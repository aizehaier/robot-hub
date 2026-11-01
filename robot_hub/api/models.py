"""API response/error models (unified envelope)."""

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiError(BaseModel):
    code: int
    message: str


class ApiResponse(BaseModel, Generic[T]):
    ok: bool = True
    data: T | None = None
    error: ApiError | None = None


class HealthInfo(BaseModel):
    status: str
    version: str
    devices: int


class ConnectionInfo(BaseModel):
    robot_id: str
    connection: str
