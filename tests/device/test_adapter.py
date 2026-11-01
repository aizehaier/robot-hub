"""DeviceAdapter interface checks."""

import pytest

from adapters.mock_biped.adapter import MockBipedAdapter
from robot_hub.device.adapter import DeviceAdapter


def test_device_adapter_is_abstract():
    with pytest.raises(TypeError):
        DeviceAdapter()  # cannot instantiate an ABC with abstract methods


def test_mock_adapter_implements_interface():
    assert isinstance(MockBipedAdapter(), DeviceAdapter)


def test_get_capabilities_default_from_device_info():
    adapter = MockBipedAdapter()
    ids = {c.id for c in adapter.get_capabilities()}
    assert {"joint_control", "imu_read", "simulation"} <= ids
