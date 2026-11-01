"""AdapterRegistry tests."""

import pytest

from adapters.mock_biped.adapter import MockBipedAdapter
from robot_hub.device.exceptions import (
    AdapterAlreadyRegisteredError,
    DeviceNotFoundError,
)
from robot_hub.device.registry import AdapterRegistry


def test_register_success():
    registry = AdapterRegistry()
    registry.register(MockBipedAdapter())
    assert len(registry) == 1
    assert "mock_biped_8dof" in registry.list_robot_ids()


def test_duplicate_register_rejected():
    registry = AdapterRegistry()
    registry.register(MockBipedAdapter())
    with pytest.raises(AdapterAlreadyRegisteredError):
        registry.register(MockBipedAdapter())


def test_lookup():
    registry = AdapterRegistry()
    adapter = MockBipedAdapter()
    registry.register(adapter)
    assert registry.get("mock_biped_8dof") is adapter
    assert registry.get("nope") is None
    with pytest.raises(DeviceNotFoundError):
        registry.require("nope")


def test_unregister():
    registry = AdapterRegistry()
    registry.register(MockBipedAdapter())
    removed = registry.unregister("mock_biped_8dof")
    assert removed is not None
    assert len(registry) == 0


def test_instances_have_distinct_ids():
    registry = AdapterRegistry()
    a1 = MockBipedAdapter(robot_id="mock_a")
    a2 = MockBipedAdapter(robot_id="mock_b")
    registry.register(a1)
    registry.register(a2)
    assert registry.get("mock_a") is a1
    assert registry.get("mock_b") is a2
    assert a1.robot_id != a2.robot_id
