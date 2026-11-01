"""Mock Biped adapter behaviour tests (behaviour, not just existence)."""

import asyncio

import pytest

from adapters.mock_biped.adapter import MockBipedAdapter
from robot_hub.core import (
    CommandStatus,
    ConnectionStatus,
    ErrorCode,
    JointTarget,
    SafetyState,
    SetJointTargetsCommand,
    StopCommand,
    StopType,
)


@pytest.fixture
async def adapter():
    a = MockBipedAdapter()
    yield a
    await a.disconnect()


async def test_connect(adapter):
    await adapter.connect()
    assert adapter.connection_status == ConnectionStatus.CONNECTED


async def test_disconnect(adapter):
    await adapter.connect()
    await adapter.disconnect()
    assert adapter.connection_status == ConnectionStatus.DISCONNECTED


async def test_8_joints_generated(adapter):
    await adapter.connect()
    await asyncio.sleep(0.1)
    frame = adapter.get_latest_telemetry()
    assert frame is not None
    assert len(frame.joint_states) == 8


async def test_imu_generated(adapter):
    await adapter.connect()
    await asyncio.sleep(0.1)
    frame = adapter.get_latest_telemetry()
    assert frame.imu is not None
    assert frame.imu.acceleration.unit == "m/s^2"
    assert abs(frame.imu.acceleration.z - 9.81) < 0.2  # 含重力
    assert frame.imu.orientation is None  # 未融合


async def test_telemetry_rate_approx_50hz(adapter):
    await adapter.connect()
    await asyncio.sleep(0.2)  # let the loop spin up
    seq0 = adapter.get_latest_telemetry().seq
    await asyncio.sleep(1.0)
    seq1 = adapter.get_latest_telemetry().seq
    rate = seq1 - seq0
    assert 40 <= rate <= 60, f"expected ~50Hz, measured {rate}Hz over 1.0s"


async def test_single_joint_control(adapter):
    await adapter.connect()
    result = await adapter.set_joint_targets(
        "req",
        SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.5)]),
    )
    assert result.status == CommandStatus.ACCEPTED
    await asyncio.sleep(0.1)
    frame = adapter.get_latest_telemetry()
    assert frame.joint_states[0].target_position == 0.5


async def test_inject_timeout(adapter):
    await adapter.connect()
    await adapter.inject_timeout()
    assert adapter.connection_status == ConnectionStatus.FAULT
    codes = [e.code for e in adapter.get_status().errors]
    assert ErrorCode.DEVICE_COMMUNICATION_TIMEOUT in codes


async def test_inject_connection_loss_stops_telemetry(adapter):
    await adapter.connect()
    await asyncio.sleep(0.1)
    await adapter.inject_connection_loss()
    assert adapter.connection_status == ConnectionStatus.FAULT
    seq = adapter.get_latest_telemetry().seq
    await asyncio.sleep(0.1)
    assert adapter.get_latest_telemetry().seq == seq  # telemetry stopped


async def test_e_stop_rejects_motion_at_adapter(adapter):
    await adapter.connect()
    await adapter.stop("req", StopCommand(stop_type=StopType.EMERGENCY_STOP))
    assert adapter.get_status().safety_state == SafetyState.E_STOP
    result = await adapter.set_joint_targets(
        "req",
        SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.0)]),
    )
    assert result.status == CommandStatus.FAILED
    assert result.error_code == ErrorCode.E_STOP_ACTIVE


async def test_instances_do_not_share_state():
    a1 = MockBipedAdapter(robot_id="mock_a")
    a2 = MockBipedAdapter(robot_id="mock_b")
    await a1.connect()
    await asyncio.sleep(0.05)
    await a1.set_joint_targets(
        "req",
        SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.5)]),
    )
    # a2 is untouched: no telemetry, still disconnected
    assert a2.get_latest_telemetry() is None
    assert a2.connection_status == ConnectionStatus.DISCONNECTED
    await a1.disconnect()
