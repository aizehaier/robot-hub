"""Skill Engine end-to-end demo via the REST API.

Run:
    py -m uv run python examples/skill_demo.py
"""

import time

from fastapi.testclient import TestClient

from robot_hub.api.app import build_full_app

ROBOT = "mock_biped_8dof"


def main() -> None:
    with TestClient(build_full_app()) as client:
        print("== skills ==")
        print("  ", [s["skill_id"] for s in client.get("/api/v1/skills").json()["data"]])

        print("== connect ==")
        client.post(f"/api/v1/devices/{ROBOT}/connect")

        print("== execute stand (duration=0.5) ==")
        r = client.post(
            f"/api/v1/devices/{ROBOT}/skills/stand/execute",
            json={"parameters": {"duration": 0.5}},
        )
        execution = r.json()["data"]
        eid = execution["execution_id"]
        print(f"   status={execution['status']} id={eid[:8]}")

        print("== poll status ==")
        for _ in range(20):
            st = client.get(f"/api/v1/executions/{eid}").json()["data"]["status"]
            print(f"   {st}")
            if st in ("completed", "stopped", "failed", "timeout", "rejected"):
                break
            time.sleep(0.05)

        print("== execute then stop ==")
        r = client.post(
            f"/api/v1/devices/{ROBOT}/skills/stand/execute",
            json={"parameters": {"duration": 5.0}},
        )
        eid2 = r.json()["data"]["execution_id"]
        time.sleep(0.15)
        r = client.post(f"/api/v1/devices/{ROBOT}/skills/{eid2}/stop")
        print(f"   stopped: {r.json()['data']['status']}")

        print("== reject: out-of-limit parameter ==")
        r = client.post(
            f"/api/v1/devices/{ROBOT}/skills/stand/execute",
            json={"parameters": {"duration": 999}},
        )
        d = r.json()["data"]
        print(f"   status={d['status']} error={d['error_code']}")

        print("== reject: E_STOP ==")
        client.post(f"/api/v1/devices/{ROBOT}/stop", json={"stop_type": "emergency_stop"})
        r = client.post(f"/api/v1/devices/{ROBOT}/skills/stand/execute", json={"parameters": {}})
        d = r.json()["data"]
        print(f"   status={d['status']} error={d['error_code']}")

        print("== execution history ==")
        history = client.get(f"/api/v1/devices/{ROBOT}/executions").json()["data"]
        print("   ", [e["status"] for e in history])

        print("done.")


if __name__ == "__main__":
    main()
