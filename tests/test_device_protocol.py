"""Tests for the device-protocol -> TelemetryFrame mapping."""

from robot_hub.device_protocol import map_telemetry_frame

SAMPLE = {
    "protocol_version": "1.0",
    "device_id": "c3_mock_001",
    "device_type": "simulated_biped",
    "hardware": "ESP32-C3 SuperMini",
    "simulated": True,
    "seq": 42,
    "timestamp_ms": 840,  # device monotonic ms (NOT UTC)
    "joints": [
        {"joint_id": "joint_1", "position": 0.500, "velocity": 0.000},
        {"joint_id": "joint_2", "position": -0.200, "velocity": 0.100},
    ],
    "imu": {
        "acceleration": {"x": 0.0, "y": 0.0, "z": 9.810, "unit": "m/s^2"},
        "angular_velocity": {"x": 0.0, "y": 0.0, "z": 0.0, "unit": "rad/s"},
        "orientation": None,
    },
}

UTC_MS = 1700000000000


def test_map_identity_and_seq():
    frame = map_telemetry_frame(SAMPLE, UTC_MS)
    assert frame.robot_id == "c3_mock_001"
    assert frame.seq == 42


def test_timestamp_ms_uses_utc_receive_time_not_device_millis():
    frame = map_telemetry_frame(SAMPLE, UTC_MS)
    assert frame.timestamp_ms == UTC_MS  # NOT the device's 840 ms


def test_position_maps_only_to_actual_not_target():
    frame = map_telemetry_frame(SAMPLE, UTC_MS)
    j0 = frame.joint_states[0]
    assert j0.actual_position == 0.5
    assert j0.target_position is None  # device has no commanded target
    assert j0.velocity == 0.0
    assert j0.unit == "rad"


def test_map_imu_fields():
    frame = map_telemetry_frame(SAMPLE, UTC_MS)
    assert frame.imu.acceleration.z == 9.810
    assert frame.imu.acceleration.unit == "m/s^2"
    assert frame.imu.angular_velocity.unit == "rad/s"
    assert frame.imu.orientation is None
