"""Skill Manifest tests."""

import pytest
from pydantic import ValidationError

from robot_hub.skills import ExecutionMode, ParameterSpec, SkillManifest


def _manifest(**kwargs):
    base = dict(
        skill_id="test",
        name="Test",
        version="0.1.0",
        required_capabilities=["joint_control"],
        supported_device_types=["biped"],
    )
    base.update(kwargs)
    return SkillManifest(**base)


def test_manifest_minimal():
    m = _manifest()
    assert m.skill_id == "test"
    assert m.execution_mode == ExecutionMode.MOTION
    assert m.safety_requirements.requires_ready is True


def test_manifest_requires_skill_id():
    with pytest.raises(ValidationError):
        SkillManifest(name="x", version="0.1.0")


def test_validate_parameters_applies_defaults():
    m = _manifest(parameters={"duration": ParameterSpec(type="number", default=1.0)})
    assert m.validate_parameters(None) == {"duration": 1.0}


def test_validate_parameters_unknown_rejected():
    m = _manifest()
    with pytest.raises(ValueError):
        m.validate_parameters({"nope": 1})


def test_validate_parameters_required_missing():
    m = _manifest(parameters={"x": ParameterSpec(type="number", required=True)})
    with pytest.raises(ValueError):
        m.validate_parameters(None)


def test_validate_parameters_bounds():
    m = _manifest(parameters={"x": ParameterSpec(type="number", minimum=0.0, maximum=5.0)})
    with pytest.raises(ValueError):
        m.validate_parameters({"x": 9.0})
    assert m.validate_parameters({"x": 3.0}) == {"x": 3.0}


def test_manifest_json_schema():
    schema = SkillManifest.model_json_schema()
    assert "skill_id" in schema["properties"]
    assert "parameters" in schema["properties"]
    assert "required_capabilities" in schema["properties"]
