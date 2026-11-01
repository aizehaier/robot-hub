"""JSON Schema export tests."""

from robot_hub.core import JointSpec
from robot_hub.core.schema import MODELS, export_schemas


def test_export_schemas_writes_files(tmp_path):
    written = export_schemas(tmp_path)
    assert len(written) == len(MODELS)
    assert all(p.exists() for p in written)


def test_joint_spec_schema_requires_limits():
    schema = JointSpec.model_json_schema()
    assert "position_limit_min" in schema.get("required", [])
    assert "position_limit_max" in schema.get("required", [])
