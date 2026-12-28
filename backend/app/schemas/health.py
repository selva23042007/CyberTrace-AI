"""Health and module metadata response schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class LivenessResponse(BaseModel):
    status: Literal["alive"] = "alive"
    service: str
    version: str
    environment: str


class DependencyCheck(BaseModel):
    status: Literal["ok", "unconfigured", "degraded", "error"]
    detail: str


class ReadinessResponse(BaseModel):
    status: Literal["ready", "degraded"]
    service: str
    version: str
    environment: str
    checks: dict[str, DependencyCheck]


class ModuleItemResponse(BaseModel):
    id: str
    number: int
    name: str
    status: Literal["foundation", "interface_only", "planned"]
    summary: str
    target_phase: str
