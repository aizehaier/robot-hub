"""Guardrail: no hardware-specific identifiers may leak into core."""

from pathlib import Path

FORBIDDEN = ["STS3215", "ESP32", "ESP-32", "Feetech", "8DOF", "8dof", "ICM42688"]

CORE = Path(__file__).resolve().parent.parent / "robot_hub" / "core"


def test_no_hardware_specific_identifiers_in_core():
    hits = []
    for path in CORE.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for token in FORBIDDEN:
            if token in text:
                hits.append((path.name, token))
    assert not hits, f"hardware-specific identifiers leaked into core: {hits}"
