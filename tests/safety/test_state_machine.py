"""Safety state machine transition tests."""

import pytest

from robot_hub.core import SafetyState
from robot_hub.safety.state_machine import (
    InvalidStateTransitionError,
    RecoveryConditionsNotMet,
    SafetyStateMachine,
)


def test_start_complete_cycle():
    sm = SafetyStateMachine()
    assert sm.state == SafetyState.READY
    sm.start()
    assert sm.state == SafetyState.RUNNING
    sm.complete()
    assert sm.state == SafetyState.READY


def test_illegal_transition():
    sm = SafetyStateMachine()
    with pytest.raises(InvalidStateTransitionError):
        sm.complete()  # READY -> READY illegal


def test_soft_stop_blocks_and_recovers_with_conditions():
    sm = SafetyStateMachine()
    sm.soft_stop()
    assert sm.state == SafetyState.SOFT_STOP
    with pytest.raises(RecoveryConditionsNotMet):
        sm.recover(conditions_ok=False)
    assert sm.state == SafetyState.SOFT_STOP
    sm.recover(conditions_ok=True)
    assert sm.state == SafetyState.READY


def test_estop_latched_and_manual_reset_only():
    sm = SafetyStateMachine()
    sm.emergency_stop()
    assert sm.state == SafetyState.E_STOP
    with pytest.raises(InvalidStateTransitionError):
        sm.complete()  # not a valid exit from E_STOP
    sm.reset_estop()
    assert sm.state == SafetyState.READY


def test_estop_from_any_state():
    sm = SafetyStateMachine()
    sm.start()  # RUNNING
    sm.emergency_stop()
    assert sm.state == SafetyState.E_STOP


def test_fault_requires_recovery():
    sm = SafetyStateMachine()
    sm.fault()
    assert sm.state == SafetyState.FAULT
    with pytest.raises(RecoveryConditionsNotMet):
        sm.recover(conditions_ok=False)
    sm.recover(conditions_ok=True)
    assert sm.state == SafetyState.READY


def test_estop_not_overridden_by_fault():
    sm = SafetyStateMachine()
    sm.emergency_stop()
    sm.fault()  # E_STOP has highest priority; must NOT downgrade
    assert sm.state == SafetyState.E_STOP


def test_estop_not_overridden_by_soft_stop():
    sm = SafetyStateMachine()
    sm.emergency_stop()
    with pytest.raises(InvalidStateTransitionError):
        sm.soft_stop()
    assert sm.state == SafetyState.E_STOP


def test_estop_not_cleared_by_recover():
    sm = SafetyStateMachine()
    sm.emergency_stop()
    with pytest.raises(InvalidStateTransitionError):
        sm.recover(conditions_ok=True)
    assert sm.state == SafetyState.E_STOP


def test_estop_not_cleared_via_fault_then_recover():
    sm = SafetyStateMachine()
    sm.emergency_stop()
    sm.fault()  # must stay E_STOP
    with pytest.raises(InvalidStateTransitionError):
        sm.recover(conditions_ok=True)
    assert sm.state == SafetyState.E_STOP
