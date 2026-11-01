"""Serial probe analyser tests (no real serial port required)."""

from robot_hub.probe import ProbeAnalyzer, describe, hexdump


def _feed(analyzer, lines, t0=0.0, interval=0.02):
    for i, line in enumerate(lines):
        analyzer.feed(line.encode("utf-8") + b"\n", t0 + i * interval)


def test_json_lines_classified_and_structure():
    a = ProbeAnalyzer()
    _feed(a, [
        '{"type":"telemetry","seq":1,"timestamp_ms":123}',
        '{"type":"telemetry","seq":2,"timestamp_ms":143}',
    ])
    assert a.count("json") == 2
    assert len(a.frames) == 2
    assert a.field_structure["seq"] == {"int"}
    assert a.field_structure["type"] == {"str"}
    assert a.total_bytes > 0


def test_classifies_binary_text_empty_json():
    a = ProbeAnalyzer()
    a.feed(b"\xff\xfe\x00\x01\n", 0.0)  # binary (invalid UTF-8)
    a.feed(b"hello not json\n", 0.1)  # text (valid UTF-8, not JSON)
    a.feed(b"\n", 0.2)  # empty
    a.feed(b'{"k": 1}\n', 0.3)  # json
    assert a.count("binary") == 1
    assert a.count("text") == 1
    assert a.count("empty") == 1
    assert a.count("json") == 1
    assert len(a.frames) == 4


def test_partial_line_spanning_chunks():
    a = ProbeAnalyzer()
    a.feed(b'{"partial":', 0.0)
    assert len(a.frames) == 0  # no complete line yet
    a.feed(b'1}\n', 0.1)
    assert a.count("json") == 1
    assert a.frames[0].parsed == {"partial": 1}


def test_describe_nested():
    assert describe({"a": 1, "b": [1.5], "c": {"d": "x"}}) == "{a:int,b:[float],c:{d:str}}"
    assert describe(None) == "null"
    assert describe(True) == "bool"
    assert describe([1, 2, 3]) == "[int]"


def test_hexdump_binary():
    d = hexdump(b"\x00\xffA")
    assert "00 ff 41" in d
    assert "|..A|" in d


def test_frame_rate_computed():
    a = ProbeAnalyzer()
    for i in range(11):
        a.feed(b'{"i":%d}\n' % i, i * 0.1)
    assert a.elapsed == 1.0
    assert abs(a.frame_rate - 11.0) < 0.01
