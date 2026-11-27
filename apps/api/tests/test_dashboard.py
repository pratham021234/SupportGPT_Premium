"""Backend tests for Prompt 5 Overview Dashboard metrics, events, RBAC, and cache isolation."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.passwords import hash_password
from app.core.rate_limit import rate_limiter
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.knowledge import KnowledgeSource
from app.models.organization_membership import OrganizationMembership
from app.models.platform_rbac import PlatformRole, PlatformRoleAssignment
from app.models.role import Role
from app.models.user import User
from app.models.user_role_assignment import UserRoleAssignment
from app.services import dashboard_cache, email_service
from app.services.email_service import EmailDeliveryResult
from app.services.rbac_seed import ensure_rbac_seeded

ORIGIN_HEADER = "http://localhost:3000"


class MailCapturer:
    """In-memory SMTP stub capturing tokens for verification tests."""

    def __init__(self) -> None:
        self.tokens: list[str] = []

    async def capture(self, *, text_body: str) -> EmailDeliveryResult:
        for line in text_body.splitlines():
            if "http" in line and ": " in line:
                url = line.split(": ", 1)[1].strip()
                token = parse_qs(urlparse(url).query).get("token", [""])[0]
                if token:
                    self.tokens.append(token)
        return EmailDeliveryResult(sent=True, status="sent", detail="Captured in test.")


class FakeRedisPipeline:
    """Minimal async pipeline matching Redis calls used in dashboard_cache."""

    def __init__(self, store: dict[str, str]) -> None:
        self._store = store
        self._ops: list[tuple[str, str, int | None]] = []

    def incr(self, key: str) -> FakeRedisPipeline:
        self._ops.append(("incr", key, None))
        return self

    def expire(self, key: str, ttl: int) -> FakeRedisPipeline:
        self._ops.append(("expire", key, ttl))
        return self

    async def execute(self) -> list[Any]:
        out: list[Any] = []
        for op, key, _ in self._ops:
            if op == "incr":
                nxt = int(self._store.get(key, "0")) + 1
                self._store[key] = str(nxt)
                out.append(nxt)
            elif op == "expire":
                out.append(True)
        return out


class FakeAsyncRedis:
    """Thread-safe async in-memory Redis substitute for cache isolation verification."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        _ = ex
        self.store[key] = value
        return True

    def pipeline(self) -> FakeRedisPipeline:
        return FakeRedisPipeline(self.store)


