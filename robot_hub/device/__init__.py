"""Device layer: uniform adapter interface and registry."""

from .adapter import DeviceAdapter
from .exceptions import (
    AdapterAlreadyRegisteredError,
    DeviceConnectionError,
    DeviceConnectionLostError,
    DeviceError,
    DeviceNotFoundError,
    DeviceTimeoutError,
)
from .registry import AdapterRegistry

__all__ = [
    "AdapterAlreadyRegisteredError",
    "AdapterRegistry",
    "DeviceAdapter",
    "DeviceConnectionError",
    "DeviceConnectionLostError",
    "DeviceError",
    "DeviceNotFoundError",
    "DeviceTimeoutError",
]
