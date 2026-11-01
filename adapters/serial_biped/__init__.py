"""Read-only serial adapter for the ESP32-C3 mock telemetry device."""

from .adapter import (
    DEFAULT_BAUDRATE,
    DEFAULT_PORT,
    DEFAULT_ROBOT_ID,
    SerialBipedAdapter,
)

__all__ = [
    "DEFAULT_BAUDRATE",
    "DEFAULT_PORT",
    "DEFAULT_ROBOT_ID",
    "SerialBipedAdapter",
]
