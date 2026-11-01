"""IMU model tests."""

from robot_hub.core import ImuState, Quaternion, Vector3


def test_imu_acceleration_includes_gravity_units():
    acc = Vector3(x=0.0, y=0.0, z=9.81, unit="m/s^2")
    gyro = Vector3(x=0.0, y=0.0, z=0.0, unit="rad/s")
    imu = ImuState(acceleration=acc, angular_velocity=gyro)
    assert imu.acceleration.unit == "m/s^2"
    assert imu.angular_velocity.unit == "rad/s"
    assert imu.orientation is None  # 未融合时为 null


def test_imu_orientation_optional():
    imu = ImuState(
        acceleration=Vector3(x=0.0, y=0.0, z=9.81, unit="m/s^2"),
        angular_velocity=Vector3(x=0.0, y=0.0, z=0.0, unit="rad/s"),
        orientation=Quaternion(w=1.0, x=0.0, y=0.0, z=0.0),
    )
    assert imu.orientation.w == 1.0
