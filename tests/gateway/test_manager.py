"""GatewayManager safety-validated command routing tests."""

import pytest

from adapters.mock_biped.adapter import MockBipedAdapter
from robot_hub.core import (
    CommandRequest,
    CommandStatus,
    ErrorCode,
    JointTarget,
    SafetyState,
    SetJointTargetsCommand,
    StopCommand,
    StopType,
)
from robot_hub.device.registry import AdapterRegistry
from robot_hub.gateway.manager import GatewayManager


@pytest.fixture
async def manager():
    registry = AdapterRegistry()
    adapter = MockBipedAdapter()
    registry.register(adapter)
    manager = GatewayManager(registry)
    yield manager
    await adapter.disconnect()


async def test_connect_and_disconnect(manager):
    await manager.connect_robot("mock_biped_8dof")
    await manager.disconnect_robot("mock_biped_8dof")


async def test_unknown_robot_returns_device_not_found(manager):
    result = await manager.send_command(CommandRequest(
        request_id="r",
        robot_id="ghost",
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.0)]),
    ))
    assert result.status == CommandStatus.FAILED
    assert result.error_code == ErrorCode.DEVICE_NOT_FOUND


async def test_motion_rejected_when_disconnected(manager):
    result = await manager.send_command(CommandRequest(
        request_id="r",
        robot_id="mock_biped_8dof",
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.0)]),
    ))
    assert result.status == CommandStatus.REJECTED
    assert result.error_code == ErrorCode.DEVICE_NOT_CONNECTED


async def test_valid_motion_accepted(manager):
    await manager.connect_robot("mock_biped_8dof")
    result = await manager.send_command(CommandRequest(
        request_id="r",
        robot_id="mock_biped_8dof",
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.4)]),
    ))
    assert result.status == CommandStatus.ACCEPTED
    assert result.request_id == "r"


async def test_out_of_limit_motion_rejected(manager):
    await manager.connect_robot("mock_biped_8dof")
    result = await manager.send_command(CommandRequest(
        request_id="r",
        robot_id="mock_biped_8dof",
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=9.9)]),
    ))
    assert result.status == CommandStatus.REJECTED
    assert result.error_code == ErrorCode.JOINT_LIMIT_VIOLATION


async def test_e_stop_rejects_motion_via_manager(manager):
    await manager.connect_robot("mock_biped_8dof")
    await manager.send_command(CommandRequest(
        request_id="estop",
        robot_id="mock_biped_8dof",
        command=StopCommand(stop_type=StopType.EMERGENCY_STOP),
    ))
    result = await manager.send_command(CommandRequest(
        request_id="motion",
        robot_id="mock_biped_8dof",
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.0)]),
    ))
    assert result.status == CommandStatus.REJECTED
    assert result.error_code == ErrorCode.E_STOP_ACTIVE


async def test_reconnect_does_not_clear_estop(manager):
    await manager.connect_robot("mock_biped_8dof")
    await manager.send_command(CommandRequest(
        request_id="estop",
        robot_id="mock_biped_8dof",
        command=StopCommand(stop_type=StopType.EMERGENCY_STOP),
    ))
    await manager.disconnect_robot("mock_biped_8dof")
    await manager.connect_robot("mock_biped_8dof")
    adapter = manager.registry.require("mock_biped_8dof")
    assert adapter.get_status().safety_state == SafetyState.E_STOP
    adapter.reset_estop()  # manual reset is the only way out
    assert adapter.get_status().safety_state == SafetyState.READY
