"""Joint model tests.

Limits used here are MOCK data for tests only -- NOT real mechanical limits.
Real limits must come from the device configuration.
"""

import pytest
from pydantic import ValidationError

from robot_hub.core import JointSpec, JointState

# --- 测试数据（非真实机械限位；真实限位由设备配置提供）---
MOCK_LIMIT_MIN = -0.5
MOCK_LIMIT_MAX = 0.5


def test_joint_spec_requires_limits():
    with pytest.raises(ValidationError):
        JointSpec(joint_id="j0", name="hip")  # 缺少限位必须失败


def test_joint_spec_rejects_inverted_limits():
    with pytest.raises(ValidationError):
        JointSpec(
            joint_id="j0",
            name="hip",
            position_limit_min=0.5,
            position_limit_max=-0.5,
        )


def test_joint_spec_valid():
    spec = JointSpec(
        joint_id="j0",
        name="hip",
        position_limit_min=MOCK_LIMIT_MIN,
        position_limit_max=MOCK_LIMIT_MAX,
    )
    assert spec.unit == "rad"
    assert spec.type == "revolute"


def test_joint_state_separates_target_and_actual():
    state = JointState(joint_id="j0", target_position=0.3, actual_position=0.31)
    assert state.target_position == 0.3
    assert state.actual_position == 0.31
    assert state.unit == "rad"


def test_joint_state_target_position_optional():
    state = JointState(joint_id="j0", actual_position=0.31)
    assert state.target_position is None
    assert state.actual_position == 0.31
