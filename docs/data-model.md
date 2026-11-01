# Robot Hub 数据模型（v0.1）

> 状态：Module 1 定稿。本文是数据模型的权威定义；JSON Schema 由
> `scripts/export_schema.py` 从 Pydantic 模型生成，落在 `schemas/`。

## 1. 设计原则

1. **核心不含任何硬件特定实现**：8DOF、STS3215、ESP32-S3、ICM42688 等只出现在 Adapter，绝不进入 `robot_hub/core`。
2. **统一 SI 单位，单位随数据下发**：每个带单位的字段都有 `unit`，避免"字段同名、含义不同"。
3. **目标与实测分离**：`target_position`（指令值）与 `actual_position`（实测值）是两个字段，绝不混用。
4. **限位来自设备**：关节机械限位必须由真实设备配置提供，核心不给任何默认值。

## 2. 单位与坐标系

| 量 | 单位 | 字段值 |
|---|---|---|
| 关节位置/角度 | 弧度 | `rad` |
| 关节速度 | 弧度/秒 | `rad/s` |
| 线加速度 | 米/秒² | `m/s^2`（**含重力**） |
| 角速度 | 弧度/秒 | `rad/s` |
| 时间戳 | Unix 毫秒（UTC） | 整数 |

**右手坐标系（平台系）**：`x=前，y=左，z=上`。物理 IMU 芯片到平台系的安装方向由设备配置声明，不进核心。

## 3. 模型清单

### 3.1 DeviceInfo — 设备静态信息
机器人注册时上报的身份与能力，不含运行时状态。

| 字段 | 类型 | 说明 |
|---|---|---|
| robot_id | str | 全局唯一 ID |
| robot_name | str | 显示名 |
| robot_type | str | 类型（如 `biped`），自由字符串 |
| manufacturer | str | 厂商，默认 `Robot Hub` |
| firmware_version | str? | 固件版本 |
| control_frequency | float? | 声明的标称控制频率（Hz） |
| capabilities | Capability[] | 能力列表 |

### 3.2 Capability — 能力描述

| 字段 | 类型 | 说明 |
|---|---|---|
| id | str | 能力名，如 `joint_control`、`imu_read`、`stand` |
| version | str? | 可选版本 |
| parameters | object | 可选参数 |

技能在执行前检查机器人是否具备所需能力。

### 3.3 JointSpec — 关节规格（静态，来自设备配置）

| 字段 | 类型 | 说明 |
|---|---|---|
| joint_id | str | 关节 ID |
| name | str | 显示名 |
| type | `revolute`/`prismatic`/`continuous` | 机械类型，默认 `revolute` |
| unit | `rad` | 固定弧度 |
| position_limit_min / max | float（**必填**） | 机械限位，**必须由设备配置提供，无默认** |
| velocity_limit | float? | 速度限位 rad/s |

约束：`position_limit_min < position_limit_max`（模型内强制校验）。

### 3.4 JointState — 关节运行时状态

| 字段 | 类型 | 说明 |
|---|---|---|
| joint_id | str | |
| target_position | float? | 指令位置（rad）；未知/无指令目标时为 `null` |
| actual_position | float | 实测位置（rad） |
| velocity | float? | rad/s |
| effort | float? | 设备定义（语义由 Adapter 文档说明） |
| unit | `rad` | |

### 3.5 ImuState — IMU

| 字段 | 类型 | 说明 |
|---|---|---|
| acceleration | Vector3 | **含重力**，unit=`m/s^2` |
| angular_velocity | Vector3 | unit=`rad/s` |
| orientation | Quaternion? | 未融合时为 `null` |

`Vector3 = {x,y,z,unit}`；`Quaternion = {w,x,y,z}`（标量在前）。

### 3.6 TelemetryFrame / SystemStatus — 遥测帧

`TelemetryFrame`：`robot_id`、`seq`（≥0，逐帧递增）、`timestamp_ms`（UTC 毫秒）、`joint_states`、`imu`、`system_status`。

`SystemStatus`：`connection`（connected/disconnected/fault）、`safety_state`、`control_frequency`（实测 Hz）、`latency_ms`、`errors[]`、`warnings[]`。

### 3.7 SafetyState / StopType — 安全

- 三种停止（StopType）：`stop_skill` / `software_stop` / `emergency_stop`。
- 五种安全状态（SafetyState）：`ready` / `running` / `soft_stop` / `e_stop` / `fault`。

详见第 4 节状态机。

### 3.8 ControlSession / CommandRequest / CommandResult — 控制会话

- `ControlSession`：`session_id`、`robot_id`、`client_id`、`created_at_ms`、`last_active_ms`、`state`（idle/active/closed）。
- `CommandRequest`：`request_id`、`robot_id`、`session_id?`、`command`（`SetJointTargetsCommand | StopCommand`）、`timestamp_ms?`。
- `SetJointTargetsCommand`：`targets`（`JointTarget[]`，非空）+ `timeout_ms?`；`JointTarget = {joint_id, position(rad)}`。
- `CommandResult`：`request_id`、`status`（accepted/rejected/completed/failed/cancelled）、`error_code?`、`message?`、`timestamp_ms?`。

### 3.9 ErrorCode / ErrorDetail

见第 5 节错误码表。`ErrorDetail = {code, message?, timestamp_ms?}`。

## 4. 安全状态机

```
              stop_skill（技能正常结束）
   RUNNING ───────────────────────────────▶ READY
      │  software_stop（超时/超限/断连/策略）
      ▼
   SOFT_STOP （拒绝新指令，按策略收尾当前动作）

   任意状态 ── emergency_stop（硬件急停）──▶ E_STOP（锁存）
```

**E_STOP 锁存规则**：

- E_STOP 由独立硬件通道触发，与软件无关。
- 锁存后**必须手动复位**；浏览器重连、WebSocket 重建、进程重启都**不得**自动清除 E_STOP。
- Safety Layer 只执行策略，**不假设"软件急停 = 硬件急停"**。
- 具体"保持 / 制动 / 断动力"由机械+电子组按机器人结构与实测定。

> 锁存与状态转换的**逻辑**在 Module 2 的 Safety Layer 状态机实现；Module 1 数据模型只提供独立的 `E_STOP` 状态和三种 `StopType`。

## 5. 错误码表

| 范围 | 子系统 | 编码 |
|---|---|---|
| 0 | 无错误 | OK(0) |
| 1000–1999 | 设备 | DEVICE_NOT_CONNECTED(1001)、DEVICE_COMMUNICATION_TIMEOUT(1002)、DEVICE_CONNECTION_LOST(1003) |
| 2000–2999 | 安全 | JOINT_LIMIT_VIOLATION(2001)、VELOCITY_LIMIT_VIOLATION(2002)、E_STOP_ACTIVE(2003)、UNAUTHORIZED_COMMAND(2004)、SAFETY_STATE_INVALID(2005) |
| 3000–3999 | 协议/校验 | INVALID_REQUEST(3001)、INVALID_PARAMETER(3002)、MALFORMED_FRAME(3003)、MISSING_FIELD(3004)、UNSUPPORTED_CAPABILITY(3005) |
| 4000–4999 | 技能（预留） | SKILL_NOT_FOUND(4001)、SKILL_CAPABILITY_MISSING(4002)、SKILL_TIMEOUT(4003)、SKILL_FAILED(4004) |
| 5000–5999 | 内部 | INTERNAL_ERROR(5001) |

## 6. JSON Schema

```bash
py -m uv run python scripts/export_schema.py
```

生成的 Schema 落在 `schemas/`（每个模型一个 `.json`）。它们是生成产物：改模型、不改文件。
