"""Safety state and stop type tests.

The actual latch/reset *logic* belongs to the Safety Layer state machine in
Module 2; the data model here only provides the distinct E_STOP state and the
three StopType values.
"""

from robot_hub.core import SafetyState, StopCommand, StopType


def test_three_stop_types_are_distinct():
    assert {t.value for t in StopType} == {
        "stop_skill",
        "software_stop",
        "emergency_stop",
    }


def test_e_stop_is_distinct_latched_state():
    assert SafetyState.E_STOP.value == "e_stop"
    assert SafetyState.SOFT_STOP.value == "soft_stop"
    assert SafetyState.E_STOP != SafetyState.SOFT_STOP
    assert SafetyState.E_STOP != SafetyState.FAULT


def test_stop_command_carries_stop_type():
    cmd = StopCommand(stop_type=StopType.EMERGENCY_STOP, reason="hardware kill")
    assert cmd.stop_type == StopType.EMERGENCY_STOP
    assert cmd.reason == "hardware kill"
