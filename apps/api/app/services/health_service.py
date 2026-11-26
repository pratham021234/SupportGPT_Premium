"""Health and dependency readiness orchestration service."""

from __future__ import annotations

import asyncio

from app.core.config import Settings
from app.db.redis import check_redis_health
from app.db.session import check_database_health
from app.integrations.vector.qdrant import QdrantHealthClient
from app.schemas.health import (
    DependencyHealth,
    DependencyState,
    HealthState,
    LivenessResponse,
    ReadinessDependencies,
    ReadinessResponse,
)


class HealthService:
    """Evaluates API liveness and configured infrastructure readiness."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def get_liveness(self) -> LivenessResponse:
        """Return basic process liveness payload."""
        return LivenessResponse(
            status="ok",
            service=f"{self._settings.APP_NAME.lower()}-api",
            version=self._settings.APP_VERSION,
            environment=self._settings.ENVIRONMENT,
        )

    async def get_readiness(self) -> ReadinessResponse:
        """Evaluate PostgreSQL, Redis, and Qdrant readiness concurrently."""
        qdrant = QdrantHealthClient(self._settings)
        pg_result, redis_result, qdrant_result = await asyncio.gather(
            check_database_health(self._settings),
            check_redis_health(self._settings),
            qdrant.check_health(),
        )

        pg_health = _to_dependency_health(pg_result)
        redis_health = _to_dependency_health(redis_result)
        qdrant_health = _to_dependency_health(qdrant_result)

        all_healthy = all(
            dep.status == "healthy" for dep in (pg_health, redis_health, qdrant_health)
        )
        overall_status: HealthState = "ok" if all_healthy else "degraded"

        return ReadinessResponse(
            status=overall_status,
            service=f"{self._settings.APP_NAME.lower()}-api",
            version=self._settings.APP_VERSION,
            environment=self._settings.ENVIRONMENT,
            dependencies=ReadinessDependencies(
                postgres=pg_health,
                redis=redis_health,
                qdrant=qdrant_health,
            ),
        )


def _to_dependency_health(raw: tuple[str, float | None, str | None]) -> DependencyHealth:
    state: DependencyState = raw[0]  # type: ignore[assignment]
    return DependencyHealth(status=state, latency_ms=raw[1], detail=raw[2])
