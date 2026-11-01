"""HTTP client for the Robot Hub API (used by the CLI)."""

import httpx


class ApiError(Exception):
    """Raised when the API returns an error or cannot be reached."""


class RobotHubClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8000") -> None:
        self.base_url = base_url.rstrip("/")
        # trust_env=False: the CLI talks to a local Gateway directly, never
        # through a system HTTP proxy.
        self._client = httpx.Client(timeout=10.0, trust_env=False)

    def _request(self, method: str, path: str, json=None) -> dict:
        try:
            response = self._client.request(method, self.base_url + path, json=json)
        except httpx.HTTPError as exc:
            raise ApiError(f"cannot reach Robot Hub API: {exc}") from exc
        if response.status_code >= 400:
            error = response.json().get("error", {})
            raise ApiError(f"{error.get('code')}: {error.get('message')}")
        return response.json().get("data")

    def list_devices(self) -> dict:
        return self._request("GET", "/api/v1/devices")

    def get_device(self, robot_id: str) -> dict:
        return self._request("GET", f"/api/v1/devices/{robot_id}")

    def get_status(self, robot_id: str) -> dict:
        return self._request("GET", f"/api/v1/devices/{robot_id}/status")

    def list_skills(self) -> dict:
        return self._request("GET", "/api/v1/skills")

    def get_skill(self, skill_id: str) -> dict:
        return self._request("GET", f"/api/v1/skills/{skill_id}")

    def execute_skill(self, robot_id: str, skill_id: str, parameters: dict | None = None) -> dict:
        return self._request(
            "POST",
            f"/api/v1/devices/{robot_id}/skills/{skill_id}/execute",
            json={"parameters": parameters or {}},
        )

    def stop_skill(self, robot_id: str, execution_id: str) -> dict:
        return self._request(
            "POST", f"/api/v1/devices/{robot_id}/skills/{execution_id}/stop"
        )

    def get_execution(self, execution_id: str) -> dict:
        return self._request("GET", f"/api/v1/executions/{execution_id}")

    def list_executions(self, robot_id: str) -> dict:
        return self._request("GET", f"/api/v1/devices/{robot_id}/executions")
