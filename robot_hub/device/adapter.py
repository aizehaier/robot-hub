"""Uniform device adapter interface.

Design choice: **synchronous reads, asynchronous operations.**

- Reading identity / status / telemetry is synchronous (cached local state).
- ``connect`` / ``disconnect`` / ``set_joint_targets`` / ``stop`` are
  asynchronous (I/O and task lifecycle), matching the future async Gateway
  and FastAPI/WebSocket layers.

Adapters never hardcode a specific robot brand; hardware specifics live in
concrete adapters (e.g. ``adapters/mock_biped``). Motion commands MUST be
validated by the platform ``SafetyGate`` before they reach
``set_joint_targets`` -- the adapter is the executor, not the validator.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable

from ..core import (
    Capability,
    CommandResult,
    ConnectionStatus,
    DeviceInfo,
    JointSpec,
    SetJointTargetsCommand,
    StopCommand,
    SystemStatus,
    TelemetryFrame,
)


class DeviceAdapter(ABC):
    """Uniform interface every robot adapter must implement."""

    def __init__(self) -> None:
        self._telemetry_subscribers: list[Callable[[TelemetryFrame], None]] = []

    def subscribe(self, callback: Callable[[TelemetryFrame], None]) -> None:
        """Register a synchronous, non-blocking telemetry callback.

        Callbacks are invoked by the adapter's own telemetry loop; they must be
        fast and non-blocking (e.g. put a frame into a bounded queue).
        """
        if callback not in self._telemetry_subscribers:
            self._telemetry_subscribers.append(callback)

    def unsubscribe(self, callback: Callable[[TelemetryFrame], None]) -> None:
        if callback in self._telemetry_subscribers:
            self._telemetry_subscribers.remove(callback)

    def _publish_telemetry(self, frame: TelemetryFrame) -> None:
        """Deliver a frame to all subscribers (called by the telemetry loop)."""
        for callback in list(self._telemetry_subscribers):
            callback(frame)

    @property
    @abstractmethod
    def robot_id(self) -> str:
        """Stable unique id of this robot instance."""

    @abstractmethod
    def get_device_info(self) -> DeviceInfo:
        """Static identity and capabilities."""

    @abstractmethod
    def get_joint_specs(self) -> list[JointSpec]:
        """Per-joint specifications, including mechanical limits."""

    def get_capabilities(self) -> list[Capability]:
        """Default: capabilities are part of ``get_device_info()``."""
        return list(self.get_device_info().capabilities)

    @abstractmethod
    async def connect(self) -> None:
        """Establish the connection and start telemetry."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Stop telemetry and close the connection."""

    @property
    @abstractmethod
    def connection_status(self) -> ConnectionStatus:
        """Current connection state."""

    @abstractmethod
    def get_latest_telemetry(self) -> TelemetryFrame | None:
        """Most recent telemetry frame, or ``None`` if none yet."""

    @abstractmethod
    def get_status(self) -> SystemStatus:
        """Current runtime status (connection, safety, errors)."""

    @abstractmethod
    async def set_joint_targets(
        self, request_id: str, command: SetJointTargetsCommand
    ) -> CommandResult:
        """Execute a joint-target command. Caller must have safety-validated it."""

    @abstractmethod
    async def stop(self, request_id: str, command: StopCommand) -> CommandResult:
        """Execute a stop command (software stop or emergency stop)."""
