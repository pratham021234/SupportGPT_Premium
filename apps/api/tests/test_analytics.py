"""Comprehensive backend tests for Prompt 11 — Enterprise Analytics & Reporting."""

from __future__ import annotations

import csv
import io
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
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
from app.models.dashboard_events import AIExecutionEvent
from app.models.inbox import (
    Conversation,
    ConversationAIDraft,
    ConversationAssignmentHistory,
    ConversationMessage,
    ConversationTag,
    ConversationTagLink,
    Customer,
)
from app.models.knowledge import (
    KnowledgeChunk,
    KnowledgeCollection,
    KnowledgeDocument,
    KnowledgeRetrievalLog,
    KnowledgeSource,
)
from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership
from app.models.platform_rbac import PlatformRole, PlatformRoleAssignment
from app.models.role import Role
from app.models.tickets import (
    EscalationExecution,
    EscalationRule,
    SlaExecutionRecord,
    SlaPolicy,
    Ticket,
    TicketAssignmentHistory,
)
from app.models.user import User
from app.models.user_role_assignment import UserRoleAssignment
from app.models.workspace import Workspace
from app.services import dashboard_cache, email_service
from app.services.analytics_service import (
    _csv_safe,
    _init_buckets,
    resolve_analytics_window,
)
from app.services.email_service import EmailDeliveryResult
from app.services.rbac_seed import ensure_rbac_seeded

ORIGIN_HEADER = "http://localhost:3000"


class MailCapturer:
    def __init__(self) -> None:
        self.tokens: list[str] = []

    async def capture(self, *, text_body: str) -> EmailDeliveryResult:
        for line in text_body.splitlines():
            if "http" in line and ": " in line:
                url = line.split(": ", 1)[1].strip()
                token = parse_qs(urlparse(url).query).get("token", [""])[0]
                if token:
                    self.tokens.append(token)
        return EmailDeliveryResult(sent=True, status="sent", detail="Captured")


@pytest.fixture
async def analytics_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> AsyncIterator[dict[str, Any]]:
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
        SECRET_KEY="test-only-analytics-secret-key-at-least-thirty-two",
        REDIS_URL="",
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

    yield {
        "app": app,
        "settings": settings,
        "new_client": new_client,
        "session_factory": session_factory,
        "capturer": capturer,
    }

    for c in clients:
        await c.aclose()
    await engine.dispose()
    await rate_limiter.reset_local()


async def _register_owner(
    env: dict[str, Any],
    *,
    email: str,
    full_name: str,
    org_name: str,
) -> tuple[AsyncClient, dict[str, Any]]:
    client = env["new_client"]()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "work_email": email,
            "organization_name": org_name,
            "password": "StrongPassword!123",
            "confirm_password": "StrongPassword!123",
            "accept_terms": True,
        },
        headers={"Origin": ORIGIN_HEADER},
    )
    assert reg.status_code == 201
    token = env["capturer"].tokens[-1]
    ver = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": token},
        headers={"Origin": ORIGIN_HEADER},
    )
    assert ver.status_code == 200
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword!123", "remember_me": True},
        headers={"Origin": ORIGIN_HEADER},
    )
    assert login.status_code == 200
    me = await client.get("/api/v1/auth/me")
    return client, me.json()


async def _add_member_with_role(
    env: dict[str, Any],
    *,
    organization_id: UUID,
    email: str,
    full_name: str,
    role_slug: str,
) -> tuple[UUID, AsyncClient]:
    session_factory = env["session_factory"]
    async with session_factory() as db:
        user = User(
            email=email,
            password_hash=hash_password("MemberPass!123"),
            full_name=full_name,
            status="active",
            is_email_verified=True,
        )
        db.add(user)
        await db.flush()
        membership = OrganizationMembership(
            organization_id=organization_id,
            user_id=user.id,
            status="active",
            is_default=True,
        )
        db.add(membership)
        await db.flush()
        role = await db.scalar(select(Role).where(Role.slug == role_slug))
        assert role is not None
        db.add(
            UserRoleAssignment(
                membership_id=membership.id,
                role_id=role.id,
            )
        )
        await db.commit()
        user_id = user.id

    client = env["new_client"]()
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "MemberPass!123", "remember_me": True},
        headers={"Origin": ORIGIN_HEADER},
    )
    assert resp.status_code == 200
    return user_id, client


@pytest.mark.asyncio
async def test_analytics_empty_honesty_and_rbac_matrix(analytics_env: dict[str, Any]) -> None:
    owner_client, owner_profile = await _register_owner(
        analytics_env,
        email="owner1@alpha.example",
        full_name="Alpha Owner",
        org_name="Alpha Analytics Corp",
    )
    org_id = UUID(owner_profile["current_organization"]["id"])

    # Empty workspace must return honest unavailable metrics, never fake numbers
    ov = await owner_client.get("/api/v1/analytics/overview?preset=7d")
    assert ov.status_code == 200
    ov_data = ov.json()
    for kpi in ov_data["kpis"]:
        assert kpi["data_status"] == "unavailable"
        assert kpi["value"] is None

    # Create specialized role clients
    _, ai_client = await _add_member_with_role(
        analytics_env,
        organization_id=org_id,
        email="ai@alpha.example",
        full_name="AI Manager",
        role_slug="ai_knowledge_manager",
    )
    _, viewer_client = await _add_member_with_role(
        analytics_env,
        organization_id=org_id,
        email="viewer@alpha.example",
        full_name="Analyst Viewer",
        role_slug="analyst_viewer",
    )
    _, agent_client = await _add_member_with_role(
        analytics_env,
        organization_id=org_id,
        email="agent@alpha.example",
        full_name="Support Agent",
        role_slug="support_agent",
    )

    # Support Agent lacks all analytics permissions -> 403 everywhere
    for path in (
        "overview",
        "filters",
        "conversations",
        "performance",
        "sla",
        "agents",
        "tickets",
        "ai",
        "knowledge",
    ):
        assert (await agent_client.get(f"/api/v1/analytics/{path}")).status_code == 403

    # AI / Knowledge Manager: overview (ai+knowledge), ai, knowledge; denied SLA/agents/tickets
    ai_ov = await ai_client.get("/api/v1/analytics/overview")
    assert ai_ov.status_code == 200
    assert set(ai_ov.json()["permitted_sections"]) == {"ai", "knowledge"}
    assert (await ai_client.get("/api/v1/analytics/ai")).status_code == 200
    assert (await ai_client.get("/api/v1/analytics/knowledge")).status_code == 200
    for denied in ("conversations", "performance", "sla", "agents", "tickets", "export/ai"):
        assert (await ai_client.get(f"/api/v1/analytics/{denied}")).status_code == 403

    # Analyst / Viewer reads all sections, but cannot export CSV (no analytics.export)
    for sec in (
        "overview",
        "conversations",
        "performance",
        "sla",
        "agents",
        "tickets",
        "ai",
        "knowledge",
    ):
        assert (await viewer_client.get(f"/api/v1/analytics/{sec}")).status_code == 200
    assert (await viewer_client.get("/api/v1/analytics/export/conversations")).status_code == 403

    # Organization Owner cannot access isolated platform analytics endpoint
    assert (await owner_client.get("/api/v1/platform/analytics")).status_code == 403

    # Platform Super Admin can read /api/v1/platform/analytics
    async with analytics_env["session_factory"]() as db:
        plat_role = await db.scalar(select(PlatformRole).where(PlatformRole.slug == "super_admin"))
        owner_uid = UUID(owner_profile["id"])
        assert plat_role is not None
        db.add(PlatformRoleAssignment(user_id=owner_uid, platform_role_id=plat_role.id))
        await db.commit()

    plat_resp = await owner_client.get("/api/v1/platform/analytics?preset=7d")
    assert plat_resp.status_code == 200
    assert plat_resp.json()["total_organizations"] >= 1


