"""Explicit safety state machine.

States: READY, RUNNING, SOFT_STOP, E_STOP, FAULT.

Allowed transitions:

    READY       -> RUNNING      start of a safety-relevant activity / skill
    RUNNING     -> READY        normal completion
    READY|RUNNING -> SOFT_STOP  software stop
    SOFT_STOP   -> READY        recover, only if recovery conditions are met
    ANY         -> E_STOP       emergency stop (latched)
    E_STOP      -> READY        manual reset only
    ANY         -> FAULT        device fault
    FAULT       -> READY        recover, only if recovery conditions are met

E_STOP and FAULT are latched: a normal disconnect / reconnect / refresh MUST
NOT clear them. This is a *software* model of the safety policy; real hardware
E_STOP is the firmware + physical kill switch's responsibility, independent of
this process.
"""

from ..core import SafetyState


class InvalidStateTransitionError(Exception):
    def __init__(self, current: SafetyState, target: SafetyState) -> None:
        super().__init__(
            f"illegal safety state transition: {current.value} -> {target.value}"
        )
        self.current = current
        self.target = target


class RecoveryConditionsNotMet(Exception):
    def __init__(self, state: SafetyState) -> None:
        super().__init__(f"recovery conditions not met from state {state.value}")
        self.state = state


class SafetyStateMachine:
    def __init__(self, initial: SafetyState = SafetyState.READY) -> None:
        self._state = initial

    @property
    def state(self) -> SafetyState:
        return self._state

    def start(self) -> None:
        """READY -> RUNNING."""
        self._transition(SafetyState.READY, SafetyState.RUNNING)

    def complete(self) -> None:
        """RUNNING -> READY."""
        self._transition(SafetyState.RUNNING, SafetyState.READY)

    def soft_stop(self) -> None:
        """READY|RUNNING -> SOFT_STOP."""
        if self._state not in (SafetyState.READY, SafetyState.RUNNING):
            raise InvalidStateTransitionError(self._state, SafetyState.SOFT_STOP)
        self._state = SafetyState.SOFT_STOP

    def emergency_stop(self) -> None:
        """ANY -> E_STOP (latched)."""
        self._state = SafetyState.E_STOP

    def fault(self) -> None:
        """ANY -> FAULT, except E_STOP which has the highest priority.

        E_STOP is latched and must not be downgraded to FAULT; only
        ``reset_estop`` can clear it. Downgrading E_STOP to FAULT would open a
        path (FAULT -> recover -> READY) that silently clears an emergency stop.
        """
        if self._state == SafetyState.E_STOP:
            return
        self._state = SafetyState.FAULT

    def reset_estop(self) -> None:
        """E_STOP -> READY (manual reset only)."""
        self._transition(SafetyState.E_STOP, SafetyState.READY)

    def recover(self, *, conditions_ok: bool) -> None:
        """SOFT_STOP|FAULT -> READY, only if recovery conditions are met."""
        if self._state not in (SafetyState.SOFT_STOP, SafetyState.FAULT):
            raise InvalidStateTransitionError(self._state, SafetyState.READY)
        if not conditions_ok:
            raise RecoveryConditionsNotMet(self._state)
        self._state = SafetyState.READY

    def _transition(self, from_state: SafetyState, to_state: SafetyState) -> None:
        if self._state != from_state:
            raise InvalidStateTransitionError(self._state, to_state)
        self._state = to_state
