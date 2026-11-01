"""Control arbitration and velocity audit tests."""

import asyncio

import pytest
from pydantic import ValidationError

from adapters.mock_biped.adapter import MockBipedAdapter
from adapters.mock_biped.skills import build_stand_skill
from robot_hub.core import (
    CommandRequest,
    CommandStatus,
    ErrorCode,
    JointTarget,
    SetJointTargetsCommand,
)
from robot_hub.device.registry import AdapterRegistry
from robot_hub.gateway.manager import GatewayManager
from robot_hub.skills import (
    ExecutionStatus,
    SkillEngine,
    SkillExecutionResult,
    SkillExecutor,
    SkillManifest,
    SkillRegistry,
)


class _BrokenExecutor(SkillExecutor):
    async def execute(self, context):
        raise RuntimeError("boom")

    async def stop(self, context):
        return None


class _SlowExecutor(SkillExecutor):
    async def execute(self, context):
        await asyncio.sleep(10.0)
        return SkillExecutionResult()

    async def stop(self, context):
        return None


class _IgnoreStopExecutor(SkillExecutor):
    async def execute(self, context):
        await asyncio.sleep(10.0)
        return SkillExecutionResult()

    async def stop(self, context):
        return None  # deliberately ignores the stop request


def _setup():
    registry = AdapterRegistry()
    adapter = MockBipedAdapter()
    registry.register(adapter)
    manager = GatewayManager(registry)
    skill_registry = SkillRegistry()
    manifest, executor = build_stand_skill()
    skill_registry.register(manifest, executor)
    engine = SkillEngine(skill_registry, manager)
    return engine, manager, adapter


async def test_missing_velocity_position_only_command_accepted():
    _engine, manager, _adapter = _setup()
    await manager.connect_robot("mock_biped_8dof")
    result = await manager.send_command(CommandRequest(
        request_id="r", robot_id="mock_biped_8dof",
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.1)]),
    ))
    assert result.status == CommandStatus.ACCEPTED
    await manager.disconnect_robot("mock_biped_8dof")


def test_negative_velocity_rejected_at_model():
    with pytest.raises(ValidationError):
        JointTarget(joint_id="j0", position=0.0, velocity=-1.0)


async def test_manual_command_rejected_during_skill():
    engine, manager, _adapter = _setup()
    await manager.connect_robot("mock_biped_8dof")
    execution = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 0.5})
    await asyncio.sleep(0.05)  # let the skill acquire motion ownership
    result = await manager.send_command(CommandRequest(
        request_id="manual", robot_id="mock_biped_8dof",
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.0)]),
    ))
    assert result.status == CommandStatus.REJECTED
    assert result.error_code == ErrorCode.SKILL_ALREADY_RUNNING
    await engine.wait_execution(execution.execution_id, timeout=2.0)
    await manager.disconnect_robot("mock_biped_8dof")


async def test_lock_released_after_skill_exception():
    engine, manager, _adapter = _setup()
    engine.registry.register(
        SkillManifest(skill_id="broken", name="B", version="0.1.0"), _BrokenExecutor()
    )
    await manager.connect_robot("mock_biped_8dof")
    e1 = await engine.execute_skill("mock_biped_8dof", "broken")
    await engine.wait_execution(e1.execution_id, timeout=2.0)
    assert e1.status == ExecutionStatus.FAILED
    assert manager.motion_owner("mock_biped_8dof") is None  # lock released on exception
    e2 = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 0.1})
    assert e2.status != ExecutionStatus.REJECTED
    await engine.wait_execution(e2.execution_id, timeout=2.0)
    await manager.disconnect_robot("mock_biped_8dof")


async def test_concurrent_skills_only_one_wins():
    engine, manager, _adapter = _setup()
    await manager.connect_robot("mock_biped_8dof")
    results = await asyncio.gather(*[
        engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 0.2})
        for _ in range(5)
    ])
    accepted = [e for e in results if e.status != ExecutionStatus.REJECTED]
    rejected = [e for e in results if e.status == ExecutionStatus.REJECTED]
    assert len(accepted) == 1, "exactly one concurrent skill must acquire motion"
    assert len(rejected) == 4
    await engine.wait_execution(accepted[0].execution_id, timeout=2.0)
    await manager.disconnect_robot("mock_biped_8dof")


async def test_lock_released_after_skill_timeout():
    engine, manager, _adapter = _setup()
    engine.registry.register(
        SkillManifest(skill_id="slow", name="S", version="0.1.0", timeout_ms=100),
        _SlowExecutor(),
    )
    await manager.connect_robot("mock_biped_8dof")
    execution = await engine.execute_skill("mock_biped_8dof", "slow")
    await engine.wait_execution(execution.execution_id, timeout=2.0)
    assert execution.status == ExecutionStatus.TIMEOUT
    assert manager.motion_owner("mock_biped_8dof") is None  # lock released on timeout
    await manager.disconnect_robot("mock_biped_8dof")


async def test_lock_released_after_force_cancel():
    registry = AdapterRegistry()
    adapter = MockBipedAdapter()
    registry.register(adapter)
    manager = GatewayManager(registry)
    skill_registry = SkillRegistry()
    skill_registry.register(
        SkillManifest(skill_id="stubborn", name="S", version="0.1.0", timeout_ms=20000),
        _IgnoreStopExecutor(),
    )
    engine = SkillEngine(skill_registry, manager, stop_timeout_ms=200)
    await manager.connect_robot("mock_biped_8dof")
    execution = await engine.execute_skill("mock_biped_8dof", "stubborn")
    await asyncio.sleep(0.1)
    execution = await engine.stop_skill(execution.execution_id)
    assert execution.status == ExecutionStatus.STOPPED  # force-cancelled -> stopped
    assert manager.motion_owner("mock_biped_8dof") is None  # lock released
    await manager.disconnect_robot("mock_biped_8dof")
