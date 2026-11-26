"""Health endpoint tests using HTTPX AsyncClient."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.services import health_service


@pytest.mark.asyncio
async def test_root_liveness_health_endpoint(api_client: AsyncClient) -> None:
    response = await api_client.get("/health", headers={"X-Request-ID": "req-health-123"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-health-123"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "supportgpt-api"
    assert payload["environment"] == "test"


@pytest.mark.asyncio
async def test_invalid_incoming_request_id_is_replaced(api_client: AsyncClient) -> None:
    response = await api_client.get("/health", headers={"X-Request-ID": "invalid\nheader!"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "invalid\nheader!"
    assert len(response.headers["X-Request-ID"]) >= 16


@pytest.mark.asyncio
async def test_v1_readiness_endpoint_healthy(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def mock_pg(_: object) -> tuple[str, float, None]:
        return ("healthy", 1.2, None)

    async def mock_redis(_: object) -> tuple[str, float, None]:
        return ("healthy", 0.6, None)

    async def mock_qdrant(_: object) -> tuple[str, float, None]:
        return ("healthy", 2.1, None)

    monkeypatch.setattr(health_service, "check_database_health", mock_pg)
    monkeypatch.setattr(health_service, "check_redis_health", mock_redis)
    monkeypatch.setattr(health_service.QdrantHealthClient, "check_health", mock_qdrant)

    response = await api_client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["dependencies"]["postgres"]["status"] == "healthy"
    assert payload["dependencies"]["redis"]["status"] == "healthy"
    assert payload["dependencies"]["qdrant"]["status"] == "healthy"


@pytest.mark.asyncio
async def test_v1_readiness_endpoint_degraded_and_strict_mode(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def mock_pg(_: object) -> tuple[str, None, str]:
        return ("unavailable", None, "database_timeout")

    async def mock_redis(_: object) -> tuple[str, float, None]:
        return ("healthy", 0.8, None)

    async def mock_qdrant(_: object) -> tuple[str, None, str]:
        return ("unavailable", None, "qdrant_error:ConnectError")

    monkeypatch.setattr(health_service, "check_database_health", mock_pg)
    monkeypatch.setattr(health_service, "check_redis_health", mock_redis)
    monkeypatch.setattr(health_service.QdrantHealthClient, "check_health", mock_qdrant)

    non_strict = await api_client.get("/api/v1/health")
    assert non_strict.status_code == 200
    assert non_strict.json()["status"] == "degraded"
    assert non_strict.json()["dependencies"]["postgres"]["detail"] == "database_timeout"

    strict = await api_client.get("/api/v1/health?strict=true")
    assert strict.status_code == 503
    assert strict.json()["status"] == "degraded"
