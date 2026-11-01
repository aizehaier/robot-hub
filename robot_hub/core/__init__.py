"""Core data model for Robot Hub.

Module 1 exposes only the shared data models. Higher layers (Gateway, Skill
Engine, adapters, API) are implemented in later modules and must not be
imported here.
"""

from .control import (
    CommandRequest,
    CommandResult,
    CommandStatus,
    ControlSession,
    JointTarget,
    SessionState,
    SetJointTargetsCommand,
)
from .device import Capability, ConnectionStatus, DeviceInfo
from .errors import ErrorCode, ErrorDetail
from .imu import ImuState, Quaternion, Vector3
from .joint import JointSpec, JointState
from .safety import SafetyState, StopCommand, StopType
from .telemetry import SystemStatus, TelemetryFrame
from .units import (
    JOINT_TYPE_CONTINUOUS,
    JOINT_TYPE_PRISMATIC,
    JOINT_TYPE_REVOLUTE,
    UNIT_M_PER_S2,
    UNIT_MS,
    UNIT_RAD,
    UNIT_RAD_PER_S,
)

__all__ = [
    "Capability",
    "CommandRequest",
    "CommandResult",
    "CommandStatus",
    "ConnectionStatus",
    "ControlSession",
    "DeviceInfo",
    "ErrorCode",
    "ErrorDetail",
    "ImuState",
    "JointSpec",
    "JointState",
    "JointTarget",
    "Quaternion",
    "SafetyState",
    "SessionState",
    "SetJointTargetsCommand",
    "StopCommand",
    "StopType",
    "SystemStatus",
    "TelemetryFrame",
    "Vector3",
    "JOINT_TYPE_CONTINUOUS",
    "JOINT_TYPE_PRISMATIC",
    "JOINT_TYPE_REVOLUTE",
    "UNIT_M_PER_S2",
    "UNIT_MS",
    "UNIT_RAD",
    "UNIT_RAD_PER_S",
]
