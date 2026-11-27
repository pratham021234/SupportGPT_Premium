"""Comprehensive test suite for Prompt 6: Inbox, Conversations, CRM, Realtime & Dashboard."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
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
from app.core.rbac import ALL_PLATFORM_PERMISSION_KEYS
from app.core.security import TenantContext
from app.db import redis as redis_mod
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.platform_rbac import PlatformRole, PlatformRoleAssignment
from app.models.user import User
from app.services import email_service
from app.services.email_service import EmailDeliveryResult
from app.services.rbac_seed import ensure_rbac_seeded
from app.services.realtime_broker import inbox_realtime_broker

ORIGIN_HEADER = "http://localhost:3000"


class MailRecorder:
    """In-memory transactional email capturer for registration and invite flows."""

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
        raise AssertionError("Verification token not found in email body.")


class FakePubSub:
    """In-memory mock Redis PubSub subscriber."""

    def __init__(self) -> None:
        self.subscribed: list[str] = []
        self.closed = False

    async def subscribe(self, channel: str) -> None:
        self.subscribed.append(channel)

    async def listen(self) -> AsyncIterator[dict[str, Any]]:
        if False:
            yield {}

    async def unsubscribe(self, channel: str) -> None:
        if channel in self.subscribed:
            self.subscribed.remove(channel)

    async def aclose(self) -> None:
        self.closed = True


class FakePipeline:
    """In-memory async Redis pipeline stub."""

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
    """Async Redis stub verifying caching, pub/sub publish, and invalidation."""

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

    async def setex(self, key: str, _ttl: int, value: str) -> bool:
        self.store[key] = value
        return True

    async def incr(self, key: str) -> int:
        current = int(self.store.get(key, "0")) + 1
        self.store[key] = str(current)
        return current

    async def expire(self, key: str, _ttl: int) -> bool:
        return key in self.store

    async def delete(self, *keys: str) -> int:
        deleted = 0
        for key in keys:
            if key in self.store:
                del self.store[key]
                deleted += 1
        return deleted

    def pipeline(self) -> FakePipeline:
        return FakePipeline(self)

    async def publish(self, channel: str, message: str) -> int:
        self.published.append((channel, message))
        return 1

    def pubsub(self) -> FakePubSub:
        return FakePubSub()


@pytest.fixture
async def inbox_env(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[dict[str, Any]]:
    """Isolated FastAPI app with seeded SQLite in-memory database and fake Redis."""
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
        SECRET_KEY="test-only-inbox-crm-secret-key-at-least-thirty-two-chars",
        FRONTEND_PUBLIC_URL=ORIGIN_HEADER,
        CORS_ORIGINS=[ORIGIN_HEADER],
        TRUSTED_ORIGINS=[ORIGIN_HEADER],
        REDIS_URL="redis://localhost:6379/0",
        REGISTER_RATE_LIMIT_MAX_REQUESTS=30,
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=30,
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
        "client": _new_client(),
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
    invite_token = recorder.last_token()

    member_client: AsyncClient = env["new_client"]()
    accept = await member_client.post(
        "/api/v1/invitations/accept-new-user",
        json={
            "token": invite_token,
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
async def test_customer_crm_identity_resolution_export_and_agent_scoping(
    inbox_env: dict[str, Any],
) -> None:
    owner_a = await _register_owner(
        inbox_env, email="owner-crm-a@example.com", full_name="Owner A", org_name="Acme CRM"
    )
    owner_b = await _register_owner(
        inbox_env, email="owner-crm-b@example.com", full_name="Owner B", org_name="Beta CRM"
    )
    agent1 = await _invite_and_login_member(
        inbox_env,
        owner_a,
        email="agent1-crm@example.com",
        full_name="Agent One",
        role_slug="support_agent",
    )

    c_owner_a: AsyncClient = owner_a["client"]
    org_a = owner_a["organization_id"]

    # 1. Create identified customer with normalized uppercase email and custom metadata
    create_cust = await c_owner_a.post(
        "/api/v1/customers",
        json={
            "display_name": "Elena Vance",
            "email": "ELENA@EXAMPLE.COM",
            "phone": "+1-555-0101",
            "external_id": "crm_elena_1",
            "company_name": "Northstar Logistics",
            "custom_attributes": {"plan": "enterprise", "region": "us-west"},
        },
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert create_cust.status_code == 201, create_cust.text
    elena = create_cust.json()
    assert elena["email"] == "elena@example.com"
    assert elena["is_anonymous"] is False
    assert elena["custom_attributes"]["plan"] == "enterprise"

    # 2. Protected attribute keys are strictly rejected
    bad_attr = await c_owner_a.post(
        "/api/v1/customers",
        json={
            "display_name": "Spoof Attempt",
            "email": "spoof@example.com",
            "custom_attributes": {"organization_id": "forged"},
        },
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert bad_attr.status_code == 422

    # 3. Safe email resolution (no duplicate row) vs 409 conflict on mismatched external_id
    resolved_same = await c_owner_a.post(
        "/api/v1/customers",
        json={"display_name": "Elena Vance Again", "email": "elena@example.com"},
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert resolved_same.status_code == 201
    assert resolved_same.json()["id"] == elena["id"]

    conflict_ext = await c_owner_a.post(
        "/api/v1/customers",
        json={
            "display_name": "Wrong Merge Attempt",
            "email": "elena@example.com",
            "external_id": "conflicting_ext_id",
        },
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert conflict_ext.status_code == 409

    # 4. Same email in Org B is completely independent
    other_org_same_email = await owner_b["client"].post(
        "/api/v1/customers",
        json={"display_name": "Elena In Beta", "email": "elena@example.com"},
        headers=_csrf_headers(owner_b["client"], org_id=owner_b["organization_id"]),
    )
    assert other_org_same_email.status_code == 201

    # 5. Anonymous visitor creation & formula-injection test record
    anon = await c_owner_a.post(
        "/api/v1/customers",
        json={"display_name": "=CMD|'/C calc'!A0", "is_anonymous": True},
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert anon.status_code == 201
    anon_data = anon.json()
    assert anon_data["is_anonymous"] is True

    # 6. Update profile with optimistic concurrency & verify timeline activity log
    patch_res = await c_owner_a.patch(
        f"/api/v1/customers/{elena['id']}",
        json={"company_name": "Northstar Global", "expected_version": elena["version"]},
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert patch_res.status_code == 200, patch_res.text
    assert patch_res.json()["version"] == elena["version"] + 1

    stale_patch = await c_owner_a.patch(
        f"/api/v1/customers/{elena['id']}",
        json={"company_name": "Stale", "expected_version": 1},
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert stale_patch.status_code == 409

    act = await c_owner_a.get(
        f"/api/v1/customers/{elena['id']}/activity",
        headers={"X-Organization-Id": org_a},
    )
    assert act.status_code == 200
    event_types = [e["event_type"] for e in act.json()["items"]]
    assert "customer.profile_updated" in event_types

    # 7. Support Agent without customers.read_all only sees customers of assigned conversations
    c_agent: AsyncClient = agent1["client"]
    agent_list_empty = await c_agent.get("/api/v1/customers", headers={"X-Organization-Id": org_a})
    assert agent_list_empty.status_code == 200
    assert agent_list_empty.json()["total"] == 0

    agent_direct_blocked = await c_agent.get(
        f"/api/v1/customers/{elena['id']}", headers={"X-Organization-Id": org_a}
    )
    assert agent_direct_blocked.status_code == 404

    # Assign a conversation for Elena to agent1 -> now agent1 can view Elena, still not anon
    conv = await c_owner_a.post(
        "/api/v1/conversations",
        json={
            "customer_id": elena["id"],
            "subject": "Enterprise SLA review",
            "assigned_user_id": agent1["user"]["id"],
            "initial_message": "Can we review billing schedule?",
        },
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert conv.status_code == 201, conv.text

    agent_list_now = await c_agent.get("/api/v1/customers", headers={"X-Organization-Id": org_a})
    assert agent_list_now.status_code == 200
    assert [c["id"] for c in agent_list_now.json()["items"]] == [elena["id"]]
    assert (
        await c_agent.get(
            f"/api/v1/customers/{anon_data['id']}", headers={"X-Organization-Id": org_a}
        )
    ).status_code == 404

    # 8. Export permission enforcement and CSV formula-injection escaping
    agent_export = await c_agent.get(
        "/api/v1/customers/export", headers={"X-Organization-Id": org_a}
    )
    assert agent_export.status_code == 403

    owner_export = await c_owner_a.get(
        "/api/v1/customers/export", headers={"X-Organization-Id": org_a}
    )
    assert owner_export.status_code == 200
    assert "text/csv" in owner_export.headers["content-type"]
    assert "'=CMD|'/C calc'!A0" in owner_export.text


@pytest.mark.asyncio
async def test_conversation_lifecycle_sequencing_idempotency_internal_notes_and_channels(
    inbox_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        inbox_env, email="owner-conv@example.com", full_name="Conv Owner", org_name="Flow Org"
    )
    org_b = await _register_owner(
        inbox_env, email="owner-orgb@example.com", full_name="Other Owner", org_name="Second Org"
    )
    agent = await _invite_and_login_member(
        inbox_env,
        owner,
        email="agent-conv@example.com",
        full_name="Agent Sam",
        role_slug="support_agent",
    )
    viewer = await _invite_and_login_member(
        inbox_env,
        owner,
        email="viewer-conv@example.com",
        full_name="Analyst Val",
        role_slug="analyst_viewer",
    )

    org_id = owner["organization_id"]
    c_owner: AsyncClient = owner["client"]
    c_agent: AsyncClient = agent["client"]
    c_viewer: AsyncClient = viewer["client"]

    # 1. Channels filter metadata honestly exposes operational adapters only
    filt_resp = await c_owner.get(
        "/api/v1/conversations/filters", headers={"X-Organization-Id": org_id}
    )
    assert filt_resp.status_code == 200
    channels_by_key = {ch["key"]: ch for ch in filt_resp.json()["channels"]}
    assert channels_by_key["workspace_inbox"]["operational"] is True
    assert channels_by_key["api_inbound"]["operational"] is True
    for planned_key in ("web_widget", "email", "whatsapp", "slack"):
        assert planned_key not in channels_by_key

    # Calling unimplemented planned channel inbound fails transparently (never fakes acceptance)
    planned_res = await c_owner.post(
        "/api/v1/channels/whatsapp/inbound",
        json={"body": "Hello from WhatsApp"},
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert planned_res.status_code >= 400

    # 2. Create first conversation in Org A -> CONV-0001, and independently CONV-0001 in Org B
    conv1_res = await c_owner.post(
        "/api/v1/conversations",
        json={
            "customer": {"display_name": "Marcus Chen", "email": "marcus@example.com"},
            "subject": "SSO certificate rotation",
            "priority": "high",
            "assigned_user_id": agent["user"]["id"],
            "initial_message": "Our IdP metadata rotated today and login broke.",
        },
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert conv1_res.status_code == 201, conv1_res.text
    conv1 = conv1_res.json()["conversation"]
    assert conv1["reference_code"] == "CONV-0001"
    assert conv1["first_customer_message_at"] is not None
    assert conv1["first_human_response_at"] is None
    assert conv1["human_participated"] is False

    conv_orgb = await org_b["client"].post(
        "/api/v1/conversations",
        json={
            "customer": {"display_name": "Other Org Customer", "email": "other@example.com"},
            "initial_message": "First in Org B",
        },
        headers=_csrf_headers(org_b["client"], org_id=org_b["organization_id"]),
    )
    assert conv_orgb.status_code == 201
    assert conv_orgb.json()["conversation"]["reference_code"] == "CONV-0001"

    # 3. Inbound API adapter creates/reuses customer and threads into CONV-0002 with idempotency
    inbound_1 = await c_owner.post(
        "/api/v1/channels/api_inbound/inbound",
        json={
            "external_thread_id": "ext-thr-900",
            "external_message_id": "ext-msg-1",
            "subject": "Webhook retries failing",
            "body": "Receiving 502 from webhook endpoint.",
            "customer_external_id": "cust_ext_900",
            "customer_name": "Priya Patel",
            "customer_email": "priya@example.com",
        },
        headers=_csrf_headers(c_owner, org_id=org_id, idempotency_key="inbound-key-1"),
    )
    assert inbound_1.status_code == 201, inbound_1.text
    conv2 = inbound_1.json()["conversation"]
    assert conv2["reference_code"] == "CONV-0002"
    assert conv2["channel"] == "api_inbound"

    # Retrying identical idempotency_key returns existing conversation cleanly without duplicates
    inbound_dup = await c_owner.post(
        "/api/v1/channels/api_inbound/inbound",
        json={
            "external_thread_id": "ext-thr-900",
            "external_message_id": "ext-msg-1",
            "subject": "Webhook retries failing",
            "body": "Receiving 502 from webhook endpoint.",
            "customer_external_id": "cust_ext_900",
            "customer_name": "Priya Patel",
            "customer_email": "priya@example.com",
        },
        headers=_csrf_headers(c_owner, org_id=org_id, idempotency_key="inbound-key-1"),
    )
    assert inbound_dup.status_code in (200, 201)
    assert inbound_dup.json()["conversation"]["id"] == conv2["id"]
    assert inbound_dup.json()["messages_total"] == 1

    # 4. Internal notes MUST NOT set first_human_response_at or expose to analyst_viewer
    note_res = await c_agent.post(
        f"/api/v1/conversations/{conv1['id']}/notes",
        json={"body": "Internal billing check: account has valid SAML entitlement."},
        headers=_csrf_headers(c_agent, org_id=org_id, idempotency_key="note-1"),
    )
    assert note_res.status_code == 201, note_res.text
    assert note_res.json()["visibility"] == "internal"

    # Duplicate internal note with same idempotency_key returns existing note cleanly
    note_dup = await c_agent.post(
        f"/api/v1/conversations/{conv1['id']}/notes",
        json={"body": "Internal billing check: account has valid SAML entitlement."},
        headers=_csrf_headers(c_agent, org_id=org_id, idempotency_key="note-1"),
    )
    assert note_dup.json()["id"] == note_res.json()["id"]

    # After internal note: first_human_response_at MUST STILL BE None!
    detail_after_note = await c_agent.get(
        f"/api/v1/conversations/{conv1['id']}", headers={"X-Organization-Id": org_id}
    )
    assert detail_after_note.status_code == 200
    assert detail_after_note.json()["conversation"]["first_human_response_at"] is None
    assert detail_after_note.json()["conversation"]["human_participated"] is False
    assert any(m["visibility"] == "internal" for m in detail_after_note.json()["messages"])

    # analyst_viewer lacks conversations.internal_note and MUST NOT see internal notes
    viewer_detail = await c_viewer.get(
        f"/api/v1/conversations/{conv1['id']}", headers={"X-Organization-Id": org_id}
    )
    assert viewer_detail.status_code == 200
    assert all(m["visibility"] == "public" for m in viewer_detail.json()["messages"])
    viewer_msgs = await c_viewer.get(
        f"/api/v1/conversations/{conv1['id']}/messages", headers={"X-Organization-Id": org_id}
    )
    assert viewer_msgs.status_code == 200
    assert all(m["visibility"] == "public" for m in viewer_msgs.json()["items"])
    # Viewer cannot post internal note either
    assert (
        await c_viewer.post(
            f"/api/v1/conversations/{conv1['id']}/notes",
            json={"body": "Not allowed"},
            headers=_csrf_headers(c_viewer, org_id=org_id),
        )
    ).status_code == 403

    # 5. Public agent reply sets first_human_response_at & human_participated=True
    reply_res = await c_agent.post(
        f"/api/v1/conversations/{conv1['id']}/messages",
        json={"body": "Hi Marcus, please upload the refreshed XML certificate."},
        headers=_csrf_headers(c_agent, org_id=org_id, idempotency_key="reply-1"),
    )
    assert reply_res.status_code == 201, reply_res.text
    assert reply_res.json()["visibility"] == "public"
    assert reply_res.json()["sender_type"] == "agent"

    detail_after_reply = await c_agent.get(
        f"/api/v1/conversations/{conv1['id']}", headers={"X-Organization-Id": org_id}
    )
    conv1_updated = detail_after_reply.json()["conversation"]
    assert conv1_updated["first_human_response_at"] is not None
    assert conv1_updated["human_participated"] is True

    # 6. Resolution rules: ai_verified MUST fail when human participated or AI never participated
    bad_ai_resolve = await c_agent.post(
        f"/api/v1/conversations/{conv1['id']}/resolve",
        json={"resolution_type": "ai_verified"},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert bad_ai_resolve.status_code >= 400

    # Valid human resolution + reopen + escalate workflow
    human_res = await c_agent.post(
        f"/api/v1/conversations/{conv1['id']}/resolve",
        json={"resolution_type": "human_resolved", "resolution_note": "Certificate updated."},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert human_res.status_code == 200
    assert human_res.json()["conversation"]["status"] == "resolved"
    assert human_res.json()["conversation"]["resolution_type"] == "human_resolved"

    # Reopen returns to open status
    reopen_res = await c_agent.post(
        f"/api/v1/conversations/{conv1['id']}/reopen",
        json={"reason": "Customer saw another edge case."},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert reopen_res.status_code == 200
    assert reopen_res.json()["conversation"]["status"] == "open"
    assert reopen_res.json()["conversation"]["reopened_at"] is not None

    # Escalate marks is_escalated=True and raises priority
    esc_res = await c_agent.post(
        f"/api/v1/conversations/{conv1['id']}/escalate",
        json={"reason": "Needs Tier 2 SSO engineer", "priority": "urgent"},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert esc_res.status_code == 200
    assert esc_res.json()["conversation"]["is_escalated"] is True
    assert esc_res.json()["conversation"]["priority"] == "urgent"


@pytest.mark.asyncio
async def test_assignments_tags_optimistic_concurrency_and_tenant_agent_isolation(
    inbox_env: dict[str, Any],
) -> None:
    owner_a = await _register_owner(
        inbox_env, email="owner-iso-a@example.com", full_name="Owner A", org_name="Org Alpha"
    )
    owner_b = await _register_owner(
        inbox_env, email="owner-iso-b@example.com", full_name="Owner B", org_name="Org Beta"
    )
    agent1 = await _invite_and_login_member(
        inbox_env,
        owner_a,
        email="agent1-iso@example.com",
        full_name="Agent 1",
        role_slug="support_agent",
    )
    agent2 = await _invite_and_login_member(
        inbox_env,
        owner_a,
        email="agent2-iso@example.com",
        full_name="Agent 2",
        role_slug="support_agent",
    )

    org_a = owner_a["organization_id"]
    c_owner_a: AsyncClient = owner_a["client"]

    # Create unassigned thread and assigned-to-agent1 thread
    unassigned_res = await c_owner_a.post(
        "/api/v1/conversations",
        json={
            "customer": {"display_name": "Unassigned User", "email": "unassigned@example.com"},
            "subject": "General question",
            "initial_message": "Where are invoices?",
        },
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    unassigned_id = unassigned_res.json()["conversation"]["id"]

    assigned_res = await c_owner_a.post(
        "/api/v1/conversations",
        json={
            "customer": {"display_name": "Agent 1 Customer", "email": "a1cust@example.com"},
            "subject": "API Key issue",
            "assigned_user_id": agent1["user"]["id"],
            "initial_message": "Key expired early.",
        },
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assigned_conv = assigned_res.json()["conversation"]
    assigned_id = assigned_conv["id"]

    # Cross-tenant isolation: Org B owner cannot view Org A conversation -> 404
    assert (
        await owner_b["client"].get(
            f"/api/v1/conversations/{assigned_id}",
            headers={"X-Organization-Id": owner_b["organization_id"]},
        )
    ).status_code == 404

    # Cross-tenant header forgery returns 403
    assert (
        await owner_b["client"].get("/api/v1/conversations", headers={"X-Organization-Id": org_a})
    ).status_code == 403

    # Resource-level Agent scoping:
    # Agent 1 sees assigned_id only; unassigned & agent2 cannot see assigned_id
    a1_list = await agent1["client"].get(
        "/api/v1/conversations", headers={"X-Organization-Id": org_a}
    )
    assert [c["id"] for c in a1_list.json()["items"]] == [assigned_id]
    assert (
        await agent1["client"].get(
            f"/api/v1/conversations/{unassigned_id}", headers={"X-Organization-Id": org_a}
        )
    ).status_code == 404
    assert (
        await agent2["client"].get(
            f"/api/v1/conversations/{assigned_id}", headers={"X-Organization-Id": org_a}
        )
    ).status_code == 404

    # Platform Super Admin without org membership cannot read Org A conversations
    async with inbox_env["session_factory"]() as session:
        sa_user = User(
            email="superadmin-inbox@example.com",
            full_name="Platform SuperAdmin",
            password_hash=hash_password("SuperPass!123"),
            is_email_verified=True,
            status="active",
        )
        session.add(sa_user)
        await session.flush()
        sa_role = await session.scalar(
            select(PlatformRole).where(PlatformRole.slug == "platform_super_admin")
        )
        if sa_role is None:
            sa_role = PlatformRole(
                slug="platform_super_admin",
                name="Platform Super Admin",
                description="Platform admin",
                is_system=True,
            )
            session.add(sa_role)
            await session.flush()
        session.add(
            PlatformRoleAssignment(
                user_id=sa_user.id,
                platform_role_id=sa_role.id,
            )
        )
        assert len(ALL_PLATFORM_PERMISSION_KEYS) > 0
        await session.commit()

    sa_client: AsyncClient = inbox_env["new_client"]()
    sa_login = await sa_client.post(
        "/api/v1/auth/login",
        json={"email": "superadmin-inbox@example.com", "password": "SuperPass!123"},
        headers={"Origin": ORIGIN_HEADER},
    )
    assert sa_login.status_code == 200
    assert (
        await sa_client.get("/api/v1/conversations", headers={"X-Organization-Id": org_a})
    ).status_code == 403

    # Reassignment, unassignment history & optimistic concurrency
    # Stale version rejected
    stale_assign = await c_owner_a.post(
        f"/api/v1/conversations/{assigned_id}/assign",
        json={"assigned_user_id": agent2["user"]["id"], "expected_version": 99},
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert stale_assign.status_code == 409

    # Valid reassign -> agent 2 now sees it, agent 1 no longer sees it
    reassign = await c_owner_a.post(
        f"/api/v1/conversations/{assigned_id}/assign",
        json={"assigned_user_id": agent2["user"]["id"], "reason": "Timezone handoff"},
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert reassign.status_code == 200
    assert reassign.json()["conversation"]["assigned_user"]["id"] == agent2["user"]["id"]

    a2_list = await agent2["client"].get(
        "/api/v1/conversations", headers={"X-Organization-Id": org_a}
    )
    assert [c["id"] for c in a2_list.json()["items"]] == [assigned_id]
    assert (
        await agent1["client"].get(
            f"/api/v1/conversations/{assigned_id}", headers={"X-Organization-Id": org_a}
        )
    ).status_code == 404

    hist = await c_owner_a.get(
        f"/api/v1/conversations/{assigned_id}/assignment-history",
        headers={"X-Organization-Id": org_a},
    )
    assert hist.status_code == 200
    actions = [h["action"] for h in hist.json()["items"]]
    assert "assign" in actions and "reassign" in actions

    # Tags CRUD, attach, filter & remove
    tag_resp = await c_owner_a.post(
        "/api/v1/conversation-tags",
        json={"name": "VIP Billing", "color": "#2563eb", "description": "Priority billing tier"},
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    assert tag_resp.status_code == 201
    tag_id = tag_resp.json()["id"]

    await c_owner_a.post(
        f"/api/v1/conversations/{assigned_id}/tags",
        json={"tag_ids": [tag_id]},
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    tagged_list = await c_owner_a.get(
        f"/api/v1/conversations?tag_id={tag_id}",
        headers={"X-Organization-Id": org_a},
    )
    assert [c["id"] for c in tagged_list.json()["items"]] == [assigned_id]

    await c_owner_a.delete(
        f"/api/v1/conversations/{assigned_id}/tags/{tag_id}",
        headers=_csrf_headers(c_owner_a, org_id=org_a),
    )
    queues = await c_owner_a.get(
        "/api/v1/conversations/queues", headers={"X-Organization-Id": org_a}
    )
    qmap = {q["key"]: q["count"] for q in queues.json()["queues"]}
    assert qmap["all"] == 2
    assert qmap["unassigned"] == 1


@pytest.mark.asyncio
async def test_realtime_status_rbac_event_authorization_and_sse_stream(
    inbox_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        inbox_env, email="owner-rt@example.com", full_name="RT Owner", org_name="Realtime Org"
    )
    agent1 = await _invite_and_login_member(
        inbox_env,
        owner,
        email="agent1-rt@example.com",
        full_name="RT Agent 1",
        role_slug="support_agent",
    )
    agent2 = await _invite_and_login_member(
        inbox_env,
        owner,
        email="agent2-rt@example.com",
        full_name="RT Agent 2",
        role_slug="support_agent",
    )
    viewer = await _invite_and_login_member(
        inbox_env,
        owner,
        email="viewer-rt@example.com",
        full_name="RT Viewer",
        role_slug="analyst_viewer",
    )

    org_id = owner["organization_id"]
    c_owner: AsyncClient = owner["client"]

    # 1. Status endpoint truthfully reports Redis Pub/Sub readiness
    status_res = await c_owner.get(
        f"/api/v1/realtime/status?organization_id={org_id}",
    )
    assert status_res.status_code == 200
    assert status_res.json()["sse_enabled"] is True
    assert status_res.json()["transport"] == "sse_redis_pubsub"

    # Create conversation assigned to agent1
    conv_res = await c_owner.post(
        "/api/v1/conversations",
        json={
            "customer": {"display_name": "SSE Customer", "email": "sse@example.com"},
            "assigned_user_id": agent1["user"]["id"],
            "initial_message": "Initial SSE check",
        },
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    conv_id = conv_res.json()["conversation"]["id"]

    # 2. Direct RBAC event authorization filtering: internal notes & agent scope
    public_event = inbox_realtime_broker.build_event(
        event_type="message.created",
        organization_id=UUID(org_id),
        conversation_id=UUID(conv_id),
        visibility="public",
        payload={"conversation_id": conv_id},
    )
    internal_event = inbox_realtime_broker.build_event(
        event_type="message.created",
        organization_id=UUID(org_id),
        conversation_id=UUID(conv_id),
        visibility="internal",
        payload={"conversation_id": conv_id},
    )

    async with inbox_env["session_factory"]() as db:
        owner_tenant = TenantContext(
            organization_id=UUID(org_id),
            actor_id=UUID(owner["user"]["id"]),
            roles=("owner",),
            permissions=frozenset(owner["user"]["memberships"][0]["effective_permissions"]),
        )
        agent1_tenant = TenantContext(
            organization_id=UUID(org_id),
            actor_id=UUID(agent1["user"]["id"]),
            roles=("support_agent",),
            permissions=frozenset(
                next(m for m in agent1["user"]["memberships"] if m["id"] == org_id)[
                    "effective_permissions"
                ]
            ),
        )
        agent2_tenant = TenantContext(
            organization_id=UUID(org_id),
            actor_id=UUID(agent2["user"]["id"]),
            roles=("support_agent",),
            permissions=agent1_tenant.permissions,
        )
        viewer_tenant = TenantContext(
            organization_id=UUID(org_id),
            actor_id=UUID(viewer["user"]["id"]),
            roles=("analyst_viewer",),
            permissions=frozenset(
                next(m for m in viewer["user"]["memberships"] if m["id"] == org_id)[
                    "effective_permissions"
                ]
            ),
        )

        assert await inbox_realtime_broker.is_event_authorized(
            db=db, tenant=owner_tenant, event=internal_event
        )
        assert await inbox_realtime_broker.is_event_authorized(
            db=db, tenant=agent1_tenant, event=internal_event
        )
        # Agent 2 is NOT assigned to conv_id -> blocked from both public & internal SSE frames
        assert not await inbox_realtime_broker.is_event_authorized(
            db=db, tenant=agent2_tenant, event=public_event
        )
        # Viewer sees public events, NEVER internal note events
        assert await inbox_realtime_broker.is_event_authorized(
            db=db, tenant=viewer_tenant, event=public_event
        )
        assert not await inbox_realtime_broker.is_event_authorized(
            db=db, tenant=viewer_tenant, event=internal_event
        )

    # 3. Live SSE HTTP stream receives connected frame + authorized published event
    connected_event = asyncio.Event()
    orig_stream = inbox_realtime_broker.stream_authorized_events

    async def _wrapped_stream(*args: Any, **kwargs: Any) -> AsyncIterator[str]:
        async for frame in orig_stream(*args, **kwargs):
            if "event: connected" in frame:
                connected_event.set()
            yield frame

    async def _publish_when_subscribed() -> None:
        await asyncio.wait_for(connected_event.wait(), timeout=5.0)
        await inbox_realtime_broker.publish(event=public_event, settings=inbox_env["settings"])

    inbox_realtime_broker.stream_authorized_events = _wrapped_stream  # type: ignore[method-assign]
    try:
        pub_task = asyncio.create_task(_publish_when_subscribed())
        chunks: list[str] = []
        async with c_owner.stream(
            "GET",
            f"/api/v1/realtime/inbox/events?organization_id={org_id}&max_events=1&heartbeat_seconds=2",
        ) as stream_resp:
            assert stream_resp.status_code == 200
            async for chunk in stream_resp.aiter_text():
                chunks.append(chunk)
        await pub_task
    finally:
        inbox_realtime_broker.stream_authorized_events = orig_stream  # type: ignore[method-assign]
    joined = "".join(chunks)
    assert "event: connected" in joined
    assert "event: message.created" in joined
    assert conv_id in joined
    assert len(inbox_env["redis"].published) >= 1


@pytest.mark.asyncio
async def test_dashboard_metrics_activation_and_cache_invalidation(
    inbox_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        inbox_env, email="owner-dash6@example.com", full_name="Dash Owner", org_name="Metrics Org"
    )
    org_id = owner["organization_id"]
    client: AsyncClient = owner["client"]
    fake_redis: FakeAsyncRedis = inbox_env["redis"]

    # 1. Empty org preserves Prompt 5 "unavailable" status cleanly
    empty_ov = await client.get(
        "/api/v1/dashboard/overview?period=30d", headers={"X-Organization-Id": org_id}
    )
    assert empty_ov.status_code == 200
    empty_kpis = {k["key"]: k for k in empty_ov.json()["support_kpis"]}
    assert empty_kpis["total_conversations"]["data_status"] == "unavailable"
    assert empty_ov.json()["trends"]["support_conversations_available"] is False
    assert empty_ov.json()["team_workload"]["inbox_operational"] is False
    assert any(f"dashboard:v1:{org_id}:v0:" in k for k in fake_redis.store)

    # 2. Create 2 conversations: one human reply + resolved + escalated; one open api_inbound
    c1 = await client.post(
        "/api/v1/conversations",
        json={
            "customer": {"display_name": "Customer One", "email": "c1@example.com"},
            "subject": "Broken export",
            "assigned_user_id": owner["user"]["id"],
            "initial_message": "CSV download fails.",
        },
        headers=_csrf_headers(client, org_id=org_id),
    )
    c1_id = c1.json()["conversation"]["id"]

    # Creating conversation MUST invalidate dashboard Redis cache epoch cleanly
    assert int(fake_redis.store.get(f"dashboard:v1:orgver:{org_id}", "0")) >= 1

    # Internal note should NOT populate first_human_response_at
    await client.post(
        f"/api/v1/conversations/{c1_id}/notes",
        json={"body": "Investigating locally"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    # Real public agent reply populates first_human_response_at
    await client.post(
        f"/api/v1/conversations/{c1_id}/messages",
        json={"body": "Fixed your export encoding."},
        headers=_csrf_headers(client, org_id=org_id),
    )
    await client.post(
        f"/api/v1/conversations/{c1_id}/escalate",
        json={"reason": "Logged root bug for eng review"},
        headers=_csrf_headers(client, org_id=org_id),
    )
    await client.post(
        f"/api/v1/conversations/{c1_id}/resolve",
        json={"resolution_type": "human_resolved"},
        headers=_csrf_headers(client, org_id=org_id),
    )

    await client.post(
        "/api/v1/channels/api_inbound/inbound",
        json={
            "external_thread_id": "t-open-2",
            "subject": "API rate check",
            "body": "What is my burst limit?",
            "customer_email": "c2@example.com",
            "customer_name": "Customer Two",
        },
        headers=_csrf_headers(client, org_id=org_id),
    )

    # 3. Dashboard overview activates support KPIs while keeping CSAT/SLA unavailable
    live_ov = await client.get(
        "/api/v1/dashboard/overview?period=30d&refresh=true",
        headers={"X-Organization-Id": org_id},
    )
    assert live_ov.status_code == 200, live_ov.text
    ov = live_ov.json()
    kpis = {k["key"]: k for k in ov["support_kpis"]}
    assert kpis["total_conversations"]["data_status"] == "available"
    assert kpis["total_conversations"]["value"] == 2
    assert kpis["open_conversations"]["value"] == 1
    assert kpis["human_resolved_conversations"]["value"] == 1
    assert kpis["ai_resolved_conversations"]["value"] == 0
    assert kpis["human_escalated_conversations"]["value"] == 1
    assert kpis["avg_first_response_seconds"]["data_status"] == "available"
    assert kpis["avg_first_response_seconds"]["value"] is not None
    assert kpis["resolution_rate"]["value"] == 50.0
    # CSAT and SLA remain strictly honest unavailable until Prompt 7+
    assert kpis["csat_score"]["data_status"] == "unavailable"
    assert kpis["sla_breach_count"]["data_status"] == "unavailable"

    assert ov["trends"]["support_conversations_available"] is True
    assert ov["trends"]["channel_distribution"] == {"workspace_inbox": 1, "api_inbound": 1}
    assert ov["team_workload"]["inbox_operational"] is True
    assert ov["team_workload"]["unassigned_conversations_count"] == 1
