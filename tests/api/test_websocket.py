"""WebSocket telemetry tests."""

import time

from robot_hub.core import ErrorCode

ROBOT = "mock_biped_8dof"


def _connect(app):
    app.client.post(f"/api/v1/devices/{ROBOT}/connect")


def test_ws_streams_telemetry(app):
    _connect(app)
    with app.client.websocket_connect(f"/ws/v1/devices/{ROBOT}/telemetry") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "telemetry"
        assert len(msg["joint_states"]) == 8
        assert msg["seq"] >= 1
        assert "timestamp_ms" in msg


def test_ws_multiple_clients(app):
    _connect(app)
    with app.client.websocket_connect(f"/ws/v1/devices/{ROBOT}/telemetry") as ws1:
        with app.client.websocket_connect(f"/ws/v1/devices/{ROBOT}/telemetry") as ws2:
            m1 = ws1.receive_json()
            m2 = ws2.receive_json()
            assert m1["type"] == "telemetry"
            assert m2["type"] == "telemetry"


def test_ws_unknown_device_error(app):
    with app.client.websocket_connect("/ws/v1/devices/ghost/telemetry") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "error"
        assert msg["code"] == int(ErrorCode.DEVICE_NOT_FOUND)


def test_ws_device_disconnect_sends_status(app):
    _connect(app)
    with app.client.websocket_connect(f"/ws/v1/devices/{ROBOT}/telemetry") as ws:
        ws.receive_json()  # first telemetry frame
        app.client.post(f"/api/v1/devices/{ROBOT}/disconnect")
        msg = ws.receive_json()
        assert msg["type"] == "status"
        assert msg["connection"] == "disconnected"


def test_ws_client_disconnect_releases_subscription(app):
    _connect(app)
    with app.client.websocket_connect(f"/ws/v1/devices/{ROBOT}/telemetry") as ws:
        ws.receive_json()
    time.sleep(0.1)  # let the portal run the handler's finally
    assert app.hub.active_subscriptions(ROBOT) == 0
