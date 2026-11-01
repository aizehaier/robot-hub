"""Skill Manifest: the standard, versioned description of a skill.

A manifest is *metadata*: it says what a skill needs and how it is called. It
must never contain unverified safety claims, and it never references a
specific servo / chip / board -- compatibility is expressed through
``required_capabilities`` and ``supported_device_types``.
"""

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class ExecutionMode(str, Enum):
    """Whether the skill moves the robot (affects per-robot concurrency)."""

    MOTION = "motion"
    READONLY = "readonly"


class StopPolicy(str, Enum):
    IMMEDIATE = "immediate"
    GRACEFUL = "graceful"


class ParameterSpec(BaseModel):
    """A single skill parameter with type and validation rules."""

    type: Literal["number", "integer", "string", "boolean"]
    description: str = ""
    required: bool = False
    default: Any = None
    minimum: float | None = None
    maximum: float | None = None
    allowed_values: list[Any] | None = None


class SafetyRequirements(BaseModel):
    """Safety preconditions a skill declares.

    Kept minimal on purpose: the manifest only declares the *minimum* it needs
    and must not contain unverified safety promises.
    """

    requires_ready: bool = True


class SkillManifest(BaseModel):
    skill_id: str
    name: str
    version: str
    description: str = ""
    required_capabilities: list[str] = Field(default_factory=list)
    supported_device_types: list[str] = Field(default_factory=list)
    parameters: dict[str, ParameterSpec] = Field(default_factory=dict)
    safety_requirements: SafetyRequirements = Field(default_factory=SafetyRequirements)
    timeout_ms: int = Field(default=5000, gt=0)
    execution_mode: ExecutionMode = ExecutionMode.MOTION
    stop_policy: StopPolicy = StopPolicy.IMMEDIATE

    def validate_parameters(self, provided: dict[str, Any] | None) -> dict[str, Any]:
        """Apply defaults and validate a parameter dict.

        Returns the fully-resolved parameters. Raises ``ValueError`` on a
        missing required parameter, an unknown parameter, a wrong type, or a
        value outside ``minimum`` / ``maximum`` / ``allowed_values``.
        """
        provided = provided or {}
        resolved: dict[str, Any] = {}

        for name, spec in self.parameters.items():
            if name in provided:
                value = provided[name]
            elif spec.default is not None:
                value = spec.default
            elif spec.required:
                raise ValueError(f"missing required parameter: {name}")
            else:
                continue
            resolved[name] = self._validate_value(name, spec, value)

        unknown = set(provided) - set(self.parameters)
        if unknown:
            raise ValueError(f"unknown parameters: {sorted(unknown)}")
        return resolved

    @staticmethod
    def _validate_value(name: str, spec: ParameterSpec, value: Any) -> Any:
        if spec.type in ("number", "integer") and isinstance(value, bool):
            raise ValueError(f"parameter {name} must be a {spec.type}, not a boolean")
        if spec.type == "number" and not isinstance(value, (int, float)):
            raise ValueError(f"parameter {name} must be a number")
        if spec.type == "integer" and not isinstance(value, int):
            raise ValueError(f"parameter {name} must be an integer")
        if spec.type == "string" and not isinstance(value, str):
            raise ValueError(f"parameter {name} must be a string")
        if spec.type == "boolean" and not isinstance(value, bool):
            raise ValueError(f"parameter {name} must be a boolean")
        if spec.minimum is not None and value < spec.minimum:
            raise ValueError(f"parameter {name} below minimum {spec.minimum}")
        if spec.maximum is not None and value > spec.maximum:
            raise ValueError(f"parameter {name} above maximum {spec.maximum}")
        if spec.allowed_values is not None and value not in spec.allowed_values:
            raise ValueError(f"parameter {name} must be one of {spec.allowed_values}")
        return value
