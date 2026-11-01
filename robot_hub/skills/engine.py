"""Skill Engine: the single entry point for executing and stopping skills.

Execution flow (per ``execute_skill``):

1. robot exists            -> else DeviceNotFoundError
2. skill exists            -> else SkillNotFoundError
3. validate parameters     -> else REJECTED (INVALID_PARAMETER)
4. device connected        -> else REJECTED (DEVICE_NOT_CONNECTED)
5. capabilities present    -> else REJECTED (SKILL_CAPABILITY_MISSING)
6. safety state allows     -> else REJECTED (E_STOP / SOFT_STOP / FAULT)
7. no concurrent motion    -> else REJECTED (SKILL_ALREADY_RUNNING)
8. create execution + task -> executor runs through GatewayManager only

The engine never calls an adapter directly; every control command goes through
``GatewayManager`` and therefore through the ``SafetyGate``.
"""

import asyncio
import time
import uuid

from ..core import (
    CommandRequest,
    CommandStatus,
    ConnectionStatus,
    ErrorCode,
    SafetyState,
    StopCommand,
    StopType,
)
from ..device.exceptions import DeviceNotFoundError
from ..gateway.manager import GatewayManager
from .exceptions import SkillExecutionNotFoundError
from .executor import SkillExecutionContext
from .log_store import SkillExecutionLogStore
from .manifest import ExecutionMode
from .models import ExecutionStatus, SkillExecution
from .registry import Skill, SkillRegistry