@pytest.mark.asyncio
async def test_analytics_timezone_presets_and_baseline_math(analytics_env: dict[str, Any]) -> None:
    # Verify America/New_York resolves boundary at midnight EST (UTC-5 in winter -> 05:00Z)
    ref_now = datetime(2026, 11, 27, 15, 0, tzinfo=UTC)
    win_today, _ = resolve_analytics_window(
        preset="today", timezone_name="America/New_York", now_utc=ref_now
    )
    assert win_today.timezone == "America/New_York"
    assert win_today.start_date == date(2026, 11, 27)
    assert win_today.start_at == datetime(2026, 11, 27, 5, 0, tzinfo=UTC)

    # Custom range validation (>366 days or reversed) returns 400
    owner_client, owner_profile = await _register_owner(
        analytics_env,
        email="tz@alpha.example",
        full_name="TZ Owner",
        org_name="NY Support Org",
    )
    org_id = UUID(owner_profile["current_organization"]["id"])

    assert (
        await owner_client.get(
            "/api/v1/analytics/conversations?preset=custom&start_date=2026-11-10&end_date=2026-11-01"
        )
    ).status_code == 400
    assert (
        await owner_client.get(
            "/api/v1/analytics/conversations?preset=custom&start_date=2025-01-01&end_date=2026-11-27"
        )
    ).status_code == 400

    # Set workspace timezone to America/New_York; 2026-11-27 02:30Z == 2026-11-26 21:30 EST
    async with analytics_env["session_factory"]() as db:
        org_row = await db.scalar(select(Organization).where(Organization.id == org_id))
        if org_row is not None:
            org_row.timezone = "America/New_York"
        ws = await db.scalar(select(Workspace).where(Workspace.organization_id == org_id))
        if ws is not None:
            ws.timezone = "America/New_York"
        cust = Customer(
            organization_id=org_id,
            display_name="NY Customer",
            email="nyc@customer.example",
        )
        db.add(cust)
        await db.flush()
        db.add(
            Conversation(
                organization_id=org_id,
                customer_id=cust.id,
                sequence_number=1,
                reference_code="CONV-NY-1",
                channel="widget",
                status="open",
                priority="high",
                created_at=datetime(2026, 11, 27, 2, 30, tzinfo=UTC),
            )
        )
        await db.commit()

    nov26 = await owner_client.get(
        "/api/v1/analytics/conversations?preset=custom&start_date=2026-11-26&end_date=2026-11-26"
    )
    assert nov26.status_code == 200
    created_m = next(m for m in nov26.json()["metrics"] if m["key"] == "created_in_period")
    assert created_m["value"] == 1
    # Prior baseline was 0 -> percentage delta MUST be omitted (None), never fabricated +100%
    assert created_m["previous_value"] == 0
    assert created_m["delta_percent"] is None

    nov27 = await owner_client.get(
        "/api/v1/analytics/conversations?preset=custom&start_date=2026-11-27&end_date=2026-11-27"
    )
    assert nov27.status_code == 200
    created_27 = next(m for m in nov27.json()["metrics"] if m["key"] == "created_in_period")
    assert created_27["value"] == 0
    assert created_27["previous_value"] == 1
    assert created_27["delta_percent"] == -100.0


