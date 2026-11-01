"""Skill execution state models."""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from ..core import ErrorCode


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    STOPPING = "stopping"
    STOPPED = "stopped"
    FAILED = "failed"
    REJECTED = "rejected"
    TIMEOUT = "timeout"


class SkillExecution(BaseModel):
    execution_id: str
    robot_id: str
    skill_id: str
    skill_version: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    status: ExecutionStatus = ExecutionStatus.PENDING
    error_code: ErrorCode | None = None
    error_message: str | None = None
    start_time_ms: int | None = None
    end_time_ms: int | None = None
