"""WebSocket real-time telemetry (read-only in Module 3)."""

from fastapi import APIRouter, WebSocket

from ...core import ErrorCode
from ...gateway.telemetry import TelemetryClosed

router = APIRouter()


@router.websocket("/ws/v1/devices/{robot_id}/telemetry")
async def telemetry_ws(websocket: WebSocket, robot_id: str) -> None:
    await websocket.accept()

    manager = websocket.app.state.manager
    hub = websocket.app.state.hub
    adapter = manager.registry.get(robot_id)
    if adapter is None:
        await websocket.send_json(
            {"type": "error", "code": int(ErrorCode.DEVICE_NOT_FOUND), "message": "unknown robot"}
        )
        await websocket.close()
        return

    subscription = hub.subscribe(robot_id)
    try:
        while True:
            try:
                frame = await subscription.receive()
            except TelemetryClosed:
                await websocket.send_json(
                    {
                        "type": "status",
                        "robot_id": robot_id,
                        "connection": "disconnected",
                        "safety_state": adapter.get_status().safety_state.value,
                    }
                )
                break
            await websocket.send_json({"type": "telemetry", **frame.model_dump(mode="json")})
    finally:
        hub.unsubscribe(subscription)
