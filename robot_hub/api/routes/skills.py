"""Skill API endpoints (routed through the Skill Engine only)."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ...skills import SkillExecution, SkillManifest
from ..dependencies import get_engine
from ..models import ApiResponse

router = APIRouter(prefix="/api/v1", tags=["skills"])


class SkillExecuteRequest(BaseModel):
    parameters: dict[str, Any] = Field(default_factory=dict)
    version: str | None = None


@router.get("/skills", response_model=ApiResponse[list[SkillManifest]])
async def list_skills(engine=Depends(get_engine)):
    return ApiResponse(data=engine.registry.list_manifests())


@router.get("/skills/{skill_id}", response_model=ApiResponse[SkillManifest])
async def get_skill(skill_id: str, engine=Depends(get_engine)):
    skill = engine.registry.get(skill_id)  # SkillNotFoundError -> 404
    return ApiResponse(data=skill.manifest)


@router.post(
    "/devices/{robot_id}/skills/{skill_id}/execute",
    response_model=ApiResponse[SkillExecution],
)
async def execute_skill(
    robot_id: str,
    skill_id: str,
    body: SkillExecuteRequest,
    engine=Depends(get_engine),
):
    execution = await engine.execute_skill(
        robot_id, skill_id, parameters=body.parameters, version=body.version
    )
    return ApiResponse(data=execution)


@router.post(
    "/devices/{robot_id}/skills/{execution_id}/stop",
    response_model=ApiResponse[SkillExecution],
)
async def stop_skill(robot_id: str, execution_id: str, engine=Depends(get_engine)):
    execution = await engine.stop_skill(execution_id)
    return ApiResponse(data=execution)


@router.get("/executions/{execution_id}", response_model=ApiResponse[SkillExecution])
async def get_execution(execution_id: str, engine=Depends(get_engine)):
    execution = engine.get_execution(execution_id)  # -> 404 if missing
    return ApiResponse(data=execution)


@router.get(
    "/devices/{robot_id}/executions",
    response_model=ApiResponse[list[SkillExecution]],
)
async def list_executions(robot_id: str, engine=Depends(get_engine)):
    return ApiResponse(data=engine.list_executions(robot_id))
