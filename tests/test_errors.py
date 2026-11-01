"""Error code tests."""

from robot_hub.core import ErrorCode, ErrorDetail


def test_error_codes_unique():
    values = [c.value for c in ErrorCode]
    assert len(values) == len(set(values))


def test_error_detail_serializes_code_as_int():
    d = ErrorDetail(code=ErrorCode.JOINT_LIMIT_VIOLATION)
    assert d.model_dump()["code"] == 2001
