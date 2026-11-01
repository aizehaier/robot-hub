"""Canonical units, coordinate frame, and shared constants for Robot Hub.

All telemetry and control values use SI units. This module is the single
source of truth for the strings used in data models, so they stay consistent
across the platform and in the exported JSON Schemas.

Units
-----
- joint position / angle : radian  (``rad``)
- joint velocity         : radian/second  (``rad/s``)
- linear acceleration    : metre/second^2  (``m/s^2``)  -- INCLUDES gravity
- angular velocity       : radian/second  (``rad/s``)
- timestamp              : integer Unix milliseconds, UTC

Coordinate frame (right-handed)
-------------------------------
- x : forward
- y : left
- z : up

This is the *platform* frame. The mapping from a physical IMU chip frame to
this platform frame (chip mounting orientation) is declared per device in the
device configuration, never hardcoded in core. See ``docs/device-protocol.md``.
"""

UNIT_RAD = "rad"
UNIT_RAD_PER_S = "rad/s"
UNIT_M_PER_S2 = "m/s^2"
UNIT_MS = "ms"

# Joint mechanical types (subset relevant to v0.1; extensible by string value).
JOINT_TYPE_REVOLUTE = "revolute"
JOINT_TYPE_PRISMATIC = "prismatic"
JOINT_TYPE_CONTINUOUS = "continuous"
