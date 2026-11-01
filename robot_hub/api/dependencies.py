"""FastAPI dependencies (access to shared application state)."""

from fastapi import Request

from ..gateway.manager import GatewayManager
from ..gateway.telemetry import TelemetryHub
from ..skills.engine import SkillEngine


def get_manager(request: Request) -> GatewayManager:
    return request.app.state.manager


def get_hub(request: Request) -> TelemetryHub:
    return request.app.state.hub


def get_engine(request: Request) -> SkillEngine:
    return request.app.state.engine