@pytest.fixture
async def dash_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> AsyncIterator[dict[str, Any]]:
    """Isolated FastAPI app with in-memory SQLite and mocked email transport."""
    await rate_limiter.reset_local()
    capturer = MailCapturer()

    async def mock_send_email(
        _self: email_service.SmtpEmailProvider,
        *,
        recipient: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult:
        _ = (recipient, subject, html_body)
        return await capturer.capture(text_body=text_body)

    monkeypatch.setattr(email_service.SmtpEmailProvider, "send_email", mock_send_email)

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
    async with session_factory() as seed_session:
        await ensure_rbac_seeded(seed_session)
        await seed_session.commit()

    settings = Settings(
        _env_file=None,
        ENVIRONMENT="test",
        DEBUG=False,
        LOG_LEVEL="WARNING",
        SECRET_KEY="test-only-dashboard-secret-key-at-least-thirty-two",
        FRONTEND_PUBLIC_URL=ORIGIN_HEADER,
        CORS_ORIGINS=[ORIGIN_HEADER],
        TRUSTED_ORIGINS=[ORIGIN_HEADER],
        KNOWLEDGE_STORAGE_DIR=str(tmp_path / "knowledge"),
        REGISTER_RATE_LIMIT_MAX_REQUESTS=40,
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=40,
    )
    app = create_app(settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    clients: list[AsyncClient] = []

    def new_client() -> AsyncClient:
        c = AsyncClient(transport=transport, base_url="http://testserver")
        clients.append(c)
        return c

    base_client = new_client()
    yield {
        "app": app,
        "settings": settings,
        "client": base_client,
        "new_client": new_client,
        "session_factory": session_factory,
        "capturer": capturer,
    }

    for c in clients:
        await c.aclose()
    await engine.dispose()
    await rate_limiter.reset_local()


def _headers(csrf: str | None = None, org_id: str | None = None) -> dict[str, str]:
    h = {"Origin": ORIGIN_HEADER}
    if csrf:
        h["X-CSRF-Token"] = csrf
    if org_id:
        h["X-Organization-Id"] = org_id
    return h


async def _register_owner_client(
    env: dict[str, Any],
    *,
    email: str,
    full_name: str,
    org_name: str,
) -> tuple[AsyncClient, dict[str, Any], str]:
    base_client: AsyncClient = env["client"]
    capturer: MailCapturer = env["capturer"]
    reg = await base_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "work_email": email,
            "organization_name": org_name,
            "password": "CorrectHorseBatteryStaple!",
            "confirm_password": "CorrectHorseBatteryStaple!",
            "accept_terms": True,
        },
        headers=_headers(),
    )
    assert reg.status_code == 201
    token = capturer.tokens[-1]
    assert (
        await base_client.post(
            "/api/v1/auth/verify-email", json={"token": token}, headers=_headers()
        )
    ).status_code == 200

    client: AsyncClient = env["new_client"]()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "CorrectHorseBatteryStaple!", "remember_me": False},
        headers=_headers(),
    )
    assert login.status_code == 200
    body = login.json()
    return (client, body["user"], body["csrf_token"])


async def _add_member(
    env: dict[str, Any],
    *,
    organization_id: UUID,
    email: str,
    full_name: str,
    role_slugs: list[str],
) -> tuple[AsyncClient, dict[str, Any], str]:
    sf: async_sessionmaker[AsyncSession] = env["session_factory"]
    async with sf() as session:
        user = User(
            full_name=full_name,
            email=email.lower(),
            password_hash=hash_password("CorrectHorseBatteryStaple!"),
            is_email_verified=True,
            email_verified_at=datetime.now(UTC),
            status="active",
            terms_accepted_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        roles = list((await session.scalars(select(Role).where(Role.slug.in_(role_slugs)))).all())
        assert roles
        membership = OrganizationMembership(
            user_id=user.id,
            organization_id=organization_id,
            role=roles[0].slug,
            status="active",
            is_default=True,
        )
        session.add(membership)
        await session.flush()
        for r in roles:
            session.add(UserRoleAssignment(membership_id=membership.id, role_id=r.id))
        await session.commit()

    client: AsyncClient = env["new_client"]()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "CorrectHorseBatteryStaple!", "remember_me": False},
        headers=_headers(),
    )
    assert login.status_code == 200
    body = login.json()
    return (client, body["user"], body["csrf_token"])


