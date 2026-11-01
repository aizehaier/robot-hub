"""Skill API tests."""

import time

import pytest
from fastapi.testclient import TestClient

from robot_hub.api.app import build_full_app
from robot_hub.core import ErrorCode

ROBOT = "mock_biped_8dof"


@pytest.fixture
def client():
    with TestClient(build_full_app()) as c:
        yield c


def _wait_terminal(client, execution_id):
    for _ in range(60):
        status = client.get(f"/api/v1/executions/{execution_id}").json()["data"]["status"]
        if status in ("completed", "stopped", "failed", "timeout", "rejected"):
            return status
        time.sleep(0.05)
    return status


def test_list_skills(client):
    r = client.get("/api/v1/skills")
    assert any(s["skill_id"] == "stand" for s in r.json()["data"])


def test_get_skill(client):
    r = client.get("/api/v1/skills/stand")
    assert r.json()["data"]["version"] == "0.1.0"


def test_unknown_skill_404(client):
    r = client.get("/api/v1/skills/ghost")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == int(ErrorCode.SKILL_NOT_FOUND)


def test_execute_skill(client):
    client.post(f"/api/v1/devices/{ROBOT}/connect")
    r = client.post(
        f"/api/v1/devices/{ROBOT}/skills/stand/execute",
        json={"parameters": {"duration": 0.1}},
    )
    execution = r.json()["data"]
    assert execution["status"] in ("pending", "running")
    assert _wait_terminal(client, execution["execution_id"]) == "completed"


def test_execute_not_connected_rejected(client):
    r = client.post(f"/api/v1/devices/{ROBOT}/skills/stand/execute", json={"parameters": {}})
    execution = r.json()["data"]
    assert execution["status"] == "rejected"
    assert execution["error_code"] == int(ErrorCode.DEVICE_NOT_CONNECTED)


def test_execute_estop_rejected(client):
    client.post(f"/api/v1/devices/{ROBOT}/connect")
    client.post(f"/api/v1/devices/{ROBOT}/stop", json={"stop_type": "emergency_stop"})
    r = client.post(f"/api/v1/devices/{ROBOT}/skills/stand/execute", json={"parameters": {}})
    execution = r.json()["data"]
    assert execution["status"] == "rejected"
    assert execution["error_code"] == int(ErrorCode.E_STOP_ACTIVE)


def test_stop_skill(client):
    client.post(f"/api/v1/devices/{ROBOT}/connect")
    r = client.post(
        f"/api/v1/devices/{ROBOT}/skills/stand/execute",
        json={"parameters": {"duration": 5.0}},
    )
    execution_id = r.json()["data"]["execution_id"]
    time.sleep(0.15)
    r = client.post(f"/api/v1/devices/{ROBOT}/skills/{execution_id}/stop")
    assert r.json()["data"]["status"] == "stopped"


def test_list_executions(client):
    client.post(f"/api/v1/devices/{ROBOT}/connect")
    r = client.post(
        f"/api/v1/devices/{ROBOT}/skills/stand/execute",
        json={"parameters": {"duration": 0.1}},
    )
    _wait_terminal(client, r.json()["data"]["execution_id"])
    r = client.get(f"/api/v1/devices/{ROBOT}/executions")
    assert len(r.json()["data"]) >= 1
