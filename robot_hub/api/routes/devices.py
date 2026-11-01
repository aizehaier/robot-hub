"""Device query and connection endpoints."""

from fastapi import APIRouter, Depends

from ...core import DeviceInfo, SystemStatus, TelemetryFrame
from ...device.exceptions import DeviceConnectionError
from ..dependencies import get_manager
from ..models import ApiResponse, ConnectionInfo

router = APIRouter(prefix="/api/v1/devices", tags=["devices"])


@router.get("", response_model=ApiResponse[list[DeviceInfo]])
async def list_devices(manager=Depends(get_manager)):
    return ApiResponse(data=[a.get_device_info() for a in manager.registry.list_adapters()])


@router.get("/{robot_id}", response_model=ApiResponse[DeviceInfo])
async def get_device(robot_id: str, manager=Depends(get_manager)):
    adapter = manager.registry.require(robot_id)  # 404 if missing
    return ApiResponse(data=adapter.get_device_info())


@router.get("/{robot_id}/status", response_model=ApiResponse[SystemStatus])
async def get_status(robot_id: str, manager=Depends(get_manager)):
    adapter = manager.registry.require(robot_id)
    return ApiResponse(data=adapter.get_status())


@router.get("/{robot_id}/telemetry", response_model=ApiResponse[TelemetryFrame])
async def get_telemetry(robot_id: str, manager=Depends(get_manager)):
    adapter = manager.registry.require(robot_id)
    frame = adapter.get_latest_telemetry()
    if frame is None:
        raise DeviceConnectionError("no telemetry available (device not connected)")
    return ApiResponse(data=frame)


@router.post("/{robot_id}/connect", response_model=ApiResponse[ConnectionInfo])
async def connect_device(robot_id: str, manager=Depends(get_manager)):
    manager.registry.require(robot_id)
    await manager.connect_robot(robot_id)
    return ApiResponse(data=ConnectionInfo(robot_id=robot_id, connection="connected"))


@router.post("/{robot_id}/disconnect", response_model=ApiResponse[ConnectionInfo])
async def disconnect_device(robot_id: str, manager=Depends(get_manager)):
    manager.registry.require(robot_id)
    await manager.disconnect_robot(robot_id)
    return ApiResponse(data=ConnectionInfo(robot_id=robot_id, connection="disconnected"))
