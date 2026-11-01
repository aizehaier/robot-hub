"""Newline-delimited JSON frame parser for the serial byte stream.

Pure logic (no I/O, no threads): feed raw bytes, receive parsed JSON objects.

Framing and recovery rules:
- A complete line longer than ``max_frame_bytes`` is dropped whole (never
  partially parsed) and counted as ``oversized_frames``.
- A partial frame (no newline yet) that grows past ``max_frame_bytes`` enters a
  *discarding* state: bytes are dropped until the next newline, so an oversized
  frame's tail is never mistaken for a new frame and the buffer cannot grow
  unboundedly.
- The parser always recovers cleanly at the next newline.
"""

import json


class FrameParser:
    def __init__(self, max_frame_bytes: int = 8192) -> None:
        self.max_frame_bytes = max_frame_bytes
        self._buffer = bytearray()
        self._discarding = False  # dropping an oversized partial frame
        self.frames_received = 0   # complete lines seen (within size limit)
        self.frames_parsed = 0     # lines parsed as valid JSON objects
        self.json_errors = 0       # lines that failed to parse as JSON
        self.empty_lines = 0       # blank lines
        self.oversized_frames = 0  # frames dropped for exceeding max length

    def reset(self) -> None:
        """Clear partial-frame buffer and counters (new connection session)."""
        self._buffer.clear()
        self._discarding = False
        self.frames_received = 0
        self.frames_parsed = 0
        self.json_errors = 0
        self.empty_lines = 0
        self.oversized_frames = 0

    def feed(self, data: bytes) -> list[dict]:
        """Feed raw bytes; return a list of parsed JSON objects (complete frames)."""
        parsed: list[dict] = []
        self._buffer.extend(data)
        while True:
            idx = self._buffer.find(b"\n")
            if idx == -1:
                break
            line = bytes(self._buffer[:idx])
            del self._buffer[: idx + 1]
            if self._discarding:
                self._discarding = False  # recovered at the newline
                continue
            if len(line) > self.max_frame_bytes:
                self.oversized_frames += 1
                continue  # drop the whole oversized line, never parse it
            obj = self._parse_line(line)
            if obj is not None:
                parsed.append(obj)
        # Bound the partial buffer so it can never grow unboundedly.
        if self._discarding:
            if len(self._buffer) > self.max_frame_bytes:
                self._buffer.clear()
        elif len(self._buffer) > self.max_frame_bytes:
            self.oversized_frames += 1
            self._discarding = True
            self._buffer.clear()
        return parsed

    def _parse_line(self, line: bytes) -> dict | None:
        line = line.rstrip(b"\r")
        if not line:
            self.empty_lines += 1
            return None
        self.frames_received += 1
        try:
            text = line.decode("utf-8")
        except UnicodeDecodeError:
            self.json_errors += 1
            return None
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            self.json_errors += 1
            return None
        if not isinstance(obj, dict):
            self.json_errors += 1  # valid JSON but not an object
            return None
        self.frames_parsed += 1
        return obj
