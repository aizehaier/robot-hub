"""Safety gate: the platform-side checks that gate every motion command.

Implemented:

- reject motion commands while E_STOP or SOFT_STOP is active
- reject joint targets outside the device's configured position limits
- reject commanded velocity above the device's configured velocity limit

A ``velocity=None`` target means the command does not constrain velocity: the
platform cannot verify the actual move speed for a position-only command, so
the velocity check is not applied. This is a documented limitation -- the real
enforcement is the device's own velocity limit (firmware / simulator), NOT the
platform gate.

State-transition policy lives in ``SafetyStateMachine`` (``state_machine.py``);
command execution timeout is enforced in ``GatewayManager``.

NOT yet implemented (marked TODO):

- firmware watchdog / hardware E_STOP (owned by the electronics team, and
  independent of this process)

The gate only *checks*; it does not pretend to be a complete safety layer.
"""

from ..core import ErrorCode, JointSpec, SafetyState, SetJointTargetsCommand


class SafetyGate:
    def check_motion(
        self,
        command: SetJointTargetsCommand,
        joint_specs: list[JointSpec],
        safety_state: SafetyState,
    ) -> ErrorCode | None:
        """Return the first violation, or ``None`` if the command is allowed."""
        if safety_state == SafetyState.E_STOP:
            return ErrorCode.E_STOP_ACTIVE
        if safety_state == SafetyState.SOFT_STOP:
            return ErrorCode.SOFT_STOP_ACTIVE

        specs = {s.joint_id: s for s in joint_specs}
        for target in command.targets:
            spec = specs.get(target.joint_id)
            if spec is None:
                return ErrorCode.INVALID_PARAMETER
            if not (
                spec.position_limit_min <= target.position <= spec.position_limit_max
            ):
                return ErrorCode.JOINT_LIMIT_VIOLATION
            if (
                target.velocity is not None
                and spec.velocity_limit is not None
                and abs(target.velocity) > spec.velocity_limit
            ):
                return ErrorCode.VELOCITY_LIMIT_VIOLATION
        return None
