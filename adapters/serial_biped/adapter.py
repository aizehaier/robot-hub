"""Read-only serial adapter for the ESP32-C3 mock telemetry device.

Implements ``DeviceAdapter`` for the real device over USB serial. STRICTLY
READ-ONLY: it never writes to the serial port and never sends motion commands;
``set_joint_targets`` / ``stop`` return ``UNAUTHORIZED_COMMAND``.

The device identity is explicitly marked as a simulation (not a real ESP32-S3
biped). Telemetry is published through the existing ``_publish_telemetry`` path
(used by ``TelemetryHub``), never by a parallel data-distribution system.
"""

import asyncio
import time
import uuid

from robot_hub.core import (
    Capability,
    CommandResult,
    CommandStatus,
    ConnectionStatus,
    DeviceInfo,
    ErrorCode,
    ErrorDetail,
    JointSpec,
    SafetyState,
    SetJointTargetsCommand,
    StopCommand,
    SystemStatus,
    TelemetryFrame,
)
from robot_hub.device.adapter import DeviceAdapter
from robot_hub.device_protocol import map_telemetry_frame

from .parser import FrameParser
from .transport import CLOSED, SerialTransport

DEFAULT_ROBOT_ID = "c3_mock_001"
DEFAULT_PORT = "COM3"
DEFAULT_BAUDRATE = 460800
CONTROL_FREQUENCY = 50.0  # Hz (declared; measured rate lives in get_stats())

# Simulated joint limits (rad) matching the firmware's generated range.
SIMULATED_JOINT_LIMIT_MIN = -0.8
SIMULATED_JOINT_LIMIT_MAX = 0.8
SIMULATED_VELOCITY_LIMIT = 6.0
NUM_JOINTS = 8