@pytest.mark.asyncio
async def test_analytics_tenant_isolation_metrics_acl_and_csv_safety(
    analytics_env: dict[str, Any],
) -> None:
    owner_a, profile_a = await _register_owner(
        analytics_env,
        email="alpha@corp.example",
        full_name="Alpha Lead",
        org_name="Alpha Corp",
    )
    owner_b, profile_b = await _register_owner(
        analytics_env,
        email="beta@corp.example",
        full_name="Beta Lead",
        org_name="Beta Corp",
    )
    org_a = UUID(profile_a["current_organization"]["id"])
    org_b = UUID(profile_b["current_organization"]["id"])
    owner_a_uid = UUID(profile_a["id"])

    agent_a_uid, _ = await _add_member_with_role(
        analytics_env,
        organization_id=org_a,
        email="agent_a@corp.example",
        full_name="Agent Alice",
        role_slug="support_agent",
    )
    _, viewer_a = await _add_member_with_role(
        analytics_env,
        organization_id=org_a,
        email="analyst_a@corp.example",
        full_name="Analyst Bob",
        role_slug="analyst_viewer",
    )

    now = datetime.now(UTC)
    async with analytics_env["session_factory"]() as db:
        # Org A CRM + Conversations (assigned human reply @ 120s, unassigned escalated)
        cust_a = Customer(
            organization_id=org_a,
            display_name="=cmd|'/C calc'!A0",
            email="cust@alpha.example",
        )
        cust_b = Customer(
            organization_id=org_b,
            display_name="Beta Secret Customer",
            email="cust@beta.example",
        )
        db.add_all([cust_a, cust_b])
        await db.flush()

        tag_a = ConversationTag(
            organization_id=org_a,
            name="Billing",
            slug="billing",
            color="#2563eb",
        )
        db.add(tag_a)
        await db.flush()

        # Conv A1: assigned to Alice; AI @ +10s; public human reply @ +120s; resolved @ +600s
        c1 = Conversation(
            organization_id=org_a,
            customer_id=cust_a.id,
            sequence_number=1,
            reference_code="CONV-A1",
            subject="+SUM(1,2)",
            channel="widget",
            status="resolved",
            priority="high",
            assigned_user_id=agent_a_uid,
            resolved_by_user_id=agent_a_uid,
            first_customer_message_at=now - timedelta(minutes=20),
            first_human_response_at=now - timedelta(minutes=18),  # 120s after customer message
            resolved_at=now - timedelta(minutes=10),
            resolution_type="manual_human",
            ai_participated=True,
            human_participated=True,
            created_at=now - timedelta(minutes=20),
        )
        # Conv A2: unassigned open with internal note only (must NOT count as human FRT)
        c2 = Conversation(
            organization_id=org_a,
            customer_id=cust_a.id,
            sequence_number=2,
            reference_code="CONV-A2",
            subject="-2+3",
            channel="email",
            status="open",
            priority="urgent",
            assigned_user_id=None,
            first_customer_message_at=now - timedelta(minutes=15),
            first_human_response_at=None,
            reopened_at=now - timedelta(minutes=5),
            reopen_count=1,
            is_escalated=True,
            escalated_at=now - timedelta(minutes=5),
            ai_participated=True,
            human_participated=False,
            created_at=now - timedelta(minutes=15),
        )
        # Conv B1 in Tenant B -> MUST NEVER appear in Org A
        c_b = Conversation(
            organization_id=org_b,
            customer_id=cust_b.id,
            sequence_number=1,
            reference_code="CONV-B-SECRET",
            channel="widget",
            status="open",
            priority="urgent",
            created_at=now - timedelta(minutes=5),
        )
        db.add_all([c1, c2, c_b])
        await db.flush()

        db.add(ConversationTagLink(organization_id=org_a, conversation_id=c1.id, tag_id=tag_a.id))
        db.add_all(
            [
                ConversationMessage(
                    organization_id=org_a,
                    conversation_id=c1.id,
                    message_sequence=1,
                    sender_type="customer",
                    body="Help with billing",
                    visibility="public",
                    created_at=now - timedelta(minutes=20),
                ),
                ConversationMessage(
                    organization_id=org_a,
                    conversation_id=c1.id,
                    message_sequence=2,
                    sender_type="ai",
                    body="AI initial reply",
                    visibility="public",
                    created_at=now - timedelta(minutes=19, seconds=50),
                ),
                ConversationMessage(
                    organization_id=org_a,
                    conversation_id=c2.id,
                    message_sequence=1,
                    sender_type="agent",
                    sender_user_id=agent_a_uid,
                    body="SECRET_INTERNAL_NOTE_DO_NOT_LEAK",
                    visibility="internal",
                    created_at=now - timedelta(minutes=14),
                ),
            ]
        )

        # Tickets & SLAs & Escalations for Org A
        pol = SlaPolicy(
            organization_id=org_a,
            name="Enterprise Gold",
            first_response_minutes=15,
            resolution_minutes=60,
        )
        db.add(pol)
        await db.flush()

        t1 = Ticket(
            organization_id=org_a,
            customer_id=cust_a.id,
            sequence_number=1,
            reference_code="TKT-A1",
            subject="@cmd|exploit",
            description="Ticket 1",
            status="resolved",
            priority="high",
            category="billing",
            source="inbox",
            assigned_user_id=agent_a_uid,
            resolved_by_user_id=agent_a_uid,
            created_at=now - timedelta(minutes=30),
            resolved_at=now - timedelta(minutes=10),
        )
        t2 = Ticket(
            organization_id=org_a,
            customer_id=cust_a.id,
            sequence_number=2,
            reference_code="TKT-A2",
            subject="Unassigned Urgent Ticket",
            description="Ticket 2",
            status="escalated",
            priority="urgent",
            category="security",
            source="widget",
            assigned_user_id=None,
            created_at=now - timedelta(minutes=25),
        )
        db.add_all([t1, t2])
        await db.flush()

        sla_met = SlaExecutionRecord(
            organization_id=org_a,
            ticket_id=t1.id,
            clock_type="first_response",
            policy_id=pol.id,
            policy_name=pol.name,
            timing_mode="calendar",
            target_minutes=15,
            started_at=now - timedelta(minutes=30),
            active_since_at=now - timedelta(minutes=30),
            warning_at=now - timedelta(minutes=18),
            calculated_due_at=now - timedelta(minutes=15),
            completed_at=now - timedelta(minutes=22),
            state="completed",
        )
        sla_breach = SlaExecutionRecord(
            organization_id=org_a,
            ticket_id=t2.id,
            clock_type="resolution",
            policy_id=pol.id,
            policy_name=pol.name,
            timing_mode="calendar",
            target_minutes=60,
            started_at=now - timedelta(minutes=25),
            active_since_at=now - timedelta(minutes=25),
            warning_at=now - timedelta(minutes=10),
            calculated_due_at=now - timedelta(minutes=5),
            breached_at=now - timedelta(minutes=5),
            state="breached",
        )
        rule = EscalationRule(organization_id=org_a, name="Urgent Breach Rule")
        db.add_all([sla_met, sla_breach, rule])
        await db.flush()
        db.add(
            EscalationExecution(
                organization_id=org_a,
                escalation_rule_id=rule.id,
                sla_execution_id=sla_breach.id,
                ticket_id=t2.id,
                status="executed",
                executed_at=now - timedelta(minutes=4),
            )
        )

        # AI executions & Drafts (must separate onboarding_test!)
        db.add_all(
            [
                AIExecutionEvent(
                    organization_id=org_a,
                    source_context="onboarding_test",
                    provider="gemini",
                    model_name="gemini-2.5-flash",
                    status="succeeded",
                    latency_ms=300,
                    created_at=now - timedelta(minutes=12),
                ),
                AIExecutionEvent(
                    organization_id=org_a,
                    conversation_id=c1.id,
                    source_context="widget_chat",
                    provider="gemini",
                    model_name="gemini-2.5-flash",
                    status="succeeded",
                    retrieval_status="ok",
                    retrieved_chunks_count=2,
                    latency_ms=420,
                    created_at=now - timedelta(minutes=19),
                ),
                AIExecutionEvent(
                    organization_id=org_a,
                    conversation_id=c2.id,
                    source_context="widget_chat",
                    provider="gemini",
                    model_name="gemini-2.5-flash",
                    status="refused",
                    retrieval_status="no_evidence",
                    refused_due_to_insufficient_evidence=True,
                    escalated=True,
                    latency_ms=210,
                    created_at=now - timedelta(minutes=14),
                ),
                ConversationAIDraft(
                    organization_id=org_a,
                    conversation_id=c1.id,
                    requested_by_user_id=agent_a_uid,
                    status="sent",
                    edited_before_send=True,
                    feedback="helpful",
                    latency_ms=380,
                    inserted_at=now - timedelta(minutes=18),
                    sent_at=now - timedelta(minutes=18),
                    created_at=now - timedelta(minutes=18),
                ),
            ]
        )

        # Knowledge: Public vs Restricted collection ACL test
        owner_role = await db.scalar(select(Role).where(Role.slug == "owner"))
        assert owner_role is not None
        pub_col = KnowledgeCollection(
            organization_id=org_a,
            name="Public Help Center",
            slug="public-help",
            visibility="workspace",
            allowed_role_ids=[],
        )
        sec_col = KnowledgeCollection(
            organization_id=org_a,
            name="Executive Confidential",
            slug="exec-confidential",
            visibility="restricted",
            allowed_role_ids=[str(owner_role.id)],
            created_by_user_id=owner_a_uid,
        )
        db.add_all([pub_col, sec_col])
        await db.flush()

        pub_src = KnowledgeSource(
            organization_id=org_a,
            collection_id=pub_col.id,
            source_type="faq",
            name="Billing FAQ",
            status="indexed",
            content_hash="hash-pub",
        )
        sec_src = KnowledgeSource(
            organization_id=org_a,
            collection_id=sec_col.id,
            source_type="file",
            name="Restricted Payroll Guide",
            status="indexed",
            content_hash="hash-sec",
        )
        db.add_all([pub_src, sec_src])
        await db.flush()

        pub_doc = KnowledgeDocument(
            organization_id=org_a,
            source_id=pub_src.id,
            collection_id=pub_col.id,
            title="Public Billing",
            content_text="How billing works",
            content_hash="dhash-pub",
            processing_state="completed",
            indexing_state="indexed",
            chunk_count=3,
        )
        sec_doc = KnowledgeDocument(
            organization_id=org_a,
            source_id=sec_src.id,
            collection_id=sec_col.id,
            title="Secret Payroll",
            content_text="Executive compensation",
            content_hash="dhash-sec",
            processing_state="completed",
            indexing_state="indexed",
            chunk_count=5,
        )
        db.add_all([pub_doc, sec_doc])
        await db.flush()
        db.add(
            KnowledgeChunk(
                organization_id=org_a,
                document_id=pub_doc.id,
                source_id=pub_src.id,
                collection_id=pub_col.id,
                stable_chunk_id="chk-pub-1",
                chunk_index=0,
                content_text="chunk pub",
                content_checksum="cs-pub",
                indexing_state="indexed",
            )
        )
        db.add_all(
            [
                KnowledgeRetrievalLog(
                    organization_id=org_a,
                    query_text="=PUBLIC_GAP_QUERY",
                    collection_id=pub_col.id,
                    insufficient_evidence=True,
                    retrieval_status="no_evidence",
                    created_at=now - timedelta(minutes=8),
                ),
                KnowledgeRetrievalLog(
                    organization_id=org_a,
                    query_text="CONFIDENTIAL_SALARY_POLICY",
                    collection_id=sec_col.id,
                    insufficient_evidence=True,
                    retrieval_status="no_evidence",
                    created_at=now - timedelta(minutes=7),
                ),
            ]
        )
        await db.commit()

    # 1. Cross-tenant verification: Tenant B must NEVER see Org A rows
    b_conv = await owner_b.get("/api/v1/analytics/conversations?preset=7d")
    assert b_conv.status_code == 200
    b_m = next(m for m in b_conv.json()["metrics"] if m["key"] == "created_in_period")
    assert b_m["value"] == 1

    # 2. Tenant A Performance metrics: First human response = 120s (internal note ignored)
    perf_resp = await owner_a.get("/api/v1/analytics/performance?preset=7d")
    assert perf_resp.status_code == 200
    perf_metrics = {m["key"]: m for m in perf_resp.json()["metrics"]}
    assert perf_metrics["first_human_response_avg_seconds"]["value"] == 120.0
    assert perf_metrics["first_ai_response_avg_seconds"]["value"] == 10.0
    assert perf_metrics["reopened_conversations_count"]["value"] == 1

    # 3. Agents attribution & Unassigned isolation: Alice 100% SLA & 120s FRT
    ag_resp = await owner_a.get("/api/v1/analytics/agents?preset=7d")
    assert ag_resp.status_code == 200
    ag_body = ag_resp.json()
    alice = next(a for a in ag_body["agents"] if a["agent_user_id"] == str(agent_a_uid))
    assert alice["conversations_resolved_in_period"] == 1
    assert alice["first_human_response_avg_seconds"] == 120.0
    assert alice["sla_met_count"] == 1
    assert alice["sla_breached_count"] == 0
    assert alice["sla_compliance_percent"] == 100.0
    assert ag_body["unassigned_summary"]["assigned_conversations_open"] == 1
    assert ag_body["unassigned_summary"]["sla_breached_count"] == 1

    # 4. SLA & Tickets validation
    sla_resp = await owner_a.get("/api/v1/analytics/sla?preset=7d")
    assert sla_resp.status_code == 200
    sla_m = {m["key"]: m for m in sla_resp.json()["metrics"]}
    assert sla_m["sla_compliance_percent"]["value"] == 50.0
    assert sla_m["sla_breaches_count"]["value"] == 1
    assert sla_m["escalations_triggered"]["value"] == 1

    tkt_resp = await owner_a.get("/api/v1/analytics/tickets?preset=7d")
    assert tkt_resp.status_code == 200
    tkt_m = {m["key"]: m for m in tkt_resp.json()["metrics"]}
    assert tkt_m["tickets_created"]["value"] == 2
    assert tkt_m["tickets_resolved"]["value"] == 1

    # 5. AI analytics: onboarding_test run excluded from support metrics, draft send/edit = 100%
    ai_resp = await owner_a.get("/api/v1/analytics/ai?preset=7d")
    assert ai_resp.status_code == 200
    ai_body = ai_resp.json()
    assert ai_body["onboarding_test_runs_excluded_count"] == 1
    ai_m = {m["key"]: m for m in ai_body["metrics"]}
    assert ai_m["widget_ai_answers"]["value"] == 2
    assert ai_m["draft_acceptance_rate"]["value"] == 100.0
    assert ai_m["draft_edit_rate"]["value"] == 100.0
    assert ai_m["ai_insufficient_evidence"]["value"] == 1

    # 6. Knowledge ACL filtering: Owner sees restricted gap; Analyst does NOT
    own_kn = await owner_a.get("/api/v1/analytics/knowledge?preset=7d")
    assert own_kn.status_code == 200
    assert own_kn.json()["restricted_collections_excluded_count"] == 0
    assert any(g["query_text"] == "CONFIDENTIAL_SALARY_POLICY" for g in own_kn.json()["top_gaps"])

    ana_kn = await viewer_a.get("/api/v1/analytics/knowledge?preset=7d")
    assert ana_kn.status_code == 200
    ana_kn_body = ana_kn.json()
    assert ana_kn_body["restricted_collections_excluded_count"] == 1
    assert all(
        c["collection_name"] != "Executive Confidential"
        for c in ana_kn_body["collections_coverage"]
    )
    assert all(g["query_text"] != "CONFIDENTIAL_SALARY_POLICY" for g in ana_kn_body["top_gaps"])
    assert any(g["query_text"] == "=PUBLIC_GAP_QUERY" for g in ana_kn_body["top_gaps"])
    # Explicitly requesting restricted collection fails 403 for unauthorized viewer
    assert (
        await viewer_a.get(f"/api/v1/analytics/knowledge?collection_id={sec_col.id}")
    ).status_code == 403

    # 7. CSV export formula neutralization & absence of internal notes
    csv_conv = await owner_a.get("/api/v1/analytics/export/conversations?preset=7d")
    assert csv_conv.status_code == 200
    body_text = csv_conv.text
    assert "'=cmd|'/C calc'!A0" in body_text
    assert "SECRET_INTERNAL_NOTE_DO_NOT_LEAK" not in body_text

    csv_tkt = await owner_a.get("/api/v1/analytics/export/tickets?preset=7d")
    assert csv_tkt.status_code == 200
    assert "'@cmd|exploit" in csv_tkt.text

    csv_kn = await owner_a.get("/api/v1/analytics/export/knowledge?preset=7d")
    assert csv_kn.status_code == 200
    assert "'=PUBLIC_GAP_QUERY" in csv_kn.text


