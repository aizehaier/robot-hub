"""SerialBipedAdapter tests using a fake serial object (no real COM port)."""

import asyncio
import json
import time

import serial

from adapters.serial_biped.adapter import SerialBipedAdapter
from adapters.serial_biped.transport import SerialTransport
from robot_hub.core import (
    CommandStatus,
    ConnectionStatus,
    ErrorCode,
    JointTarget,
    SetJointTargetsCommand,
    StopCommand,
    StopType,
)


class FakeSerial:
    def __init__(self, chunks=(), in_waiting=0):
        self._chunks = list(chunks)
        self.in_waiting = in_waiting
        self.writes = []
        self.closed = False

    def read(self, n=1):
        if not self._chunks:
            time.sleep(0.01)  # simulate real serial read timeout; avoid busy-loop
            return b""
        item = self._chunks.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed = True

    def write(self, data):
        self.writes.append(data)


def _frame_bytes(seq):
    return json.dumps({
        "protocol_version": "1.0",
        "device_id": "c3_mock_001",
        "device_type": "simulated_biped",
        "hardware": "ESP32-C3 SuperMini",
        "simulated": True,
        "seq": seq,
        "timestamp_ms": seq * 20,
        "joints": [{"joint_id": f"joint_{i}", "position": 0.1, "velocity": 0.0} for i in range(1, 9)],
        "imu": {"acceleration": {"x": 0.0, "y": 0.0, "z": 9.81, "unit": "m/s^2"},
                "angular_velocity": {"x": 0.0, "y": 0.0, "z": 0.0, "unit": "rad/s"},
                "orientation": None},
    }).encode()


def _adapter(chunks):
    fake = FakeSerial(chunks=chunks)
    transport = SerialTransport(
        "TEST", 460800, read_timeout=0.05, queue_size=8, serial_factory=lambda: fake
    )
    return SerialBipedAdapter(transport=transport), fake


async def _wait_telemetry(adapter, timeout=1.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        frame = adapter.get_latest_telemetry()
        if frame is not None:
            return frame
        await asyncio.sleep(0.02)
    return None


async def test_connect_receive_and_publish():
    adapter, _ = _adapter([_frame_bytes(0) + b"\n", _frame_bytes(1) + b"\n"])
    await adapter.connect()
    assert adapter.connection_status == ConnectionStatus.CONNECTED
    await asyncio.sleep(0.2)  # let both frames (seq 0 and 1) be processed
    frame = adapter.get_latest_telemetry()
    assert frame is not None
    assert frame.robot_id == "c3_mock_001"
    assert frame.seq == 1  # latest frame
    assert len(frame.joint_states) == 8
    assert frame.joint_states[0].actual_position == 0.1
    assert frame.joint_states[0].target_position is None  # no commanded target
    await adapter.disconnect()
    assert adapter.connection_status == ConnectionStatus.DISCONNECTED


async def test_utc_timestamp_is_receive_time():
    adapter, _ = _adapter([_frame_bytes(0) + b"\n"])
    await adapter.connect()
    frame = await _wait_telemetry(adapter)
    now_ms = int(time.time() * 1000)
    assert frame is not None
    assert abs(frame.timestamp_ms - now_ms) < 5000  # ~UTC receive time, not device millis
    assert frame.timestamp_ms != 0
    await adapter.disconnect()


async def test_set_joint_targets_read_only():
    adapter, _ = _adapter([])
    await adapter.connect()
    result = await adapter.set_joint_targets(
        "r", SetJointTargetsCommand(targets=[JointTarget(joint_id="joint_1", position=0.0)])
    )
    assert result.status == CommandStatus.FAILED
    assert result.error_code == ErrorCode.UNAUTHORIZED_COMMAND
    await adapter.disconnect()


async def test_stop_read_only():
    adapter, _ = _adapter([])
    await adapter.connect()
    result = await adapter.stop("r", StopCommand(stop_type=StopType.EMERGENCY_STOP))
    assert result.error_code == ErrorCode.UNAUTHORIZED_COMMAND
    await adapter.disconnect()


async def test_seq_reset_not_a_gap():
    adapter, _ = _adapter([_frame_bytes(100) + b"\n", _frame_bytes(1) + b"\n"])
    await adapter.connect()
    await asyncio.sleep(0.2)
    stats = adapter.get_stats()
    assert stats["sequence_gaps"] == 0  # not counted as a gap
    assert stats["device_resets"] == 1  # seq AND timestamp dropped -> device reset
    await adapter.disconnect()


async def test_identity_mismatch_rejected():
    bad = json.dumps({
        "device_id": "other_device", "seq": 0, "timestamp_ms": 0,
        "joints": [], "imu": None,
    }).encode()
    adapter, _ = _adapter([bad + b"\n"])
    await adapter.connect()
    await asyncio.sleep(0.2)
    assert adapter.get_latest_telemetry() is None  # mismatched frame NOT published
    assert adapter.get_stats()["identity_mismatch"] == 1
    await adapter.disconnect()


async def test_duplicate_seq_counted():
    adapter, _ = _adapter([_frame_bytes(5) + b"\n", _frame_bytes(5) + b"\n"])
    await adapter.connect()
    await asyncio.sleep(0.2)
    assert adapter.get_stats()["duplicate_frames"] == 1
    await adapter.disconnect()


async def test_out_of_order_not_reset():
    def frame(seq, ts):
        d = json.loads(_frame_bytes(seq).decode())
        d["timestamp_ms"] = ts
        return json.dumps(d).encode()

    adapter, _ = _adapter([frame(5, 100) + b"\n", frame(3, 3000) + b"\n"])
    await adapter.connect()
    await asyncio.sleep(0.2)
    stats = adapter.get_stats()
    assert stats["out_of_order"] == 1  # seq dropped but timestamp increased
    assert stats["device_resets"] == 0
    await adapter.disconnect()


async def test_reconnect_creates_new_session():
    adapter, _ = _adapter([_frame_bytes(0) + b"\n"])
    await adapter.connect()
    await asyncio.sleep(0.15)
    sid1 = adapter.get_stats()["current_session_id"]
    await adapter.disconnect()
    await adapter.connect()
    stats = adapter.get_stats()
    assert stats["current_session_id"] != sid1
    assert stats["reconnect_count"] == 2
    assert stats["frames_received"] == 0  # per-session counters reset
    await adapter.disconnect()


async def test_unplug_sets_fault():
    adapter, _ = _adapter([b"data\n", serial.SerialException("unplugged")])
    await adapter.connect()
    await asyncio.sleep(0.3)
    assert adapter.connection_status == ConnectionStatus.FAULT
    await adapter.disconnect()


async def test_device_identity():
    adapter, _ = _adapter([])
    info = adapter.get_device_info()
    assert info.robot_id == "c3_mock_001"
    assert info.robot_type == "simulated_biped"
    assert info.manufacturer == "ESP32-C3 SuperMini"
    ids = {c.id for c in info.capabilities}
    assert {"imu_read", "simulation"} <= ids
    assert "joint_control" not in ids  # read-only: does NOT advertise control


async def test_no_serial_write():
    adapter, fake = _adapter([_frame_bytes(0) + b"\n"])
    await adapter.connect()
    await _wait_telemetry(adapter)
    await adapter.set_joint_targets(
        "r", SetJointTargetsCommand(targets=[JointTarget(joint_id="joint_1", position=0.5)])
    )
    await adapter.disconnect()
    assert fake.writes == []  # the adapter never wrote to the serial port
