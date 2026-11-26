"""Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.schemas.health import LivenessResponse, ReadinessResponse
from app.services.health_service import HealthService

router = APIRouter()


def liveness_probe(settings: Settings = Depends(get_settings)) -> LivenessResponse:
    """Lightweight liveness check confirming API process readiness."""
    return HealthService(settings).get_liveness()


@router.get(
    "/health",
    response_model=ReadinessResponse,
    summary="Versioned readiness and dependency check",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "One or more required dependencies are degraded (when strict=true).",
        }
    },
)
async def readiness_probe(
    strict: bool = Query(
        default=False,
        description="Return HTTP 503 when any dependency is unavailable.",
    ),
    settings: Settings = Depends(get_settings),
) -> ReadinessResponse | JSONResponse:
    """Check PostgreSQL, Redis, and Qdrant connectivity without exposing secrets."""
    result = await HealthService(settings).get_readiness()
    if strict and result.status != "ok":
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=result.model_dump(),
        )
    return result
