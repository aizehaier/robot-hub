"""Device identity and capability description.

These are *static* facts about a robot. Runtime state (connection, safety
state, telemetry) lives in :mod:`robot_hub.core.telemetry`.

Nothing in this module may reference a specific robot model (a specific servo
or MCU part number) -- those belong in adapters, not core.
"""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ConnectionStatus(str, Enum):
    """Live connection state of a device, reported in ``SystemStatus``."""

    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    FAULT = "fault"


class Capability(BaseModel):
    """A named thing a robot can do, with optional version and parameters.

    Examples: ``joint_control``, ``imu_read``, ``stand``. Skills declare the
    capabilities they require; the platform checks them before execution.
    """

    id: str
    version: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class DeviceInfo(BaseModel):
    """Static identity and capabilities of a robot, reported on registration.

    ``joint_specs`` (per-joint limits) are NOT part of ``DeviceInfo``; they are
    supplied separately as device configuration (see
    :mod:`robot_hub.core.joint`) because limits must come from the device and
    must not have core-side defaults.
    """

    robot_id: str
    robot_name: str
    robot_type: str
    manufacturer: str = "Robot Hub"
    firmware_version: str | None = None
    control_frequency: float | None = None  # Hz, *declared* nominal rate
    capabilities: list[Capability] = Field(default_factory=list)