@pytest.mark.asyncio
async def test_audit_agent_reassignment_historical_attribution_and_reopen_cycles(
    analytics_env: dict[str, Any],
) -> None:
    """Historical FRT, resolutions, and SLA outcomes stay attributed to the actor at event time."""
    owner, profile = await _register_owner(
        analytics_env,
        email="owner_attr@corp.example",
        full_name="Owner Attr",
        org_name="Attribution Corp",
    )
    org_id = UUID(profile["current_organization"]["id"])
    agent_a_uid, _ = await _add_member_with_role(
        analytics_env,
        organization_id=org_id,
        email="agent_one@corp.example",
        full_name="Agent One",
        role_slug="support_agent",
    )
    agent_b_uid, _ = await _add_member_with_role(
        analytics_env,
        organization_id=org_id,
        email="agent_two@corp.example",
        full_name="Agent Two",
        role_slug="support_agent",
    )

    now = datetime.now(UTC)
    p1_start = now - timedelta(days=4)
    p1_reply = p1_start + timedelta(seconds=90)
    p1_resolve = p1_start + timedelta(minutes=20)
    p2_reopen = now - timedelta(days=1)
    p2_reassign = p2_reopen + timedelta(minutes=5)
    p2_breach = now - timedelta(hours=4)

    async with analytics_env["session_factory"]() as db:
        cust = Customer(
            organization_id=org_id,
            display_name="Reassigned Customer",
            email="reassigned@cust.example",
        )
        db.add(cust)
        await db.flush()

        # C1: Period 1 -> A handles & resolves; Period 2 -> reopened & reassigned to B
        c1 = Conversation(
            organization_id=org_id,
            customer_id=cust.id,
            sequence_number=101,
            reference_code="CONV-ATTR-1",
            channel="widget",
            status="open",
            priority="high",
            assigned_user_id=agent_b_uid,
            resolved_by_user_id=None,
            first_customer_message_at=p1_start,
            first_human_response_at=p1_reply,
            resolved_at=None,
            reopened_at=p2_reopen,
            reopen_count=1,
            created_at=p1_start,
        )
        # C2: Multi-agent public collaboration (both A and B replied publicly)
        c2 = Conversation(
            organization_id=org_id,
            customer_id=cust.id,
            sequence_number=102,
            reference_code="CONV-ATTR-2",
            channel="widget",
            status="resolved",
            priority="medium",
            assigned_user_id=agent_b_uid,
            resolved_by_user_id=agent_b_uid,
            first_customer_message_at=p2_reopen,
            first_human_response_at=p2_reopen + timedelta(seconds=60),
            resolved_at=p2_reopen + timedelta(minutes=15),
            created_at=p2_reopen,
        )
        # Pre-analytics legacy reopened row (reopened_at present, reopen_count=0)
        c3 = Conversation(
            organization_id=org_id,
            customer_id=cust.id,
            sequence_number=103,
            reference_code="CONV-ATTR-LEGACY",
            channel="email",
            status="open",
            priority="low",
            assigned_user_id=None,
            reopened_at=p2_reopen,
            reopen_count=0,
            created_at=p1_start,
        )
        db.add_all([c1, c2, c3])
        await db.flush()

        db.add_all(
            [
                ConversationAssignmentHistory(
                    organization_id=org_id,
                    conversation_id=c1.id,
                    action="assign",
                    previous_assigned_user_id=None,
                    new_assigned_user_id=agent_a_uid,
                    created_at=p1_start,
                ),
                ConversationAssignmentHistory(
                    organization_id=org_id,
                    conversation_id=c1.id,
                    action="reassign",
                    previous_assigned_user_id=agent_a_uid,
                    new_assigned_user_id=agent_b_uid,
                    created_at=p2_reassign,
                ),
                ConversationMessage(
                    organization_id=org_id,
                    conversation_id=c1.id,
                    message_sequence=1,
                    sender_type="customer",
                    body="Customer opening question",
                    visibility="public",
                    created_at=p1_start,
                ),
                ConversationMessage(
                    organization_id=org_id,
                    conversation_id=c1.id,
                    message_sequence=2,
                    sender_type="agent",
                    sender_user_id=agent_a_uid,
                    body="Agent One public reply",
                    visibility="public",
                    created_at=p1_reply,
                ),
                ConversationMessage(
                    organization_id=org_id,
                    conversation_id=c2.id,
                    message_sequence=1,
                    sender_type="agent",
                    sender_user_id=agent_a_uid,
                    body="Agent One triage reply on C2",
                    visibility="public",
                    created_at=p2_reopen + timedelta(seconds=60),
                ),
                ConversationMessage(
                    organization_id=org_id,
                    conversation_id=c2.id,
                    message_sequence=2,
                    sender_type="agent",
                    sender_user_id=agent_b_uid,
                    body="Agent Two closing reply on C2",
                    visibility="public",
                    created_at=p2_reopen + timedelta(minutes=10),
                ),
            ]
        )

        # Ticket T1: A owns Period 1 SLA completion, then B gets reassigned before Period 2 breach
        pol = SlaPolicy(
            organization_id=org_id,
            name="Attribution Policy",
            first_response_minutes=30,
            resolution_minutes=60,
        )
        db.add(pol)
        await db.flush()

        t1 = Ticket(
            organization_id=org_id,
            customer_id=cust.id,
            sequence_number=101,
            reference_code="TKT-ATTR-1",
            subject="Reassigned Ticket",
            description="SLA attribution test",
            status="open",
            priority="high",
            category="billing",
            source="inbox",
            assigned_user_id=agent_b_uid,
            created_at=p1_start,
        )
        db.add(t1)
        await db.flush()

        db.add_all(
            [
                TicketAssignmentHistory(
                    organization_id=org_id,
                    ticket_id=t1.id,
                    action="initial_assign",
                    previous_assigned_user_id=None,
                    new_assigned_user_id=agent_a_uid,
                    created_at=p1_start,
                ),
                TicketAssignmentHistory(
                    organization_id=org_id,
                    ticket_id=t1.id,
                    action="reassign",
                    previous_assigned_user_id=agent_a_uid,
                    new_assigned_user_id=agent_b_uid,
                    created_at=p2_reassign,
                ),
                SlaExecutionRecord(
                    organization_id=org_id,
                    ticket_id=t1.id,
                    clock_type="first_response",
                    cycle_number=1,
                    policy_id=pol.id,
                    policy_name=pol.name,
                    timing_mode="calendar",
                    target_minutes=30,
                    started_at=p1_start,
                    active_since_at=p1_start,
                    warning_at=p1_start + timedelta(minutes=24),
                    calculated_due_at=p1_start + timedelta(minutes=30),
                    completed_at=p1_resolve,
                    state="completed",
                ),
                SlaExecutionRecord(
                    organization_id=org_id,
                    ticket_id=t1.id,
                    clock_type="resolution",
                    cycle_number=1,
                    policy_id=pol.id,
                    policy_name=pol.name,
                    timing_mode="calendar",
                    target_minutes=60,
                    started_at=p1_start,
                    active_since_at=p1_start,
                    warning_at=p2_reopen,
                    calculated_due_at=p2_breach,
                    breached_at=p2_breach,
                    state="breached",
                ),
            ]
        )
        await db.commit()

    # Check Agents endpoint over 7d:
    ag_resp = await owner.get("/api/v1/analytics/agents?preset=7d")
    assert ag_resp.status_code == 200
    by_uid = {a["agent_user_id"]: a for a in ag_resp.json()["agents"]}
    a1 = by_uid[str(agent_a_uid)]
    a2 = by_uid[str(agent_b_uid)]

    # Agent One kept Period 1 FRT (avg 75s) and SLA Met = 1 (never stolen by Agent Two)
    assert a1["first_human_response_avg_seconds"] == 75.0
    assert a1["sla_met_count"] == 1
    assert a1["sla_breached_count"] == 0
    assert a1["conversations_active_in_period"] == 2
    assert a1["assigned_conversations_open"] == 0

    # Agent Two received reassignment & breached Period 2 SLA, did NOT get A's FRT or SLA Met!
    assert a2["first_human_response_avg_seconds"] is None
    assert a2["sla_met_count"] == 0
    assert a2["sla_breached_count"] == 1
    assert a2["conversations_resolved_in_period"] == 1
    assert a2["assigned_conversations_open"] == 1
    assert a2["conversations_active_in_period"] == 2

    # Check SLA endpoint historical attribution by_agent & filter parity
    sla_a1 = await owner.get(f"/api/v1/analytics/sla?preset=7d&agent_user_id={agent_a_uid}")
    assert sla_a1.status_code == 200
    sla_a1_m = {m["key"]: m for m in sla_a1.json()["metrics"]}
    assert sla_a1_m["sla_compliance_percent"]["value"] == 100.0
    assert sla_a1_m["sla_breaches_count"]["value"] == 0

    # Check Performance endpoint partial reopen honesty flag for c3
    perf = await owner.get("/api/v1/analytics/performance?preset=7d")
    assert perf.status_code == 200
    reo_m = next(m for m in perf.json()["metrics"] if m["key"] == "reopened_conversations_count")
    assert reo_m["data_status"] == "partial"
    assert reo_m["value"] == 2


