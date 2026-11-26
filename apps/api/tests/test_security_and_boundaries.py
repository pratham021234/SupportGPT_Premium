"""Security baseline, redaction, exception handling, and boundary contract tests."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.logging import redact_sensitive_fields
from app.core.security import build_session_cookie_options
from app.db.base import NAMING_CONVENTION, Base, TenantScopedMixin
from app.integrations.ai.registry import AIProviderRegistry
from app.integrations.vector.base import VectorStore
from app.integrations.vector.qdrant import QdrantHealthClient
from app.main import create_app
from app.workers.celery_app import celery_app
from app.workers.tasks.system import ping_worker


def test_logging_redacts_sensitive_fields_recursively() -> None:
    event = {
        "event": "config_loaded",
        "api_key": "raw-secret-123",
        "database_url": "postgresql://user:pass@host/db",
        "nested": {
            "authorization": "Bearer xyz",
            "safe_field": "visible",
        },
    }
    redacted = redact_sensitive_fields(None, "info", dict(event))
    assert redacted["api_key"] == "***REDACTED***"
    assert redacted["database_url"] == "***REDACTED***"
    assert redacted["nested"]["authorization"] == "***REDACTED***"
    assert redacted["nested"]["safe_field"] == "visible"


@pytest.mark.asyncio
async def test_production_masks_unhandled_exception_details() -> None:
    prod_settings = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        SESSION_COOKIE_SECURE=True,
        CORS_ORIGINS=["https://app.supportgpt.example"],
        SECRET_KEY="a9F!kLm2PqR8sTuVwXyZ0123456789AbCdEfGhIjKlMnOp",
    )
    app = create_app(prod_settings)

    @app.get("/_boom")
    async def trigger_boom() -> None:
        raise RuntimeError("sensitive internal connection detail")

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/_boom")

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_server_error"
    assert "sensitive internal connection detail" not in str(body)
    assert "details" not in body["error"]


def test_cookie_security_defaults() -> None:
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        SESSION_COOKIE_SECURE=True,
        CORS_ORIGINS=["https://app.supportgpt.example"],
        SECRET_KEY="a9F!kLm2PqR8sTuVwXyZ0123456789AbCdEfGhIjKlMnOp",
    )
    options = build_session_cookie_options(settings)
    assert options["httponly"] is True
    assert options["secure"] is True
    assert options["samesite"] == "lax"


def test_ai_provider_registry_and_vector_boundaries() -> None:
    settings = Settings(_env_file=None)
    registry = AIProviderRegistry(settings)
    providers = {p.name: p for p in registry.list_providers()}
    assert set(providers.keys()) == {"gemini", "openai", "anthropic"}
    assert providers["gemini"].configured is False

    policy = registry.get_fallback_policy()
    assert policy.primary_provider == "gemini"
    assert policy.fallback_providers == ()

    qdrant = QdrantHealthClient(settings)
    assert qdrant.collection_name("knowledge") == "supportgpt_knowledge"
    assert hasattr(VectorStore, "search")


def test_database_foundation_and_celery_registration() -> None:
    assert Base.metadata.naming_convention == NAMING_CONVENTION
    assert hasattr(TenantScopedMixin, "organization_id")
    assert ping_worker.name == "system.ping"
    assert "system.ping" in celery_app.tasks
