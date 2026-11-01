# ESP32-C3 SuperMini 模拟遥测固件（只读）

纯模拟机器人遥测设备。目标 50Hz，通过 USB 串口输出 JSON 遥测行。

- **不连接舵机、不连接电机、不发送任何运动控制命令。**
- 设备身份明确标记为模拟，不冒充真实 ESP32-S3 或真实双足机器人。

## 1. 开发板与串口

| 项 | 值 |
|---|---|
| 目标板 | `ESP32C3 Dev Module`（FQBN `esp32:esp32:esp32c3`） |
| 波特率 | **460800**（见带宽说明） |
| USB CDC On Boot | 原生 USB 变体 → `CDCOnBoot=cdc`；CH340 变体 → 默认(禁用) |
| 输出 | 每条 JSON 独占一行，`\n` 结尾 |

> **硬件不确定点**：SuperMini 有「CH340 外部桥」和「原生 USB」两种常见变体，Device Manager 里都可能显示为 `USB 串行设备`。是否启用 USB CDC On Boot 取决于具体变体——**需确认，不猜**。

## 2. JSON 协议（设备通信协议）

```json
{"protocol_version":"1.0","device_id":"c3_mock_001","device_type":"simulated_biped","hardware":"ESP32-C3 SuperMini","simulated":true,"seq":42,"timestamp_ms":840,"joints":[{"joint_id":"joint_1","position":0.500,"velocity":0.000}, …8个…],"imu":{"acceleration":{"x":0.000,"y":0.000,"z":9.810,"unit":"m/s^2"},"angular_velocity":{"x":0.000,"y":0.000,"z":0.000,"unit":"rad/s"},"orientation":null}}
```

单位：位置 rad、速度 rad/s、加速度 m/s²（含重力）、角速度 rad/s——与 `robot_hub/core` 一致。

## 3. 协议兼容方案（选 B）

固件输出**设备通信协议**（设备自己的稳定 wire format），**不直接序列化平台的 Pydantic 模型**。Serial Adapter（Module 5A-1）负责把它映射到 Core 模型。

映射规则已实现为**纯函数并可测试**：`robot_hub/device_protocol.py::map_telemetry_frame()` + `tests/test_device_protocol.py`。

| 设备协议字段 | Core 字段 |
|---|---|
| device_id | `TelemetryFrame.robot_id` |
| seq | `TelemetryFrame.seq` |
| timestamp_ms | **不映射**；`TelemetryFrame.timestamp_ms` 由 Gateway 记录的 **UTC 接收时间**填充 |
| joints[i].joint_id | `JointState.joint_id` |
| joints[i].position | `JointState.actual_position`（实测）；`target_position` = `null` |
| joints[i].velocity | `JointState.velocity` |
| imu.acceleration | `ImuState.acceleration`（m/s² 含重力） |
| imu.angular_velocity | `ImuState.angular_velocity`（rad/s） |
| imu.orientation | `ImuState.orientation`（null = 未融合） |

> 选择 B 的理由：设备协议与平台内部模型分层，Core 演进不强制改固件；设备侧还有 `hardware`/`simulated` 等 Core 没有的身份字段。

## 4. 时间戳

`timestamp_ms` = `millis()`，**设备启动后的单调毫秒，不是 UTC Unix 时间戳**（板子无 RTC）。Adapter 映射时需补 epoch 偏移。

## 5. 带宽与阻塞

本帧 JSON 约 **780 字节**（8N1，10 bit/字节）：

| 波特率 | 单帧耗时 | 实际帧率 |
|---|---|---|
| 115200 | ~67ms | ~15Hz |
| 230400 | ~34ms | ~30Hz |
| **460800** | ~17ms | **~59Hz** |

- `SERIAL_BAUD` 已设为 **460800**，可稳定 ~50Hz。
- 固件用 `millis()` 非阻塞调度 +「跳过过期帧」，不用 `delay()`，不补发堆积帧。
- `setup()` 里 `Serial.setTxBufferSize(1024)`：把整帧写入发送缓冲后立即返回，UART 后台排空，减少循环阻塞。
- **USB CDC vs USB-UART 区别**：USB-UART（CH340）走 `HardwareSerial` 的 1024 字节发送缓冲；原生 USB CDC 由 CDC 栈按 64 字节 USB 包分片发送，行为不同但同样非阻塞（整帧拷贝进 CDC 缓冲后返回）。实测帧率以 `serial_probe.py` 为准。

## 6. 编译（已通过）

本机 ESP32 Arduino Core 3.3.8 已存在，arduino-cli 1.5.1 已通过 winget 安装。

```bash
# 默认（USB CDC 禁用，适合 CH340 变体）
arduino-cli compile --fqbn esp32:esp32:esp32c3 firmware/esp32c3_mock_telemetry

# 启用 USB CDC On Boot（适合原生 USB 变体）
arduino-cli compile --fqbn esp32:esp32:esp32c3 --board-options CDCOnBoot=cdc firmware/esp32c3_mock_telemetry
```

编译结果：默认 280KB(21%) / CDC 启用 300KB(22%)，均成功。

## 7. 烧录（下一阶段，待确认端口后执行）

```bash
arduino-cli board list
arduino-cli upload -p COM3 --fqbn esp32:esp32:esp32c3 firmware/esp32c3_mock_telemetry
# 若启用原生 USB CDC，追加 --board-options CDCOnBoot=cdc
```

**烧录失败时**：按住 **BOOT** → 按 **RESET** → 松开 BOOT，再 upload。

## 8. 联调验证

1. 串口监视器确认 JSON（再关闭监视器，释放 COM 口）。
2. `py -m uv run python scripts/serial_probe.py --port COM3 --baud 460800 --duration 10 --hex`
3. 观察帧率（预期 ~50Hz）、分类（应为 `json`）、字段结构。
4. serial_probe 只做分类与结构提取，**不做 TelemetryFrame 映射**——映射由 `robot_hub/device_protocol.py` 提供（可测试），Serial Adapter 使用它。
