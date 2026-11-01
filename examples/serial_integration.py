"""Real-device integration check for the ESP32-C3 Serial Adapter.

Phase 1: connect via GatewayManager, subscribe via TelemetryHub, capture 30 s.
Phase 2: subscribe via WebSocket (TestClient) for 10 s.

Strictly READ-ONLY: no serial write, no motion control.
"""

import asyncio
import json
import statistics
import time

from fastapi.testclient import TestClient

from adapters.serial_biped.adapter import SerialBipedAdapter
from robot_hub.api.app import create_app
from robot_hub.core import ConnectionStatus
from robot_hub.device.registry import AdapterRegistry
from robot_hub.gateway.manager import GatewayManager
from robot_hub.gateway.telemetry import TelemetryHub
from robot_hub.skills import SkillEngine, SkillRegistry

ROBOT = "c3_mock_001"


def _build_stack():
    registry = AdapterRegistry()
    adapter = SerialBipedAdapter(port="COM3", baudrate=460800)
    registry.register(adapter)
    hub = TelemetryHub()
    manager = GatewayManager(registry, telemetry_hub=hub)
    engine = SkillEngine(SkillRegistry(), manager)  # empty skills; adapter is read-only
    return registry, adapter, hub, manager, engine


async def phase1_capture_30s() -> None:
    registry, adapter, hub, manager, _ = _build_stack()
    print("== Phase 1: connect + 30s telemetry ==")
    await manager.connect_robot(ROBOT)
    if adapter.connection_status != ConnectionStatus.CONNECTED:
        print("CONNECT FAILED:", adapter.get_status().model_dump())
        return
    print("connected:", adapter.connection_status.value)

    sub = hub.subscribe(ROBOT, maxsize=4000)
    frames = []  # (receive_monotonic, frame, device_timestamp_ms)
    t0 = time.monotonic()
    while time.monotonic() - t0 < 30.0:
        try:
            frame = await asyncio.wait_for(sub.receive(), timeout=1.0)
        except asyncio.TimeoutError:
            continue
        dev_ts = adapter.get_stats()["last_device_timestamp_ms"]
        frames.append((time.monotonic(), frame, dev_ts))

    n = len(frames)
    recv = [frames[i][0] - frames[i - 1][0] for i in range(1, n)]
    dev_ts_series = [f[2] for f in frames if f[2] is not None]
    dev_dt = [dev_ts_series[i] - dev_ts_series[i - 1] for i in range(1, len(dev_ts_series))]
    seqs = [f[1].seq for f in frames]
    seq_gaps = sum(1 for i in range(1, n) if seqs[i] != seqs[i - 1] + 1)

    # field checks
    violations = 0
    for _, f, _ in frames:
        if f.robot_id != ROBOT or len(f.joint_states) != 8:
            violations += 1
        elif any(j.target_position is not None for j in f.joint_states):
            violations += 1
        elif f.imu is None or f.imu.acceleration is None or f.imu.angular_velocity is None:
            violations += 1

    print(f"frames captured      : {n}")
    print(f"frame rate           : {n / 30.0:.2f} fps")
    if recv:
        print(f"receive interval     : avg={statistics.mean(recv)*1000:.2f}ms "
              f"min={min(recv)*1000:.2f}ms max={max(recv)*1000:.2f}ms")
    if dev_dt:
        print(f"device ts interval   : avg={statistics.mean(dev_dt):.2f}ms "
              f"min={min(dev_dt)}ms max={max(dev_dt)}ms")
    print(f"seq range            : {seqs[0]}..{seqs[-1]}" if seqs else "n/a")
    print(f"seq gaps (frames)    : {seq_gaps}")
    print(f"field violations     : {violations}")
    print("adapter stats        :", json.dumps(adapter.get_stats(), default=str))

    if frames:
        s = frames[-1][1]
        print("sample frame:")
        print(f"  robot_id={s.robot_id} seq={s.seq} ts(UTC)={s.timestamp_ms}")
        print(f"  joints={len(s.joint_states)}  "
              f"j0 target={s.joint_states[0].target_position} actual={s.joint_states[0].actual_position:.3f} "
              f"vel={s.joint_states[0].velocity:.3f}")
        print(f"  imu accel_z={s.imu.acceleration.z} angvel_x={s.imu.angular_velocity.x} "
              f"orient={s.imu.orientation}")

    await manager.disconnect_robot(ROBOT)
    print("disconnected:", adapter.connection_status.value)


def phase2_websocket_10s() -> None:
    registry, adapter, hub, manager, engine = _build_stack()
    app = create_app(manager, hub, engine)
    print("\n== Phase 2: WebSocket 10s ==")
    with TestClient(app) as client:
        r = client.post(f"/api/v1/devices/{ROBOT}/connect")
        print("connect:", r.status_code, r.json()["data"])
        with client.websocket_connect(f"/ws/v1/devices/{ROBOT}/telemetry") as ws:
            count = 0
            first = None
            t0 = time.monotonic()
            while time.monotonic() - t0 < 10.0:
                msg = ws.receive_json()
                count += 1
                if first is None:
                    first = msg
            elapsed = time.monotonic() - t0
            print(f"WS frames : {count} in {elapsed:.2f}s = {count / elapsed:.2f} fps")
            if first:
                print(f"WS sample : type={first['type']} robot_id={first.get('robot_id')} "
                      f"seq={first.get('seq')} joints={len(first.get('joint_states', []))} "
                      f"imu={'imu' in first}")
        client.post(f"/api/v1/devices/{ROBOT}/disconnect")
    print("done")


if __name__ == "__main__":
    asyncio.run(phase1_capture_30s())
    phase2_websocket_10s()
