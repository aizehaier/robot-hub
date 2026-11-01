"""Read-only serial protocol probe for the ESP32-S3.

This tool ONLY reads from the serial port. It never writes a single byte, so it
cannot send motor commands or modify firmware. Raw bytes are written to a log
file; newline-delimited lines are classified as JSON / text / binary / empty.

Close any other serial monitor before running -- a serial port can usually be
opened exclusively by only one program at a time.

Usage:
    py -m uv run python scripts/serial_probe.py --port COM3 --baud 115200 --duration 10
"""

import argparse
import json
import sys
import time

import serial

from robot_hub.probe import ProbeAnalyzer, hexdump, summary_lines


def _print_samples(analyzer: ProbeAnalyzer, show_hex: bool, limit: int = 5) -> None:
    json_shown = 0
    other_shown = 0
    print("\n== Sample frames ==")
    for frame in analyzer.frames:
        if frame.classification == "json" and json_shown < limit:
            json_shown += 1
            print(f"[{frame.index}] json: {json.dumps(frame.parsed)[:200]}")
        elif frame.classification in ("binary", "text") and other_shown < limit:
            other_shown += 1
            text = frame.raw.decode("utf-8", errors="replace")
            print(f"[{frame.index}] {frame.classification}: {text[:100]!r}")
            if show_hex:
                print(f"    hex: {hexdump(frame.raw)[:200]}")
        if json_shown >= limit and other_shown >= limit:
            break


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="serial_probe", description="Read-only serial protocol probe"
    )
    parser.add_argument("--port", required=True, help="serial port (e.g. COM3, /dev/ttyUSB0)")
    parser.add_argument("--baud", type=int, required=True, help="baud rate (do NOT assume 230400)")
    parser.add_argument("--duration", type=float, default=10.0, help="capture duration in seconds")
    parser.add_argument("--timeout", type=float, default=1.0, help="per-read timeout in seconds")
    parser.add_argument("--raw", default="probe_raw.log", help="raw bytes output file")
    parser.add_argument("--hex", action="store_true", help="also hex-dump non-text frames")
    parser.add_argument("--max-frames", type=int, default=2000, help="stop after N frames")
    args = parser.parse_args(argv)

    analyzer = ProbeAnalyzer()
    try:
        ser = serial.Serial(args.port, args.baud, timeout=args.timeout)
    except serial.SerialException as exc:
        print(f"serial error (cannot open {args.port}): {exc}", file=sys.stderr)
        return 1

    print(f"capturing from {args.port} @ {args.baud} baud (READ-ONLY) for {args.duration}s ...")
    t0 = time.monotonic()
    try:
        with open(args.raw, "wb") as raw_file:
            while (
                time.monotonic() - t0 < args.duration
                and len(analyzer.frames) < args.max_frames
            ):
                try:
                    # read available bytes (or block for one byte up to timeout)
                    data = ser.read(ser.in_waiting or 1)
                except serial.SerialException as exc:
                    print(f"read error: {exc}", file=sys.stderr)
                    break
                if not data:
                    continue
                raw_file.write(data)
                raw_file.flush()
                analyzer.feed(data, time.monotonic())
    except OSError as exc:
        print(f"cannot write raw file {args.raw!r}: {exc}", file=sys.stderr)
        ser.close()
        return 1
    finally:
        ser.close()

    duration = time.monotonic() - t0
    for line in summary_lines(analyzer, duration):
        print(line)
    print(f"raw bytes saved to: {args.raw}")
    _print_samples(analyzer, args.hex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
