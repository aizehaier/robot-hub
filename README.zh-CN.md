# Robot Hub

[English](README.md) · 简体中文

换一套低扭矩电机，小车还能爬坡吗？用同一动作对比两组参数，无需实体机器人。首版仅模拟扭矩限制，尚不支持真实舵机控制和自定义模型导入。项目采用 [Apache-2.0](LICENSE)。

## 3D 运动测试场（可选）

在仓库根目录安装依赖并启动本地服务。需要 Python、uv 和 npm。

```sh
uv sync --extra playground
npm ci --prefix apps/web
uv run --extra playground python -m uvicorn apps.playground:app --host 127.0.0.1 --port 8766
```

打开 [运动测试场](http://127.0.0.1:8766/)。首次安装后可离线运行。用 Ctrl+C 停止服务。
运行含仿真的测试用 `uv run --extra playground python -m pytest`。

选择轮式小车直行（平地、10° 斜坡或 8 cm 台阶）、机械臂摆动或双足下蹲（后两项仅平地）。
修改 A/B 单轴扭矩上限后移出输入框，页面自动重算。选择单轴可设定目标，其余轴目标为零。
小车控制轮速（rad/s），其余模型控制角度（rad）。每组独立计算 4 秒，步长 2 ms，以 25 fps 回放。
暂停和重置只影响回放。JSON 报告包含参数、全程跟踪误差、峰值施加扭矩及适用的末态指标。

模型、质量、控制增益及扭矩均为演示参数。仅比较理想扭矩限幅对运动的影响，未模拟特定厂商的电气特性、协议或驱动。
测试场独立于设备网关，不连接真机，结果不能证明零件可直接替换。

## 已实现

- **核心数据模型**（Pydantic v2）：设备/能力、关节、IMU、遥测帧、安全状态、控制会话、统一错误码。
- **设备接入**：`DeviceAdapter` 接口 + `AdapterRegistry` + Mock Biped 8DOF 适配器（50Hz 遥测）。
- **本地 Gateway**：`GatewayManager`（安全校验控制链路）+ `TelemetryHub`（多客户端遥测扇出，有界队列 drop-oldest）。
- **安全层**：`SafetyGate`（E_STOP/SOFT_STOP/位置/速度限制）+ `SafetyStateMachine`（显式状态转换、E_STOP 锁存）+ 命令执行超时。
- **Skill Engine**：Skill Manifest / Registry / Engine / Executor，内置 `stand` 技能，SQLite 执行日志。
- **REST API**（FastAPI）+ **WebSocket** 实时遥测。
- **CLI**：`robot-hub devices|skills ...`（通过 HTTP API 通信）。

## 目录结构

```
robot-hub/
├── robot_hub/
│   ├── core/          # 数据模型 + 错误码 + 单位
│   ├── device/        # DeviceAdapter / AdapterRegistry / exceptions
│   ├── safety/        # SafetyGate + SafetyStateMachine
│   ├── gateway/       # GatewayManager + TelemetryHub
│   ├── skills/        # manifest / registry / engine / executor / log_store
│   ├── api/           # FastAPI app + routes
│   └── cli/           # robot-hub 命令行
├── adapters/
│   └── mock_biped/    # Mock 8DOF 适配器 + stand 技能
├── examples/          # mock_biped_demo / api_demo / skill_demo
├── docs/  schemas/  scripts/  tests/  pyproject.toml
```

## 开发

本机 Python 通过 `py` 启动器（3.14.4）。uv 通过 `py -m pip install uv` 安装，之后用 `py -m uv` 调用。

```bash
py -m uv sync          # 创建 .venv 并安装依赖（含 dev）
py -m uv run pytest    # 运行测试
py -m uv run python scripts/export_schema.py   # 重新生成 JSON Schema
```

启动本地 API（需在组合根中注册设备/技能，见 `build_full_app`）：

```bash
py -m uv run uvicorn robot_hub.api.app:build_full_app --factory --port 8000
py -m uv run robot-hub --url http://127.0.0.1:8000 devices list
```

## 文档

- `docs/data-model.md` — 核心数据模型
- `docs/device-protocol.md` — 设备通信协议草案
- `docs/serial-adapter-validation.md` — ESP32-C3 实体遥测联调验证记录（只读）
- `firmware/esp32c3_mock_telemetry/README.md` — 模拟遥测固件

## 设计约束（详见 docs/）

- 核心不含 8DOF / STS3215 / ESP32-S3 / ICM42688 等硬件特定实现。
- 关节对外统一弧度，`target_position` 与 `actual_position` 分离，限位来自设备配置。
- 三种停止：Stop Skill / Software Stop / Emergency Stop；E_STOP 锁存、手动复位，重连不清除。
- SOFT_STOP 与 FAULT 恢复需满足安全条件；命令有执行超时；速度受 `JointSpec.velocity_limit` 限制。
- 技能执行只能经 `GatewayManager`（过 `SafetyGate`），同一机器人同时只允许一个运动技能。
- Mock 数据明确标记，不代表真实双足安全行为。

