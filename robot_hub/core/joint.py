"""Joint specification and runtime state.

All joint angles are expressed in radians (``rad``). The commanded target and
the measured actual position are two distinct fields and must never be
conflated.

Per-joint mechanical limits (``position_limit_min``/``max``) are REQUIRED and
have no default in core: they must be provided by the real device's
configuration. Any limits used in tests are mock data, clearly labelled as such.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class JointSpec(BaseModel):
    """Static specification of a single joint, supplied by the device."""

    joint_id: str
    name: str
    type: Literal["revolute", "prismatic", "continuous"] = "revolute"
    unit: Literal["rad"] = "rad"
    position_limit_min: float  # rad -- REQUIRED, from device config
    position_limit_max: float  # rad -- REQUIRED, from device config
    velocity_limit: float | None = None  # rad/s, optional

    @model_validator(mode="after")
    def _limits_ordered(self) -> "JointSpec":
        if self.position_limit_min >= self.position_limit_max:
            raise ValueError(
                "position_limit_min must be strictly less than position_limit_max"
            )
        return self


class JointState(BaseModel):
    """Runtime state of a single joint in a telemetry frame."""

    joint_id: str
    target_position: float | None = None  # rad, commanded (None when unknown/not commanded)
    actual_position: float  # rad, measured
    velocity: float | None = None  # rad/s
    effort: float | None = None  # device-defined; semantics documented per adapter
    unit: Literal["rad"] = "rad"
