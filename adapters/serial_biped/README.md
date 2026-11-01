# Serial Biped Adapter（只读）

将真实 ESP32-C3 SuperMini（烧录模拟遥测固件）接入 Robot Hub 的 `DeviceAdapter` 接口。

## 定位

- **只读**：只读串口、发布遥测，**不写串口、不发运动控制指令**。`set_joint_targets`/`stop` 返回 `UNAUTHORIZED_COMMAND`。
- 设备身份明确为模拟：`c3_mock_001` / `simulated_biped` / `ESP32-C3 SuperMini` / `simulated=true`，不冒充真实 ESP32-S3 双足。
- 走现有发布路径（`_publish_telemetry` → `TelemetryHub`），不另建分发系统。

## 架构

```
[pyserial 工作线程] --字节块--> [有界 queue.Queue] --to_thread--> [async 消费循环]
  → FrameParser(换行分帧+JSON) → map_telemetry_frame() → _publish_telemetry()
```

- **transport.py**：阻塞串口读 → 独立工作线程 → 有界队列（满时丢弃最新块，`dropped_chunks` 计数）。绝不 `write`。
- **parser.py**：纯逻辑，换行分帧、多帧/跨块、非法 JSON、超长帧、空行，一个坏帧不崩线程。
- **adapter.py**：`DeviceAdapter` 实现 + 会话管理 + 统计。

## 会话与 seq

- 每次 `connect()` 建立**独立 session**（新 session_id、清空 parser 缓冲与部分帧缓存、`drain()` 旧队列）。
- `seq` 会话内检查：首帧/设备复位（seq 变小）**不判为丢帧**，只有正向跳变才计 `sequence_gaps`。
- 设备拔出 → 线程读异常 → `last_error` 置位 → 消费循环收到 `CLOSED` → 状态置 `FAULT`。
- 旧 session 的数据不进入新 session。

## 统计（`get_stats()`）

`bytes_received / frames_received / frames_parsed / frames_rejected / json_errors / empty_lines / oversized_frames / dropped_chunks / sequence_gaps / last_received_at / last_device_timestamp_ms / reconnect_count / current_session_id / last_transport_error`

- `frames_received`=原始行数，`frames_parsed`=合法 JSON 对象数，`frames_rejected`=映射失败数，`json_errors`=JSON 解析失败数。

## 默认配置

| 项 | 值 |
|---|---|
| port | `COM3`（可配置） |
| baudrate | `460800` |
| read_timeout | `0.1s` |
| queue_size | `64`（可配置） |
| max_frame_bytes | `8192` |

## 使用（真实联调，只读）

```python
from adapters.serial_biped.adapter import SerialBipedAdapter
from robot_hub.device.registry import AdapterRegistry
from robot_hub.gateway.manager import GatewayManager
from robot_hub.gateway.telemetry import TelemetryHub

registry = AdapterRegistry()
registry.register(SerialBipedAdapter(port="COM3", baudrate=460800))
hub = TelemetryHub()
manager = GatewayManager(registry, telemetry_hub=hub)
await manager.connect_robot("c3_mock_001")   # 开始收遥测
# ... 通过 WebSocket / REST 订阅 ...
await manager.disconnect_robot("c3_mock_001")
```

> 联调前关闭所有占用 COM3 的串口监视器；USB Serial/JTAG 打开串口时可能触发设备复位（属正常，每次连接即新会话）。
