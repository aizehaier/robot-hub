"""Skill Registry tests."""

import pytest

from robot_hub.skills import (
    SkillAlreadyRegisteredError,
    SkillExecutionResult,
    SkillExecutor,
    SkillManifest,
    SkillNotFoundError,
    SkillRegistry,
)


class _Dummy(SkillExecutor):
    async def execute(self, context):
        return SkillExecutionResult()

    async def stop(self, context):
        return None


def _manifest(skill_id="s", version="0.1.0"):
    return SkillManifest(skill_id=skill_id, name=skill_id, version=version)


def test_register_and_get():
    registry = SkillRegistry()
    registry.register(_manifest(), _Dummy())
    assert registry.get("s").manifest.version == "0.1.0"
    assert len(registry) == 1


def test_duplicate_rejected():
    registry = SkillRegistry()
    registry.register(_manifest(), _Dummy())
    with pytest.raises(SkillAlreadyRegisteredError):
        registry.register(_manifest(), _Dummy())


def test_versioning_returns_latest():
    registry = SkillRegistry()
    registry.register(_manifest(version="0.1.0"), _Dummy())
    registry.register(_manifest(version="0.2.0"), _Dummy())
    assert registry.get("s").manifest.version == "0.2.0"
    assert registry.get("s", version="0.1.0").manifest.version == "0.1.0"


def test_not_found():
    registry = SkillRegistry()
    with pytest.raises(SkillNotFoundError):
        registry.get("ghost")


def test_unregister():
    registry = SkillRegistry()
    registry.register(_manifest(), _Dummy())
    registry.unregister("s")
    assert len(registry) == 0
