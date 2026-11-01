"""Telemetry frame and system status.

A telemetry frame is the unit of real-time data pushed from a device to the
platform. Every frame carries an incrementing ``seq`` and a UTC ``timestamp_ms``.
"""

from pydantic import BaseModel, Field

from .device import ConnectionStatus
from .errors import ErrorDetail
from .imu import ImuState
from .joint import JointState
from .safety import SafetyState


class SystemStatus(BaseModel):
    connection: ConnectionStatus = ConnectionStatus.DISCONNECTED
    safety_state: SafetyState = SafetyState.READY
    control_frequency: float | None = None  # Hz, measured (not declared)
    latency_ms: float | None = None  # round-trip communication latency
    errors: list[ErrorDetail] = Field(default_factory=list)
    warnings: list[ErrorDetail] = Field(default_factory=list)


class TelemetryFrame(BaseModel):
    robot_id: str
    seq: int = Field(ge=0)  # monotonic, increments per frame per connection
    timestamp_ms: int  # Unix epoch milliseconds, UTC
    joint_states: list[JointState] = Field(default_factory=list)
    imu: ImuState | None = None
    system_status: SystemStatus = Field(default_factory=SystemStatus)