class SerialBipedAdapter(DeviceAdapter):
    def __init__(
        self,
        *,
        robot_id: str = DEFAULT_ROBOT_ID,
        port: str = DEFAULT_PORT,
        baudrate: int = DEFAULT_BAUDRATE,
        read_timeout: float = 0.1,
        queue_size: int = 64,
        max_frame_bytes: int = 8192,
        transport: SerialTransport | None = None,  # injectable for tests
    ) -> None:
        super().__init__()
        self._robot_id = robot_id
        self._parser = FrameParser(max_frame_bytes)
        self._transport = transport or SerialTransport(
            port, baudrate, read_timeout=read_timeout, queue_size=queue_size
        )
        self._connection_status = ConnectionStatus.DISCONNECTED
        self._latest: TelemetryFrame | None = None
        self._consume_task: asyncio.Task | None = None
        self._status_errors: list[ErrorDetail] = []
        # session + per-session stats
        self._session_id: str | None = None
        self._reconnect_count = 0
        self._last_seq: int | None = None
        self._sequence_gaps = 0
        self._frames_rejected = 0
        self._last_received_at: float | None = None
        self._last_device_timestamp_ms: int | None = None
        self._identity_mismatch = 0
        self._device_resets = 0
        self._duplicate_frames = 0
        self._out_of_order = 0

    # --- identity / static ---
    @property
    def robot_id(self) -> str:
        return self._robot_id

    def get_device_info(self) -> DeviceInfo:
        return DeviceInfo(
            robot_id=self._robot_id,
            robot_name="C3 Mock Telemetry (Simulation)",
            robot_type="simulated_biped",
            manufacturer="ESP32-C3 SuperMini",
            firmware_version=None,
            control_frequency=CONTROL_FREQUENCY,
            capabilities=[
                Capability(id="imu_read"),
                Capability(id="simulation", version="0.1.0"),
            ],
        )

    def get_joint_specs(self) -> list[JointSpec]:
        # Simulated limits matching the firmware's generated range (TEST data,
        # NOT real mechanical limits).
        return [
            JointSpec(
                joint_id=f"joint_{i + 1}",
                name=f"joint_{i + 1}",
                position_limit_min=SIMULATED_JOINT_LIMIT_MIN,
                position_limit_max=SIMULATED_JOINT_LIMIT_MAX,
                velocity_limit=SIMULATED_VELOCITY_LIMIT,
            )
            for i in range(NUM_JOINTS)
        ]

    # --- lifecycle ---
    @property
    def connection_status(self) -> ConnectionStatus:
        return self._connection_status

    async def connect(self) -> None:
        if self._connection_status == ConnectionStatus.CONNECTED:
            return  # idempotent
        self._begin_session()
        try:
            self._transport.open()
        except Exception as exc:
            self._connection_status = ConnectionStatus.FAULT
            self._status_errors.append(
                ErrorDetail(code=ErrorCode.DEVICE_CONNECTION_LOST, message=str(exc))
            )
            return
        self._connection_status = ConnectionStatus.CONNECTED
        self._consume_task = asyncio.create_task(self._consume_loop())

    async def disconnect(self) -> None:
        if self._connection_status == ConnectionStatus.DISCONNECTED:
            return
        if self._consume_task is not None:
            self._consume_task.cancel()
            try:
                await self._consume_task
            except asyncio.CancelledError:
                pass
            self._consume_task = None
        self._transport.close()
        self._connection_status = ConnectionStatus.DISCONNECTED

    # --- telemetry / status ---
    def get_latest_telemetry(self) -> TelemetryFrame | None:
        return self._latest

    def get_status(self) -> SystemStatus:
        return SystemStatus(
            connection=self._connection_status,
            safety_state=SafetyState.READY,  # read-only: no safety transitions
            control_frequency=CONTROL_FREQUENCY,
            errors=list(self._status_errors),
        )

    # --- control: strictly read-only ---
    async def set_joint_targets(
        self, request_id: str, command: SetJointTargetsCommand
    ) -> CommandResult:
        return CommandResult(
            request_id=request_id,
            status=CommandStatus.FAILED,
            error_code=ErrorCode.UNAUTHORIZED_COMMAND,
            message="read-only telemetry adapter; control not supported",
        )

    async def stop(self, request_id: str, command: StopCommand) -> CommandResult:
        return CommandResult(
            request_id=request_id,
            status=CommandStatus.FAILED,
            error_code=ErrorCode.UNAUTHORIZED_COMMAND,
            message="read-only telemetry adapter; control not supported",
        )

    # --- statistics ---
    def get_stats(self) -> dict:
        return {
            "bytes_received": self._transport.bytes_received,
            "frames_received": self._parser.frames_received,
            "frames_parsed": self._parser.frames_parsed,
            "frames_rejected": self._frames_rejected,
            "json_errors": self._parser.json_errors,
            "empty_lines": self._parser.empty_lines,
            "oversized_frames": self._parser.oversized_frames,
            "dropped_chunks": self._transport.dropped_chunks,
            "sequence_gaps": self._sequence_gaps,
            "duplicate_frames": self._duplicate_frames,
            "device_resets": self._device_resets,
            "out_of_order": self._out_of_order,
            "identity_mismatch": self._identity_mismatch,
            "last_received_at": self._last_received_at,
            "last_device_timestamp_ms": self._last_device_timestamp_ms,
            "reconnect_count": self._reconnect_count,
            "current_session_id": self._session_id,
            "last_transport_error": self._transport.last_error,
        }

    # --- internal ---
    def _begin_session(self) -> None:
        self._session_id = uuid.uuid4().hex
        self._reconnect_count += 1
        self._last_seq = None
        self._sequence_gaps = 0
        self._frames_rejected = 0
        self._last_received_at = None
        self._last_device_timestamp_ms = None
        self._identity_mismatch = 0
        self._device_resets = 0
        self._duplicate_frames = 0
        self._out_of_order = 0
        self._parser.reset()
        self._transport.drain()  # drop stale bytes from any previous session
        self._latest = None

    async def _consume_loop(self) -> None:
        # Poll the bounded queue from the event loop (no blocking thread, no
        # asyncio.to_thread, so no orphaned executor threads on cancel).
        try:
            while True:
                chunk = self._transport.get_chunk_nowait()
                if chunk is CLOSED:
                    self._on_transport_ended()
                    break
                if chunk is None:
                    if self._transport.is_closed:
                        self._on_transport_ended()
                        break
                    await asyncio.sleep(0.01)  # yield; poll again shortly
                    continue
                self._last_received_at = time.monotonic()
                for obj in self._parser.feed(chunk):
                    self._process(obj)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._status_errors.append(
                ErrorDetail(code=ErrorCode.INTERNAL_ERROR, message=str(exc))
            )
            self._connection_status = ConnectionStatus.FAULT

    def _on_transport_ended(self) -> None:
        error = self._transport.last_error
        if error is not None:
            self._connection_status = ConnectionStatus.FAULT
            self._status_errors.append(
                ErrorDetail(code=ErrorCode.DEVICE_CONNECTION_LOST, message=error)
            )
        elif self._connection_status == ConnectionStatus.CONNECTED:
            self._connection_status = ConnectionStatus.DISCONNECTED

    def _process(self, obj: dict) -> None:
        if obj.get("device_id") != self._robot_id:
            self._identity_mismatch += 1  # reject data from a different device
            return
        frame = self._map_frame(obj)
        if frame is None:
            self._frames_rejected += 1
            return
        self._latest = frame
        self._publish_telemetry(frame)

    def _map_frame(self, obj: dict) -> TelemetryFrame | None:
        try:
            frame = map_telemetry_frame(obj, int(time.time() * 1000))
        except Exception:
            return None
        seq = obj.get("seq")
        ts = obj.get("timestamp_ms")
        if isinstance(seq, int):
            self._track_seq(seq, ts if isinstance(ts, int) else None)
        if isinstance(ts, int):
            self._last_device_timestamp_ms = ts
        return frame

    def _track_seq(self, seq: int, timestamp_ms: int | None) -> None:
        """Classify a frame's seq against the previous one.

        - ``seq == last + 1``: normal increment.
        - ``seq == last``:     duplicate (keep the higher watermark).
        - ``seq < last``:      backward. A *device reset* if the device clock
          (``timestamp_ms``) also dropped; otherwise *out-of-order* (a late frame).
        - ``seq > last + 1``:  forward jump -> ``sequence_gaps``.
        """
        if self._last_seq is None:
            self._last_seq = seq  # first frame of the session
            return
        if seq == self._last_seq + 1:
            self._last_seq = seq
        elif seq == self._last_seq:
            self._duplicate_frames += 1
        elif seq < self._last_seq:
            if (
                timestamp_ms is not None
                and self._last_device_timestamp_ms is not None
                and timestamp_ms < self._last_device_timestamp_ms
            ):
                self._device_resets += 1
                self._last_seq = seq
            else:
                self._out_of_order += 1
        else:
            self._sequence_gaps += 1
            self._last_seq = seq
