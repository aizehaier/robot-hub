"""Skill Executor: the code that actually runs a skill.

An executor is decoupled from its manifest and from the registry. It receives
a ``SkillExecutionContext`` (which includes the ``GatewayManager``) and MUST
route all robot control through it -- never call an adapter directly.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from ..core import ErrorCode
from ..gateway.manager import GatewayManager


@dataclass
class SkillExecutionContext:
    execution_id: str
    robot_id: str
    skill_id: str
    parameters: dict[str, Any]
    manager: GatewayManager


@dataclass
class SkillExecutionResult:
    """Returned by ``execute``; ``error_code=None`` means success."""

    error_code: ErrorCode | None = None
    error_message: str | None = None


class SkillExecutor(ABC):
    @abstractmethod
    async def execute(self, context: SkillExecutionContext) -> SkillExecutionResult:
        """Run the skill to completion (or return an error result)."""

    @abstractmethod
    async def stop(self, context: SkillExecutionContext) -> None:
        """Request a graceful stop of a running execution."""
