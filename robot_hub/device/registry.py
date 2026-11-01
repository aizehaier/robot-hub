"""Adapter registry: an in-memory store of device adapter instances.

Each adapter instance is independent; the registry shares no mutable state
between devices, so telemetry/status of one device can never leak into another.
"""

from .adapter import DeviceAdapter
from .exceptions import AdapterAlreadyRegisteredError, DeviceNotFoundError


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, DeviceAdapter] = {}

    def register(self, adapter: DeviceAdapter) -> None:
        """Register an adapter under its ``robot_id``.

        Raises ``AdapterAlreadyRegisteredError`` on a duplicate robot id.
        """
        robot_id = adapter.robot_id
        if robot_id in self._adapters:
            raise AdapterAlreadyRegisteredError(
                f"adapter already registered: {robot_id}"
            )
        self._adapters[robot_id] = adapter

    def unregister(self, robot_id: str) -> DeviceAdapter:
        """Remove and return the adapter; raises if absent."""
        adapter = self.get(robot_id)
        if adapter is None:
            raise DeviceNotFoundError(f"no adapter registered for: {robot_id}")
        del self._adapters[robot_id]
        return adapter

    def get(self, robot_id: str) -> DeviceAdapter | None:
        """Return the adapter, or ``None`` if not registered."""
        return self._adapters.get(robot_id)

    def require(self, robot_id: str) -> DeviceAdapter:
        """Return the adapter, raising ``DeviceNotFoundError`` if absent."""
        adapter = self.get(robot_id)
        if adapter is None:
            raise DeviceNotFoundError(f"no adapter registered for: {robot_id}")
        return adapter

    def list_robot_ids(self) -> list[str]:
        return list(self._adapters.keys())

    def list_adapters(self) -> list[DeviceAdapter]:
        return list(self._adapters.values())

    def __len__(self) -> int:
        return len(self._adapters)
