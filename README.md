# Robot Hub

**One Platform. Every Robot.**

面向机器人开发者的开源机器人开发与管理平台（Open Core：底层开源，云端/企业闭源）。

> **当前进度：Module 4 — Safety 增强 + Skill Engine + CLI。** 已可：连接 Mock Biped、实时遥测、安全控制、注册/执行/停止技能、通过 REST API 与 CLI 操作。尚未实现 Web Console 与真实硬件驱动（后续模块）。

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
