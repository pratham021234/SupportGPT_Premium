"""Environment configuration and production security guardrail tests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_default_development_settings() -> None:
    settings = Settings(_env_file=None)
    assert settings.ENVIRONMENT == "development"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert "http://localhost:3000" in settings.CORS_ORIGINS


def test_comma_separated_cors_origins_parsing() -> None:
    settings = Settings(
        _env_file=None,
        CORS_ORIGINS="https://app.supportgpt.example, https://admin.supportgpt.example",
    )
    assert settings.CORS_ORIGINS == [
        "https://app.supportgpt.example",
        "https://admin.supportgpt.example",
    ]


def test_production_rejects_placeholder_secret() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=False,
            SESSION_COOKIE_SECURE=True,
            CORS_ORIGINS=["https://app.supportgpt.example"],
            SECRET_KEY="dev-only-insecure-secret-key-change-before-staging",
        )


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=False,
            SESSION_COOKIE_SECURE=True,
            CORS_ORIGINS=["*"],
            SECRET_KEY="x" * 48,
        )


def test_production_rejects_debug_and_insecure_cookies() -> None:
    with pytest.raises(ValidationError, match="DEBUG"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=True,
            SESSION_COOKIE_SECURE=True,
            CORS_ORIGINS=["https://app.supportgpt.example"],
            SECRET_KEY="x" * 48,
        )

    with pytest.raises(ValidationError, match="SESSION_COOKIE_SECURE"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=False,
            SESSION_COOKIE_SECURE=False,
            CORS_ORIGINS=["https://app.supportgpt.example"],
            SECRET_KEY="x" * 48,
        )


def test_valid_production_settings_accepted() -> None:
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        SESSION_COOKIE_SECURE=True,
        CORS_ORIGINS=["https://app.supportgpt.example"],
        SECRET_KEY="a9F!kLm2PqR8sTuVwXyZ0123456789AbCdEfGhIjKlMnOp",
    )
    assert settings.is_production is True
