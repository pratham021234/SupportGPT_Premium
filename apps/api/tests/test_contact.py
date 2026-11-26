"""End-to-end tests for public contact enquiry persistence, validation, and rate limiting."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.rate_limit import contact_rate_limiter
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.contact_message import ContactMessage


@pytest.fixture
async def contact_client() -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession]]]:
    """Provide an isolated FastAPI test client backed by an in-memory SQLite database."""
    await contact_rate_limiter.reset_local()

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
        CONTACT_RATE_LIMIT_MAX_REQUESTS=3,
        CONTACT_RATE_LIMIT_WINDOW_SECONDS=60,
        CONTACT_DUPLICATE_WINDOW_SECONDS=600,
    )
    app = create_app(settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, session_factory

    await engine.dispose()


def _valid_payload(**overrides: str) -> dict[str, str]:
    base = {
        "full_name": "Jordan Mercer",
        "work_email": "Jordan.Mercer@AcmeOps.example",
        "company": "Acme Operations",
        "enquiry_type": "sales",
        "subject": "Enterprise workspace rollout",
        "message": "We would like to discuss SupportGPT architecture for our 40-seat support team.",
        "website": "",
    }
    base.update(overrides)
    return base


@pytest.mark.asyncio
async def test_contact_submission_persists_and_reports_unconfigured_email(
    contact_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = contact_client

    response = await client.post("/api/v1/contact", json=_valid_payload())
    assert response.status_code == 201

    body = response.json()
    assert body["status"] == "recorded"
    assert body["delivery_status"] == "persisted_email_unconfigured"
    assert body["email_delivery_configured"] is False
    assert "not configured" in body["message"].lower()

    async with session_factory() as session:
        count = await session.scalar(select(func.count()).select_from(ContactMessage))
        row = await session.scalar(select(ContactMessage))
        assert count == 1
        assert row is not None
        assert row.work_email == "jordan.mercer@acmeops.example"
        assert row.enquiry_type == "sales"


@pytest.mark.asyncio
async def test_contact_duplicate_submission_rejected(
    contact_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = contact_client

    first = await client.post("/api/v1/contact", json=_valid_payload())
    assert first.status_code == 201

    second = await client.post("/api/v1/contact", json=_valid_payload())
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "duplicate_submission"


@pytest.mark.asyncio
async def test_contact_validation_and_honeypot_protection(
    contact_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = contact_client

    bad_email = await client.post(
        "/api/v1/contact",
        json=_valid_payload(work_email="not-an-email"),
    )
    assert bad_email.status_code == 422
    assert bad_email.json()["error"]["code"] == "validation_error"

    honeypot = await client.post(
        "/api/v1/contact",
        json=_valid_payload(website="https://spam-bot.invalid"),
    )
    assert honeypot.status_code == 400
    assert honeypot.json()["error"]["code"] == "spam_detected"

    async with session_factory() as session:
        count = await session.scalar(select(func.count()).select_from(ContactMessage))
        assert count == 0


@pytest.mark.asyncio
async def test_contact_rate_limiting_enforced(
    contact_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = contact_client

    for idx in range(3):
        resp = await client.post(
            "/api/v1/contact",
            json=_valid_payload(subject=f"Enquiry number {idx + 1}"),
        )
        assert resp.status_code == 201

    fourth = await client.post(
        "/api/v1/contact",
        json=_valid_payload(subject="Enquiry number 4"),
    )
    assert fourth.status_code == 429
    assert fourth.json()["error"]["code"] == "rate_limit_exceeded"
    assert "Retry-After" in fourth.headers


@pytest.mark.asyncio
async def test_contact_db_failure_returns_503_without_faking_success() -> None:
    await contact_rate_limiter.reset_local()
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="test",
        DEBUG=False,
        SECRET_KEY="test-only-secret-key-at-least-thirty-two-chars",
    )
    app = create_app(settings)

    class FailingSession:
        async def execute(self, *args: object, **kwargs: object) -> object:
            raise OperationalError("SELECT 1", {}, Exception("db down"))

        async def rollback(self) -> None:
            return None

    async def broken_db() -> AsyncIterator[FailingSession]:
        yield FailingSession()

    app.dependency_overrides[get_db] = broken_db  # type: ignore[assignment]
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post("/api/v1/contact", json=_valid_payload())

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "dependency_unavailable"
