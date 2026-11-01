"""End-to-end API + WebSocket demo against a Mock Biped.

Run:
    py -m uv run python examples/api_demo.py
"""

from fastapi.testclient import TestClient

from adapters.mock_biped.adapter import MockBipedAdapter
from robot_hub.api.app import create_app
from robot_hub.device.registry import AdapterRegistry
from robot_hub.gateway.manager import GatewayManager
from robot_hub.gateway.telemetry import TelemetryHub

ROBOT = "mock_biped_8dof"


def main() -> None:
    registry = AdapterRegistry()
    registry.register(MockBipedAdapter(latency_ms=3.0))
    hub = TelemetryHub()
    manager = GatewayManager(registry, telemetry_hub=hub)
    app = create_app(manager, hub)

    with TestClient(app) as client:
        print("== health ==")
        print("  ", client.get("/api/v1/health").json())

        print("== list devices ==")
        d = client.get("/api/v1/devices").json()["data"][0]
        print("  ", d["robot_name"], d["robot_id"])

        print("== connect ==")
        print("  ", client.post(f"/api/v1/devices/{ROBOT}/connect").json()["data"])

        print("== status ==")
        print("  ", client.get(f"/api/v1/devices/{ROBOT}/status").json()["data"])

        print("== valid joint command (j0 -> 0.5) ==")
        r = client.post(f"/api/v1/devices/{ROBOT}/joints/targets",
                        json={"targets": [{"joint_id": "j0", "position": 0.5}]})
        print("  ", r.json()["data"])

        print("== out-of-limit command (9.9) ==")
        r = client.post(f"/api/v1/devices/{ROBOT}/joints/targets",
                        json={"targets": [{"joint_id": "j0", "position": 9.9}]})
        print("  ", r.json()["data"])

        print("== websocket telemetry (2 frames) ==")
        with client.websocket_connect(f"/ws/v1/devices/{ROBOT}/telemetry") as ws:
            for _ in range(2):
                m = ws.receive_json()
                print(f"    type={m['type']} seq={m['seq']} "
                      f"j0_actual={m['joint_states'][0]['actual_position']:.3f} "
                      f"accel_z={m['imu']['acceleration']['z']:.2f}")

            print("== disconnect device -> WS status notification ==")
            client.post(f"/api/v1/devices/{ROBOT}/disconnect")
            print("  ", ws.receive_json())

        print("== E_STOP persists across reconnect ==")
        client.post(f"/api/v1/devices/{ROBOT}/connect")
        client.post(f"/api/v1/devices/{ROBOT}/stop", json={"stop_type": "emergency_stop"})
        client.post(f"/api/v1/devices/{ROBOT}/disconnect")
        client.post(f"/api/v1/devices/{ROBOT}/connect")
        s = client.get(f"/api/v1/devices/{ROBOT}/status").json()["data"]
        print("   safety_state after reconnect =", s["safety_state"])

        print("done.")


if __name__ == "__main__":
    main()
