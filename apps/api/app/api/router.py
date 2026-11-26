"""Top-level API router assembly."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.health import liveness_probe
from app.api.v1.router import v1_router
from app.core.config import Settings
from app.schemas.health import LivenessResponse


def build_root_router(settings: Settings) -> APIRouter:
    """Assemble root liveness routes and versioned API routers."""
    router = APIRouter()
    router.add_api_route(
        "/health",
        liveness_probe,
        methods=["GET"],
        response_model=LivenessResponse,
        tags=["Health"],
        summary="Root API liveness check",
    )
    router.include_router(v1_router, prefix=settings.API_V1_PREFIX)
    return router