class SkillEngine:
    def __init__(
        self,
        registry: SkillRegistry,
        manager: GatewayManager,
        log_store: SkillExecutionLogStore | None = None,
        stop_timeout_ms: int = 5000,
    ) -> None:
        self.registry = registry
        self.manager = manager
        self.log_store = log_store
        self.stop_timeout_ms = stop_timeout_ms
        self._executions: dict[str, SkillExecution] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._executor_ctx: dict[str, tuple[Skill, SkillExecutionContext]] = {}

    async def execute_skill(
        self,
        robot_id: str,
        skill_id: str,
        parameters: dict | None = None,
        version: str | None = None,
    ) -> SkillExecution:
        adapter = self.manager.registry.get(robot_id)
        if adapter is None:
            raise DeviceNotFoundError(robot_id)

        skill = self.registry.get(skill_id, version)  # raises SkillNotFoundError
        manifest = skill.manifest

        try:
            resolved = manifest.validate_parameters(parameters)
        except ValueError as exc:
            return await self._reject(
                robot_id, manifest, parameters, ErrorCode.INVALID_PARAMETER, str(exc)
            )

        if adapter.connection_status != ConnectionStatus.CONNECTED:
            return await self._reject(
                robot_id, manifest, resolved, ErrorCode.DEVICE_NOT_CONNECTED,
                "device not connected",
            )

        caps = {c.id for c in adapter.get_capabilities()}
        missing = [c for c in manifest.required_capabilities if c not in caps]
        if missing:
            return await self._reject(
                robot_id, manifest, resolved, ErrorCode.SKILL_CAPABILITY_MISSING,
                f"missing capabilities: {missing}",
            )

        execution_id = uuid.uuid4().hex
        acquired = False
        if manifest.execution_mode == ExecutionMode.MOTION:
            if not await self.manager.try_begin_motion(robot_id, execution_id):
                return await self._reject(
                    robot_id, manifest, resolved, ErrorCode.SKILL_ALREADY_RUNNING,
                    "a motion skill is already running on this robot",
                )
            acquired = True

        if manifest.safety_requirements.requires_ready:
            state = adapter.get_status().safety_state
            if state != SafetyState.READY:
                if acquired:
                    self.manager.end_motion(robot_id, execution_id)
                return await self._reject(
                    robot_id, manifest, resolved, self._safety_code(state),
                    f"safety state is {state.value}",
                )

        execution = SkillExecution(
            execution_id=execution_id,
            robot_id=robot_id,
            skill_id=skill_id,
            skill_version=manifest.version,
            parameters=resolved,
            status=ExecutionStatus.PENDING,
        )
        self._executions[execution_id] = execution

        task = asyncio.create_task(self._run(execution.execution_id, skill, resolved))
        self._tasks[execution.execution_id] = task
        task.add_done_callback(lambda t: self._tasks.pop(execution.execution_id, None))
        return execution

    async def stop_skill(self, execution_id: str) -> SkillExecution:
        execution = self._executions.get(execution_id)
        if execution is None:
            raise SkillExecutionNotFoundError(execution_id)
        if execution.status not in (ExecutionStatus.PENDING, ExecutionStatus.RUNNING):
            return execution  # already terminal; idempotent

        execution.status = ExecutionStatus.STOPPING
        # Notify the device that the skill is stopping, through the safety path.
        # This is a StopType.STOP_SKILL -- it must NOT clear E_STOP.
        stop_result = await self.manager.send_command(CommandRequest(
            request_id=f"stop-skill-{execution_id}",
            robot_id=execution.robot_id,
            session_id=execution_id,
            command=StopCommand(stop_type=StopType.STOP_SKILL),
        ))
        if stop_result.status != CommandStatus.ACCEPTED:
            # The device did not accept the stop: do NOT report a clean stop.
            execution.status = ExecutionStatus.FAILED
            execution.error_code = stop_result.error_code or ErrorCode.SKILL_FAILED
            execution.error_message = (
                f"device did not accept stop: "
                f"{stop_result.message or stop_result.status.value}"
            )
            task = self._tasks.get(execution_id)
            if task is not None:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            return self._executions[execution_id]

        skill, context = self._executor_ctx.get(execution_id, (None, None))
        if skill is not None and context is not None:
            try:
                await skill.executor.stop(context)
            except Exception:
                pass

        task = self._tasks.get(execution_id)
        if task is not None:
            try:
                await asyncio.wait_for(task, timeout=self.stop_timeout_ms / 1000.0)
            except asyncio.TimeoutError:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                execution.status = ExecutionStatus.STOPPED  # force-cancelled
        return self._executions[execution_id]

    def get_execution(self, execution_id: str) -> SkillExecution:
        execution = self._executions.get(execution_id)
        if execution is None:
            raise SkillExecutionNotFoundError(execution_id)
        return execution

    def list_executions(self, robot_id: str | None = None) -> list[SkillExecution]:
        if robot_id is None:
            return list(self._executions.values())
        return [e for e in self._executions.values() if e.robot_id == robot_id]

    async def wait_execution(
        self, execution_id: str, timeout: float | None = None
    ) -> SkillExecution:
        task = self._tasks.get(execution_id)
        if task is not None:
            await asyncio.wait_for(asyncio.shield(task), timeout=timeout)
        return self._executions[execution_id]

    # --- internal ---
    async def _reject(
        self,
        robot_id: str,
        manifest,
        parameters: dict | None,
        code: ErrorCode,
        message: str,
    ) -> SkillExecution:
        execution = SkillExecution(
            execution_id=uuid.uuid4().hex,
            robot_id=robot_id,
            skill_id=manifest.skill_id,
            skill_version=manifest.version,
            parameters=parameters or {},
            status=ExecutionStatus.REJECTED,
            error_code=code,
            error_message=message,
            end_time_ms=int(time.time() * 1000),
        )
        self._executions[execution.execution_id] = execution
        if self.log_store is not None:
            await self._record(execution)
        return execution

    async def _run(self, execution_id: str, skill: Skill, params: dict) -> None:
        execution = self._executions[execution_id]
        manifest = skill.manifest
        is_motion = manifest.execution_mode == ExecutionMode.MOTION
        try:
            if is_motion:
                self._call_safe(lambda: self.manager.start_activity(execution.robot_id))
            if execution.status == ExecutionStatus.PENDING:
                execution.status = ExecutionStatus.RUNNING
                execution.start_time_ms = int(time.time() * 1000)

            context = SkillExecutionContext(
                execution_id=execution_id,
                robot_id=execution.robot_id,
                skill_id=manifest.skill_id,
                parameters=params,
                manager=self.manager,
            )
            self._executor_ctx[execution_id] = (skill, context)

            try:
                result = await asyncio.wait_for(
                    skill.executor.execute(context), timeout=manifest.timeout_ms / 1000.0
                )
            except asyncio.TimeoutError:
                execution.status = ExecutionStatus.TIMEOUT
                execution.error_code = ErrorCode.SKILL_TIMEOUT
                execution.error_message = "skill execution timed out"
            else:
                if execution.status == ExecutionStatus.STOPPING:
                    execution.status = ExecutionStatus.STOPPED
                elif result is not None and result.error_code is not None:
                    execution.status = ExecutionStatus.FAILED
                    execution.error_code = result.error_code
                    execution.error_message = result.error_message
                else:
                    execution.status = ExecutionStatus.COMPLETED
        except Exception as exc:
            if execution.status == ExecutionStatus.STOPPING:
                execution.status = ExecutionStatus.STOPPED
            else:
                execution.status = ExecutionStatus.FAILED
            if execution.error_code is None:
                execution.error_code = ErrorCode.SKILL_FAILED
            execution.error_message = str(exc)
        finally:
            execution.end_time_ms = int(time.time() * 1000)
            self._executor_ctx.pop(execution_id, None)
            if is_motion:
                self.manager.end_motion(execution.robot_id, execution_id)
                self._call_safe(lambda: self.manager.complete_activity(execution.robot_id))
            if self.log_store is not None:
                await self._record(execution)

    async def _record(self, execution: SkillExecution) -> None:
        try:
            await self.log_store.record(execution)
        except Exception:
            pass  # logging must never break the control / stop path

    @staticmethod
    def _call_safe(fn) -> None:
        try:
            fn()
        except Exception:
            pass

    @staticmethod
    def _safety_code(state: SafetyState) -> ErrorCode:
        if state == SafetyState.E_STOP:
            return ErrorCode.E_STOP_ACTIVE
        if state == SafetyState.SOFT_STOP:
            return ErrorCode.SOFT_STOP_ACTIVE
        return ErrorCode.SAFETY_STATE_INVALID
