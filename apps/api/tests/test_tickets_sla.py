"""Comprehensive Prompt 7 test suite: Tickets, Lifecycle, SLA Clocks, Escalations & RBAC."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.db import redis as redis_mod
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.inbox import Customer
from app.models.tickets import SlaExecutionRecord
from app.services import email_service
from app.services.email_service import EmailDeliveryResult
from app.services.escalation_service import (
    EscalationService,
    NotificationDispatchResult,
)
from app.services.rbac_seed import ensure_rbac_seeded
from app.services.realtime_broker import inbox_realtime_broker

ORIGIN_HEADER = "http://localhost:3000"


class MailRecorder:
    def __init__(self) -> None:
        self.messages: list[dict[str, str]] = []

    async def capture(
        self,
        *,
        recipient: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult:
        self.messages.append(
            {
                "recipient": recipient,
                "subject": subject,
                "html_body": html_body,
                "text_body": text_body,
            }
        )
        return EmailDeliveryResult(sent=True, status="sent", detail="Captured in test recorder.")

    def last_token(self) -> str:
        text = self.messages[-1]["text_body"]
        for line in text.splitlines():
            if "http" in line and ": " in line:
                url = line.split(": ", 1)[1].strip()
                token = parse_qs(urlparse(url).query).get("token", [""])[0]
                if token:
                    return token
        raise AssertionError("Token not found in email body.")


class FakePipeline:
    def __init__(self, redis: FakeAsyncRedis) -> None:
        self._redis = redis
        self._ops: list[tuple[str, tuple[Any, ...]]] = []

    def incr(self, key: str) -> FakePipeline:
        self._ops.append(("incr", (key,)))
        return self

    def expire(self, key: str, ttl: int) -> FakePipeline:
        self._ops.append(("expire", (key, ttl)))
        return self

    async def execute(self) -> list[Any]:
        results: list[Any] = []
        for op, args in self._ops:
            if op == "incr":
                results.append(await self._redis.incr(args[0]))
            elif op == "expire":
                results.append(await self._redis.expire(args[0], args[1]))
        return results


class FakeAsyncRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.published: list[tuple[str, str]] = []

    async def ping(self) -> bool:
        return True

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        _ = ex
        self.store[key] = value
        return True

    async def incr(self, key: str) -> int:
        current = int(self.store.get(key, "0")) + 1
        self.store[key] = str(current)
        return current

    async def expire(self, key: str, _ttl: int) -> bool:
        return key in self.store

    def pipeline(self) -> FakePipeline:
        return FakePipeline(self)

    async def publish(self, channel: str, message: str) -> int:
        self.published.append((channel, message))
        return 1


@pytest.fixture
async def ticket_env(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[dict[str, Any]]:
    await rate_limiter.reset_local()
    inbox_realtime_broker._local_subscribers.clear()
    recorder = MailRecorder()
    fake_redis = FakeAsyncRedis()

    async def mock_send_email(
        _self: email_service.SmtpEmailProvider,
        *,
        recipient: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult:
        return await recorder.capture(
            recipient=recipient,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )

    monkeypatch.setattr(email_service.SmtpEmailProvider, "send_email", mock_send_email)
    monkeypatch.setattr(redis_mod, "_redis_client", fake_redis)
    monkeypatch.setattr(redis_mod, "get_redis", lambda: fake_redis)
    monkeypatch.setattr(redis_mod, "init_redis", lambda _settings=None: fake_redis)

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
        SECRET_KEY="test-only-tickets-sla-secret-key-at-least-thirty-two-chars",
        FRONTEND_PUBLIC_URL=ORIGIN_HEADER,
        CORS_ORIGINS=[ORIGIN_HEADER],
        TRUSTED_ORIGINS=[ORIGIN_HEADER],
        REDIS_URL="redis://localhost:6379/0",
        REGISTER_RATE_LIMIT_MAX_REQUESTS=40,
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=40,
    )
    app = create_app(settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    created_clients: list[AsyncClient] = []

    def _new_client() -> AsyncClient:
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        client = AsyncClient(transport=transport, base_url="http://testserver")
        created_clients.append(client)
        return client

    yield {
        "app": app,
        "new_client": _new_client,
        "session_factory": session_factory,
        "recorder": recorder,
        "redis": fake_redis,
        "settings": settings,
    }

    inbox_realtime_broker._local_subscribers.clear()
    for client in created_clients:
        await client.aclose()
    await engine.dispose()


def _csrf_headers(
    client: AsyncClient,
    *,
    org_id: str | None = None,
    idempotency_key: str | None = None,
) -> dict[str, str]:
    token = client.cookies.get("supportgpt_csrf") or ""
    headers = {"Origin": ORIGIN_HEADER, "X-CSRF-Token": token}
    if org_id:
        headers["X-Organization-Id"] = org_id
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    return headers


async def _register_owner(
    env: dict[str, Any],
    *,
    email: str,
    full_name: str,
    org_name: str,
) -> dict[str, Any]:
    client: AsyncClient = env["new_client"]()
    recorder: MailRecorder = env["recorder"]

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
    assert reg.status_code == 201, reg.text
    verify = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": recorder.last_token()},
        headers={"Origin": ORIGIN_HEADER},
    )
    assert verify.status_code == 200, verify.text

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword!123"},
        headers={"Origin": ORIGIN_HEADER},
    )
    assert login.status_code == 200, login.text
    payload = login.json()
    return {
        "client": client,
        "user": payload["user"],
        "organization_id": payload["user"]["memberships"][0]["id"],
    }


async def _invite_and_login_member(
    env: dict[str, Any],
    owner: dict[str, Any],
    *,
    email: str,
    full_name: str,
    role_slug: str,
) -> dict[str, Any]:
    owner_client: AsyncClient = owner["client"]
    recorder: MailRecorder = env["recorder"]

    inv_list = await owner_client.get(
        "/api/v1/onboarding/invitations",
        headers={"X-Organization-Id": owner["organization_id"]},
    )
    assert inv_list.status_code == 200, inv_list.text
    roles = inv_list.json()["delegatable_roles"]
    target_role = next(r for r in roles if r["slug"] == role_slug)

    inv = await owner_client.post(
        "/api/v1/onboarding/invitations",
        json={"emails": [email], "role_ids": [target_role["id"]]},
        headers=_csrf_headers(owner_client, org_id=owner["organization_id"]),
    )
    assert inv.status_code == 201, inv.text

    member_client: AsyncClient = env["new_client"]()
    accept = await member_client.post(
        "/api/v1/invitations/accept-new-user",
        json={
            "token": recorder.last_token(),
            "full_name": full_name,
            "password": "StrongPassword!123",
            "confirm_password": "StrongPassword!123",
            "accept_terms": True,
        },
        headers={"Origin": ORIGIN_HEADER},
    )
    assert accept.status_code == 200, accept.text
    payload = accept.json()
    return {
        "client": member_client,
        "user": payload["user"],
        "organization_id": owner["organization_id"],
    }


@pytest.mark.asyncio
async def test_ticket_creation_atomic_sequence_idempotency_rbac_and_tenant_isolation(
    ticket_env: dict[str, Any],
) -> None:
    owner_a = await _register_owner(
        ticket_env, email="owner-tkt-a@example.com", full_name="Owner A", org_name="Acme TKT"
    )
    owner_b = await _register_owner(
        ticket_env, email="owner-tkt-b@example.com", full_name="Owner B", org_name="Beta TKT"
    )
    agent = await _invite_and_login_member(
        ticket_env,
        owner_a,
        email="agent-tkt@example.com",
        full_name="Agent Assigned",
        role_slug="support_agent",
    )
    viewer = await _invite_and_login_member(
        ticket_env,
        owner_a,
        email="viewer-tkt@example.com",
        full_name="Analyst Viewer",
        role_slug="analyst_viewer",
    )
    kb_mgr = await _invite_and_login_member(
        ticket_env,
        owner_a,
        email="kbmgr-tkt@example.com",
        full_name="KB Manager",
        role_slug="ai_knowledge_manager",
    )

    c_a: AsyncClient = owner_a["client"]
    org_a = owner_a["organization_id"]

    # Missing customer info rejected
    bad_req = await c_a.post(
        "/api/v1/tickets",
        json={"subject": "No customer", "description": "Missing ref"},
        headers=_csrf_headers(c_a, org_id=org_a),
    )
    assert bad_req.status_code == 400

    # Create first ticket with idempotency key + spreadsheet formula payload
    tkt1_resp = await c_a.post(
        "/api/v1/tickets",
        json={
            "subject": "=cmd|' /C calc'!A0 SSO failure",
            "description": "Tenant SAML redirect fails.",
            "priority": "high",
            "category": "auth",
            "customer": {
                "display_name": '=HYPERLINK("http://evil", "Click")',
                "email": "sso@acme.example.com",
            },
        },
        headers=_csrf_headers(c_a, org_id=org_a, idempotency_key="tkt-idem-1"),
    )
    assert tkt1_resp.status_code == 201, tkt1_resp.text
    tkt1 = tkt1_resp.json()["ticket"]
    assert tkt1["reference_code"] == "TKT-000001"
    cust_id = tkt1["customer"]["id"]

    # Same idempotency key returns identical ticket without creating duplicate
    tkt1_dup = await c_a.post(
        "/api/v1/tickets",
        json={
            "subject": "=cmd|' /C calc'!A0 SSO failure",
            "description": "Tenant SAML redirect fails.",
            "priority": "high",
            "customer_id": cust_id,
        },
        headers=_csrf_headers(c_a, org_id=org_a, idempotency_key="tkt-idem-1"),
    )
    assert tkt1_dup.status_code == 201
    assert tkt1_dup.json()["ticket"]["id"] == tkt1["id"]
    assert tkt1_dup.json()["ticket"]["reference_code"] == "TKT-000001"

    # Second concurrent batch of creations generates unique sequential codes
    batch = await asyncio.gather(
        c_a.post(
            "/api/v1/tickets",
            json={"subject": "Batch 1", "description": "D1", "customer_id": cust_id},
            headers=_csrf_headers(c_a, org_id=org_a),
        ),
        c_a.post(
            "/api/v1/tickets",
            json={"subject": "Batch 2", "description": "D2", "customer_id": cust_id},
            headers=_csrf_headers(c_a, org_id=org_a),
        ),
    )
    assert all(r.status_code == 201 for r in batch)
    batch_codes = sorted(r.json()["ticket"]["reference_code"] for r in batch)
    assert batch_codes == ["TKT-000002", "TKT-000003"]

    # Org B starts cleanly at TKT-000001 and cannot see Org A tickets (404)
    c_b: AsyncClient = owner_b["client"]
    org_b = owner_b["organization_id"]
    tkt_b = await c_b.post(
        "/api/v1/tickets",
        json={
            "subject": "Org B Ticket",
            "description": "Isolated",
            "customer": {"display_name": "Beta User", "email": "b@beta.example.com"},
        },
        headers=_csrf_headers(c_b, org_id=org_b),
    )
    assert tkt_b.status_code == 201
    assert tkt_b.json()["ticket"]["reference_code"] == "TKT-000001"
    assert (
        await c_b.get(f"/api/v1/tickets/{tkt1['id']}", headers={"X-Organization-Id": org_b})
    ).status_code == 404

    # KB Manager blocked from Tickets & SLAs
    c_kb: AsyncClient = kb_mgr["client"]
    assert (
        await c_kb.get("/api/v1/tickets", headers={"X-Organization-Id": org_a})
    ).status_code == 403
    assert (
        await c_kb.get("/api/v1/sla/policies", headers={"X-Organization-Id": org_a})
    ).status_code == 403

    # Support Agent cannot read unassigned ticket or unassigned queue
    c_ag: AsyncClient = agent["client"]
    assert (
        await c_ag.get(f"/api/v1/tickets/{tkt1['id']}", headers={"X-Organization-Id": org_a})
    ).status_code == 404
    assert (
        await c_ag.get("/api/v1/tickets?queue=unassigned", headers={"X-Organization-Id": org_a})
    ).status_code == 403
    assert (
        await c_ag.get("/api/v1/tickets/export", headers={"X-Organization-Id": org_a})
    ).status_code == 403

    # Assign tkt1 to Support Agent -> agent can now read it, post internal note & public reply
    assign_resp = await c_a.post(
        f"/api/v1/tickets/{tkt1['id']}/assign",
        json={"assigned_user_id": agent["user"]["id"], "reason": "Route to SAML specialist"},
        headers=_csrf_headers(c_a, org_id=org_a),
    )
    assert assign_resp.status_code == 200
    assert (
        await c_ag.get(f"/api/v1/tickets/{tkt1['id']}", headers={"X-Organization-Id": org_a})
    ).status_code == 200

    # Post internal note BEFORE first public reply -> FRT stays unset!
    note_resp = await c_ag.post(
        f"/api/v1/tickets/{tkt1['id']}/notes",
        json={"body": "Internal trace: IdP cert expired."},
        headers=_csrf_headers(c_ag, org_id=org_a),
    )
    assert note_resp.status_code == 201
    note_data = note_resp.json()
    assert note_data["visibility"] == "internal"
    assert note_data["counts_for_first_response"] is False
    assert note_data["delivery_status"] == "internal_only"

    # Analyst viewer lacks internal_note permission -> never sees internal note!
    c_vw: AsyncClient = viewer["client"]
    vw_detail = await c_vw.get(
        f"/api/v1/tickets/{tkt1['id']}", headers={"X-Organization-Id": org_a}
    )
    assert vw_detail.status_code == 200
    assert vw_detail.json()["ticket"]["first_response_at"] is None
    assert vw_detail.json()["comments"] == []
    # Viewer cannot post reply or internal note
    assert (
        await c_vw.post(
            f"/api/v1/tickets/{tkt1['id']}/comments",
            json={"body": "Blocked viewer reply"},
            headers=_csrf_headers(c_vw, org_id=org_a),
        )
    ).status_code == 403

    # Viewer lacks tickets.export -> 403; Owner/Manager CAN export CSV with formula safety!
    assert (
        await c_vw.get("/api/v1/tickets/export", headers={"X-Organization-Id": org_a})
    ).status_code == 403
    csv_resp = await c_a.get("/api/v1/tickets/export", headers={"X-Organization-Id": org_a})
    assert csv_resp.status_code == 200
    assert "'=cmd|' /C calc'!A0 SSO failure" in csv_resp.text
    assert "'=HYPERLINK(" in csv_resp.text


@pytest.mark.asyncio
async def test_conversation_linking_channel_delivery_sla_lifecycle_and_reopen(
    ticket_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        ticket_env, email="owner-sla@example.com", full_name="Owner SLA", org_name="Acme SLA"
    )
    client: AsyncClient = owner["client"]
    org_id = owner["organization_id"]

    # 1) Create Business Hours Calendar + Holiday + Active SLA Policy
    cal_resp = await client.post(
        "/api/v1/sla/calendars",
        json={
            "name": "US Support Hours",
            "timezone": "America/New_York",
            "is_default": True,
            "weekly_schedule": {
                "0": [{"start": "09:00", "end": "17:00"}],
                "1": [{"start": "09:00", "end": "17:00"}],
                "2": [{"start": "09:00", "end": "17:00"}],
                "3": [{"start": "09:00", "end": "17:00"}],
                "4": [{"start": "09:00", "end": "17:00"}],
                "5": [],
                "6": [],
            },
        },
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert cal_resp.status_code == 201, cal_resp.text
    cal_id = cal_resp.json()["id"]

    hol_resp = await client.post(
        f"/api/v1/sla/calendars/{cal_id}/holidays",
        json={"holiday_date": "2026-12-25", "name": "Christmas Day", "is_closed": True},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert hol_resp.status_code == 201

    pol_resp = await client.post(
        "/api/v1/sla/policies",
        json={
            "name": "High Priority SLA",
            "priority": "high",
            "first_response_minutes": 30,
            "resolution_minutes": 120,
            "warning_threshold_percent": 75,
            "timing_mode": "calendar_hours",
            "pause_on_pending": True,
            "pause_on_on_hold": True,
            "reopen_sla_mode": "restart_resolution",
            "calendar_id": cal_id,
        },
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert pol_resp.status_code == 201, pol_resp.text

    # Simulate SLA deadlines cleanly
    prev_resp = await client.post(
        "/api/v1/sla/preview",
        json={"priority": "high", "started_at": "2026-11-27T10:00:00Z"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert prev_resp.status_code == 200
    assert prev_resp.json()["matched_policy_name"] == "High Priority SLA"
    assert prev_resp.json()["first_response_due_at"].startswith("2026-11-27T10:30:00")

    # 2) Create two conversations for the same customer via Inbox API
    conv1_resp = await client.post(
        "/api/v1/conversations",
        json={
            "subject": "Billing double charge",
            "channel": "workspace_inbox",
            "initial_message": "Charged twice on invoice #99",
            "customer": {"display_name": "Claire Vance", "email": "claire@northstar.example.com"},
        },
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert conv1_resp.status_code == 201, conv1_resp.text
    conv1_id = conv1_resp.json()["conversation"]["id"]
    customer_id = conv1_resp.json()["conversation"]["customer"]["id"]

    conv2_resp = await client.post(
        "/api/v1/conversations",
        json={
            "subject": "Follow-up on invoice #99",
            "channel": "api_inbound",
            "initial_message": "Any update?",
            "customer_id": customer_id,
        },
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert conv2_resp.status_code == 201
    conv2_id = conv2_resp.json()["conversation"]["id"]

    # Convert Conv1 to Ticket -> reuses existing customer cleanly (never duplicates!)
    from_conv = await client.post(
        f"/api/v1/conversations/{conv1_id}/tickets",
        json={"priority": "high", "category": "billing"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert from_conv.status_code == 201, from_conv.text
    tkt_detail = from_conv.json()
    tkt_id = tkt_detail["ticket"]["id"]
    assert tkt_detail["ticket"]["customer"]["id"] == customer_id
    assert len(tkt_detail["sla_executions"]) == 2
    assert {c["clock_type"] for c in tkt_detail["sla_executions"]} == {
        "first_response",
        "resolution",
    }

    async with ticket_env["session_factory"]() as s:
        cust_count = await s.scalar(
            select(func.count(Customer.id)).where(
                Customer.organization_id == UUID(org_id),
                Customer.email == "claire@northstar.example.com",
            )
        )
        assert cust_count == 1

    # Link second conversation of same customer to same ticket
    link_resp = await client.post(
        f"/api/v1/tickets/{tkt_id}/links/conversations",
        json={"conversation_id": conv2_id, "link_type": "related"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert link_resp.status_code == 200
    assert len(link_resp.json()) == 2

    # List linked tickets from Inbox conversation endpoint
    conv_tickets = await client.get(
        f"/api/v1/conversations/{conv2_id}/tickets",
        headers={"X-Organization-Id": org_id},
    )
    assert conv_tickets.status_code == 200
    assert conv_tickets.json()[0]["id"] == tkt_id

    # 3) Public reply via workspace_inbox conversation -> delivered + FRT met
    pub_reply = await client.post(
        f"/api/v1/tickets/{tkt_id}/comments",
        json={"body": "We issued a refund for the duplicate invoice."},
        headers=_csrf_headers(client, org_id=org_id, idempotency_key="reply-idem-1"),
    )
    assert pub_reply.status_code == 201, pub_reply.text
    assert pub_reply.json()["delivery_status"] == "delivered"
    assert pub_reply.json()["counts_for_first_response"] is True

    # Standalone ticket without channel -> honest unavailable_no_channel delivery status
    standalone = await client.post(
        "/api/v1/tickets",
        json={
            "subject": "Standalone API incident",
            "description": "No conversation linked",
            "customer_id": customer_id,
            "priority": "high",
        },
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert standalone.status_code == 201
    st_id = standalone.json()["ticket"]["id"]
    st_reply = await client.post(
        f"/api/v1/tickets/{st_id}/comments",
        json={"body": "Public reply without linked channel"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert st_reply.status_code == 201
    assert st_reply.json()["delivery_status"] == "unavailable_no_channel"

    # 4) State transitions + SLA Pause/Resume + Stale version 409 + Resolve + Close + Reopen
    pend = await client.post(
        f"/api/v1/tickets/{tkt_id}/transition",
        json={"target_status": "pending", "reason": "Waiting on customer confirmation"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert pend.status_code == 200
    assert pend.json()["status"] == "pending"
    assert pend.json()["sla_summary_state"] == "paused"

    # Optimistic concurrency version mismatch -> 409
    stale = await client.patch(
        f"/api/v1/tickets/{tkt_id}",
        json={"subject": "Stale edit", "expected_version": 1},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert stale.status_code == 409

    # Resume back to open
    resumed = await client.post(
        f"/api/v1/tickets/{tkt_id}/transition",
        json={"target_status": "open", "reason": "Customer replied"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert resumed.status_code == 200
    assert resumed.json()["sla_summary_state"] in {"active", "warning"}

    # Resolve -> Close -> Verify linked conversation remains open -> Reopen preserving summary!
    resolved = await client.post(
        f"/api/v1/tickets/{tkt_id}/resolve",
        json={"resolution_summary": "Refund confirmed on gateway", "resolution_code": "refunded"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolution_summary"] == "Refund confirmed on gateway"

    closed = await client.post(
        f"/api/v1/tickets/{tkt_id}/close",
        json={"close_note": "Confirmed settled"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"

    # Invalid general transition while closed -> 409
    bad_tr = await client.post(
        f"/api/v1/tickets/{tkt_id}/transition",
        json={"target_status": "pending"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert bad_tr.status_code == 409

    # Linked conversation was NOT closed when ticket closed
    conv_check = await client.get(
        f"/api/v1/conversations/{conv1_id}", headers={"X-Organization-Id": org_id}
    )
    assert conv_check.status_code == 200
    assert conv_check.json()["conversation"]["status"] != "closed"

    reopened = await client.post(
        f"/api/v1/tickets/{tkt_id}/reopen",
        json={"reason": "Customer reported bank chargeback fee"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert reopened.status_code == 200
    re_data = reopened.json()
    assert re_data["status"] == "open"
    assert re_data["reopen_count"] == 1
    # Historical resolution preserved cleanly!
    assert re_data["resolution_summary"] == "Refund confirmed on gateway"
    assert re_data["resolved_at"] is not None

    detail_after = (
        await client.get(f"/api/v1/tickets/{tkt_id}", headers={"X-Organization-Id": org_id})
    ).json()
    res_cycles = [c for c in detail_after["sla_executions"] if c["clock_type"] == "resolution"]
    assert [c["cycle_number"] for c in sorted(res_cycles, key=lambda x: x["cycle_number"])] == [
        1,
        2,
    ]


@pytest.mark.asyncio
async def test_escalation_idempotency_retry_recovery_runtime_and_dashboard_metrics(
    ticket_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        ticket_env, email="owner-esc@example.com", full_name="Owner Esc", org_name="Acme ESC"
    )
    agent = await _invite_and_login_member(
        ticket_env,
        owner,
        email="agent-esc@example.com",
        full_name="Agent Esc",
        role_slug="support_agent",
    )
    client: AsyncClient = owner["client"]
    org_id = owner["organization_id"]

    # Create calendar + short calendar_hours SLA policy
    cal = (
        await client.post(
            "/api/v1/sla/calendars",
            json={
                "name": "24x7 Esc Calendar",
                "timezone": "UTC",
                "is_default": True,
                "weekly_schedule": {str(d): [{"start": "00:00", "end": "24:00"}] for d in range(7)},
            },
            headers=_csrf_headers(client, org_id=org_id),
        )
    ).json()
    await client.post(
        "/api/v1/sla/policies",
        json={
            "name": "Default Esc Policy",
            "first_response_minutes": 10,
            "resolution_minutes": 20,
            "timing_mode": "calendar_hours",
            "calendar_id": cal["id"],
        },
        headers=_csrf_headers(client, org_id=org_id),
    )

    # Create two escalation rules on SLA breach
    r1 = await client.post(
        "/api/v1/escalations/rules",
        json={
            "name": "Raise Breach Priority",
            "trigger_type": "sla_breach",
            "clock_type": "first_response",
            "action_type": "raise_priority",
            "target_priority": "urgent",
        },
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert r1.status_code == 201, r1.text

    r2 = await client.post(
        "/api/v1/escalations/rules",
        json={
            "name": "Notify On Resolution Breach",
            "trigger_type": "sla_breach",
            "clock_type": "resolution",
            "action_type": "record_notification",
        },
        headers=_csrf_headers(client, org_id=org_id),
    )
    assert r2.status_code == 201, r2.text

    # Create two tickets (one assigned to agent, one unassigned)
    t_assigned = (
        await client.post(
            "/api/v1/tickets",
            json={
                "subject": "Assigned SLA ticket",
                "description": "Will breach",
                "priority": "medium",
                "assigned_user_id": agent["user"]["id"],
                "customer": {"display_name": "Cust A", "email": "ca@esc.example.com"},
            },
            headers=_csrf_headers(client, org_id=org_id),
        )
    ).json()["ticket"]

    t_unassigned = (
        await client.post(
            "/api/v1/tickets",
            json={
                "subject": "Unassigned SLA ticket",
                "description": "Active warning check",
                "priority": "low",
                "customer": {"display_name": "Cust B", "email": "cb@esc.example.com"},
            },
            headers=_csrf_headers(client, org_id=org_id),
        )
    ).json()["ticket"]

    # Backdate t_assigned's first_response clock so it breaches cleanly
    now = datetime.now(UTC)
    async with ticket_env["session_factory"]() as s:
        clocks = list(
            (
                await s.scalars(
                    select(SlaExecutionRecord).where(
                        SlaExecutionRecord.ticket_id == UUID(t_assigned["id"])
                    )
                )
            ).all()
        )
        for c in clocks:
            if c.clock_type == "first_response":
                c.warning_at = now - timedelta(minutes=15)
                c.calculated_due_at = now - timedelta(minutes=5)
        # Put t_unassigned into warning window
        un_clocks = list(
            (
                await s.scalars(
                    select(SlaExecutionRecord).where(
                        SlaExecutionRecord.ticket_id == UUID(t_unassigned["id"])
                    )
                )
            ).all()
        )
        for c in un_clocks:
            if c.clock_type == "resolution":
                c.warning_at = now - timedelta(minutes=2)
                c.calculated_due_at = now + timedelta(minutes=30)
        await s.commit()

    # Run evaluation via API TWICE to confirm idempotency
    eval1 = await client.post(
        "/api/v1/escalations/evaluate", headers=_csrf_headers(client, org_id=org_id)
    )
    assert eval1.status_code == 200, eval1.text
    assert eval1.json()["breaches_detected"] == 1
    assert eval1.json()["warnings_triggered"] == 1
    assert eval1.json()["escalations_completed"] == 1

    eval2 = await client.post(
        "/api/v1/escalations/evaluate", headers=_csrf_headers(client, org_id=org_id)
    )
    assert eval2.status_code == 200
    assert eval2.json()["escalations_completed"] == 0

    # Confirm priority raised to urgent & only 1 EscalationExecution row exists
    updated_t = (
        await client.get(
            f"/api/v1/tickets/{t_assigned['id']}", headers={"X-Organization-Id": org_id}
        )
    ).json()["ticket"]
    assert updated_t["priority"] == "urgent"

    execs = (
        await client.get("/api/v1/escalations/executions", headers={"X-Organization-Id": org_id})
    ).json()
    assert execs["total"] == 1
    assert execs["items"][0]["status"] == "completed"

    # Test failing notification dispatcher -> stays failed + schedules retry -> succeeds when fixed
    class FlakyDispatcher:
        is_configured = True

        def __init__(self, should_fail: bool) -> None:
            self.should_fail = should_fail

        async def dispatch(self, **_kwargs: Any) -> NotificationDispatchResult:
            if self.should_fail:
                return NotificationDispatchResult(
                    status="failed", detail="Webhook 503 Service Unavailable"
                )
            return NotificationDispatchResult(status="delivered", detail="Webhook 200 OK")

    # Backdate t_assigned's resolution clock to breach cleanly for rule r2 (record_notification)
    async with ticket_env["session_factory"]() as s:
        res_clock = await s.scalar(
            select(SlaExecutionRecord).where(
                SlaExecutionRecord.ticket_id == UUID(t_assigned["id"]),
                SlaExecutionRecord.clock_type == "resolution",
            )
        )
        assert res_clock is not None
        res_clock.warning_at = now - timedelta(minutes=25)
        res_clock.calculated_due_at = now - timedelta(minutes=10)
        await s.commit()

    async with ticket_env["session_factory"]() as s:
        fail_run = await EscalationService(
            s, ticket_env["settings"], notification_dispatcher=FlakyDispatcher(True)
        ).evaluate_pending_slas_and_escalations(organization_id=UUID(org_id), now=now)
        assert fail_run.breaches_detected == 1
        assert fail_run.escalations_failed == 1
        assert fail_run.escalations_completed == 0

    # Immediately running again before next_retry_at skips cleanly
    async with ticket_env["session_factory"]() as s:
        skip_run = await EscalationService(
            s, ticket_env["settings"], notification_dispatcher=FlakyDispatcher(False)
        ).evaluate_pending_slas_and_escalations(
            organization_id=UUID(org_id), now=now + timedelta(seconds=10)
        )
        assert skip_run.escalations_retried == 0

    # Advance past retry backoff (2 minutes later) -> retries and completes!
    async with ticket_env["session_factory"]() as s:
        retry_run = await EscalationService(
            s, ticket_env["settings"], notification_dispatcher=FlakyDispatcher(False)
        ).evaluate_pending_slas_and_escalations(
            organization_id=UUID(org_id), now=now + timedelta(minutes=3)
        )
        assert retry_run.escalations_retried == 1
        assert retry_run.escalations_completed == 1

    # Honest runtime status check
    rt = await client.get("/api/v1/sla/runtime-status", headers={"X-Organization-Id": org_id})
    assert rt.status_code == 200
    assert rt.json()["notification_provider_configured"] is False
    assert rt.json()["worker_status"] in {"unavailable", "not_verified", "healthy"}

    # Dashboard Ticket + SLA Metrics reflect real tenant & RBAC scoped data
    owner_dash = (
        await client.get(
            "/api/v1/dashboard/metrics?period=7d", headers={"X-Organization-Id": org_id}
        )
    ).json()
    kpis_owner = {m["key"]: m for m in owner_dash["support_kpis"]}
    assert kpis_owner["tickets_created"]["data_status"] == "available"
    assert kpis_owner["tickets_created"]["value"] == 2
    assert kpis_owner["open_tickets"]["value"] == 2
    assert kpis_owner["sla_at_risk_tickets"]["value"] == 1
    assert kpis_owner["sla_breach_count"]["data_status"] == "available"
    assert kpis_owner["sla_breach_count"]["value"] == 2

    # Scoped agent sees ONLY their 1 assigned ticket in Dashboard metrics
    c_ag: AsyncClient = agent["client"]
    ag_dash = (
        await c_ag.get("/api/v1/dashboard/metrics?period=7d", headers={"X-Organization-Id": org_id})
    ).json()
    kpis_ag = {m["key"]: m for m in ag_dash["support_kpis"]}
    assert kpis_ag["tickets_created"]["value"] == 1
    assert kpis_ag["sla_at_risk_tickets"]["value"] == 0
