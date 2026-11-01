"""End-to-end demo: connect Mock Biped, read telemetry, send a command.

Run:
    py -m uv run python examples/mock_biped_demo.py
"""

import asyncio

from adapters.mock_biped.adapter import MockBipedAdapter
from robot_hub.core import (
    CommandRequest,
    JointTarget,
    SetJointTargetsCommand,
    StopCommand,
    StopType,
)
from robot_hub.device.registry import AdapterRegistry
from robot_hub.gateway.manager import GatewayManager


async def main() -> None:
    registry = AdapterRegistry()
    registry.register(MockBipedAdapter(latency_ms=3.0))
    manager = GatewayManager(registry)
    robot_id = "mock_biped_8dof"

    print("== 1. connect ==")
    await manager.connect_robot(robot_id)

    adapter = registry.require(robot_id)
    info = adapter.get_device_info()
    print(f"   {info.robot_name} | type={info.robot_type} | "
          f"caps={[c.id for c in info.capabilities]}")
    print("   joint limits:", [(j.joint_id, j.position_limit_min, j.position_limit_max)
                                for j in adapter.get_joint_specs()])

    print("== 2. telemetry (2 samples) ==")
    for _ in range(2):
        await asyncio.sleep(0.06)
        f = adapter.get_latest_telemetry()
        print(f"   seq={f.seq} joints={[round(j.actual_position, 3) for j in f.joint_states]} "
              f"accel_z={f.imu.acceleration.z:.2f} safety={f.system_status.safety_state.value}")

    print("== 3. valid joint command (j0 -> 0.5) ==")
    result = await manager.send_command(CommandRequest(
        request_id="req-1", robot_id=robot_id,
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.5)]),
    ))
    print(f"   status={result.status.value} error={result.error_code}")

    await asyncio.sleep(0.15)
    f = adapter.get_latest_telemetry()
    j0 = f.joint_states[0]
    print(f"   j0 target={j0.target_position:.3f} actual={j0.actual_position:.3f}")

    print("== 4. out-of-limit command (should be REJECTED) ==")
    result = await manager.send_command(CommandRequest(
        request_id="req-2", robot_id=robot_id,
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=9.9)]),
    ))
    print(f"   status={result.status.value} error={result.error_code}")

    print("== 5. E_STOP then motion (should be REJECTED) ==")
    await manager.send_command(CommandRequest(
        request_id="req-3", robot_id=robot_id,
        command=StopCommand(stop_type=StopType.EMERGENCY_STOP),
    ))
    result = await manager.send_command(CommandRequest(
        request_id="req-4", robot_id=robot_id,
        command=SetJointTargetsCommand(targets=[JointTarget(joint_id="j0", position=0.0)]),
    ))
    print(f"   motion after E_STOP: status={result.status.value} error={result.error_code}")

    print("== 6. reconnect does NOT clear E_STOP ==")
    await manager.disconnect_robot(robot_id)
    await manager.connect_robot(robot_id)
    print(f"   safety after reconnect = {adapter.get_status().safety_state.value}")

    print("== 7. manual reset + disconnect ==")
    adapter.reset_estop()
    print(f"   safety after reset = {adapter.get_status().safety_state.value}")
    await manager.disconnect_robot(robot_id)
    print("   done.")


if __name__ == "__main__":
    asyncio.run(main())