@pytest.mark.asyncio
async def test_dashboard_empty_org_honest_kpis_and_period_validation(
    dash_env: dict[str, Any],
) -> None:
    """Empty organizations report real foundation state and explicitly unavailable inbox KPIs."""
    owner_client, profile, _ = await _register_owner_client(
        dash_env,
        email="empty-owner@northstar.example",
        full_name="Elena Owner",
        org_name="Northstar Empty",
    )

    resp = await owner_client.get("/api/v1/dashboard/overview")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["context"]["organization_id"] == profile["current_organization"]["id"]
    assert data["context"]["onboarding_status"] == "not_started"
    assert data["context"]["onboarding_redirect_recommended"] is True

    # All 8 canonical support KPIs must explicitly report unavailable rather than fake 0/%
    support_by_key = {m["key"]: m for m in data["support_kpis"]}
    for expected_key in (
        "total_conversations",
        "open_conversations",
        "ai_resolved_conversations",
        "human_escalated_conversations",
        "avg_first_response_seconds",
        "csat_score",
        "resolution_rate",
        "sla_breach_count",
    ):
        assert expected_key in support_by_key
        assert support_by_key[expected_key]["data_status"] == "unavailable"
        assert support_by_key[expected_key]["value"] is None
        assert support_by_key[expected_key]["formula"]

    foundation_by_key = {m["key"]: m for m in data["foundation_kpis"]}
    assert foundation_by_key["onboarding_completion"]["value"] == 0
    assert foundation_by_key["active_team_members"]["value"] == 1
    assert foundation_by_key["pending_invitations"]["value"] == 0
    assert foundation_by_key["knowledge_sources_total"]["value"] == 0
    assert foundation_by_key["ai_execution_runs"]["value"] == 0

    assert data["trends"]["support_conversations_available"] is False
    assert data["trends"]["totals_in_window"]["ai_runs"] == 0
    assert data["ai_health"]["configured"] is False
    assert data["ai_health"]["conversation_metrics_available"] is False
    assert data["knowledge_health"]["total_sources"] == 0
    assert data["team_workload"]["inbox_operational"] is False
    assert data["team_workload"]["active_members_count"] == 1

    # Invalid reporting period bounds rejected cleanly
    assert (await owner_client.get("/api/v1/dashboard/metrics?period=custom")).status_code == 400
    assert (
        await owner_client.get(
            "/api/v1/dashboard/metrics?period=custom&start_date=2026-05-10&end_date=2026-05-01"
        )
    ).status_code == 400
    assert (
        await owner_client.get(
            "/api/v1/dashboard/metrics?period=custom&start_date=2025-01-01&end_date=2026-05-01"
        )
    ).status_code == 400
    assert (
        await owner_client.get(
            "/api/v1/dashboard/metrics?period=7d&start_date=2026-05-01&end_date=2026-05-05"
        )
    ).status_code == 400


