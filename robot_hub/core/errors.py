"""Unified error codes for Robot Hub.

Codes are stable integers grouped into ranges by subsystem so that new codes
can be added without renumbering existing ones. They are transmitted as
integers over the wire (serial/WebSocket) and logged with their symbolic name.

Ranges
------
- 0             : no error
- 1000 - 1999   : device
- 2000 - 2999   : safety
- 3000 - 3999   : protocol / validation
- 4000 - 4999   : skill (reserved; Skill Engine ships in a later module)
- 5000 - 5999   : internal
"""

from enum import IntEnum

from pydantic import BaseModel


class ErrorCode(IntEnum):
    OK = 0

    # --- device (1000) ---
    DEVICE_NOT_CONNECTED = 1001
    DEVICE_COMMUNICATION_TIMEOUT = 1002
    DEVICE_CONNECTION_LOST = 1003
    DEVICE_NOT_FOUND = 1004

    # --- safety (2000) ---
    JOINT_LIMIT_VIOLATION = 2001
    VELOCITY_LIMIT_VIOLATION = 2002
    E_STOP_ACTIVE = 2003
    UNAUTHORIZED_COMMAND = 2004
    SAFETY_STATE_INVALID = 2005
    SOFT_STOP_ACTIVE = 2006

    # --- protocol / validation (3000) ---
    INVALID_REQUEST = 3001
    INVALID_PARAMETER = 3002
    MALFORMED_FRAME = 3003
    MISSING_FIELD = 3004
    UNSUPPORTED_CAPABILITY = 3005
    COMMAND_EXECUTION_TIMEOUT = 3006

    # --- skill (4000, reserved) ---
    SKILL_NOT_FOUND = 4001
    SKILL_CAPABILITY_MISSING = 4002
    SKILL_TIMEOUT = 4003
    SKILL_FAILED = 4004
    SKILL_ALREADY_RUNNING = 4005

    # --- internal (5000) ---
    INTERNAL_ERROR = 5001


class ErrorDetail(BaseModel):
    """A single error or warning occurrence attached to telemetry or a result."""

    code: ErrorCode
    message: str | None = None
    timestamp_ms: int | None = None
