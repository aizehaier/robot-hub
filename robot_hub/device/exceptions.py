"""Device-layer exceptions.

Adapters raise these for expected failures (connection lost, timeout, not
found); the GatewayManager converts them into ``CommandResult`` with the
matching ``ErrorCode`` so callers get unified error feedback.
"""

from ..core import ErrorCode


class DeviceError(Exception):
    """Base class for expected device-layer failures."""

    code: ErrorCode = ErrorCode.INTERNAL_ERROR


class DeviceNotFoundError(DeviceError):
    """No adapter is registered for the requested robot id."""

    code = ErrorCode.DEVICE_NOT_FOUND


class DeviceConnectionError(DeviceError):
    """The device is not connected."""

    code = ErrorCode.DEVICE_NOT_CONNECTED


class DeviceTimeoutError(DeviceError):
    """Communication with the device timed out."""

    code = ErrorCode.DEVICE_COMMUNICATION_TIMEOUT


class DeviceConnectionLostError(DeviceError):
    """The device connection was lost unexpectedly."""

    code = ErrorCode.DEVICE_CONNECTION_LOST


class AdapterAlreadyRegisteredError(DeviceError):
    """An adapter with the same robot id is already registered."""

    code = ErrorCode.INVALID_REQUEST
