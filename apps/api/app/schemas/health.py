"""Health check and standard error response schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

HealthState = Literal["ok", "degraded"]
DependencyState = Literal["healthy", "unavailable", "not_configured"]


class DependencyHealth(BaseModel):
    """Status summary for an external infrastructure dependency."""

    status: DependencyState
    latency_ms: float | None = Field(default=None, ge=0.0)
    detail: str | None = None


class LivenessResponse(BaseModel):
    """Lightweight API liveness probe response."""

    status: HealthState
    service: str
    version: str
    environment: str


class ReadinessDependencies(BaseModel):
    """Configured infrastructure dependencies evaluated on readiness checks."""

    postgres: DependencyHealth
    redis: DependencyHealth
    qdrant: DependencyHealth


class ReadinessResponse(LivenessResponse):
    """Versioned readiness probe response including dependency states."""

    dependencies: ReadinessDependencies
