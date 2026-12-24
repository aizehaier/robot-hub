import pytest

pytest.importorskip("mujoco")
from fastapi.testclient import TestClient

from apps.playground import app

client = TestClient(app)


def simulate(robot, terrain="flat", torque=6, joint=-1):
    return client.get("/run", params=dict(robot=robot, terrain=terrain, torque=torque,
                                         joint=joint, target=.5))


@pytest.mark.parametrize("robot,count", [("car", 4), ("arm", 2), ("biped", 6)])
def test_motion(robot, count):
    data = simulate(robot).json()
    assert len(data["frames"]) == 100
    assert len(data["names"]) == count
    assert data["report"]["peak"] <= 6
    assert data["frames"][0] != data["frames"][20]


def test_comparison():
    base = simulate("car").json()["report"]
    assert base["distance"] > simulate("car", torque=.2).json()["report"]["distance"]
    for terrain in ("ramp", "step"):
        assert simulate("car", terrain).json()["report"] != base
    assert simulate("biped", joint=5).status_code == 200
    assert simulate("arm", joint=2).status_code == 422
    assert simulate("car", torque=-1).status_code == 422

