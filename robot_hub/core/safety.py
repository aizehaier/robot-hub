"""Safety states and stop types.

Robot Hub distinguishes three stop behaviours. "急停" (emergency stop) is NOT
the same as a normal skill stop or a software stop:

- ``STOP_SKILL``     : a normal, skill-defined stop that ends the current
                       skill cleanly (e.g. the ``stand``/``stop`` skill).
- ``SOFTWARE_STOP``  : reject new commands and resolve the in-flight action
                       according to safety policy; the robot remains powered
                       and controlled.
- ``EMERGENCY_STOP`` : an independent hardware path (physical kill switch /
                       servo power cut / firmware hard-stop). It LATCHES and
                       requires a manual reset.

How exactly to hold / brake / cut power is decided by the mechanical and
electronics teams per robot; the Safety Layer executes the policy and must NOT
assume a software stop equals a hardware stop. Browser reconnect must NOT
clear E_STOP.
"""

from enum import Enum

from pydantic import BaseModel


class StopType(str, Enum):
    STOP_SKILL = "stop_skill"
    SOFTWARE_STOP = "software_stop"
    EMERGENCY_STOP = "emergency_stop"


class SafetyState(str, Enum):
    READY = "ready"  # powered, no skill running, limits active
    RUNNING = "running"  # a skill / command is executing
    SOFT_STOP = "soft_stop"  # software stop active; new commands rejected
    E_STOP = "e_stop"  # hardware emergency stop, latched until manual reset
    FAULT = "fault"  # unexpected condition; safe-state handling engaged


class StopCommand(BaseModel):
    """A request to stop, carrying which stop behaviour was invoked."""

    stop_type: StopType
    reason: str | None = None
