"""Read-only serial protocol discovery helpers.

This module only *analyses* bytes that were already received. It never writes
to a serial port. ``scripts/serial_probe.py`` uses it to characterise an
unknown device protocol (JSON lines vs binary vs other text).

Framing heuristic: newline-delimited lines. Each complete line is classified
as one of:

- ``json``   : valid UTF-8 and valid JSON (the parsed object is kept)
- ``text``   : valid UTF-8 but not JSON (kept verbatim)
- ``binary`` : not valid UTF-8 (kept verbatim; use ``hexdump`` for inspection)
- ``empty``  : blank line

Raw bytes are never modified or discarded -- the caller (the script) writes
them to a raw log file.
"""

import json
from dataclasses import dataclass
from typing import Any


def describe(value: Any) -> str:
    """Compact recursive type description of a JSON value."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        if not value:
            return "[]"
        return "[" + describe(value[0]) + "]"
    if isinstance(value, dict):
        if not value:
            return "{}"
        inner = ",".join(f"{k}:{describe(v)}" for k, v in list(value.items())[:8])
        return "{" + inner + "}"
    return type(value).__name__


@dataclass
class FrameRecord:
    index: int
    received_at: float
    classification: str  # "json" | "text" | "binary" | "empty"
    raw: bytes
    parsed: Any = None
    error: str | None = None


class ProbeAnalyzer:
    """Accumulates received bytes and classifies newline-delimited frames."""

    def __init__(self) -> None:
        self._line_buffer = bytearray()
        self.frames: list[FrameRecord] = []
        self.total_bytes = 0
        self.field_structure: dict[str, set[str]] = {}
        self.first_received_at: float | None = None
        self.last_received_at: float | None = None

    def feed(self, data: bytes, received_at: float) -> None:
        """Feed one chunk of received bytes (never modified)."""
        self.total_bytes += len(data)
        if self.first_received_at is None:
            self.first_received_at = received_at
        self.last_received_at = received_at
        self._line_buffer.extend(data)
        while True:
            idx = self._line_buffer.find(b"\n")
            if idx == -1:
                break
            line = bytes(self._line_buffer[:idx])
            del self._line_buffer[: idx + 1]
            self._process_line(line, received_at)

    def _process_line(self, line: bytes, received_at: float) -> None:
        line = line.rstrip(b"\r")
        record = FrameRecord(
            index=len(self.frames), received_at=received_at, classification="", raw=line
        )
        if not line:
            record.classification = "empty"
        else:
            try:
                text = line.decode("utf-8")
            except UnicodeDecodeError:
                record.classification = "binary"
            else:
                try:
                    record.parsed = json.loads(text)
                except json.JSONDecodeError as exc:
                    record.classification = "text"
                    record.error = exc.msg
                else:
                    record.classification = "json"
                    self._merge_structure(record.parsed)
        self.frames.append(record)

    def _merge_structure(self, obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                self.field_structure.setdefault(key, set()).add(describe(value))

    def count(self, classification: str) -> int:
        return sum(1 for f in self.frames if f.classification == classification)

    @property
    def elapsed(self) -> float:
        if self.first_received_at is None or self.last_received_at is None:
            return 0.0
        return self.last_received_at - self.first_received_at

    @property
    def frame_rate(self) -> float:
        elapsed = self.elapsed
        return len(self.frames) / elapsed if elapsed > 0 else 0.0


def hexdump(data: bytes) -> str:
    """Hex + ASCII dump for binary inspection."""
    if not data:
        return ""
    hex_part = data.hex(" ")
    ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
    return f"{hex_part}  |{ascii_part}|"


def summary_lines(analyzer: ProbeAnalyzer, duration: float | None = None) -> list[str]:
    """Human-readable summary. ``duration`` is the wall-clock capture time."""
    elapsed = duration if duration is not None else analyzer.elapsed
    rate = len(analyzer.frames) / elapsed if elapsed and elapsed > 0 else 0.0
    lines = [
        "== Serial Probe Summary ==",
        f"total bytes  : {analyzer.total_bytes}",
        f"total frames : {len(analyzer.frames)}",
        f"  json        : {analyzer.count('json')}",
        f"  text        : {analyzer.count('text')}",
        f"  binary      : {analyzer.count('binary')}",
        f"  empty       : {analyzer.count('empty')}",
        f"elapsed      : {elapsed:.3f}s",
        f"frame rate   : {rate:.2f} frames/s",
    ]
    if analyzer.field_structure:
        lines.append("JSON field structure (union across frames):")
        for key in sorted(analyzer.field_structure):
            types = "/".join(sorted(analyzer.field_structure[key]))
            lines.append(f"  {key}: {types}")
    return lines
