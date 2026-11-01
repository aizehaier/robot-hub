"""JSON Schema export for the core data models.

Used by ``scripts/export_schema.py`` to emit one schema file per model into
``schemas/``. Schemas are generated artifacts: edit the models, not the files.
"""

import json
from pathlib import Path

from .control import (
    CommandRequest,
    CommandResult,
    ControlSession,
    SetJointTargetsCommand,
)
from .device import Capability, DeviceInfo
from .errors import ErrorDetail
from .imu import ImuState, Quaternion, Vector3
from .joint import JointSpec, JointState
from .safety import StopCommand
from .telemetry import SystemStatus, TelemetryFrame

# Order matters only for readability of the generated directory.
MODELS: dict[str, type] = {
    "device_info": DeviceInfo,
    "capability": Capability,
    "joint_spec": JointSpec,
    "joint_state": JointState,
    "imu_state": ImuState,
    "vector3": Vector3,
    "quaternion": Quaternion,
    "telemetry_frame": TelemetryFrame,
    "system_status": SystemStatus,
    "stop_command": StopCommand,
    "control_session": ControlSession,
    "set_joint_targets_command": SetJointTargetsCommand,
    "command_request": CommandRequest,
    "command_result": CommandResult,
    "error_detail": ErrorDetail,
}


def export_schemas(out_dir: Path) -> list[Path]:
    """Write a JSON Schema file per model into ``out_dir``; return the paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, model in MODELS.items():
        path = out_dir / f"{name}.json"
        path.write_text(
            json.dumps(model.model_json_schema(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(path)
    return written
