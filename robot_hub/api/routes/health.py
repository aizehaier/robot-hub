"""Health endpoint."""

from fastapi import APIRouter, Depends

from robot_hub import __version__

from ..dependencies import get_manager
from ..models import ApiResponse, HealthInfo

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health", response_model=ApiResponse[HealthInfo])
async def health(manager=Depends(get_manager)):
    return ApiResponse(
        data=HealthInfo(status="ok", version=__version__, devices=len(manager.registry))
    )