@pytest.mark.asyncio
async def test_dashboard_real_telemetry_trends_knowledge_and_activity_pagination(
    dash_env: dict[str, Any],
) -> None:
    """AI test failures/refusals, knowledge statuses, trends, and activity paginate accurately."""
    sf: async_sessionmaker[AsyncSession] = dash_env["session_factory"]
    owner_client, profile, csrf = await _register_owner_client(
        dash_env,
        email="ops-owner@alpha.example",
        full_name="Aria Alpha",
        org_name="Alpha Operations",
    )
    org_id = UUID(profile["current_organization"]["id"])

    # Configure workspace + AI + FAQ + invitation + Test Agent (without GEMINI_API_KEY)
    assert (
        await owner_client.post("/api/v1/onboarding/start", json={}, headers=_headers(csrf))
    ).status_code == 200
    assert (
        await owner_client.put(
            "/api/v1/onboarding/workspace",
            json={
                "name": "Alpha Core Queue",
                "description": "Primary enterprise desk",
                "default_language": "en",
                "timezone": "America/New_York",
                "default_support_settings": {},
                "branding_config": {},
            },
            headers=_headers(csrf),
        )
    ).status_code == 200

    faq = await owner_client.post(
        "/api/v1/onboarding/knowledge-sources/faq",
        json={
            "name": "SLA Policy FAQ",
            "question": "What is our response SLA?",
            "answer": "Enterprise tickets receive responses within 4 business hours.",
        },
        headers=_headers(csrf),
    )
    assert faq.status_code == 201
    source_id = faq.json()["id"]

    # Configure strict_grounded AI agent & run Test Agent -> records provider_unavailable trace
    assert (
        await owner_client.put(
            "/api/v1/onboarding/ai-config",
            json={
                "agent_name": "Alpha Bot",
                "welcome_message": "Welcome to Alpha Support.",
                "supported_language": "en",
                "provider": "gemini",
                "model_name": "gemini-2.5-flash",
                "selected_source_ids": [source_id],
                "response_behavior": "strict_grounded",
                "insufficient_evidence_behavior": "refuse_and_clarify",
                "fallback_message": "Unable to verify answer from indexed docs.",
                "human_escalation_enabled": True,
                "escalation_trigger_mode": "both",
            },
            headers=_headers(csrf),
        )
    ).status_code == 200

    test_resp = await owner_client.post(
        "/api/v1/onboarding/test-agent",
        json={"question": "What is our SLA?"},
        headers=_headers(csrf),
    )
    assert test_resp.status_code == 200
    assert test_resp.json()["executed"] is False

    # Retry FAQ without Redis/Qdrant -> marks knowledge source 'failed' cleanly
    assert (
        await owner_client.patch(
            f"/api/v1/onboarding/knowledge-sources/{source_id}",
            json={"action": "retry"},
            headers=_headers(csrf),
        )
    ).status_code == 200

    # Configure key strictly inside strict_grounded with 0 indexed sources -> genuine refusal trace
    app_settings: Settings = dash_env["settings"]
    from pydantic import SecretStr

    app_settings.GEMINI_API_KEY = SecretStr("test-key-not-called-in-strict-refusal")
    refusal_resp = await owner_client.post(
        "/api/v1/onboarding/test-agent",
        json={"question": "Can I get a custom discount?"},
        headers=_headers(csrf),
    )
    assert refusal_resp.status_code == 200
    assert refusal_resp.json()["refused_due_to_insufficient_evidence"] is True

    # Invite a colleague
    roles = (await owner_client.get("/api/v1/rbac/roles")).json()["roles"]
    agent_role_id = next(r["id"] for r in roles if r["slug"] == "support_agent")
    assert (
        await owner_client.post(
            "/api/v1/onboarding/invitations",
            json={"emails": ["teammate@alpha.example"], "role_ids": [agent_role_id]},
            headers=_headers(csrf),
        )
    ).status_code == 201

    # Verify consolidated overview matches every persisted record honestly
    ov = (await owner_client.get("/api/v1/dashboard/overview?period=7d")).json()
    assert ov["context"]["workspace_name"] == "Alpha Core Queue"
    assert ov["ai_health"]["configured"] is True
    assert ov["ai_health"]["total_executions_in_window"] == 2
    assert ov["ai_health"]["failed_or_unavailable_executions"] == 1
    assert ov["ai_health"]["refused_insufficient_evidence"] == 1
    assert ov["ai_health"]["succeeded_executions"] == 0
    assert ov["knowledge_health"]["total_sources"] == 1
    assert ov["knowledge_health"]["failed_sources"] == 1
    assert ov["knowledge_health"]["indexed_sources"] == 0
    assert ov["team_workload"]["pending_invitations_count"] == 1

    # Support KPIs STILL remain unavailable (AI test traces never count as resolved customer convos)
    support_by_key = {m["key"]: m for m in ov["support_kpis"]}
    assert support_by_key["ai_resolved_conversations"]["data_status"] == "unavailable"
    assert support_by_key["ai_resolved_conversations"]["value"] is None

    # Past window excludes today's activity cleanly
    old_start = (datetime.now(UTC) - timedelta(days=30)).date().isoformat()
    old_end = (datetime.now(UTC) - timedelta(days=20)).date().isoformat()
    old_trends = (
        await owner_client.get(
            f"/api/v1/dashboard/trends?period=custom&start_date={old_start}&end_date={old_end}"
        )
    ).json()
    assert old_trends["totals_in_window"]["ai_runs"] == 0

    # Activity pagination returns disjoint bounded windows
    page1 = (await owner_client.get("/api/v1/dashboard/activity?limit=2&offset=0")).json()
    page2 = (await owner_client.get("/api/v1/dashboard/activity?limit=2&offset=2")).json()
    assert len(page1["items"]) == 2
    assert page1["has_more"] is True
    assert len(page2["items"]) == 2
    ids1 = {i["id"] for i in page1["items"]}
    ids2 = {i["id"] for i in page2["items"]}
    assert ids1.isdisjoint(ids2)

    # Confirm direct knowledge source row remained tenant-scoped
    async with sf() as session:
        rows = list(
            (
                await session.scalars(
                    select(KnowledgeSource).where(KnowledgeSource.organization_id == org_id)
                )
            ).all()
        )
        assert len(rows) == 1


