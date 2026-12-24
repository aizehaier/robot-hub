"""Offline actuator comparison. Run from the repository root."""
from math import cos, pi
from pathlib import Path
from typing import Literal

import mujoco as mj
import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

WEB = Path(__file__).resolve().parent / "web"
app = FastAPI()
app.mount("/three", StaticFiles(directory=WEB / "node_modules/three/build"), name="three")


@app.get("/")
def home():
    return FileResponse(WEB / "index.html")


def robot_xml(robot):
    if robot == "car":
        wheels = "".join(f"""
        <body pos="{x} {y} 0">
          <joint name="wheel{i}" axis="0 1 0"/>
          <geom type="cylinder" size=".15 .055" euler="90 0 0" mass=".35"
                friction="1 .005 .001" rgba=".13 .19 .25 1"/>
        </body>""" for i, (x, y) in enumerate(
            [(x, y) for x in (-.24, .24) for y in (-.24, .24)]))
        return f"""<body pos="0 0 .151"><freejoint/>
          <geom size=".39 .18 .075" mass="4"/>
          <geom pos=".06 0 .105" size=".19 .14 .03" mass=".2" rgba=".15 .22 .3 1"/>
          {wheels}</body>"""
    if robot == "arm":
        return """<body pos="0 0 .18">
          <geom size=".32 .3 .18"/>
          <body pos="0 0 .18"><joint name="shoulder" axis="0 1 0"/>
            <geom pos="0 0 .32" size=".075 .075 .32" mass="1"/>
            <body pos="0 0 .64"><joint name="elbow" axis="0 1 0"/>
              <geom pos="0 0 .26" size=".055 .055 .26" mass=".6" rgba=".16 .25 .35 1"/>
            </body>
          </body></body>"""
    legs = "".join(f"""
        <body pos="0 {y} -.12"><joint name="{side}_hip" axis="0 1 0"/>
          <geom pos="0 0 -.2" size=".065 .065 .19" mass=".6"/>
          <body pos="0 0 -.4"><joint name="{side}_knee" axis="0 1 0"/>
            <geom pos="0 0 -.2" size=".055 .055 .19" mass=".4" rgba=".16 .25 .35 1"/>
            <body pos="0 0 -.4"><joint name="{side}_ankle" axis="0 1 0"/>
              <geom pos="0 0 -.04" size=".2 .09 .04" mass=".25"/>
            </body>
          </body>
        </body>""" for y, side in [(-.14, "right"), (.14, "left")])
    return f"""<body pos="0 0 1.001"><freejoint/>
        <geom size=".13 .24 .12" mass="2"/>{legs}</body>"""


@app.get("/run")
def run(robot: Literal["car", "arm", "biped"], terrain: Literal["flat", "ramp", "step"],
        torque: float = Query(gt=0, le=50), joint: int = Query(ge=-1, le=5),
        target: float = Query(ge=-10, le=10)):
    obstacle = {
        "flat": "",
        "step": '<geom pos="1.4 0 .04" size=".4 1 .04"/>',
        "ramp": '<geom pos="2 0 .145" size="1 1 .03" euler="0 -10 0"/>',
    }[terrain]
    model = mj.MjModel.from_xml_string(f"""<mujoco>
      <option timestep=".002" integrator="implicitfast"/>
      <default><geom type="box" rgba=".1 .63 .58 1"/>
        <joint damping=".02" armature=".015"/></default>
      <worldbody><geom pos="2 0 -.05" size="10 5 .05"/>{obstacle}
        {robot_xml(robot)}</worldbody></mujoco>""")
    data = mj.MjData(model)
    car = robot == "car"
    start = int(robot != "arm")
    names = [model.joint(i).name for i in range(start, model.njnt)]
    n = len(names)
    if joint >= n or (not car and (terrain != 'flat' or abs(target) > 1)):
        raise HTTPException(422, 'Invalid joint, terrain or target')
    frames = []
    errors = []
    peak = 0
    for i in range(2000):
        wave = (1 - cos(pi * data.time)) / 2
        if joint >= 0:
            goal = np.zeros(n)
            goal[joint] = target
        elif car:
            goal = np.full(n, 8.0)
        elif robot == "arm":
            goal = np.array([.65, .7]) * wave
        else:
            goal = np.array([.32, -.64, .32] * 2) * wave
        speed = data.qvel[-n:]
        actual = speed if car else data.qpos[-n:]
        error = goal - actual
        force = .6 * error if car else 120 * error - 5 * speed
        data.qfrc_applied[-n:] = np.clip(force, -torque, torque)
        errors.append(np.mean(error**2))
        peak = max(peak, np.max(np.abs(data.qfrc_applied)))
        mj.mj_step(model, data)
        if i % 20 == 19:
            poses = np.column_stack((data.geom_xpos, data.geom_xmat))
            frames.append([poses.round(6).tolist(), actual.round(4).tolist()])
    return dict(names=names, sizes=model.geom_size.tolist(), frames=frames,
                report=dict(rmse=round(float(np.sqrt(np.mean(errors))), 4),
                            peak=round(float(peak), 3),
                            distance=round(float(data.qpos[0]), 3) if car else None,
                            height=round(float(data.qpos[2]), 3) if robot == "biped" else None))


