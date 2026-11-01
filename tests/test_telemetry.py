"""Telemetry frame and system status tests."""

import pytest
from pydantic import ValidationError

from robot_hub.core import ImuState, JointState, SystemStatus, TelemetryFrame, Vector3


def test_telemetry_frame_rejects_negative_seq():
    with pytest.raises(ValidationError):
        TelemetryFrame(robot_id="mock_robot", seq=-1, timestamp_ms=0)


def test_telemetry_frame_roundtrip():
    frame = TelemetryFrame(
        robot_id="mock_robot",
        seq=0,
        timestamp_ms=1700000000000,
        joint_states=[JointState(joint_id="j0", target_position=0.0, actual_position=0.01)],
        imu=ImuState(
            acceleration=Vector3(x=0.0, y=0.0, z=9.81, unit="m/s^2"),
            angular_velocity=Vector3(x=0.0, y=0.0, z=0.0, unit="rad/s"),
        ),
    )
    data = frame.model_dump()
    assert data["seq"] == 0
    assert data["joint_states"][0]["unit"] == "rad"
    assert data["imu"]["acceleration"]["unit"] == "m/s^2"
    assert TelemetryFrame.model_validate(data) == frame


def test_system_status_defaults():
    status = SystemStatus()
    assert status.connection.value == "disconnected"
    assert status.safety_state.value == "ready"
    assert status.errors == []
    assert status.warnings == []