def test_audit_timezone_dst_month_year_and_half_open_boundaries() -> None:
    """DST spring-forward/fall-back, Tokyo fixed offset, fallback UTC, Dec->Jan & [start, end)."""
    # 1. Invalid timezone gracefully falls back to UTC
    win_bad, tz_bad = resolve_analytics_window(
        preset="yesterday",
        timezone_name="Invalid/Timezone",
        now_utc=datetime(2026, 6, 15, 12, 0, tzinfo=UTC),
    )
    assert win_bad.timezone == "UTC"
    assert str(tz_bad) == "UTC"
    assert win_bad.start_at == datetime(2026, 6, 14, 0, 0, tzinfo=UTC)
    assert win_bad.end_at == datetime(2026, 6, 15, 0, 0, tzinfo=UTC)

    # 2. DST Spring Forward in America/New_York: 2026-03-08 is a 23-hour day (05:00Z -> 04:00Z)
    win_sf, tz_ny = resolve_analytics_window(
        preset="yesterday",
        timezone_name="America/New_York",
        now_utc=datetime(2026, 3, 9, 12, 0, tzinfo=UTC),
    )
    assert win_sf.start_at == datetime(2026, 3, 8, 5, 0, tzinfo=UTC)
    assert win_sf.end_at == datetime(2026, 3, 9, 4, 0, tzinfo=UTC)
    assert (win_sf.end_at - win_sf.start_at) == timedelta(hours=23)
    order_sf, _ = _init_buckets(win_sf, tz_ny, ("c",))
    assert len(order_sf) == 23

    # 3. DST Fall Back in America/New_York: 2026-11-01 is a 25-hour day (04:00Z -> 05:00Z)
    win_fb, _ = resolve_analytics_window(
        preset="yesterday",
        timezone_name="America/New_York",
        now_utc=datetime(2026, 11, 2, 12, 0, tzinfo=UTC),
    )
    assert win_fb.start_at == datetime(2026, 11, 1, 4, 0, tzinfo=UTC)
    assert win_fb.end_at == datetime(2026, 11, 2, 5, 0, tzinfo=UTC)
    assert (win_fb.end_at - win_fb.start_at) == timedelta(hours=25)
    order_fb, _ = _init_buckets(win_fb, tz_ny, ("c",))
    assert len(order_fb) == 25

    # 4. Fixed-offset Asia/Tokyo (no DST, UTC+9): last_month Dec -> Jan year rollover
    win_nyr, tz_tokyo = resolve_analytics_window(
        preset="last_month",
        timezone_name="Asia/Tokyo",
        now_utc=datetime(2026, 1, 10, 6, 0, tzinfo=UTC),
    )
    assert str(tz_tokyo) == "Asia/Tokyo"
    assert win_nyr.start_date == date(2025, 12, 1)
    assert win_nyr.end_date == date(2025, 12, 31)
    assert win_nyr.start_at == datetime(2025, 11, 30, 15, 0, tzinfo=UTC)
    assert win_nyr.end_at == datetime(2025, 12, 31, 15, 0, tzinfo=UTC)
    assert win_nyr.previous_start_at == datetime(2025, 10, 31, 15, 0, tzinfo=UTC)
    assert win_nyr.previous_end_at == datetime(2025, 11, 30, 15, 0, tzinfo=UTC)

    # 5. Half-open boundary test: custom 2026-11-26..2026-11-26 NY ends strictly < 2026-11-27 05:00Z
    win_half, _ = resolve_analytics_window(
        preset="custom",
        timezone_name="America/New_York",
        start_date=date(2026, 11, 26),
        end_date=date(2026, 11, 26),
    )
    assert win_half.start_at == datetime(2026, 11, 26, 5, 0, tzinfo=UTC)
    assert win_half.end_at == datetime(2026, 11, 27, 5, 0, tzinfo=UTC)
    assert win_half.previous_end_at == win_half.start_at


