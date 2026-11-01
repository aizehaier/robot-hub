"""REST API behaviour tests (real request/response through the ASGI app)."""

from robot_hub.core import ErrorCode

ROBOT = "mock_biped_8dof"


def test_health(app):
    r = app.client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["data"]["status"] == "ok"


def test_list_devices(app):
    r = app.client.get("/api/v1/devices")
    assert r.status_code == 200
    assert any(d["robot_id"] == ROBOT for d in r.json()["data"])


def test_get_device(app):
    r = app.client.get(f"/api/v1/devices/{ROBOT}")
    assert r.status_code == 200
    assert r.json()["data"]["robot_id"] == ROBOT


def test_unknown_device_returns_404(app):
    r = app.client.get("/api/v1/devices/ghost")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == int(ErrorCode.DEVICE_NOT_FOUND)


def test_connect_and_status(app):
    assert app.client.post(f"/api/v1/devices/{ROBOT}/connect").status_code == 200
    r = app.client.get(f"/api/v1/devices/{ROBOT}/status")
    assert r.json()["data"]["connection"] == "connected"


def test_get_telemetry_after_connect(app):
    app.client.post(f"/api/v1/devices/{ROBOT}/connect")
    r = app.client.get(f"/api/v1/devices/{ROBOT}/telemetry")
    assert r.status_code == 200
    frame = r.json()["data"]
    assert len(frame["joint_states"]) == 8
    assert frame["seq"] >= 1


def test_valid_joint_control(app):
    app.client.post(f"/api/v1/devices/{ROBOT}/connect")
    r = app.client.post(
        f"/api/v1/devices/{ROBOT}/joints/targets",
        json={"targets": [{"joint_id": "j0", "position": 0.5}]},
    )
    assert r.status_code == 200
    result = r.json()["data"]
    assert result["status"] == "accepted"


def test_out_of_limit_rejected(app):
    app.client.post(f"/api/v1/devices/{ROBOT}/connect")
    r = app.client.post(
        f"/api/v1/devices/{ROBOT}/joints/targets",
        json={"targets": [{"joint_id": "j0", "position": 9.9}]},
    )
    result = r.json()["data"]
    assert result["status"] == "rejected"
    assert result["error_code"] == int(ErrorCode.JOINT_LIMIT_VIOLATION)


def test_estop_rejects_motion(app):
    app.client.post(f"/api/v1/devices/{ROBOT}/connect")
    app.client.post(f"/api/v1/devices/{ROBOT}/stop", json={"stop_type": "emergency_stop"})
    r = app.client.post(
        f"/api/v1/devices/{ROBOT}/joints/targets",
        json={"targets": [{"joint_id": "j0", "position": 0.0}]},
    )
    result = r.json()["data"]
    assert result["status"] == "rejected"
    assert result["error_code"] == int(ErrorCode.E_STOP_ACTIVE)


def test_control_rejected_when_disconnected(app):
    r = app.client.post(
        f"/api/v1/devices/{ROBOT}/joints/targets",
        json={"targets": [{"joint_id": "j0", "position": 0.0}]},
    )
    result = r.json()["data"]
    assert result["status"] == "rejected"
    assert result["error_code"] == int(ErrorCode.DEVICE_NOT_CONNECTED)


def test_unknown_device_control_404(app):
    r = app.client.post(
        "/api/v1/devices/ghost/joints/targets",
        json={"targets": [{"joint_id": "j0", "position": 0.0}]},
    )
    assert r.status_code == 404
    assert r.json()["error"]["code"] == int(ErrorCode.DEVICE_NOT_FOUND)


def test_reconnect_does_not_clear_estop(app):
    app.client.post(f"/api/v1/devices/{ROBOT}/connect")
    app.client.post(f"/api/v1/devices/{ROBOT}/stop", json={"stop_type": "emergency_stop"})
    app.client.post(f"/api/v1/devices/{ROBOT}/disconnect")
    app.client.post(f"/api/v1/devices/{ROBOT}/connect")
    r = app.client.get(f"/api/v1/devices/{ROBOT}/status")
    assert r.json()["data"]["safety_state"] == "e_stop"


def test_soft_stop_rejects_motion(app):
    app.client.post(f"/api/v1/devices/{ROBOT}/connect")
    app.client.post(f"/api/v1/devices/{ROBOT}/stop", json={"stop_type": "software_stop"})
    r = app.client.post(
        f"/api/v1/devices/{ROBOT}/joints/targets",
        json={"targets": [{"joint_id": "j0", "position": 0.0}]},
    )
    result = r.json()["data"]
    assert result["status"] == "rejected"
    assert result["error_code"] == int(ErrorCode.SOFT_STOP_ACTIVE)
