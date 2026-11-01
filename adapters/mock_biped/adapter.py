"""Mock Biped 8DOF adapter.

A software test double implementing ``DeviceAdapter`` over an in-process
simulator. All data is clearly marked as mock: robot id prefix, name,
manufacturer, and a ``simulation`` capability.

Safety state is modelled with a real ``SafetyStateMachine`` so the mock's
transitions are testable, but this is a *software* model -- it does not equal
the safe-stop behaviour of a real biped.
"""

import asyncio
import time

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
    StopType,
    SystemStatus,
    TelemetryFrame,
)
from robot_hub.device.adapter import DeviceAdapter
from robot_hub.safety.state_machine import SafetyStateMachine

from .simulator import MockBipedSimulator

DEFAULT_ROBOT_ID = "mock_biped_8dof"
CONTROL_FREQUENCY = 50.0  # Hz


class MockBipedAdapter(DeviceAdapter):
    def __init__(
        self,
        *,
        robot_id: str = DEFAULT_ROBOT_ID,
        latency_ms: float = 5.0,
        rng_seed: int | None = 42,
    ) -> None:
        super().__init__()
        self._robot_id = robot_id
        self._sim = MockBipedSimulator(latency_ms=latency_ms, rng_seed=rng_seed)
        self._connection_status = ConnectionStatus.DISCONNECTED
        self._safety = SafetyStateMachine()
        self._seq = 0
        self._latest: TelemetryFrame | None = None
        self._loop_task: asyncio.Task | None = None
        self._status_errors: list[ErrorDetail] = []
        self._received_stops: list[StopType] = []

    # --- identity / static ---
    @property
    def robot_id(self) -> str:
        return self._robot_id

    def get_device_info(self) -> DeviceInfo:
        return DeviceInfo(
            robot_id=self._robot_id,
            robot_name="Mock Biped 8DOF",
            robot_type="biped",
            manufacturer="Robot Hub (Simulation)",
            firmware_version="mock-0.1.0",
            control_frequency=CONTROL_FREQUENCY,
            capabilities=[
                Capability(id="joint_control"),
                Capability(id="imu_read"),
                Capability(id="simulation", version="0.1.0"),
            ],
        )

    def get_joint_specs(self) -> list[JointSpec]:
        return self._sim.joint_specs

    # --- lifecycle ---
    @property
    def connection_status(self) -> ConnectionStatus:
        return self._connection_status

    async def connect(self) -> None:
        if self._connection_status == ConnectionStatus.CONNECTED:
            return  # idempotent
        self._connection_status = ConnectionStatus.CONNECTED
        self._loop_task = asyncio.create_task(self._telemetry_loop())
        # NOTE: deliberately does NOT touch the safety state, so E_STOP stays
        # latched across a reconnect (browser reconnect must not clear it).

    async def disconnect(self) -> None:
        if self._connection_status == ConnectionStatus.DISCONNECTED:
            return
        self._connection_status = ConnectionStatus.DISCONNECTED
        await self._stop_loop()

    # --- telemetry / status ---
    def get_latest_telemetry(self) -> TelemetryFrame | None:
        return self._latest

    def get_status(self) -> SystemStatus:
        return SystemStatus(
            connection=self._connection_status,
            safety_state=self._safety.state,
            control_frequency=CONTROL_FREQUENCY,
            latency_ms=self._sim.latency_ms,
            errors=list(self._status_errors),
        )

    # --- control ---
    async def set_joint_targets(
        self, request_id: str, command: SetJointTargetsCommand
    ) -> CommandResult:
        if self._connection_status != ConnectionStatus.CONNECTED:
            return CommandResult(
                request_id=request_id,
                status=CommandStatus.FAILED,
                error_code=ErrorCode.DEVICE_NOT_CONNECTED,
            )
        if self._safety.state == SafetyState.E_STOP:
            return CommandResult(
                request_id=request_id,
                status=CommandStatus.FAILED,
                error_code=ErrorCode.E_STOP_ACTIVE,
            )
        if self._safety.state == SafetyState.SOFT_STOP:
            return CommandResult(
                request_id=request_id,
                status=CommandStatus.FAILED,
                error_code=ErrorCode.SOFT_STOP_ACTIVE,
            )
        await asyncio.sleep(self._sim.latency_ms / 1000.0)  # simulated comms latency
        for target in command.targets:
            self._sim.set_target(target.joint_id, target.position)
        return CommandResult(request_id=request_id, status=CommandStatus.ACCEPTED)

    async def stop(self, request_id: str, command: StopCommand) -> CommandResult:
        if self._connection_status != ConnectionStatus.CONNECTED:
            return CommandResult(
                request_id=request_id,
                status=CommandStatus.FAILED,
                error_code=ErrorCode.DEVICE_NOT_CONNECTED,
            )
        self._received_stops.append(command.stop_type)
        if command.stop_type == StopType.EMERGENCY_STOP:
            self._safety.emergency_stop()  # latched
        elif command.stop_type == StopType.SOFTWARE_STOP:
            self._safety.soft_stop()
        # STOP_SKILL is a normal skill stop; it does not change the safety state.
        return CommandResult(request_id=request_id, status=CommandStatus.ACCEPTED)

    # --- safety hooks (mock-specific, optional on DeviceAdapter) ---
    def reset_estop(self) -> None:
        """Manual reset of the latched E_STOP (the only way to clear it)."""
        self._safety.reset_estop()

    def received_stops(self) -> list[StopType]:
        """Stop commands this mock has received (test instrumentation)."""
        return list(self._received_stops)

    def start_activity(self) -> None:
        self._safety.start()

    def complete_activity(self) -> None:
        self._safety.complete()

    def recover_safety(self, *, conditions_ok: bool) -> None:
        self._safety.recover(conditions_ok=conditions_ok)

    # --- mock-only test hooks (not part of DeviceAdapter) ---
    async def inject_connection_loss(self) -> None:
        self._status_errors.append(
            ErrorDetail(code=ErrorCode.DEVICE_CONNECTION_LOST, message="simulated connection loss")
        )
        self._connection_status = ConnectionStatus.FAULT
        await self._stop_loop()

    async def inject_timeout(self) -> None:
        self._status_errors.append(
            ErrorDetail(code=ErrorCode.DEVICE_COMMUNICATION_TIMEOUT, message="simulated comms timeout")
        )
        self._connection_status = ConnectionStatus.FAULT
        await self._stop_loop()

    # --- internal ---
    async def _stop_loop(self) -> None:
        if self._loop_task is not None:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
            self._loop_task = None

    async def _telemetry_loop(self) -> None:
        period = 1.0 / CONTROL_FREQUENCY
        loop = asyncio.get_running_loop()
        next_t = loop.time() + period
        while self._connection_status == ConnectionStatus.CONNECTED:
            self._seq += 1
            self._sim.step(period)
            self._latest = TelemetryFrame(
                robot_id=self._robot_id,
                seq=self._seq,
                timestamp_ms=int(time.time() * 1000),
                joint_states=self._sim.build_joint_states(),
                imu=self._sim.sample_imu(),
                system_status=self.get_status(),
            )
            self._publish_telemetry(self._latest)
            next_t += period
            delay = next_t - loop.time()
            await asyncio.sleep(delay if delay > 0 else 0.0)
