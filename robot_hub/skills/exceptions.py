"""Skill-layer exceptions."""

from ..core import ErrorCode


class SkillError(Exception):
    code: ErrorCode = ErrorCode.SKILL_FAILED


class SkillNotFoundError(SkillError):
    code = ErrorCode.SKILL_NOT_FOUND


class SkillExecutionNotFoundError(SkillError):
    code = ErrorCode.SKILL_NOT_FOUND


class SkillAlreadyRegisteredError(SkillError):
    code = ErrorCode.SKILL_FAILED
