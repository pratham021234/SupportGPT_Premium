"""Unit and integration tests for Resend HTTPS email delivery and provider selection."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.services import email_service
from app.services.email_service import (
    RESEND_EMAILS_ENDPOINT,
    ResendEmailProvider,
    SmtpEmailProvider,
    build_email_provider,
)


def _resend_settings(**overrides: Any) -> Settings:
    params: dict[str, Any] = {
        "_env_file": None,
        "ENVIRONMENT": "test",
        "SECRET_KEY": "test-only-secret-key-at-least-thirty-two-chars",
        "FRONTEND_PUBLIC_URL": "https://supportgpt-web.vercel.app",
        "CORS_ORIGINS": ["https://supportgpt-web.vercel.app"],
        "TRUSTED_ORIGINS": ["https://supportgpt-web.vercel.app"],
        "EMAIL_PROVIDER": "resend",
        "EMAIL_HTTP_TIMEOUT_SECONDS": 5.0,
        "RESEND_API_KEY": "re_test_dummy_secret_key_value",
        "RESEND_FROM_EMAIL": "onboarding@resend.dev",
    }
    params.update(overrides)
    return Settings(**params)


def test_email_provider_selection_and_configuration_flags() -> None:
    smtp_default = Settings(_env_file=None)
    assert smtp_default.EMAIL_PROVIDER == "smtp"
    assert isinstance(build_email_provider(smtp_default), SmtpEmailProvider)
    assert smtp_default.is_email_delivery_configured is False

    resend_cfg = _resend_settings(EMAIL_PROVIDER="  Resend ")
    assert resend_cfg.EMAIL_PROVIDER == "resend"
    assert isinstance(build_email_provider(resend_cfg), ResendEmailProvider)
    assert resend_cfg.is_resend_configured is True
    assert resend_cfg.is_email_delivery_configured is True
    assert resend_cfg.is_smtp_configured is False

    missing_key = _resend_settings(RESEND_API_KEY=None)
    assert missing_key.is_resend_configured is False
    assert missing_key.is_email_delivery_configured is False

    missing_sender = _resend_settings(RESEND_FROM_EMAIL="   ")
    assert missing_sender.is_resend_configured is False
    assert missing_sender.is_email_delivery_configured is False


@pytest.mark.asyncio
async def test_resend_provider_success_payload_and_headers() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers.get("authorization")
        captured["content_type"] = request.headers.get("content-type")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"id": "re_email_abc123"})

    provider = ResendEmailProvider(
        _resend_settings(),
        transport=httpx.MockTransport(handler),
    )
    result = await provider.send_email(
        recipient="owner@acme.example",
        subject="Verify your SupportGPT email address",
        html_body="<p>Hello</p>",
        text_body="Hello",
    )

    assert result.sent is True
    assert result.status == "sent"
    assert captured["method"] == "POST"
    assert captured["url"] == RESEND_EMAILS_ENDPOINT
    assert captured["authorization"] == "Bearer re_test_dummy_secret_key_value"
    assert captured["content_type"] == "application/json"
    assert captured["body"] == {
        "from": "SupportGPT <onboarding@resend.dev>",
        "to": ["owner@acme.example"],
        "subject": "Verify your SupportGPT email address",
        "html": "<p>Hello</p>",
        "text": "Hello",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [401, 403, 429, 500])
async def test_resend_provider_http_errors_and_no_secret_logging(
    status_code: int,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code,
            json={"name": "provider_error", "message": "sensitive error detail"},
        )

    provider = ResendEmailProvider(
        _resend_settings(),
        transport=httpx.MockTransport(handler),
    )

    with caplog.at_level(logging.ERROR):
        result = await provider.send_email(
            recipient="owner@acme.example",
            subject="Verify",
            html_body="<p>Verify</p>",
            text_body="Verify",
        )

    assert result.sent is False
    assert result.status == "delivery_failed"
    assert "re_test_dummy_secret_key_value" not in result.detail
    assert "re_test_dummy_secret_key_value" not in caplog.text
    assert "Bearer" not in caplog.text
    assert "sensitive error detail" not in result.detail


@pytest.mark.asyncio
async def test_resend_provider_malformed_or_missing_id_responses() -> None:
    malformed_provider = ResendEmailProvider(
        _resend_settings(),
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, text="not-json")),
    )
    malformed_result = await malformed_provider.send_email(
        recipient="owner@acme.example",
        subject="Test",
        html_body="<p>Test</p>",
        text_body="Test",
    )
    assert malformed_result.sent is False
    assert malformed_result.status == "delivery_failed"

    missing_id_provider = ResendEmailProvider(
        _resend_settings(),
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={"id": ""})),
    )
    missing_id_result = await missing_id_provider.send_email(
        recipient="owner@acme.example",
        subject="Test",
        html_body="<p>Test</p>",
        text_body="Test",
    )
    assert missing_id_result.sent is False
    assert missing_id_result.status == "delivery_failed"


@pytest.mark.asyncio
async def test_resend_provider_timeout_and_network_error() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    timeout_provider = ResendEmailProvider(
        _resend_settings(),
        transport=httpx.MockTransport(timeout_handler),
    )
    timeout_result = await timeout_provider.send_email(
        recipient="owner@acme.example",
        subject="Test",
        html_body="<p>Test</p>",
        text_body="Test",
    )
    assert timeout_result.sent is False
    assert timeout_result.status == "delivery_failed"

    def network_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("network unreachable", request=request)

    network_provider = ResendEmailProvider(
        _resend_settings(),
        transport=httpx.MockTransport(network_handler),
    )
    network_result = await network_provider.send_email(
        recipient="owner@acme.example",
        subject="Test",
        html_body="<p>Test</p>",
        text_body="Test",
    )
    assert network_result.sent is False
    assert network_result.status == "delivery_failed"


@pytest.mark.asyncio
async def test_resend_provider_missing_api_key_returns_unconfigured() -> None:
    called = False

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={"id": "should_not_run"})

    provider = ResendEmailProvider(
        _resend_settings(RESEND_API_KEY=None),
        transport=httpx.MockTransport(handler),
    )
    result = await provider.send_email(
        recipient="owner@acme.example",
        subject="Test",
        html_body="<p>Test</p>",
        text_body="Test",
    )
    assert called is False
    assert result.sent is False
    assert result.status == "provider_unconfigured"


@pytest.mark.asyncio
async def test_auth_flows_with_resend_provider_end_to_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await rate_limiter.reset_local()
    captured_requests: list[dict[str, Any]] = []
    next_status = 200

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append(body)
        if next_status >= 400:
            return httpx.Response(next_status, json={"message": "upstream failure"})
        return httpx.Response(200, json={"id": f"re_msg_{len(captured_requests)}"})

    transport = httpx.MockTransport(handler)
    original_build = email_service.build_email_provider

    def mock_build(settings: Settings) -> email_service.EmailProvider:
        if settings.EMAIL_PROVIDER == "resend":
            return ResendEmailProvider(settings, transport=transport)
        return original_build(settings)

    monkeypatch.setattr(email_service, "build_email_provider", mock_build)

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    settings = _resend_settings(
        REGISTER_RATE_LIMIT_MAX_REQUESTS=10,
        RESEND_VERIFICATION_RATE_LIMIT_MAX_REQUESTS=5,
    )
    app = create_app(settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Elena Vance",
                "work_email": "elena@acme.example",
                "organization_name": "Acme Corp",
                "password": "CorrectHorseBatteryStaple!",
                "confirm_password": "CorrectHorseBatteryStaple!",
                "accept_terms": True,
            },
            headers={"Origin": "https://supportgpt-web.vercel.app"},
        )
        assert reg.status_code == 201
        reg_json = reg.json()
        assert reg_json["verification_email_sent"] is True
        assert reg_json["delivery_status"] == "sent"
        assert len(captured_requests) == 1
        verify_prefix = "https://supportgpt-web.vercel.app/verify-email?token="
        assert verify_prefix in captured_requests[0]["text"]

        # Simulate Resend rejecting resend-verification with HTTP 500
        next_status = 500
        failed_resend = await client.post(
            "/api/v1/auth/resend-verification",
            json={"email": "elena@acme.example"},
            headers={"Origin": "https://supportgpt-web.vercel.app"},
        )
        assert failed_resend.status_code == 200
        assert failed_resend.json()["email_delivery_configured"] is True
        assert failed_resend.json()["delivery_status"] == "delivery_failed"

        # Resend succeeds once upstream recovers
        next_status = 200
        ok_resend = await client.post(
            "/api/v1/auth/resend-verification",
            json={"email": "elena@acme.example"},
            headers={"Origin": "https://supportgpt-web.vercel.app"},
        )
        assert ok_resend.status_code == 200
        assert ok_resend.json()["email_delivery_configured"] is True
        assert ok_resend.json()["delivery_status"] == "sent"

        # Forgot-password uses the same Resend provider
        forgot = await client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "elena@acme.example"},
            headers={"Origin": "https://supportgpt-web.vercel.app"},
        )
        assert forgot.status_code == 200
        assert forgot.json()["email_delivery_configured"] is True
        assert forgot.json()["delivery_status"] == "sent"
        reset_prefix = "https://supportgpt-web.vercel.app/reset-password?token="
        assert reset_prefix in captured_requests[-1]["text"]

    await engine.dispose()