@pytest.mark.asyncio
async def test_dashboard_rbac_cross_tenant_platform_and_cache_isolation(
    dash_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enforce RBAC section permissions, agent self-scope, cross-org isolation, and Redis keys."""
    sf: async_sessionmaker[AsyncSession] = dash_env["session_factory"]
    settings: Settings = dash_env["settings"]
    fake_redis = FakeAsyncRedis()
    settings.REDIS_URL = "redis://localhost:6379/15"
    monkeypatch.setattr(dashboard_cache, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(dashboard_cache, "init_redis", lambda _s: fake_redis)

    # Org A + Org B
    owner_a, profile_a, csrf_a = await _register_owner_client(
        dash_env,
        email="owner-a@orga.example",
        full_name="Owner A",
        org_name="Organization A",
    )
    org_a_id = UUID(profile_a["current_organization"]["id"])

    owner_b, profile_b, csrf_b = await _register_owner_client(
        dash_env,
        email="owner-b@orgb.example",
        full_name="Owner B",
        org_name="Organization B",
    )
    org_b_id = UUID(profile_b["current_organization"]["id"])

    # Create custom zero-dashboard role (only billing.read) in Org A
    billing_only_role = (
        await owner_a.post(
            "/api/v1/rbac/roles",
            json={"name": "Billing Only", "permissions": ["billing.read"]},
            headers=_headers(csrf_a),
        )
    ).json()

    # Add Support Agent, Analyst/Viewer, and Billing-Only users to Org A
    agent_client, _, _ = await _add_member(
        dash_env,
        organization_id=org_a_id,
        email="agent-a@orga.example",
        full_name="Agent A",
        role_slugs=["support_agent"],
    )
    analyst_client, _, _ = await _add_member(
        dash_env,
        organization_id=org_a_id,
        email="analyst-a@orga.example",
        full_name="Analyst A",
        role_slugs=["analyst_viewer"],
    )
    billing_client, _, _ = await _add_member(
        dash_env,
        organization_id=org_a_id,
        email="billing-a@orga.example",
        full_name="Billing A",
        role_slugs=[billing_only_role["slug"]],
    )

    # Seed Org A operational/audit records
    assert (
        await owner_a.post(
            "/api/v1/onboarding/knowledge-sources/faq",
            json={
                "name": "Org A Secret Policy",
                "question": "What is Org A policy?",
                "answer": "Org A strictly isolates customer datasets inside workspace A.",
            },
            headers=_headers(csrf_a),
        )
    ).status_code == 201

    # Zero-dashboard user denied everywhere
    for ep in ("overview", "metrics", "trends", "activity", "knowledge-health", "team-workload"):
        assert (await billing_client.get(f"/api/v1/dashboard/{ep}")).status_code == 403

    # Support agent: self workload scope, cannot read audit logs or org members
    agent_team = await agent_client.get("/api/v1/dashboard/team-workload")
    assert agent_team.status_code == 200
    assert agent_team.json()["scope"] == "self"
    assert agent_team.json()["active_members_count"] is None
    assert agent_team.json()["pending_invitations_count"] is None

    agent_activity = (await agent_client.get("/api/v1/dashboard/activity")).json()
    assert agent_activity["audit_logs_included"] is False
    assert all(item["source"] != "audit" for item in agent_activity["items"])

    # Analyst viewer sees org metrics & team counts, NOT audit logs or management flags
    analyst_ov = (await analyst_client.get("/api/v1/dashboard/overview")).json()
    assert analyst_ov["capabilities"]["can_view_org_members"] is True
    assert analyst_ov["capabilities"]["can_manage_team"] is False
    assert analyst_ov["capabilities"]["can_view_audit_logs"] is False
    assert analyst_ov["recent_activity"]["audit_logs_included"] is False

    # Multi-role union grants extra permissions accurately
    multi_client, _, _ = await _add_member(
        dash_env,
        organization_id=org_a_id,
        email="multi-a@orga.example",
        full_name="Multi A",
        role_slugs=["support_agent", "analyst_viewer"],
    )
    multi_ov = (await multi_client.get("/api/v1/dashboard/overview")).json()
    assert multi_ov["team_workload"]["scope"] == "organization"
    assert multi_ov["team_workload"]["active_members_count"] == 5

    # Platform Super Admin without org membership remains strictly isolated from tenant dashboard
    async with sf() as session:
        plat_role = await session.scalar(
            select(PlatformRole).where(PlatformRole.slug == "super_admin")
        )
        assert plat_role is not None
        plat_user = User(
            full_name="Platform Admin",
            email="super@platform.example",
            password_hash=hash_password("CorrectHorseBatteryStaple!"),
            is_email_verified=True,
            email_verified_at=datetime.now(UTC),
            status="active",
            terms_accepted_at=datetime.now(UTC),
        )
        session.add(plat_user)
        await session.flush()
        session.add(
            PlatformRoleAssignment(
                user_id=plat_user.id,
                platform_role_id=plat_role.id,
                justification="Audit platform operations",
            )
        )
        await session.commit()

    plat_client: AsyncClient = dash_env["new_client"]()
    assert (
        await plat_client.post(
            "/api/v1/auth/login",
            json={
                "email": "super@platform.example",
                "password": "CorrectHorseBatteryStaple!",
                "remember_me": False,
            },
            headers=_headers(),
        )
    ).status_code == 200
    assert (await plat_client.get("/api/v1/dashboard/overview")).status_code == 403

    # Cross-org isolation + header spoof guard
    spoof = await owner_b.get("/api/v1/dashboard/overview", headers=_headers(org_id=str(org_a_id)))
    assert spoof.status_code == 403

    # Redis cache isolation: Org A hit never bleeds into Org B or across permission scopes
    ov_a_1 = (await owner_a.get("/api/v1/dashboard/overview")).json()
    assert ov_a_1["cache_hit"] is False
    ov_a_2 = (await owner_a.get("/api/v1/dashboard/overview")).json()
    assert ov_a_2["cache_hit"] is True
    assert ov_a_2["context"]["organization_id"] == str(org_a_id)

    ov_b = (await owner_b.get("/api/v1/dashboard/overview")).json()
    assert ov_b["cache_hit"] is False
    assert ov_b["context"]["organization_id"] == str(org_b_id)
    assert ov_b["knowledge_health"]["total_sources"] == 0

    # Cache invalidation on Org A mutation busts stale cache cleanly
    assert (
        await owner_a.post(
            "/api/v1/onboarding/knowledge-sources/faq",
            json={
                "name": "Org A Refund Rule",
                "question": "How fast are refunds processed?",
                "answer": "Refunds complete within 5 to 7 business days after approval.",
            },
            headers=_headers(csrf_a),
        )
    ).status_code == 201
    ov_a_3 = (await owner_a.get("/api/v1/dashboard/overview")).json()
    assert ov_a_3["cache_hit"] is False
    assert ov_a_3["knowledge_health"]["total_sources"] == 2
    assert (await owner_a.get("/api/v1/dashboard/overview?refresh=true")).json()[
        "cache_hit"
    ] is False

    # Suppress unused warning while ensuring CSRF check works for Org B isolation check
    assert csrf_b
