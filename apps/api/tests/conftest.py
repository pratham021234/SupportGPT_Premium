"""Shared pytest fixtures for environment-independent backend tests."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Return isolated test settings independent of host .env state."""
    return Settings(
        ENVIRONMENT="test",
        DEBUG=False,
        LOG_LEVEL="WARNING",
        LOG_JSON=False,
        CORS_ORIGINS=["http://localhost:3000"],
        SECRET_KEY="test-only-secret-key-at-least-thirty-two-chars",
        DATABASE_URL="postgresql+asyncpg://supportgpt:test@localhost:5432/supportgpt_test",
        DATABASE_URL_SYNC="postgresql+psycopg://supportgpt:test@localhost:5432/supportgpt_test",
        REDIS_URL="redis://localhost:6379/15",
        QDRANT_URL="http://localhost:6333",
    )


@pytest.fixture
async def api_client(test_settings: Settings) -> AsyncIterator[AsyncClient]:
    """Provide an HTTPX AsyncClient wired to a fresh FastAPI test app."""
    app = create_app(test_settings)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
