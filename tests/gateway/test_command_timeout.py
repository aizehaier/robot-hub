"""Command timeout and velocity limit tests."""

import time

import pytest

from adapters.mock_biped.adapter import MockBipedAdapter
from robot_hub.core import (
    CommandRequest,
    CommandStatus,
    ErrorCode,
    JointTarget,
    SetJointTargetsCommand,
)
from robot_hub.device.registry import AdapterRegistry
from robot_hub.gateway.manager import GatewayManager


@pytest.fixture
async def slow_manager():
    registry = AdapterRegistry()
    adapter = MockBipedAdapter(latency_ms=200)  # slow simulated command
    registry.register(adapter)
    manager = GatewayManager(registry, default_command_timeout_ms=50)
    await manager.connect_robot("mock_biped_8dof")
    yield manager
    await manager.disconnect_robot("mock_biped_8dof")


async def test_command_execution_timeout(slow_manager):
    result = await slow_manager.send_command(CommandRequest(
        request_id="r",
        robot_id="mock_biped_8dof",
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.1)]),
    ))
    assert result.status == CommandStatus.FAILED
    assert result.error_code == ErrorCode.COMMAND_EXECUTION_TIMEOUT


async def test_expired_command_rejected(slow_manager):
    past = int(time.time() * 1000) - 10000  # issued 10s ago
    result = await slow_manager.send_command(CommandRequest(
        request_id="r",
        robot_id="mock_biped_8dof",
        timestamp_ms=past,
        command=SetJointTargetsCommand(
            targets=[JointTarget(joint_id="j0", position=0.1)], timeout_ms=100
        ),
    ))
    assert result.status == CommandStatus.FAILED
    assert result.error_code == ErrorCode.COMMAND_EXECUTION_TIMEOUT


async def test_velocity_limit_rejected():
    registry = AdapterRegistry()
    adapter = MockBipedAdapter()  # mock velocity limit is 6.0 rad/s
    registry.register(adapter)
    manager = GatewayManager(registry)
    await manager.connect_robot("mock_biped_8dof")
    result = await manager.send_command(CommandRequest(
        request_id="r",
        robot_id="mock_biped_8dof",
        command=SetJointTargetsCommand(
            targets=[JointTarget(joint_id="j0", position=0.0, velocity=100.0)]
        ),
    ))
    assert result.status == CommandStatus.REJECTED
    assert result.error_code == ErrorCode.VELOCITY_LIMIT_VIOLATION
    await manager.disconnect_robot("mock_biped_8dof")
