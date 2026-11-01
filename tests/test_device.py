"""Device info and capability tests."""

from robot_hub.core import Capability, DeviceInfo


def test_device_info_minimal():
    d = DeviceInfo(robot_id="mock_001", robot_name="Mock Robot", robot_type="biped")
    assert d.capabilities == []
    assert d.manufacturer == "Robot Hub"


def test_device_info_capabilities():
    d = DeviceInfo(
        robot_id="mock_001",
        robot_name="Mock Robot",
        robot_type="biped",
        capabilities=[Capability(id="joint_control"), Capability(id="imu_read")],
    )
    assert [c.id for c in d.capabilities] == ["joint_control", "imu_read"]


def test_capability_defaults():
    c = Capability(id="imu_read")
    assert c.version is None
    assert c.parameters == {}
