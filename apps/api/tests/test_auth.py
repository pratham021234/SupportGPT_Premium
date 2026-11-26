"""Comprehensive automated tests for authentication, verification, reset, sessions, and CSRF."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.core.tokens import hash_token
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.auth_session import AuthSession
from app.models.email_verification_token import EmailVerificationToken
from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership
from app.models.password_reset_token import PasswordResetToken
from app.models.user import User
from app.services import email_service
from app.services.email_service import EmailDeliveryResult


class MockMailRecorder:
    """Captures transactional emails dispatched during tests without real SMTP calls."""

    def __init__(self) -> None:
        self.sent_messages: list[dict[str, str]] = []

    async def fake_send_email(
        self,
        *,
        recipient: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult:
        self.sent_messages.append(
            {
                "recipient": recipient,
                "subject": subject,
                "html_body": html_body,
                "text_body": text_body,
            }
        )
        return EmailDeliveryResult(sent=True, status="sent", detail="Mocked SMTP delivery.")

    def extract_last_token(self) -> str:
        assert self.sent_messages, "Expected at least one captured email."
        text = self.sent_messages[-1]["text_body"]
        for token_url in [line.split(": ", 1)[1] for line in text.splitlines() if "http" in line]:
            parsed = urlparse(token_url.strip())
            token = parse_qs(parsed.query).get("token", [""])[0]
            if token:
                return token
        raise AssertionError("Could not extract token from mocked email body.")


@pytest.fixture
async def auth_env(
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[dict[str, Any]]:
    """Isolated FastAPI app, SQLite async DB, and mocked SMTP recorder."""
    await rate_limiter.reset_local()
    recorder = MockMailRecorder()

    async def mock_send_email(
        _self: email_service.SmtpEmailProvider,
        *,
        recipient: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult:
        return await recorder.fake_send_email(
            recipient=recipient,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )

    monkeypatch.setattr(
        email_service.SmtpEmailProvider,
        "send_email",
        mock_send_email,
    )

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

    settings = Settings(
        _env_file=None,
        ENVIRONMENT="test",
        DEBUG=False,
        LOG_LEVEL="WARNING",
        SECRET_KEY="test-only-secret-key-at-least-thirty-two-chars",
        FRONTEND_PUBLIC_URL="http://localhost:3000",
        CORS_ORIGINS=["http://localhost:3000"],
        TRUSTED_ORIGINS=["http://localhost:3000"],
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=4,
        RESEND_VERIFICATION_RATE_LIMIT_MAX_REQUESTS=2,
        REGISTER_RATE_LIMIT_MAX_REQUESTS=10,
    )
    app = create_app(settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield {
            "app": app,
            "client": client,
            "session_factory": session_factory,
            "recorder": recorder,
            "settings": settings,
        }

    await engine.dispose()


def _register_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "full_name": "Elena Vance",
        "work_email": "Elena.Vance@Northstar.example",
        "organization_name": "Northstar Support",
        "password": "CorrectHorseBatteryStaple!",
        "confirm_password": "CorrectHorseBatteryStaple!",
        "accept_terms": True,
    }
    payload.update(overrides)
    return payload


async def _register_and_verify(
    client: AsyncClient,
    recorder: MockMailRecorder,
    *,
    email: str = "elena@northstar.example",
    org: str = "Northstar Support",
    password: str = "CorrectHorseBatteryStaple!",
) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json=_register_payload(
            work_email=email,
            organization_name=org,
            password=password,
            confirm_password=password,
        ),
        headers={"Origin": "http://localhost:3000"},
    )
    assert reg.status_code == 201
    token = recorder.extract_last_token()
    ver = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": token},
        headers={"Origin": "http://localhost:3000"},
    )
    assert ver.status_code == 200
    assert ver.json()["verified"] is True


@pytest.mark.asyncio
async def test_registration_creates_atomic_owner_bundle_and_hashes_password(
    auth_env: dict[str, Any],
) -> None:
    client: AsyncClient = auth_env["client"]
    session_factory: async_sessionmaker[AsyncSession] = auth_env["session_factory"]
    recorder: MockMailRecorder = auth_env["recorder"]

    resp = await client.post(
        "/api/v1/auth/register",
        json=_register_payload(),
        headers={"Origin": "http://localhost:3000"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "elena.vance@northstar.example"
    assert body["verification_email_sent"] is True
    assert body["delivery_status"] == "sent"
    assert "token" not in body

    raw_token = recorder.extract_last_token()

    async with session_factory() as db:
        user = await db.scalar(select(User).where(User.email == "elena.vance@northstar.example"))
        assert user is not None
        assert user.is_email_verified is False
        assert user.password_hash.startswith("$argon2id$")
        assert "CorrectHorseBatteryStaple!" not in user.password_hash

        org = await db.scalar(select(Organization))
        membership = await db.scalar(select(OrganizationMembership))
        token_row = await db.scalar(select(EmailVerificationToken))
        assert org is not None and org.name == "Northstar Support"
        assert membership is not None and membership.role == "owner"
        assert token_row is not None
        assert token_row.token_hash == hash_token(raw_token)
        assert token_row.token_hash != raw_token

    dup = await client.post(
        "/api/v1/auth/register",
        json=_register_payload(),
        headers={"Origin": "http://localhost:3000"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "email_already_registered"


@pytest.mark.asyncio
async def test_registration_validation_and_transaction_rollback(
    auth_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client: AsyncClient = auth_env["client"]
    session_factory: async_sessionmaker[AsyncSession] = auth_env["session_factory"]

    bad_terms = await client.post(
        "/api/v1/auth/register",
        json=_register_payload(accept_terms=False),
    )
    assert bad_terms.status_code == 422

    bad_pw = await client.post(
        "/api/v1/auth/register",
        json=_register_payload(password="short", confirm_password="short"),
    )
    assert bad_pw.status_code == 422

    # Force commit failure during atomic transaction and assert rollback leaves zero partial rows
    async def broken_commit(self: AsyncSession) -> None:
        raise SQLAlchemyError("simulated commit failure")

    monkeypatch.setattr(AsyncSession, "commit", broken_commit)
    failed = await client.post(
        "/api/v1/auth/register",
        json=_register_payload(work_email="rollback@northstar.example"),
    )
    assert failed.status_code == 503
    monkeypatch.undo()

    async with session_factory() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 0
        assert await db.scalar(select(func.count()).select_from(Organization)) == 0


@pytest.mark.asyncio
async def test_registration_reports_unconfigured_smtp_truthfully(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await rate_limiter.reset_local()
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    settings = Settings(
        _env_file=None,
        ENVIRONMENT="test",
        SECRET_KEY="test-only-secret-key-at-least-thirty-two-chars",
        SMTP_HOST=None,
        SMTP_FROM_EMAIL=None,
    )
    app = create_app(settings)

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        resp = await client.post("/api/v1/auth/register", json=_register_payload())
    assert resp.status_code == 201
    assert resp.json()["verification_email_sent"] is False
    assert resp.json()["delivery_status"] == "smtp_unconfigured"
    await engine.dispose()


@pytest.mark.asyncio
async def test_email_verification_lifecycle_and_resend_throttling(
    auth_env: dict[str, Any],
) -> None:
    client: AsyncClient = auth_env["client"]
    session_factory: async_sessionmaker[AsyncSession] = auth_env["session_factory"]
    recorder: MockMailRecorder = auth_env["recorder"]

    await client.post("/api/v1/auth/register", json=_register_payload())
    first_token = recorder.extract_last_token()

    # Invalid token
    invalid = await client.post("/api/v1/auth/verify-email", json={"token": "x" * 32})
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "invalid_verification_token"

    # Unverified user blocked from signing in
    blocked_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "elena.vance@northstar.example", "password": "CorrectHorseBatteryStaple!"},
    )
    assert blocked_login.status_code == 403
    assert blocked_login.json()["error"]["code"] == "email_not_verified"

    # Resend verification twice works, third time hits throttle (429)
    r1 = await client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "elena.vance@northstar.example"},
    )
    assert r1.status_code == 200
    second_token = recorder.extract_last_token()
    assert second_token != first_token

    # Superseded first token cannot be reused
    old_attempt = await client.post("/api/v1/auth/verify-email", json={"token": first_token})
    assert old_attempt.status_code == 400
    assert old_attempt.json()["error"]["code"] == "token_already_used"

    r2 = await client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "unknown-user@northstar.example"},
    )
    assert r2.status_code == 200

    r3 = await client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "elena.vance@northstar.example"},
    )
    assert r3.status_code == 429

    # Valid latest token succeeds, then reuse fails
    latest_token = recorder.extract_last_token()
    ok = await client.post("/api/v1/auth/verify-email", json={"token": latest_token})
    assert ok.status_code == 200
    assert ok.json()["verified"] is True

    reused = await client.post("/api/v1/auth/verify-email", json={"token": latest_token})
    assert reused.status_code == 400
    assert reused.json()["error"]["code"] == "token_already_used"

    # Expired token test
    async with session_factory() as db:
        token_row = await db.scalar(
            select(EmailVerificationToken).where(
                EmailVerificationToken.token_hash == hash_token(latest_token)
            )
        )
        assert token_row is not None
        token_row.consumed_at = None
        token_row.revoked_at = None
        token_row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
        await db.commit()

    expired = await client.post("/api/v1/auth/verify-email", json={"token": latest_token})
    assert expired.status_code == 400
    assert expired.json()["error"]["code"] == "token_expired"


@pytest.mark.asyncio
async def test_login_brute_force_disabled_account_and_me_profile(
    auth_env: dict[str, Any],
) -> None:
    client: AsyncClient = auth_env["client"]
    session_factory: async_sessionmaker[AsyncSession] = auth_env["session_factory"]
    recorder: MockMailRecorder = auth_env["recorder"]

    await _register_and_verify(client, recorder, email="sam@acme.example")

    # Wrong password attempts trigger rate limit after 4 attempts
    for _ in range(4):
        bad = await client.post(
            "/api/v1/auth/login",
            json={"email": "sam@acme.example", "password": "WrongPassword123"},
        )
        assert bad.status_code == 401
        assert bad.json()["error"]["code"] == "invalid_credentials"

    throttled = await client.post(
        "/api/v1/auth/login",
        json={"email": "sam@acme.example", "password": "CorrectHorseBatteryStaple!"},
    )
    assert throttled.status_code == 429

    await rate_limiter.reset_local()

    # Unknown email returns same generic 401 message
    unknown = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@acme.example", "password": "CorrectHorseBatteryStaple!"},
    )
    assert unknown.status_code == 401
    assert unknown.json()["error"]["message"] == "Invalid email or password."

    # Valid login sets secure cookies & returns safe profile
    ok = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "sam@acme.example",
            "password": "CorrectHorseBatteryStaple!",
            "remember_me": True,
        },
        headers={"Origin": "http://localhost:3000", "User-Agent": "Mozilla/5.0 Chrome/130.0"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["user"]["email"] == "sam@acme.example"
    assert "password_hash" not in str(body)
    assert "supportgpt_access" in client.cookies
    assert "supportgpt_refresh" in client.cookies
    assert "supportgpt_csrf" in client.cookies

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["current_organization"]["role"] == "owner"

    # Disabled account rejected cleanly
    async with session_factory() as db:
        user = await db.scalar(select(User).where(User.email == "sam@acme.example"))
        assert user is not None
        user.status = "disabled"
        await db.commit()

    disabled_me = await client.get("/api/v1/auth/me")
    assert disabled_me.status_code == 401

    disabled_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "sam@acme.example", "password": "CorrectHorseBatteryStaple!"},
    )
    assert disabled_login.status_code == 403
    assert disabled_login.json()["error"]["code"] == "account_disabled"


@pytest.mark.asyncio
async def test_session_rotation_reuse_detection_csrf_and_cross_user_isolation(
    auth_env: dict[str, Any],
) -> None:
    app = auth_env["app"]
    client: AsyncClient = auth_env["client"]
    recorder: MockMailRecorder = auth_env["recorder"]

    await _register_and_verify(client, recorder, email="alice@org1.example", org="Org One")
    login_a = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@org1.example", "password": "CorrectHorseBatteryStaple!"},
    )
    assert login_a.status_code == 200
    csrf_a = login_a.json()["csrf_token"]
    old_refresh = client.cookies.get("supportgpt_refresh")
    assert old_refresh is not None

    # Origin & CSRF enforcement checks
    bad_origin = await client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "https://evil.example", "X-CSRF-Token": csrf_a},
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["error"]["code"] == "invalid_origin"

    missing_csrf = await client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:3000"},
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["error"]["code"] == "csrf_validation_failed"

    # Valid refresh rotates token
    refreshed = await client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:3000", "X-CSRF-Token": csrf_a},
    )
    assert refreshed.status_code == 200
    csrf_a2 = refreshed.json()["csrf_token"]
    new_refresh = client.cookies.get("supportgpt_refresh")
    assert new_refresh is not None and new_refresh != old_refresh

    # Replay OLD refresh token -> triggers reuse detection and revokes session!
    client.cookies.set("supportgpt_refresh", old_refresh, path="/api/v1/auth")
    reuse_resp = await client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:3000", "X-CSRF-Token": csrf_a2},
    )
    assert reuse_resp.status_code == 401
    assert reuse_resp.json()["error"]["code"] == "token_reuse_detected"

    # Even presenting the newer token afterwards fails because entire session was revoked
    client.cookies.set("supportgpt_refresh", new_refresh, path="/api/v1/auth")
    revoked_resp = await client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:3000", "X-CSRF-Token": csrf_a2},
    )
    assert revoked_resp.status_code == 401
    assert revoked_resp.json()["error"]["code"] == "session_revoked"

    # Separate User B session cannot be revoked by User A
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client_b:
        await _register_and_verify(client_b, recorder, email="bob@org2.example", org="Org Two")
        login_b = await client_b.post(
            "/api/v1/auth/login",
            json={"email": "bob@org2.example", "password": "CorrectHorseBatteryStaple!"},
        )
        assert login_b.status_code == 200
        bob_session_id = login_b.json()["session_id"]

        # Log Alice back in freshly
        login_a2 = await client.post(
            "/api/v1/auth/login",
            json={"email": "alice@org1.example", "password": "CorrectHorseBatteryStaple!"},
        )
        csrf_a3 = login_a2.json()["csrf_token"]

        cross_delete = await client.delete(
            f"/api/v1/auth/sessions/{bob_session_id}",
            headers={"Origin": "http://localhost:3000", "X-CSRF-Token": csrf_a3},
        )
        assert cross_delete.status_code == 404

        # Bob's session remains active
        bob_me = await client_b.get("/api/v1/auth/me")
        assert bob_me.status_code == 200


@pytest.mark.asyncio
async def test_forgot_and_reset_password_revokes_all_sessions(
    auth_env: dict[str, Any],
) -> None:
    client: AsyncClient = auth_env["client"]
    session_factory: async_sessionmaker[AsyncSession] = auth_env["session_factory"]
    recorder: MockMailRecorder = auth_env["recorder"]

    await _register_and_verify(client, recorder, email="reset@acme.example")

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "reset@acme.example", "password": "CorrectHorseBatteryStaple!"},
    )
    assert login.status_code == 200
    assert (await client.get("/api/v1/auth/me")).status_code == 200

    # Generic response for non-existent & existing emails
    missing = await client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "missing@acme.example"},
    )
    forgot = await client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "reset@acme.example"},
    )
    assert missing.status_code == 200
    assert forgot.status_code == 200
    assert missing.json()["message"] == forgot.json()["message"]

    reset_token = recorder.extract_last_token()

    # Reset token cannot authenticate as access cookie
    client.cookies.set("supportgpt_access", reset_token, path="/")
    assert (await client.get("/api/v1/auth/me")).status_code == 401

    # Re-attach real session cookie by logging in again, then complete password reset
    await client.post(
        "/api/v1/auth/login",
        json={"email": "reset@acme.example", "password": "CorrectHorseBatteryStaple!"},
    )
    reset_ok = await client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "new_password": "BrandNewSecurePassword!99",
            "confirm_password": "BrandNewSecurePassword!99",
        },
    )
    assert reset_ok.status_code == 200

    # Reusing reset token fails
    reused_reset = await client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "new_password": "AnotherPassword!99",
            "confirm_password": "AnotherPassword!99",
        },
    )
    assert reused_reset.status_code == 400
    assert reused_reset.json()["error"]["code"] == "token_already_used"

    # Existing sessions were revoked
    async with session_factory() as db:
        active_count = await db.scalar(
            select(func.count()).select_from(AuthSession).where(AuthSession.revoked_at.is_(None))
        )
        assert active_count == 0

        # Also test expired reset token
        reset_row = await db.scalar(select(PasswordResetToken))
        assert reset_row is not None
        reset_row.consumed_at = None
        reset_row.revoked_at = None
        reset_row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        await db.commit()

    expired_reset = await client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "new_password": "AnotherPassword!99",
            "confirm_password": "AnotherPassword!99",
        },
    )
    assert expired_reset.status_code == 400
    assert expired_reset.json()["error"]["code"] == "token_expired"

    # Old password fails, new password succeeds
    old_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "reset@acme.example", "password": "CorrectHorseBatteryStaple!"},
    )
    assert old_pw.status_code == 401
    new_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "reset@acme.example", "password": "BrandNewSecurePassword!99"},
    )
    assert new_pw.status_code == 200


@pytest.mark.asyncio
async def test_logout_and_logout_all_sessions(auth_env: dict[str, Any]) -> None:
    app = auth_env["app"]
    client_1: AsyncClient = auth_env["client"]
    recorder: MockMailRecorder = auth_env["recorder"]

    await _register_and_verify(client_1, recorder, email="multi@acme.example")
    login_1 = await client_1.post(
        "/api/v1/auth/login",
        json={"email": "multi@acme.example", "password": "CorrectHorseBatteryStaple!"},
    )
    csrf_1 = login_1.json()["csrf_token"]

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client_2:
        login_2 = await client_2.post(
            "/api/v1/auth/login",
            json={"email": "multi@acme.example", "password": "CorrectHorseBatteryStaple!"},
        )
        csrf_2 = login_2.json()["csrf_token"]

        sessions_resp = await client_1.get("/api/v1/auth/sessions")
        assert sessions_resp.status_code == 200
        assert len(sessions_resp.json()["sessions"]) == 2

        # Logout other sessions from client_1 -> client_2 becomes unauthorized
        others_resp = await client_1.post(
            "/api/v1/auth/logout-all?keep_current=true",
            headers={"Origin": "http://localhost:3000", "X-CSRF-Token": csrf_1},
        )
        assert others_resp.status_code == 200
        assert (await client_1.get("/api/v1/auth/me")).status_code == 200
        assert (await client_2.get("/api/v1/auth/me")).status_code == 401

        # Logout current session from client_1
        logout_resp = await client_1.post(
            "/api/v1/auth/logout",
            headers={"Origin": "http://localhost:3000", "X-CSRF-Token": csrf_1},
        )
        assert logout_resp.status_code == 200
        assert (await client_1.get("/api/v1/auth/me")).status_code == 401
        assert csrf_2


@pytest.mark.asyncio
async def test_production_auth_security_constraints_and_fail_closed_rate_limit() -> None:
    from pydantic import ValidationError

    from app.core.exceptions import DependencyUnavailableError

    with pytest.raises(ValidationError, match="DEV_AUTH_OUTBOX_ENABLED"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=False,
            SESSION_COOKIE_SECURE=True,
            CORS_ORIGINS=["https://app.supportgpt.example"],
            TRUSTED_ORIGINS=["https://app.supportgpt.example"],
            SECRET_KEY="a9F!kLm2PqR8sTuVwXyZ0123456789AbCdEfGhIjKlMnOp",
            DEV_AUTH_OUTBOX_ENABLED=True,
        )

    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=False,
            SESSION_COOKIE_SECURE=True,
            CORS_ORIGINS=["https://app.supportgpt.example"],
            TRUSTED_ORIGINS=["*"],
            SECRET_KEY="a9F!kLm2PqR8sTuVwXyZ0123456789AbCdEfGhIjKlMnOp",
        )

    prod_settings = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        SESSION_COOKIE_SECURE=True,
        CORS_ORIGINS=["https://app.supportgpt.example"],
        TRUSTED_ORIGINS=["https://app.supportgpt.example"],
        SECRET_KEY="a9F!kLm2PqR8sTuVwXyZ0123456789AbCdEfGhIjKlMnOp",
    )
    assert prod_settings.allow_rate_limit_memory_fallback is False

    # In production, missing Redis fails closed (503) rather than silently disabling limits.
    with pytest.raises(DependencyUnavailableError):
        await rate_limiter.enforce(
            key="auth:prod_check",
            max_requests=5,
            window_seconds=60,
            allow_memory_fallback=prod_settings.allow_rate_limit_memory_fallback,
        )
