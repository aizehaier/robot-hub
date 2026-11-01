"""GatewayManager: device lifecycle + safety-validated command routing.

This is the *only* entry point that turns a client command into adapter
calls. The ``SafetyGate`` runs before any motion command reaches an adapter,
so a concrete adapter cannot bypass platform safety by being called directly.

Motion commands also carry an execution timeout: a command that exceeds its
validity window is rejected, and a command whose execution takes too long is
aborted with ``COMMAND_EXECUTION_TIMEOUT`` (distinct from
``DEVICE_COMMUNICATION_TIMEOUT``, which is a device-level comms failure).
"""

import asyncio
import time

from ..core import (
    CommandRequest,
    CommandResult,
    CommandStatus,
    ConnectionStatus,
    ErrorCode,
    SafetyState,
    SetJointTargetsCommand,
    StopCommand,
)
from ..device.adapter import DeviceAdapter
from ..device.exceptions import DeviceError
from ..device.registry import AdapterRegistry
from ..safety.gate import SafetyGate
from .telemetry import TelemetryHub


class GatewayManager:
    def __init__(
        self,
        registry: AdapterRegistry,
        safety_gate: SafetyGate | None = None,
        telemetry_hub: TelemetryHub | None = None,
        default_command_timeout_ms: int = 1000,
    ) -> None:
        self.registry = registry
        self.safety_gate = safety_gate or SafetyGate()
        self.telemetry_hub = telemetry_hub
        self.default_command_timeout_ms = default_command_timeout_ms
        self._motion_owner: dict[str, str] = {}  # robot_id -> owner token
        self._admission_locks: dict[str, asyncio.Lock] = {}  # robot_id -> admission lock

    async def connect_robot(self, robot_id: str) -> None:
        adapter = self.registry.require(robot_id)
        await adapter.connect()
        if self.telemetry_hub is not None:
            self.telemetry_hub.attach(adapter)

    async def disconnect_robot(self, robot_id: str) -> None:
        adapter = self.registry.require(robot_id)
        if self.telemetry_hub is not None:
            self.telemetry_hub.detach(adapter)
        await adapter.disconnect()

    def safety_state(self, robot_id: str) -> SafetyState:
        return self.registry.require(robot_id).get_status().safety_state

    def start_activity(self, robot_id: str) -> None:
        self._call_optional(robot_id, "start_activity")

    def complete_activity(self, robot_id: str) -> None:
        self._call_optional(robot_id, "complete_activity")

    def recover_safety(self, robot_id: str, *, conditions_ok: bool) -> None:
        self._call_optional(robot_id, "recover_safety", conditions_ok=conditions_ok)

    def _call_optional(self, robot_id: str, method: str, **kwargs) -> None:
        adapter = self.registry.require(robot_id)
        fn = getattr(adapter, method, None)
        if fn is None:
            raise DeviceError(f"adapter does not support safety hook: {method}")
        fn(**kwargs)

    async def try_begin_motion(self, robot_id: str, owner: str) -> bool:
        """Acquire the robot's single motion-control slot; False if already owned.

        Atomic with respect to command admission: it runs under the per-robot
        admission lock, so a manual command can never pass its ownership check
        in the gap between a skill's check and its acquisition.
        """
        lock = self._admission_locks.setdefault(robot_id, asyncio.Lock())
        async with lock:
            if robot_id in self._motion_owner:
                return False
            self._motion_owner[robot_id] = owner
            return True

    def end_motion(self, robot_id: str, owner: str) -> None:
        """Release the motion slot if ``owner`` still holds it."""
        if self._motion_owner.get(robot_id) == owner:
            del self._motion_owner[robot_id]

    def motion_owner(self, robot_id: str) -> str | None:
        return self._motion_owner.get(robot_id)

    async def send_command(self, request: CommandRequest) -> CommandResult:
        adapter = self.registry.get(request.robot_id)
        if adapter is None:
            return CommandResult(
                request_id=request.request_id,
                status=CommandStatus.FAILED,
                error_code=ErrorCode.DEVICE_NOT_FOUND,
                message=f"unknown robot: {request.robot_id}",
            )

        command = request.command

        # Stop commands are always allowed -- they are how you reach a safe state.
        if isinstance(command, StopCommand):
            return await self._run(adapter, request.request_id, command)

        # Motion commands: connection check, then safety gate.
        if adapter.connection_status != ConnectionStatus.CONNECTED:
            return CommandResult(
                request_id=request.request_id,
                status=CommandStatus.REJECTED,
                error_code=ErrorCode.DEVICE_NOT_CONNECTED,
                message="device not connected",
            )

        # Admission lock: makes the ownership check + safety check + execution
        # atomic per robot, so a manual command cannot slip past the ownership
        # check and then execute after a skill acquires control.
        lock = self._admission_locks.setdefault(request.robot_id, asyncio.Lock())
        async with lock:
            owner = self._motion_owner.get(request.robot_id)
            if owner is not None and request.session_id != owner:
                return CommandResult(
                    request_id=request.request_id,
                    status=CommandStatus.REJECTED,
                    error_code=ErrorCode.SKILL_ALREADY_RUNNING,
                    message="motion already controlled by another session",
                )

            error = self.safety_gate.check_motion(
                command, adapter.get_joint_specs(), adapter.get_status().safety_state
            )
            if error is not None:
                return CommandResult(
                    request_id=request.request_id,
                    status=CommandStatus.REJECTED,
                    error_code=error,
                    message=error.name,
                )

            timeout_ms = command.timeout_ms or self.default_command_timeout_ms
            if request.timestamp_ms is not None:
                if int(time.time() * 1000) - request.timestamp_ms > timeout_ms:
                    return CommandResult(
                        request_id=request.request_id,
                        status=CommandStatus.FAILED,
                        error_code=ErrorCode.COMMAND_EXECUTION_TIMEOUT,
                        message="command already expired",
                    )

            try:
                return await asyncio.wait_for(
                    adapter.set_joint_targets(request.request_id, command),
                    timeout=timeout_ms / 1000.0,
                )
            except asyncio.TimeoutError:
                return CommandResult(
                    request_id=request.request_id,
                    status=CommandStatus.FAILED,
                    error_code=ErrorCode.COMMAND_EXECUTION_TIMEOUT,
                    message="command execution timed out",
                )
            except DeviceError as exc:
                return CommandResult(
                    request_id=request.request_id,
                    status=CommandStatus.FAILED,
                    error_code=exc.code,
                    message=str(exc),
                )

    async def _run(
        self, adapter: DeviceAdapter, request_id: str, command
    ) -> CommandResult:
        try:
            if isinstance(command, StopCommand):
                return await adapter.stop(request_id, command)
            return await adapter.set_joint_targets(request_id, command)
        except DeviceError as exc:
            return CommandResult(
                request_id=request_id,
                status=CommandStatus.FAILED,
                error_code=exc.code,
                message=str(exc),
            )
