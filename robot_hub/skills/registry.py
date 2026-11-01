"""Skill Registry: maps skill_id (+ version) to a Skill (manifest + executor)."""

from dataclasses import dataclass

from .exceptions import SkillAlreadyRegisteredError, SkillNotFoundError
from .executor import SkillExecutor
from .manifest import SkillManifest


@dataclass
class Skill:
    manifest: SkillManifest
    executor: SkillExecutor


class SkillRegistry:
    def __init__(self) -> None:
        self._skills: dict[str, dict[str, Skill]] = {}

    def register(self, manifest: SkillManifest, executor: SkillExecutor) -> None:
        versions = self._skills.setdefault(manifest.skill_id, {})
        if manifest.version in versions:
            raise SkillAlreadyRegisteredError(
                f"skill already registered: {manifest.skill_id}@{manifest.version}"
            )
        versions[manifest.version] = Skill(manifest, executor)

    def unregister(self, skill_id: str, version: str | None = None) -> None:
        versions = self._skills.get(skill_id)
        if versions is None:
            raise SkillNotFoundError(skill_id)
        if version is None:
            del self._skills[skill_id]
            return
        if version not in versions:
            raise SkillNotFoundError(f"{skill_id}@{version}")
        del versions[version]
        if not versions:
            del self._skills[skill_id]

    def get(self, skill_id: str, version: str | None = None) -> Skill:
        versions = self._skills.get(skill_id)
        if versions is None:
            raise SkillNotFoundError(skill_id)
        if version is not None:
            if version not in versions:
                raise SkillNotFoundError(f"{skill_id}@{version}")
            return versions[version]
        latest = sorted(versions.keys())[-1]  # naive semver ordering; fine for MVP
        return versions[latest]

    def list_manifests(self) -> list[SkillManifest]:
        result: list[SkillManifest] = []
        for versions in self._skills.values():
            for skill in versions.values():
                result.append(skill.manifest)
        return result

    def __len__(self) -> int:
        return sum(len(v) for v in self._skills.values())
