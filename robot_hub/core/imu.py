"""IMU data model.

The accelerometer reading ``acceleration`` INCLUDES gravity (i.e. it is the
raw specific-force reading, not gravity-removed linear acceleration). The
``angular_velocity`` is in rad/s. ``orientation`` is only present when the
firmware runs a sensor-fusion algorithm; otherwise it is ``null``.

Coordinate frame and chip mounting are declared in the device configuration
(see docs/device-protocol.md), not in this model.
"""

from pydantic import BaseModel


class Vector3(BaseModel):
    """A three-component quantity with an explicit unit."""

    x: float
    y: float
    z: float
    unit: str  # e.g. "m/s^2", "rad/s"


class Quaternion(BaseModel):
    """Unitless rotation, scalar-first convention (w, x, y, z)."""

    w: float
    x: float
    y: float
    z: float


class ImuState(BaseModel):
    acceleration: Vector3  # m/s^2, includes gravity
    angular_velocity: Vector3  # rad/s
    orientation: Quaternion | None = None  # null unless firmware runs fusion
