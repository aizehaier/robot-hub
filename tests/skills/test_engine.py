"""Skill Engine execution tests."""

import asyncio

import pytest

from adapters.mock_biped.adapter import MockBipedAdapter
from adapters.mock_biped.skills import build_stand_skill
from robot_hub.core import CommandRequest, ErrorCode, SafetyState, StopCommand, StopType
from robot_hub.device.registry import AdapterRegistry
from robot_hub.gateway.manager import GatewayManager
from robot_hub.skills import (
    ExecutionMode,
    ExecutionStatus,
    SkillEngine,
    SkillExecutionLogStore,
    SkillExecutionResult,
    SkillExecutor,
    SkillManifest,
    SkillNotFoundError,
    SkillRegistry,
)


class _SlowExecutor(SkillExecutor):
    async def execute(self, context):
        await asyncio.sleep(10.0)
        return SkillExecutionResult()

    async def stop(self, context):
        return None


class _BrokenExecutor(SkillExecutor):
    async def execute(self, context):
        raise RuntimeError("boom")

    async def stop(self, context):
        return None


@pytest.fixture
async def engine_ctx():
    registry = AdapterRegistry()
    adapter = MockBipedAdapter()
    registry.register(adapter)
    manager = GatewayManager(registry)
    skill_registry = SkillRegistry()
    manifest, executor = build_stand_skill()
    skill_registry.register(manifest, executor)
    log_store = SkillExecutionLogStore()
    engine = SkillEngine(skill_registry, manager, log_store=log_store)
    await manager.connect_robot("mock_biped_8dof")
    yield engine, manager, adapter
    await manager.disconnect_robot("mock_biped_8dof")
    await log_store.close()


async def test_stand_normal_execution(engine_ctx):
    engine, _manager, _adapter = engine_ctx
    execution = await engine.execute_skill(
        "mock_biped_8dof", "stand", parameters={"duration": 0.1}
    )
    assert execution.status == ExecutionStatus.PENDING
    execution = await engine.wait_execution(execution.execution_id, timeout=2.0)
    assert execution.status == ExecutionStatus.COMPLETED


async def test_stand_status_query(engine_ctx):
    engine, _manager, _adapter = engine_ctx
    execution = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 0.2})
    status = engine.get_execution(execution.execution_id).status
    assert status in (ExecutionStatus.PENDING, ExecutionStatus.RUNNING)
    await engine.wait_execution(execution.execution_id, timeout=2.0)
    assert engine.get_execution(execution.execution_id).status == ExecutionStatus.COMPLETED


async def test_stop_skill(engine_ctx):
    engine, _manager, _adapter = engine_ctx
    execution = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 5.0})
    await asyncio.sleep(0.15)  # let it start and create its stop event
    execution = await engine.stop_skill(execution.execution_id)
    assert execution.status == ExecutionStatus.STOPPED


async def test_concurrent_motion_rejected(engine_ctx):
    engine, _manager, _adapter = engine_ctx
    e1 = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 0.4})
    await asyncio.sleep(0.05)
    e2 = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 0.1})
    assert e2.status == ExecutionStatus.REJECTED
    assert e2.error_code == ErrorCode.SKILL_ALREADY_RUNNING
    await engine.wait_execution(e1.execution_id, timeout=2.0)


async def test_different_robots_parallel():
    registry = AdapterRegistry()
    registry.register(MockBipedAdapter(robot_id="mock_a"))
    registry.register(MockBipedAdapter(robot_id="mock_b"))
    manager = GatewayManager(registry)
    skill_registry = SkillRegistry()
    manifest, executor = build_stand_skill()
    skill_registry.register(manifest, executor)
    engine = SkillEngine(skill_registry, manager)
    await manager.connect_robot("mock_a")
    await manager.connect_robot("mock_b")
    e1 = await engine.execute_skill("mock_a", "stand", parameters={"duration": 0.3})
    e2 = await engine.execute_skill("mock_b", "stand", parameters={"duration": 0.3})
    assert e2.status != ExecutionStatus.REJECTED
    r1 = await engine.wait_execution(e1.execution_id, timeout=2.0)
    r2 = await engine.wait_execution(e2.execution_id, timeout=2.0)
    assert r1.status == ExecutionStatus.COMPLETED
    assert r2.status == ExecutionStatus.COMPLETED
    await manager.disconnect_robot("mock_a")
    await manager.disconnect_robot("mock_b")


async def test_skill_timeout(engine_ctx):
    engine, _manager, _adapter = engine_ctx
    engine.registry.register(
        SkillManifest(
            skill_id="slow", name="Slow", version="0.1.0",
            timeout_ms=100, execution_mode=ExecutionMode.MOTION,
        ),
        _SlowExecutor(),
    )
    execution = await engine.execute_skill("mock_biped_8dof", "slow")
    execution = await engine.wait_execution(execution.execution_id, timeout=2.0)
    assert execution.status == ExecutionStatus.TIMEOUT
    assert execution.error_code == ErrorCode.SKILL_TIMEOUT


