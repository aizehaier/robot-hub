"""Map the ESP32-C3 mock device protocol to Robot Hub Core models.

The firmware speaks a *device protocol*; the Serial Adapter maps it to the
platform's Core models. This module contains only the pure mapping (no serial
I/O), so it is unit-testable and reusable by the Serial Adapter.

Two clocks are kept strictly separate:

- The device's ``timestamp_ms`` is **device monotonic milliseconds** (millis()
  since boot), NOT UTC. It is NOT mapped to ``TelemetryFrame.timestamp_ms``.
- ``TelemetryFrame.timestamp_ms`` is **UTC** and comes from the Gateway, which
  records the UTC receive time and passes it in as ``received_at_utc_ms``.

Field mapping (device protocol -> Core):

    device_id            -> TelemetryFrame.robot_id
    seq                  -> TelemetryFrame.seq
    (Gateway UTC time)   -> TelemetryFrame.timestamp_ms
    joints[i].joint_id   -> JointState.joint_id
    joints[i].position   -> JointState.actual_position   (measured only)
    joints[i].velocity   -> JointState.velocity
    imu.acceleration     -> ImuState.acceleration
    imu.angular_velocity -> ImuState.angular_velocity
    imu.orientation      -> ImuState.orientation

``JointState.target_position`` is set to ``None``: the mock device reports only
a measured position and has no commanded target.
"""

from .core import ImuState, JointState, Quaternion, TelemetryFrame, Vector3


def map_telemetry_frame(obj: dict, received_at_utc_ms: int) -> TelemetryFrame:
    """Map one device-protocol JSON object to a ``TelemetryFrame``.

    ``received_at_utc_ms`` is the UTC receive timestamp recorded by the Gateway.
    """
    joints = [
        JointState(
            joint_id=j["joint_id"],
            target_position=None,  # telemetry-only device: no commanded target
            actual_position=j["position"],
            velocity=j.get("velocity"),
            unit="rad",
        )
        for j in obj.get("joints", [])
    ]

    imu = None
    imu_obj = obj.get("imu")
    if imu_obj is not None:
        acc = imu_obj["acceleration"]
        gyro = imu_obj["angular_velocity"]
        orientation = imu_obj.get("orientation")
        imu = ImuState(
            acceleration=Vector3(
                x=acc["x"], y=acc["y"], z=acc["z"], unit=acc.get("unit", "m/s^2")
            ),
            angular_velocity=Vector3(
                x=gyro["x"], y=gyro["y"], z=gyro["z"], unit=gyro.get("unit", "rad/s")
            ),
            orientation=Quaternion(**orientation) if orientation else None,
        )

    return TelemetryFrame(
        robot_id=obj["device_id"],
        seq=obj["seq"],
        timestamp_ms=received_at_utc_ms,
        joint_states=joints,
        imu=imu,
    )
