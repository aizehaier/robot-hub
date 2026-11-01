"""Shared fixtures for API tests."""

import pytest
from fastapi.testclient import TestClient

from adapters.mock_biped.adapter import MockBipedAdapter
from robot_hub.api.app import create_app
from robot_hub.device.registry import AdapterRegistry
from robot_hub.gateway.manager import GatewayManager
from robot_hub.gateway.telemetry import TelemetryHub
from robot_hub.skills import SkillEngine, SkillRegistry


class AppContext:
    def __init__(self, client, hub):
        self.client = client
        self.hub = hub


@pytest.fixture
def app():
    registry = AdapterRegistry()
    registry.register(MockBipedAdapter())
    hub = TelemetryHub()
    manager = GatewayManager(registry, telemetry_hub=hub)
    engine = SkillEngine(SkillRegistry(), manager)
    fastapi_app = create_app(manager, hub, engine)
    with TestClient(fastapi_app) as client:
        yield AppContext(client, hub)
