"""FastAPI application factory."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..core import ConnectionStatus, ErrorCode
from ..device.exceptions import DeviceError
from ..gateway.manager import GatewayManager
from ..gateway.telemetry import TelemetryHub
from ..skills.engine import SkillEngine
from ..skills.exceptions import SkillError
from ..skills.log_store import SkillExecutionLogStore

from .routes import control, devices, health, skills, websocket


def _status_for(code: ErrorCode) -> int:
    if code == ErrorCode.DEVICE_NOT_FOUND:
        return 404
    if code == ErrorCode.SKILL_NOT_FOUND:
        return 404
    if code in (ErrorCode.DEVICE_NOT_CONNECTED, ErrorCode.SKILL_ALREADY_RUNNING):
        return 409
    if code in (
        ErrorCode.DEVICE_COMMUNICATION_TIMEOUT,
        ErrorCode.COMMAND_EXECUTION_TIMEOUT,
        ErrorCode.SKILL_TIMEOUT,
    ):
        return 504
    if code == ErrorCode.DEVICE_CONNECTION_LOST:
        return 502
    if code in (
        ErrorCode.E_STOP_ACTIVE,
        ErrorCode.SOFT_STOP_ACTIVE,
        ErrorCode.UNAUTHORIZED_COMMAND,
    ):
        return 403
    if code in (
        ErrorCode.JOINT_LIMIT_VIOLATION,
        ErrorCode.VELOCITY_LIMIT_VIOLATION,
        ErrorCode.SAFETY_STATE_INVALID,
        ErrorCode.INVALID_REQUEST,
        ErrorCode.INVALID_PARAMETER,
        ErrorCode.MALFORMED_FRAME,
        ErrorCode.MISSING_FIELD,
        ErrorCode.UNSUPPORTED_CAPABILITY,
        ErrorCode.SKILL_CAPABILITY_MISSING,
    ):
        return 422
    return 500


def create_app(
    manager: GatewayManager,
    hub: TelemetryHub,
    engine: SkillEngine,
    log_store: SkillExecutionLogStore | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        # Clean shutdown: disconnect devices to cancel their telemetry tasks,
        # then close the log store.
        for adapter in app.state.manager.registry.list_adapters():
            if adapter.connection_status != ConnectionStatus.DISCONNECTED:
                await adapter.disconnect()
        if app.state.log_store is not None:
            await app.state.log_store.close()

    app = FastAPI(title="Robot Hub API", version="0.1.0", lifespan=lifespan)
    app.state.manager = manager
    app.state.hub = hub
    app.state.engine = engine
    app.state.log_store = log_store

    @app.exception_handler(DeviceError)
    async def _device_error(request: Request, exc: DeviceError):
        return JSONResponse(
            status_code=_status_for(exc.code),
            content={"ok": False, "error": {"code": int(exc.code), "message": str(exc)}},
        )

    @app.exception_handler(SkillError)
    async def _skill_error(request: Request, exc: SkillError):
        return JSONResponse(
            status_code=_status_for(exc.code),
            content={"ok": False, "error": {"code": int(exc.code), "message": str(exc)}},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "ok": False,
                "error": {"code": int(ErrorCode.INVALID_PARAMETER), "message": "invalid request body"},
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "ok": False,
                "error": {"code": int(ErrorCode.INVALID_REQUEST), "message": str(exc.detail)},
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content={
                "ok": False,
                "error": {"code": int(ErrorCode.INTERNAL_ERROR), "message": "internal error"},
            },
        )

    app.include_router(health.router)
    app.include_router(devices.router)
    app.include_router(control.router)
    app.include_router(skills.router)
    app.include_router(websocket.router)
    return app


def build_full_app(*, log_db_path: str = ":memory:") -> FastAPI:
    """Composition root: a full app with a Mock Biped and the ``stand`` skill."""
    from adapters.mock_biped.adapter import MockBipedAdapter
    from adapters.mock_biped.skills import build_stand_skill

    from ..device.registry import AdapterRegistry
    from ..skills.registry import SkillRegistry

    registry = AdapterRegistry()
    registry.register(MockBipedAdapter())
    hub = TelemetryHub()
    manager = GatewayManager(registry, telemetry_hub=hub)

    skill_registry = SkillRegistry()
    manifest, executor = build_stand_skill()
    skill_registry.register(manifest, executor)

    log_store = SkillExecutionLogStore(log_db_path)
    engine = SkillEngine(skill_registry, manager, log_store=log_store)
    return create_app(manager, hub, engine, log_store)
