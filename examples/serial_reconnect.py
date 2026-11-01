"""Reconnection check for the ESP32-C3 Serial Adapter after a physical replug.

Read-only. Verifies: new session_id, seq/timestamp reset, thread lifecycle,
no old-session data pollution, and that COM3 is released on disconnect.
"""

import asyncio
import json
import threading
import time

import serial

from adapters.serial_biped.adapter import SerialBipedAdapter
from robot_hub.core import ConnectionStatus
from robot_hub.device.registry import AdapterRegistry
from robot_hub.gateway.manager import GatewayManager
from robot_hub.gateway.telemetry import TelemetryHub

ROBOT = "c3_mock_001"


def _transport_threads():
    return [t.name for t in threading.enumerate() if "serial-transport" in t.name]


def _build_stack():
    registry = AdapterRegistry()
    adapter = SerialBipedAdapter(port="COM3", baudrate=460800)
    registry.register(adapter)
    hub = TelemetryHub()
    manager = GatewayManager(registry, telemetry_hub=hub)
    return registry, adapter, hub, manager


async def main() -> None:
    print("transport threads BEFORE connect:", _transport_threads())

    registry, adapter, hub, manager = _build_stack()
    await manager.connect_robot(ROBOT)
    if adapter.connection_status != ConnectionStatus.CONNECTED:
        print("CONNECT FAILED:", json.dumps(adapter.get_stats(), default=str))
        return
    print("connected. transport threads:", _transport_threads())
    print("session_id:", adapter.get_stats()["current_session_id"])

    sub = hub.subscribe(ROBOT, maxsize=4000)
    frames = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < 30.0:
        try:
            f = await asyncio.wait_for(sub.receive(), timeout=1.0)
        except asyncio.TimeoutError:
            continue
        frames.append((time.monotonic(), f, adapter.get_stats()["last_device_timestamp_ms"]))

    n = len(frames)
    seqs = [f[1].seq for f in frames]
    dev_ts = [f[2] for f in frames if f[2] is not None]
    stats = adapter.get_stats()

    print(f"frames        : {n}  ({n / 30.0:.2f} fps)")
    print(f"seq range     : {seqs[0]}..{seqs[-1]}" if seqs else "n/a")
    print(f"device ts     : {dev_ts[0]}..{dev_ts[-1]}" if dev_ts else "n/a")
    print("stats         :", json.dumps(stats, default=str))
    bad = sum(
        1 for _, f, _ in frames
        if f.robot_id != ROBOT or len(f.joint_states) != 8
        or any(j.target_position is not None for j in f.joint_states)
    )
    print("field violations:", bad)

    await manager.disconnect_robot(ROBOT)
    print("disconnected. status:", adapter.connection_status.value)
    print("transport threads AFTER disconnect:", _transport_threads())

    # Verify COM3 was released by reopening it briefly (read-only).
    try:
        s = serial.Serial("COM3", 460800, timeout=0.2)
        s.close()
        print("COM3 re-open check: OK (port released)")
    except Exception as exc:
        print("COM3 re-open check FAILED:", exc)


if __name__ == "__main__":
    asyncio.run(main())
