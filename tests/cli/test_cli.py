"""CLI tests against a live uvicorn server."""

import json
import threading
import time

import httpx
import pytest
import uvicorn

from robot_hub.api.app import build_full_app
from robot_hub.cli.client import ApiError, RobotHubClient
from robot_hub.cli.main import main


@pytest.fixture(scope="module")
def live_server():
    app = build_full_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=8123, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 5.0
    while time.time() < deadline:
        try:
            httpx.get("http://127.0.0.1:8123/api/v1/health", timeout=0.5, trust_env=False)
            break
        except Exception:
            time.sleep(0.05)
    yield "http://127.0.0.1:8123"
    server.should_exit = True
    thread.join(timeout=5.0)


def test_client_list_devices(live_server):
    client = RobotHubClient(live_server)
    assert any(d["robot_id"] == "mock_biped_8dof" for d in client.list_devices())


def test_client_list_skills(live_server):
    client = RobotHubClient(live_server)
    assert any(s["skill_id"] == "stand" for s in client.list_skills())


def test_client_unknown_device_error(live_server):
    client = RobotHubClient(live_server)
    with pytest.raises(ApiError):
        client.get_device("ghost")


def test_cli_devices_list(live_server, capsys):
    assert main(["--url", live_server, "devices", "list"]) == 0
    assert "mock_biped_8dof" in capsys.readouterr().out


def test_cli_skills_list(live_server, capsys):
    assert main(["--url", live_server, "skills", "list"]) == 0
    assert "stand" in capsys.readouterr().out


def test_cli_execute_skill(live_server, capsys):
    httpx.post(f"{live_server}/api/v1/devices/mock_biped_8dof/connect", timeout=5.0, trust_env=False)
    rc = main([
        "--url", live_server, "skills", "execute", "mock_biped_8dof", "stand",
        "--params", '{"duration": 0.1}',
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["skill_id"] == "stand"


def test_cli_help(capsys):
    import pytest
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