class _FakeRedisPipe:
    def __init__(self, store: dict[str, str]) -> None:
        self._store = store
        self._ops: list[tuple[str, str]] = []

    def incr(self, key: str) -> _FakeRedisPipe:
        self._ops.append(("incr", key))
        return self

    def expire(self, _key: str, _ttl: int) -> _FakeRedisPipe:
        return self

    async def execute(self) -> list[Any]:
        res: list[Any] = []
        for op, key in self._ops:
            if op == "incr":
                nxt = int(self._store.get(key, "0")) + 1
                self._store[key] = str(nxt)
                res.append(nxt)
        return res


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        _ = ex
        self.store[key] = value
        return True

    def pipeline(self) -> _FakeRedisPipe:
        return _FakeRedisPipe(self.store)


@pytest.mark.asyncio
async def test_audit_cache_isolation_across_permissions_and_timezones(
    analytics_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Permission updates, cross-role calls, and timezone updates never reuse stale cache keys."""
    analytics_env["settings"].REDIS_URL = "redis://localhost:6379/0"
    fake_redis = _FakeRedis()
    monkeypatch.setattr(dashboard_cache, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(dashboard_cache, "init_redis", lambda _s: fake_redis)

    owner_client, profile = await _register_owner(
        analytics_env,
        email="cache_owner@corp.example",
        full_name="Cache Owner",
        org_name="Cache Corp",
    )
    org_id = UUID(profile["current_organization"]["id"])
    _, ai_client = await _add_member_with_role(
        analytics_env,
        organization_id=org_id,
        email="cache_ai@corp.example",
        full_name="Cache AI",
        role_slug="ai_knowledge_manager",
    )

    # First owner overview populates cache, second hits cache
    ov1 = await owner_client.get("/api/v1/analytics/overview?preset=7d")
    assert ov1.status_code == 200
    assert ov1.json()["cache_hit"] is False
    assert set(ov1.json()["permitted_sections"]) == {
        "conversations",
        "performance",
        "tickets",
        "sla",
        "agents",
        "ai",
        "knowledge",
    }

    ov2 = await owner_client.get("/api/v1/analytics/overview?preset=7d")
    assert ov2.status_code == 200
    assert ov2.json()["cache_hit"] is True

    # AI Manager MUST miss owner cache & disclose zero SLA/ticket sections
    ai_ov = await ai_client.get("/api/v1/analytics/overview?preset=7d")
    assert ai_ov.status_code == 200
    assert ai_ov.json()["cache_hit"] is False
    assert set(ai_ov.json()["permitted_sections"]) == {"ai", "knowledge"}
    for hidden_key in ("conversations_created", "tickets_created", "sla_compliance_percent"):
        assert all(k["key"] != hidden_key for k in ai_ov.json()["kpis"])

    # Timezone mutation produces distinct cache key immediately without serving UTC cached payload
    async with analytics_env["session_factory"]() as db:
        org_row = await db.scalar(select(Organization).where(Organization.id == org_id))
        assert org_row is not None
        org_row.timezone = "Asia/Tokyo"
        await db.commit()

    ov_tz = await owner_client.get("/api/v1/analytics/overview?preset=7d")
    assert ov_tz.status_code == 200
    assert ov_tz.json()["cache_hit"] is False
    assert ov_tz.json()["window"]["timezone"] == "Asia/Tokyo"

    # Mutating a member's role invalidates org cache version and strips previous permission access
    async with analytics_env["session_factory"]() as db:
        ai_user = await db.scalar(select(User).where(User.email == "cache_ai@corp.example"))
        assert ai_user is not None
        ai_mem = await db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org_id,
                OrganizationMembership.user_id == ai_user.id,
            )
        )
        agent_role = await db.scalar(select(Role).where(Role.slug == "support_agent"))
        assert ai_mem is not None and agent_role is not None
        mem_id = ai_mem.id
        agent_role_id = agent_role.id

    # Fetch /api/v1/auth/me and grab exact configured CSRF cookie for owner role update
    me_owner = await owner_client.get("/api/v1/auth/me")
    assert me_owner.status_code == 200
    csrf_tok = owner_client.cookies.get(analytics_env["settings"].CSRF_COOKIE_NAME, "")
    upd_role = await owner_client.put(
        f"/api/v1/rbac/members/{mem_id}/roles",
        json={"role_ids": [str(agent_role_id)]},
        headers={"Origin": ORIGIN_HEADER, "X-CSRF-Token": csrf_tok},
    )
    assert upd_role.status_code == 200
    assert (await ai_client.get("/api/v1/analytics/overview?preset=7d")).status_code == 403
    assert (await ai_client.get("/api/v1/analytics/ai?preset=7d")).status_code == 403


@pytest.mark.asyncio
async def test_audit_csv_security_negative_numbers_unicode_quotes_newlines_and_sla_category(
    analytics_env: dict[str, Any],
) -> None:
    """Verify CSV formula escaping, negative numbers, unicode, quotes, newlines, and filters."""
    # _csv_safe preserves numeric negative values while escaping untrusted string formulas
    assert _csv_safe(-42.5) == "-42.5"
    assert _csv_safe(-10) == "-10"
    assert _csv_safe("-42.5") == "'-42.5"
    assert _csv_safe("-2+3") == "'-2+3"
    assert _csv_safe("\t=cmd") == "'\t=cmd"
    assert _csv_safe("José García — 日本語サポート") == "José García — 日本語サポート"

    owner, profile = await _register_owner(
        analytics_env,
        email="csv@corp.example",
        full_name="CSV Owner",
        org_name="CSV Security Corp",
    )
    org_id = UUID(profile["current_organization"]["id"])
    other_owner, _ = await _register_owner(
        analytics_env,
        email="other@corp.example",
        full_name="Other Owner",
        org_name="Other Corp",
    )

    now = datetime.now(UTC)
    async with analytics_env["session_factory"]() as db:
        cust = Customer(
            organization_id=org_id,
            display_name='José García, "VIP"\n日本語サポート',
            email="jose@cust.example",
        )
        db.add(cust)
        await db.flush()

        db.add(
            Conversation(
                organization_id=org_id,
                customer_id=cust.id,
                sequence_number=1,
                reference_code="CONV-CSV-1",
                channel="widget",
                status="open",
                priority="high",
                created_at=now - timedelta(minutes=10),
            )
        )

        pol = SlaPolicy(
            organization_id=org_id,
            name="SLA Export Pol",
            first_response_minutes=15,
            resolution_minutes=60,
        )
        db.add(pol)
        await db.flush()

        t_sec = Ticket(
            organization_id=org_id,
            customer_id=cust.id,
            sequence_number=1,
            reference_code="TKT-SEC-1",
            subject="-2+3\nMulti-line",
            description="Security incident",
            status="open",
            priority="urgent",
            category="security",
            source="inbox",
            created_at=now - timedelta(minutes=10),
        )
        t_bill = Ticket(
            organization_id=org_id,
            customer_id=cust.id,
            sequence_number=2,
            reference_code="TKT-BILL-1",
            subject="Billing question",
            description="Billing",
            status="open",
            priority="medium",
            category="billing",
            source="inbox",
            created_at=now - timedelta(minutes=10),
        )
        db.add_all([t_sec, t_bill])
        await db.flush()

        db.add_all(
            [
                SlaExecutionRecord(
                    organization_id=org_id,
                    ticket_id=t_sec.id,
                    clock_type="first_response",
                    policy_id=pol.id,
                    policy_name=pol.name,
                    timing_mode="calendar",
                    target_minutes=15,
                    started_at=now - timedelta(minutes=10),
                    active_since_at=now - timedelta(minutes=10),
                    warning_at=now,
                    calculated_due_at=now + timedelta(minutes=5),
                    state="active",
                ),
                SlaExecutionRecord(
                    organization_id=org_id,
                    ticket_id=t_bill.id,
                    clock_type="first_response",
                    policy_id=pol.id,
                    policy_name=pol.name,
                    timing_mode="calendar",
                    target_minutes=15,
                    started_at=now - timedelta(minutes=10),
                    active_since_at=now - timedelta(minutes=10),
                    warning_at=now,
                    calculated_due_at=now + timedelta(minutes=5),
                    state="active",
                ),
            ]
        )
        await db.commit()

    # Round-trip RFC 4180 CSV parsing validates embedded quotes, commas, newlines, Unicode
    conv_csv = await owner.get("/api/v1/analytics/export/conversations?preset=7d")
    assert conv_csv.status_code == 200
    parsed_conv = list(csv.reader(io.StringIO(conv_csv.text)))
    assert len(parsed_conv) == 2
    assert parsed_conv[1][5] == 'José García, "VIP"\n日本語サポート'

    tkt_csv = await owner.get("/api/v1/analytics/export/tickets?preset=7d")
    parsed_tkt = list(csv.reader(io.StringIO(tkt_csv.text)))
    sec_row = next(r for r in parsed_tkt[1:] if r[0] == "TKT-SEC-1")
    assert sec_row[1] == "'-2+3\nMulti-line"

    # SLA export MUST match view filters (category=security excludes TKT-BILL-1)
    sla_sec_csv = await owner.get("/api/v1/analytics/export/sla?preset=7d&category=security")
    assert sla_sec_csv.status_code == 200
    assert "TKT-SEC-1" in sla_sec_csv.text
    assert "TKT-BILL-1" not in sla_sec_csv.text

    # Cross-tenant owner gets ZERO rows from CSV Security Corp
    other_csv = await other_owner.get("/api/v1/analytics/export/tickets?preset=7d")
    assert other_csv.status_code == 200
    assert "TKT-SEC-1" not in other_csv.text
    assert "José" not in other_csv.text
