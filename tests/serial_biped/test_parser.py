"""FrameParser tests (pure, no serial I/O)."""

import json

from adapters.serial_biped.parser import FrameParser


def _frame_bytes(seq):
    return json.dumps({
        "device_id": "c3_mock_001",
        "seq": seq,
        "timestamp_ms": seq * 20,
        "joints": [{"joint_id": f"joint_{i}", "position": 0.0, "velocity": 0.0} for i in range(1, 9)],
        "imu": {"acceleration": {"x": 0, "y": 0, "z": 9.81, "unit": "m/s^2"},
                "angular_velocity": {"x": 0, "y": 0, "z": 0, "unit": "rad/s"},
                "orientation": None},
    }).encode()


def test_single_frame():
    p = FrameParser()
    out = p.feed(_frame_bytes(1) + b"\n")
    assert len(out) == 1
    assert out[0]["seq"] == 1
    assert p.frames_received == 1
    assert p.frames_parsed == 1
    assert p.json_errors == 0


def test_multiple_frames_in_one_read():
    p = FrameParser()
    data = _frame_bytes(1) + b"\n" + _frame_bytes(2) + b"\n" + _frame_bytes(3) + b"\n"
    out = p.feed(data)
    assert len(out) == 3
    assert p.frames_received == 3


def test_frame_split_across_reads():
    p = FrameParser()
    full = _frame_bytes(1) + b"\n"
    half = len(full) // 2
    assert p.feed(full[:half]) == []  # no complete line yet
    out = p.feed(full[half:])
    assert len(out) == 1
    assert out[0]["seq"] == 1


def test_invalid_json():
    p = FrameParser()
    assert p.feed(b"not-json\n") == []
    assert p.frames_received == 1
    assert p.frames_parsed == 0
    assert p.json_errors == 1


def test_empty_line():
    p = FrameParser()
    out = p.feed(b"\n" + _frame_bytes(1) + b"\n\n")
    assert len(out) == 1
    assert p.empty_lines == 2


def test_oversized_frame_dropped():
    p = FrameParser(max_frame_bytes=16)
    assert p.feed(b"x" * 100) == []  # no newline, exceeds max length
    assert p.oversized_frames == 1


def test_non_dict_json_rejected():
    p = FrameParser()
    assert p.feed(b"123\n") == []  # valid JSON but not an object
    assert p.json_errors == 1


def test_oversized_then_valid_recovers():
    p = FrameParser(max_frame_bytes=1024)
    assert p.feed(b"x" * 2000) == []  # no newline -> oversized, start discarding
    assert p.oversized_frames == 1
    out = p.feed(b"tail-of-oversized\n" + _frame_bytes(1) + b"\n")
    assert len(out) == 1  # recovered at the newline; valid frame parsed
    assert out[0]["seq"] == 1


def test_oversized_line_not_partially_parsed():
    p = FrameParser(max_frame_bytes=1024)
    assert p.feed(b"x" * 2000 + b"\n") == []
    assert p.oversized_frames == 1
    assert p.frames_received == 0  # the oversized line was never treated as a frame


def test_consecutive_oversized_no_buffer_growth():
    p = FrameParser(max_frame_bytes=1024)
    for _ in range(5):
        p.feed(b"x" * 2000)
    assert len(p._buffer) == 0  # buffer never grows unboundedly