async def test_capability_missing(engine_ctx):
    engine, _manager, _adapter = engine_ctx
    engine.registry.register(
        SkillManifest(
            skill_id="needs_arm", name="X", version="0.1.0",
            required_capabilities=["arm_control"],
        ),
        _BrokenExecutor(),
    )
    execution = await engine.execute_skill("mock_biped_8dof", "needs_arm")
    assert execution.status == ExecutionStatus.REJECTED
    assert execution.error_code == ErrorCode.SKILL_CAPABILITY_MISSING


async def test_invalid_parameters(engine_ctx):
    engine, _manager, _adapter = engine_ctx
    execution = await engine.execute_skill(
        "mock_biped_8dof", "stand", parameters={"duration": 999.0}
    )
    assert execution.status == ExecutionStatus.REJECTED
    assert execution.error_code == ErrorCode.INVALID_PARAMETER


async def test_estop_rejects_skill(engine_ctx):
    engine, manager, _adapter = engine_ctx
    await manager.send_command(CommandRequest(
        request_id="r", robot_id="mock_biped_8dof",
        command=StopCommand(stop_type=StopType.EMERGENCY_STOP),
    ))
    execution = await engine.execute_skill("mock_biped_8dof", "stand")
    assert execution.status == ExecutionStatus.REJECTED
    assert execution.error_code == ErrorCode.E_STOP_ACTIVE


async def test_soft_stop_rejects_skill(engine_ctx):
    engine, manager, _adapter = engine_ctx
    await manager.send_command(CommandRequest(
        request_id="r", robot_id="mock_biped_8dof",
        command=StopCommand(stop_type=StopType.SOFTWARE_STOP),
    ))
    execution = await engine.execute_skill("mock_biped_8dof", "stand")
    assert execution.status == ExecutionStatus.REJECTED
    assert execution.error_code == ErrorCode.SOFT_STOP_ACTIVE


async def test_not_connected_rejects():
    registry = AdapterRegistry()
    registry.register(MockBipedAdapter())
    manager = GatewayManager(registry)
    skill_registry = SkillRegistry()
    manifest, executor = build_stand_skill()
    skill_registry.register(manifest, executor)
    engine = SkillEngine(skill_registry, manager)
    execution = await engine.execute_skill("mock_biped_8dof", "stand")
    assert execution.status == ExecutionStatus.REJECTED
    assert execution.error_code == ErrorCode.DEVICE_NOT_CONNECTED


async def test_execution_exception(engine_ctx):
    engine, _manager, _adapter = engine_ctx
    engine.registry.register(
        SkillManifest(skill_id="broken", name="B", version="0.1.0"), _BrokenExecutor()
    )
    execution = await engine.execute_skill("mock_biped_8dof", "broken")
    execution = await engine.wait_execution(execution.execution_id, timeout=2.0)
    assert execution.status == ExecutionStatus.FAILED


async def test_skill_not_found(engine_ctx):
    engine, _manager, _adapter = engine_ctx
    with pytest.raises(SkillNotFoundError):
        await engine.execute_skill("mock_biped_8dof", "ghost")


async def test_log_records_execution(engine_ctx):
    engine, _manager, _adapter = engine_ctx
    execution = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 0.1})
    await engine.wait_execution(execution.execution_id, timeout=2.0)
    rows = await engine.log_store.query("mock_biped_8dof")
    assert any(r.execution_id == execution.execution_id and r.status == ExecutionStatus.COMPLETED for r in rows)


async def test_stop_skill_notifies_device(engine_ctx):
    engine, _manager, adapter = engine_ctx
    execution = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 5.0})
    await asyncio.sleep(0.15)
    execution = await engine.stop_skill(execution.execution_id)
    assert execution.status == ExecutionStatus.STOPPED
    # the device actually received a StopType.STOP_SKILL stop request
    assert StopType.STOP_SKILL in adapter.received_stops()


async def test_stop_skill_cleans_up_task_and_lock(engine_ctx):
    engine, manager, _adapter = engine_ctx
    execution = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 5.0})
    await asyncio.sleep(0.15)
    await engine.stop_skill(execution.execution_id)
    assert execution.execution_id not in engine._tasks  # task cleaned up
    assert manager.motion_owner("mock_biped_8dof") is None  # motion lock released


async def test_stop_skill_does_not_clear_estop(engine_ctx):
    engine, manager, adapter = engine_ctx
    execution = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 5.0})
    await asyncio.sleep(0.15)
    await manager.send_command(CommandRequest(
        request_id="estop", robot_id="mock_biped_8dof",
        command=StopCommand(stop_type=StopType.EMERGENCY_STOP),
    ))
    assert adapter.get_status().safety_state == SafetyState.E_STOP
    execution = await engine.stop_skill(execution.execution_id)
    assert execution.status == ExecutionStatus.STOPPED
    # STOP_SKILL must NOT clear the latched E_STOP
    assert adapter.get_status().safety_state == SafetyState.E_STOP


async def test_stop_skill_reports_failure_when_device_stop_fails(engine_ctx):
    engine, manager, _adapter = engine_ctx
    execution = await engine.execute_skill("mock_biped_8dof", "stand", parameters={"duration": 5.0})
    await asyncio.sleep(0.15)
    await manager.disconnect_robot("mock_biped_8dof")  # device goes offline
    execution = await engine.stop_skill(execution.execution_id)
    # the device did not accept the stop -> do NOT report a clean stop
    assert execution.status == ExecutionStatus.FAILED
