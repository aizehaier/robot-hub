"""Deterministic-enough 8-joint + IMU simulator for the Mock Biped.

This is a *software test double*, NOT a dynamics simulation. It cannot prove
anything about real biped motion safety. Every number here is MOCK data, and
the device advertises a ``simulation`` capability so it can never be mistaken
for a real robot.
"""

import math
import random
from dataclasses import dataclass

from robot_hub.core import ImuState, JointSpec, JointState, Vector3

# --- MOCK joint limits (测试数据，非真实机械限位；真实限位由设备配置提供) ---
MOCK_JOINT_LIMIT_MIN = -0.8  # rad
MOCK_JOINT_LIMIT_MAX = 0.8  # rad
MOCK_VELOCITY_LIMIT = 6.0  # rad/s

NUM_JOINTS = 8


@dataclass
class _Joint:
    spec: JointSpec
    target: float = 0.0
    actual: float = 0.0
    velocity: float = 0.0


class MockBipedSimulator:
    def __init__(self, *, latency_ms: float = 5.0, rng_seed: int | None = 42) -> None:
        self._rng = random.Random(rng_seed)
        self.latency_ms = latency_ms
        self._joints = [
            _Joint(
                JointSpec(
                    joint_id=f"j{i}",
                    name=f"joint_{i}",
                    position_limit_min=MOCK_JOINT_LIMIT_MIN,
                    position_limit_max=MOCK_JOINT_LIMIT_MAX,
                    velocity_limit=MOCK_VELOCITY_LIMIT,
                )
            )
            for i in range(NUM_JOINTS)
        ]

    @property
    def joint_specs(self) -> list[JointSpec]:
        return [j.spec for j in self._joints]

    def set_target(self, joint_id: str, position: float) -> None:
        """Set a joint target, clamped to the (mock) joint limits.

        The clamp models the firmware's own limit enforcement -- a secondary
        protection behind the platform ``SafetyGate``.
        """
        joint = self._joint_by_id(joint_id)
        lo, hi = joint.spec.position_limit_min, joint.spec.position_limit_max
        joint.target = min(max(position, lo), hi)

    def _joint_by_id(self, joint_id: str) -> _Joint:
        for j in self._joints:
            if j.spec.joint_id == joint_id:
                return j
        raise KeyError(joint_id)

    def step(self, dt: float) -> None:
        """Advance the (mock) state by ``dt`` seconds: first-order approach."""
        k = 1.0 - math.exp(-dt * 10.0)  # ~10 rad/s approach bandwidth
        for j in self._joints:
            prev = j.actual
            j.actual += (j.target - j.actual) * k
            j.velocity = (j.actual - prev) / dt if dt > 0 else 0.0

    def build_joint_states(self) -> list[JointState]:
        return [
            JointState(
                joint_id=j.spec.joint_id,
                target_position=j.target,
                actual_position=j.actual,
                velocity=j.velocity,
            )
            for j in self._joints
        ]

    def sample_imu(self) -> ImuState:
        """Gravity on +z (含重力), small noise; no fusion -> orientation None."""
        acc = Vector3(
            x=self._noise(0.05),
            y=self._noise(0.05),
            z=9.81 + self._noise(0.05),
            unit="m/s^2",
        )
        gyro = Vector3(
            x=self._noise(0.02), y=self._noise(0.02), z=self._noise(0.02), unit="rad/s"
        )
        return ImuState(acceleration=acc, angular_velocity=gyro, orientation=None)

    def _noise(self, scale: float) -> float:
        return self._rng.uniform(-scale, scale)
