"""Control session and command/result models.

A control session binds a client to a robot for the duration of authorized
control. Commands are correlated to results by ``request_id``.
"""

from enum import Enum

from pydantic import BaseModel, Field

from .errors import ErrorCode
from .safety import StopCommand


class SessionState(str, Enum):
    IDLE = "idle"
    ACTIVE = "active"
    CLOSED = "closed"


class ControlSession(BaseModel):
    session_id: str
    robot_id: str
    client_id: str
    created_at_ms: int
    last_active_ms: int
    state: SessionState = SessionState.IDLE


class JointTarget(BaseModel):
    """A single commanded joint position (radians)."""

    joint_id: str
    position: float  # rad
    velocity: float | None = Field(default=None, ge=0)  # rad/s, optional commanded velocity (magnitude)


class SetJointTargetsCommand(BaseModel):
    targets: list[JointTarget] = Field(min_length=1)
    timeout_ms: int | None = Field(default=None, gt=0)


class CommandRequest(BaseModel):
    """A control request. ``command`` is a union; the wire protocol adds an
    explicit ``type`` discriminator when the Gateway serializes commands."""

    request_id: str
    robot_id: str
    session_id: str | None = None
    command: SetJointTargetsCommand | StopCommand
    timestamp_ms: int | None = None


class CommandStatus(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CommandResult(BaseModel):
    request_id: str
    status: CommandStatus
    error_code: ErrorCode | None = None
    message: str | None = None
    timestamp_ms: int | None = None
