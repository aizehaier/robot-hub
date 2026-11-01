# ESP32-C3 Serial Adapter 实体联调验证记录

> 状态：已归档（Module 5A-1B / 5A-1C 结果）。日期：2026-11-01。
> 关联：`adapters/serial_biped/`（Adapter 实现）、`firmware/esp32c3_mock_telemetry/`（固件）、`robot_hub/device_protocol.py`（协议映射）。

## 0. 重要声明

本次验证的是 **ESP32-C3 SuperMini 上的纯模拟遥测固件**（`simulated=true`）。

- ❌ 不是真实舵机控制验证。
- ❌ 不是真实 IMU 传感器采集验证。
- ❌ 不是双足机器人运动验证。
- ✅ 只验证：USB 串口通信、JSON 遥测、50Hz 定时、Serial Adapter 只读接入、WebSocket 订阅、物理拔插/重连生命周期。

模拟关节数据由固件正弦生成，模拟 IMU 是静止含重力（z≈9.81 m/s²）的常量。**这些数据不代表任何真实传感器的读数。**

## 1. 测试环境

| 项 | 值 |
|---|---|
| 操作系统 | Windows 11 Home China 10.0.26200 |
| Python | 3.14.4（`py` 启动器） |
| 依赖 | pyserial 3.5、fastapi、uvicorn、httpx、pytest 等 |
| 串口工具 | `scripts/serial_probe.py`（只读）、`examples/serial_integration.py`、`examples/serial_reconnect.py` |

## 2. 设备信息

| 项 | 值 |
|---|---|
| 开发板 | ESP32-C3 SuperMini |
| USB | Espressif 原生 USB Serial/JTAG（`VID_303A&PID_1001`，非 CH340） |
| 串口 | COM3 |
| 波特率 | 460800 |
| device_id | `c3_mock_001` |
| device_type | `simulated_biped` |
| simulated | `true` |
| 数据 | 8 关节 + IMU，换行分隔 JSON |

## 3. 数据链路

```
ESP32-C3 固件(模拟遥测, 50Hz, 只发不收)
  └─ USB-CDC (COM3, 460800)
       └─ SerialBipedAdapter (只读, 工作线程 + 有界队列 + 消费循环)
            └─ GatewayManager (connect_robot / TelemetryHub.attach)
                 └─ TelemetryHub (扇出到订阅者)
                      ├─ hub.subscribe()          (直接订阅)
                      └─ /ws/v1/devices/.../telemetry (WebSocket)
```

组合根（实体联调用，未改生产架构）：

```python
registry = AdapterRegistry()
registry.register(SerialBipedAdapter(port="COM3", baudrate=460800))
hub = TelemetryHub()
manager = GatewayManager(registry, telemetry_hub=hub)
engine = SkillEngine(SkillRegistry(), manager)  # 只读，无技能
app = create_app(manager, hub, engine)
```

## 4. 测试步骤

1. 关闭所有占用 COM3 的串口监视器。
2. 注册 `SerialBipedAdapter`，经 `GatewayManager.connect_robot("c3_mock_001")` 连接。
3. 经 `TelemetryHub.subscribe()` 订阅，采集 30 秒。
4. 经 WebSocket `/ws/v1/devices/c3_mock_001/telemetry` 订阅，观察 10 秒。
5. `disconnect_robot` 断开。
6. （5A-1C）用户物理拔插 USB 后，重新建立 session，再采集 30 秒。

## 5. 测试结果

### 5A-1B：首次连接（30 秒采集 + WebSocket 10 秒）

| 指标 | 值 |
|---|---|
| 接收帧数 | 1500（30s × 50Hz） |
| 实际帧率 | **50.00 fps** |
| 合法 JSON / 映射 / 发布 | 1500 / 1500 / 1500 |
| 接收端间隔（monotonic） | avg 20.01ms，min 0ms，max 63.54ms |
| 设备侧时间戳间隔 | avg 20.01ms，min 0ms，max 60ms |
| seq 范围 / 连续性 | 2..1501，gaps=0 |
| 字段校验 | 0 违规（8 关节、target=None、IMU 完整、robot_id 正确） |
| identity_mismatch / dropped_chunks / frames_rejected | 0 / 0 / 0 |
| WebSocket 10 秒 | 496 帧，**49.58 fps** |

### 5A-1C：物理拔插后重连（30 秒采集）

| 项 | 第一次 | 第二次 |
|---|---|---|
| session_id | `862bac74…` | `00b737b7…`（**不同**） |
| seq 范围 | 2..1501 | 2..1500（**已重置**） |
| device millis() | 结束值 2689728 | 87227..117202（**已重置**） |

| 指标 | 第二次值 |
|---|---|
| 接收帧数 / 帧率 | 1499 / **49.97 fps** |
| json_errors | 0 |
| sequence_gaps / duplicate / out_of_order / device_resets | 0 / 0 / 0 / 0 |
| identity_mismatch / dropped_chunks | 0 / 0 |
| 字段校验 | 0 违规 |
| 读取线程 | 连接前 0 → 连接后 1 → 断开后 0 |
| disconnect 后 COM3 | 成功释放（可重新打开） |

## 6. 异常情况（如实记录）

1. **seq 从 2 开始**：每次主机打开端口时，前 ~2 帧（seq 0/1）在 USB CDC 枚举窗口内丢失/损坏。原生 USB 的既有行为。
2. **5A-1B 有 1 个 json_errors**：连接初期 seq 0/1 边界被拆分的残余字节，非 Adapter 缺陷（5A-1C 重连后为 0）。
3. **接收端 min 间隔 0ms**：USB CDC 批量传输把相邻帧打包送达，平均仍 20ms。
4. **USB CDC 打开可能触发板子复位**（DTR/RTS 自动复位电路，非每次必现）：表现为 `device millis()` 在两次采集间可能回退。这是硬件接口既有行为，**不是串口控制指令**；`device_resets` 会话内统计为 0。

## 7. 限制

- **只读**：`SerialBipedAdapter.set_joint_targets` / `stop` 返回 `UNAUTHORIZED_COMMAND`，无任何串口 write。
- 关节限位为**模拟值**（±0.8 rad，匹配固件生成范围），非真实机械限位。
- `TelemetryFrame.timestamp_ms` 是 Gateway 记录的 **UTC 接收时间**；设备的 `millis()` 单调时钟仅在 `get_stats().last_device_timestamp_ms` 中保留。
- 设备身份字段（device_type/hardware/simulated）仅体现在 `DeviceInfo`，固件未单独发送 `info` 消息。
- 消费轮询粒度 10ms；极端落后时丢块会破坏个别帧（解析器在下个换行恢复）。

## 8. 结论

**第一条实体硬件遥测链路已打通**：真实 ESP32-C3 → USB-CDC(COM3, 460800) → SerialBipedAdapter → GatewayManager → TelemetryHub →（含 WebSocket），实测稳定 50Hz、1500 帧全部合法、seq 连续、身份校验通过、物理拔插后干净重连、无旧 session 污染、只读无任何串口 write。

本验证**不构成**对真实机器人控制、真实 IMU 或双足运动的安全验证。
