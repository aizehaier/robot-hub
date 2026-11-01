"""Control session and command/result tests."""

import pytest
from pydantic import ValidationError

from robot_hub.core import (
    CommandRequest,
    CommandResult,
    CommandStatus,
    JointTarget,
    SetJointTargetsCommand,
    StopCommand,
    StopType,
)


def test_set_joint_targets_rejects_empty():
    with pytest.raises(ValidationError):
        SetJointTargetsCommand(targets=[])


def test_command_request_joint_target():
    req = CommandRequest(
        request_id="req-1",
        robot_id="mock_robot",
        command=SetJointTargetsCommand(
            targets=[JointTarget(joint_id="j0", position=0.1)]
        ),
    )
    assert isinstance(req.command, SetJointTargetsCommand)


def test_command_request_stop():
    req = CommandRequest(
        request_id="req-2",
        robot_id="mock_robot",
        command=StopCommand(stop_type=StopType.SOFTWARE_STOP),
    )
    assert isinstance(req.command, StopCommand)
    assert req.command.stop_type == StopType.SOFTWARE_STOP


def test_command_result_defaults():
    res = CommandResult(request_id="req-1", status=CommandStatus.ACCEPTED)
    assert res.error_code is None
    assert res.status == CommandStatus.ACCEPTED
