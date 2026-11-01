"""Control endpoints (routed through GatewayManager + SafetyGate)."""

from uuid import uuid4

from fastapi import APIRouter, Depends

from ...core import CommandRequest, CommandResult, SetJointTargetsCommand, StopCommand
from ..dependencies import get_manager
from ..models import ApiResponse

router = APIRouter(prefix="/api/v1/devices", tags=["control"])


@router.post("/{robot_id}/joints/targets", response_model=ApiResponse[CommandResult])
async def set_joint_targets(
    robot_id: str, command: SetJointTargetsCommand, manager=Depends(get_manager)
):
    manager.registry.require(robot_id)  # 404 if missing
    request = CommandRequest(request_id=uuid4().hex, robot_id=robot_id, command=command)
    return ApiResponse(data=await manager.send_command(request))


@router.post("/{robot_id}/stop", response_model=ApiResponse[CommandResult])
async def stop_device(
    robot_id: str, command: StopCommand, manager=Depends(get_manager)
):
    manager.registry.require(robot_id)
    request = CommandRequest(request_id=uuid4().hex, robot_id=robot_id, command=command)
    return ApiResponse(data=await manager.send_command(request))
