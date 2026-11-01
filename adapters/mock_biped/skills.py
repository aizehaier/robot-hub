"""Mock Biped skills.

``stand`` is a *framework validation* skill: it drives the mock's 8 joints to a
neutral pose through the normal safety-validated control path. It does NOT
simulate real biped dynamics and must not be read as a real standing behaviour.
"""

import asyncio

from robot_hub.core import (
    CommandRequest,
    CommandStatus,
    ErrorCode,
    JointTarget,
    SetJointTargetsCommand,
)
from robot_hub.skills import (
    ExecutionMode,
    ParameterSpec,
    SafetyRequirements,
    SkillExecutionResult,
    SkillExecutionContext,
    SkillExecutor,
    SkillManifest,
    StopPolicy,
)

# MOCK neutral pose (测试数据，非真实站立姿态)
STAND_POSE: dict[str, float] = {f"j{i}": 0.0 for i in range(8)}


class StandSkillExecutor(SkillExecutor):
    def __init__(self, pose: dict[str, float]) -> None:
        self._pose = pose
        self._stop_events: dict[str, asyncio.Event] = {}

    async def execute(self, context: SkillExecutionContext) -> SkillExecutionResult:
        command = SetJointTargetsCommand(
            targets=[JointTarget(joint_id=j, position=p) for j, p in self._pose.items()]
        )
        result = await context.manager.send_command(
            CommandRequest(
                request_id=f"skill-{context.execution_id}",
                robot_id=context.robot_id,
                session_id=context.execution_id,  # identify as this skill's motion owner
                command=command,
            )
        )
        if result.status != CommandStatus.ACCEPTED:
            return SkillExecutionResult(
                error_code=result.error_code or ErrorCode.SKILL_FAILED,
                error_message=result.message,
            )

        duration = float(context.parameters.get("duration", 1.0))
        stop_event = asyncio.Event()
        self._stop_events[context.execution_id] = stop_event
        try:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=duration)
            except asyncio.TimeoutError:
                pass  # hold duration elapsed -> normal completion
        finally:
            self._stop_events.pop(context.execution_id, None)
        return SkillExecutionResult()

    async def stop(self, context: SkillExecutionContext) -> None:
        event = self._stop_events.get(context.execution_id)
        if event is not None:
            event.set()


def build_stand_skill() -> tuple[SkillManifest, SkillExecutor]:
    manifest = SkillManifest(
        skill_id="stand",
        name="Stand",
        version="0.1.0",
        description=(
            "Command the mock biped's 8 joints to a neutral pose "
            "(MOCK: not a real standing behaviour)."
        ),
        required_capabilities=["joint_control"],
        supported_device_types=["biped"],
        parameters={
            "duration": ParameterSpec(
                type="number",
                description="hold time in seconds",
                required=False,
                default=1.0,
                minimum=0.0,
                maximum=5.0,
            ),
        },
        safety_requirements=SafetyRequirements(requires_ready=True),
        timeout_ms=10000,
        execution_mode=ExecutionMode.MOTION,
        stop_policy=StopPolicy.GRACEFUL,
    )
    return manifest, StandSkillExecutor(STAND_POSE)
