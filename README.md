# Robot Hub

English · [简体中文](README.zh-CN.md)

Can a lower-torque motor still drive your rover up a ramp? Compare two torque limits in a local 3D playground. No physical robot required.

![Two simulated rovers on a ramp](docs/playground.png)

## Quick start

Install Python 3.11+, [uv](https://docs.astral.sh/uv/) and Node.js with npm. Run from the repository root.

```sh
uv sync --locked --extra playground
npm ci --prefix apps/web
uv run --locked --extra playground python -m uvicorn apps.playground:app --host 127.0.0.1 --port 8766
```

Open [the playground](http://127.0.0.1:8766/). The interface is in Chinese. Select **10° 斜坡** for the ramp and click **播放** to play. Drag to orbit, scroll to zoom and click **导出报告** for JSON. Press Ctrl+C to stop the server.

## What the alpha measures

| Model | Test | Feedback |
| --- | --- | --- |
| Rover | Drive on level ground, a ramp or a step | Wheel speed and displacement |
| Arm | Swing on a fixed base | Joint angles |
| Biped | Squat on level ground | Joint angles and final torso height |

Change either torque limit in N·m and leave the input to recompute both four-second MuJoCo runs. Reports include RMS tracking error and peak applied torque. Models use illustrative parameters. Only torque saturation varies. Results cannot establish electrical compatibility, mechanical fit or safe operation on hardware.

The separate Python gateway includes a mock biped, [read-only serial telemetry](adapters/serial_biped/README.md), REST and WebSocket APIs, a CLI and skills. See [examples](examples/).

## Roadmap

Actuator mappings, component compatibility checks and user-supplied models are planned. See [contributing](CONTRIBUTING.md) and [Apache-2.0](LICENSE).
