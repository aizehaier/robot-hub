"""Generate JSON Schemas for core + skill models into the ``schemas/`` directory.

Usage:
    py -m uv run python scripts/export_schema.py
"""

import json
from pathlib import Path

from robot_hub.core.schema import export_schemas as export_core_schemas
from robot_hub.skills.manifest import ParameterSpec, SafetyRequirements, SkillManifest

ROOT = Path(__file__).resolve().parent.parent

SKILL_MODELS = {
    "skill_manifest": SkillManifest,
    "parameter_spec": ParameterSpec,
    "safety_requirements": SafetyRequirements,
}


def export_skill_schemas(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, model in SKILL_MODELS.items():
        path = out_dir / f"{name}.json"
        path.write_text(
            json.dumps(model.model_json_schema(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(path)
    return written


def main() -> None:
    out_dir = ROOT / "schemas"
    core = export_core_schemas(out_dir)
    skills = export_skill_schemas(out_dir)
    print(f"Wrote {len(core) + len(skills)} schemas to {out_dir}")


if __name__ == "__main__":
    main()
