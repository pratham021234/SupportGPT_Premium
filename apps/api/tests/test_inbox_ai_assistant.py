"""Prompt 9 integration tests: AI-Assisted Inbox, Unread State, Filters & Ticket Sync."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.core.security import TenantContext
from app.db import redis as redis_mod
from app.db.base import Base
from app.db.session import get_db
from app.integrations.ai.base import AIMessage, AIResponse
from app.integrations.ai.embeddings import EmbeddingBatchResult
from app.integrations.ai.llm import LLMExecutionError
from app.integrations.vector.qdrant_store import QdrantVectorStore
from app.main import create_app
from app.models.dashboard_events import AIExecutionEvent
from app.models.inbox import ConversationAIDraft
from app.repositories.rbac_repository import RbacRepository
from app.services import conversation_ai_service, email_service, retrieval_service
from app.services.authorization_service import AuthorizationService
from app.services.conversation_ai_service import ai_suggest_rate_limiter
from app.services.email_service import EmailDeliveryResult
from app.services.knowledge_service import KnowledgeService
from app.services.rbac_seed import ensure_rbac_seeded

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
        self._data: dict[str, str] = {}

    async def ping(self) -> bool:
        return True

    async def get(self, key: str) -> str | None:
        return self._data.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self._data[key] = value
        return True

    async def setex(self, key: str, time: int, value: str) -> bool:
        self._data[key] = value
        return True

    async def incr(self, key: str) -> int:
        val = int(self._data.get(key, "0")) + 1
        self._data[key] = str(val)
        return val

    async def expire(self, key: str, ttl: int) -> bool:
        return True

    async def delete(self, *keys: str) -> int:
        removed = 0
        for key in keys:
            if key in self._data:
                del self._data[key]
                removed += 1
        return removed

    async def ttl(self, key: str) -> int:
        return 60 if key in self._data else -1

    async def publish(self, channel: str, message: str) -> int:
        return 1

    def pipeline(self) -> FakePipeline:
        return FakePipeline(self)


class FakeEmbeddingProvider:
    provider_name = "gemini"
    model_name = "gemini-embedding-001"
    dimensions = 64

    @staticmethod
    def _vec_for(text: str) -> list[float]:
        lower = text.lower()
        base = [
            1.0 if ("saml" in lower or "certificate" in lower or "sso" in lower) else 0.05,
            1.0 if ("refund" in lower or "billing" in lower or "credit" in lower) else 0.05,
            1.0 if ("sla" in lower or "uptime" in lower) else 0.05,
            0.25,
        ]
        return base + [0.0] * 60

    async def embed_documents(self, texts: list[str]) -> EmbeddingBatchResult:
        return EmbeddingBatchResult(
            vectors=[self._vec_for(t) for t in texts],
            provider=self.provider_name,
            model=self.model_name,
            dimensions=self.dimensions,
            total_inputs=len(texts),
        )

    async def embed_query(self, text: str) -> list[float]:
        return self._vec_for(text)


class InMemoryQdrantClient:
    def __init__(self) -> None:
        self.collections: set[str] = set()
        self.points: dict[str, dict[str, Any]] = {}

    def collection_exists(self, collection_name: str) -> bool:
        return collection_name in self.collections

    def create_collection(self, *, collection_name: str, **kwargs: Any) -> None:
        self.collections.add(collection_name)

    def create_payload_index(self, *, collection_name: str, **kwargs: Any) -> None:
        return None

    def upsert(self, *, collection_name: str, points: list[Any], wait: bool = True) -> None:
        self.collections.add(collection_name)
        for pt in points:
            self.points[str(pt.id)] = {
                "id": str(pt.id),
                "vector": list(pt.vector),
                "payload": dict(pt.payload),
            }

    @staticmethod
    def _matches_filter(payload: dict[str, Any], flt: Any) -> bool:
        for cond in getattr(flt, "must", None) or []:
            key = cond.key
            val = payload.get(key)
            if hasattr(cond.match, "value"):
                if val != cond.match.value:
                    return False
            elif hasattr(cond.match, "any") and val not in cond.match.any:
                return False
        return True

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b, strict=False))
        na = sum(x * x for x in a) ** 0.5
        nb = sum(x * x for x in b) ** 0.5
        return dot / (na * nb) if na > 0 and nb > 0 else 0.0

    def query_points(
        self,
        *,
        collection_name: str,
        query: list[float],
        query_filter: Any = None,
        limit: int = 8,
        with_payload: bool = True,
        score_threshold: float | None = None,
        **kwargs: Any,
    ) -> Any:
        scored: list[Any] = []
        for pt in self.points.values():
            if query_filter is not None and not self._matches_filter(pt["payload"], query_filter):
                continue
            score = self._cosine(query, pt["vector"])
            if score_threshold is not None and score < score_threshold:
                continue
            scored.append(
                SimpleNamespace(
                    id=pt["id"],
                    score=score,
                    payload=pt["payload"] if with_payload else {},
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        return SimpleNamespace(points=scored[:limit])

    def delete(self, *, collection_name: str, points_selector: Any, wait: bool = True) -> None:
        flt = getattr(points_selector, "filter", None)
        if flt is None:
            return
        to_remove = [
            pid for pid, pt in self.points.items() if self._matches_filter(pt["payload"], flt)
        ]
        for pid in to_remove:
            self.points.pop(pid, None)


class FakeLLMProvider:
    provider_name = "gemini"

    def __init__(self) -> None:
        self.calls: list[list[AIMessage]] = []
        self.fail_next = False
        self.enabled = False

    async def generate(
        self,
        messages: Sequence[AIMessage],
        *,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> AIResponse:
        self.calls.append(list(messages))
        if self.fail_next:
            self.fail_next = False
            raise LLMExecutionError("Simulated upstream LLM timeout.")
        user_msg = messages[-1].content
        is_detailed = "thorough, well-structured" in messages[0].content.lower()
        content = (
            "Detailed draft: Based on our verified guide [Citation 1], upload the new SAML "
            "certificate in Workspace Security settings within the rotation window."
            if is_detailed
            else "Upload your new SAML certificate under Workspace Security settings [Citation 1]."
        )
        return AIResponse(
            content=content,
            provider=self.provider_name,
            model=model or "gemini-2.5-flash",
            finish_reason="stop",
            trace_metadata={"user_prompt_len": len(user_msg)},
        )


@pytest.fixture
async def ai_inbox_env(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    await rate_limiter.reset_local()
    await ai_suggest_rate_limiter.reset_local()
    recorder = MailRecorder()
    fake_redis = FakeAsyncRedis()
    fake_qdrant = InMemoryQdrantClient()
    fake_embed = FakeEmbeddingProvider()
    fake_llm = FakeLLMProvider()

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
        SECRET_KEY="test-only-ai-inbox-secret-key-at-least-thirty-two-chars",
        FRONTEND_PUBLIC_URL=ORIGIN_HEADER,
        CORS_ORIGINS=[ORIGIN_HEADER],
        TRUSTED_ORIGINS=[ORIGIN_HEADER],
        REDIS_URL="redis://localhost:6379/0",
        KNOWLEDGE_STORAGE_DIR=str(tmp_path / "knowledge_storage"),
        GEMINI_API_KEY="",
        EMBEDDING_PROVIDER="gemini",
        EMBEDDING_MODEL="gemini-embedding-001",
        EMBEDDING_DIMENSIONS=64,
        REGISTER_RATE_LIMIT_MAX_REQUESTS=40,
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=40,
    )

    vector_store = QdrantVectorStore(settings, client=fake_qdrant)
    monkeypatch.setattr(retrieval_service, "get_embedding_provider", lambda _s: fake_embed)
    monkeypatch.setattr(
        retrieval_service,
        "QdrantVectorStore",
        lambda _s, client=None: vector_store,
    )

    real_get_llm = conversation_ai_service.get_llm_provider

    def _resolve_llm(s: Settings, *, provider_name: str | None = None) -> Any:
        if fake_llm.enabled:
            return fake_llm
        return real_get_llm(s, provider_name=provider_name)

    monkeypatch.setattr(conversation_ai_service, "get_llm_provider", _resolve_llm)

    app = create_app(settings)

    async def override_get_db() -> Any:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    clients: list[AsyncClient] = []

    def _new_client() -> AsyncClient:
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        client = AsyncClient(transport=transport, base_url="http://testserver")
        clients.append(client)
        return client

    yield {
        "app": app,
        "new_client": _new_client,
        "session_factory": session_factory,
        "recorder": recorder,
        "redis": fake_redis,
        "fake_llm": fake_llm,
        "fake_embed": fake_embed,
        "vector_store": vector_store,
        "fake_qdrant": fake_qdrant,
        "settings": settings,
    }

    for client in clients:
        await client.aclose()
    await engine.dispose()


def _csrf_headers(client: AsyncClient, *, org_id: str | None = None) -> dict[str, str]:
    token = client.cookies.get("supportgpt_csrf") or ""
    headers = {"Origin": ORIGIN_HEADER, "X-CSRF-Token": token}
    if org_id:
        headers["X-Organization-Id"] = org_id
    return headers


async def _register_owner(
    env: dict[str, Any], *, email: str, full_name: str, org_name: str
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
    org_id = owner["organization_id"]
    recorder: MailRecorder = env["recorder"]

    roles_res = await owner_client.get("/api/v1/rbac/roles", headers={"X-Organization-Id": org_id})
    assert roles_res.status_code == 200
    role_id = next(r["id"] for r in roles_res.json()["roles"] if r["slug"] == role_slug)

    inv = await owner_client.post(
        "/api/v1/onboarding/invitations",
        json={"emails": [email], "role_ids": [role_id]},
        headers=_csrf_headers(owner_client, org_id=org_id),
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
    return {"client": member_client, "user": accept.json()["user"], "role_id": role_id}


@pytest.mark.asyncio
async def test_inbox_unread_tracking_filters_pagination_close_reopen_and_ticket_sync(
    ai_inbox_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        ai_inbox_env, email="owner-p9a@example.com", full_name="Owner P9", org_name="Org Alpha"
    )
    agent = await _invite_and_login_member(
        ai_inbox_env,
        owner,
        email="agent-p9a@example.com",
        full_name="Agent P9",
        role_slug="support_agent",
    )
    other_owner = await _register_owner(
        ai_inbox_env, email="owner-p9b@example.com", full_name="Owner Beta", org_name="Org Beta"
    )

    org_id = owner["organization_id"]
    c_owner: AsyncClient = owner["client"]
    c_agent: AsyncClient = agent["client"]
    c_other: AsyncClient = other_owner["client"]

    # Create two conversations as owner (urgent assigned to agent; low unassigned)
    r1 = await c_owner.post(
        "/api/v1/conversations",
        json={
            "customer": {"display_name": "Dana Customer", "email": "dana@client.example"},
            "subject": "Urgent SSO expiration",
            "priority": "urgent",
            "assigned_user_id": agent["user"]["id"],
            "initial_message": "Our SAML certificate fails since 08:00 UTC.",
            "initial_sender": "customer",
        },
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert r1.status_code == 201, r1.text
    c1 = r1.json()["conversation"]
    c1_id = c1["id"]
    cust_id = c1["customer"]["id"]

    r2 = await c_owner.post(
        "/api/v1/conversations",
        json={
            "customer_id": cust_id,
            "subject": "Low billing question",
            "priority": "low",
            "initial_message": "Can we download last quarter PDF?",
            "initial_sender": "customer",
        },
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert r2.status_code == 201, r2.text
    c2_id = r2.json()["conversation"]["id"]

    # Agent sees unread_count == 1 for assigned thread C1 (and does NOT see unassigned C2)
    lst_agent = await c_agent.get("/api/v1/conversations", headers={"X-Organization-Id": org_id})
    assert lst_agent.status_code == 200
    assert lst_agent.json()["total"] == 1
    assert lst_agent.json()["items"][0]["id"] == c1_id
    assert lst_agent.json()["items"][0]["unread_count"] == 1

    # Viewing detail with mark_read=false preserves unread_count
    d_no_read = await c_agent.get(
        f"/api/v1/conversations/{c1_id}?mark_read=false",
        headers={"X-Organization-Id": org_id},
    )
    assert d_no_read.status_code == 200
    assert d_no_read.json()["conversation"]["unread_count"] == 1

    # Explicit POST /read clears unread count cleanly
    mark_res = await c_agent.post(
        f"/api/v1/conversations/{c1_id}/read",
        json={},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert mark_res.status_code == 200, mark_res.text
    assert mark_res.json()["unread_count"] == 0
    assert mark_res.json()["last_read_sequence"] == 1

    # Inbound customer follow-up bumps unread count back to 1
    inb = await c_owner.post(
        "/api/v1/channels/api_inbound/inbound",
        json={
            "conversation_id": c1_id,
            "body": "Any update on the SAML certificate issue?",
            "idempotency_key": "inb-p9-1",
        },
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert inb.status_code in {200, 201}, inb.text
    lst_after_inb = await c_agent.get(
        "/api/v1/conversations", headers={"X-Organization-Id": org_id}
    )
    assert lst_after_inb.json()["items"][0]["unread_count"] == 1

    # Opening detail (default mark_read=true) clears unread count to 0
    d_read = await c_agent.get(
        f"/api/v1/conversations/{c1_id}", headers={"X-Organization-Id": org_id}
    )
    assert d_read.status_code == 200
    assert d_read.json()["conversation"]["unread_count"] == 0
    assert d_read.json()["conversation"]["last_read_sequence"] == 2

    # High-priority queue, date range, pagination & closed queue
    queues_res = await c_owner.get(
        "/api/v1/conversations/queues", headers={"X-Organization-Id": org_id}
    )
    assert queues_res.status_code == 200
    qmap = {q["key"]: q["count"] for q in queues_res.json()["queues"]}
    assert qmap["high_priority"] == 1
    assert qmap["closed"] == 0

    hp_list = await c_owner.get(
        "/api/v1/conversations?queue=high_priority&limit=1&offset=0",
        headers={"X-Organization-Id": org_id},
    )
    assert hp_list.status_code == 200
    assert hp_list.json()["total"] == 1
    assert hp_list.json()["items"][0]["id"] == c1_id

    page_1 = await c_owner.get(
        "/api/v1/conversations?limit=1&offset=0", headers={"X-Organization-Id": org_id}
    )
    page_2 = await c_owner.get(
        "/api/v1/conversations?limit=1&offset=1", headers={"X-Organization-Id": org_id}
    )
    assert page_1.json()["total"] == 2
    assert page_1.json()["has_more"] is True
    assert page_2.json()["has_more"] is False
    assert page_1.json()["items"][0]["id"] != page_2.json()["items"][0]["id"]

    future_from = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    empty_date = await c_owner.get(
        "/api/v1/conversations",
        params={"date_from": future_from},
        headers={"X-Organization-Id": org_id},
    )
    assert empty_date.status_code == 200
    assert empty_date.json()["total"] == 0

    # Stale version conflict (409), Close -> Reopen lifecycle
    stale_close = await c_agent.post(
        f"/api/v1/conversations/{c1_id}/close",
        json={"reason": "Done", "expected_version": 1},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert stale_close.status_code == 409

    latest_ver = d_read.json()["conversation"]["version"]
    close_res = await c_agent.post(
        f"/api/v1/conversations/{c1_id}/close",
        json={"reason": "Confirmed fixed by customer", "expected_version": latest_ver},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert close_res.status_code == 200, close_res.text
    assert close_res.json()["conversation"]["status"] == "closed"
    assert close_res.json()["conversation"]["closed_at"] is not None

    patch_closed = await c_agent.patch(
        f"/api/v1/conversations/{c1_id}",
        json={"status": "open"},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert patch_closed.status_code == 409

    reopen_res = await c_agent.post(
        f"/api/v1/conversations/{c1_id}/reopen",
        json={"reason": "Customer requested verification"},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert reopen_res.status_code == 200, reopen_res.text
    assert reopen_res.json()["conversation"]["status"] == "open"
    assert reopen_res.json()["conversation"]["closed_at"] is None

    # Ticket Integration: Create standalone ticket, Link from Conversation, Resolve syncs timeline
    ticket_res = await c_owner.post(
        "/api/v1/tickets",
        json={
            "subject": "Root SAML key rotation tracker",
            "description": "Engineering tracking ticket",
            "customer_id": cust_id,
            "priority": "high",
            "assigned_user_id": agent["user"]["id"],
        },
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert ticket_res.status_code == 201, ticket_res.text
    t_id = ticket_res.json()["ticket"]["id"]
    t_ref = ticket_res.json()["ticket"]["reference_code"]

    link_res = await c_agent.post(
        f"/api/v1/conversations/{c1_id}/tickets/link",
        json={"ticket_id": t_id, "link_type": "related"},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert link_res.status_code == 200, link_res.text
    assert len(link_res.json()) == 1
    assert link_res.json()[0]["id"] == t_id

    resolve_t = await c_agent.post(
        f"/api/v1/tickets/{t_id}/resolve",
        json={"resolution_summary": "Rotated key verified."},
        headers=_csrf_headers(c_agent, org_id=org_id),
    )
    assert resolve_t.status_code == 200, resolve_t.text

    detail_after_ticket = await c_agent.get(
        f"/api/v1/conversations/{c1_id}", headers={"X-Organization-Id": org_id}
    )
    sys_bodies = [
        m["body"] for m in detail_after_ticket.json()["messages"] if m["sender_type"] == "system"
    ]
    assert any(f"Linked existing ticket {t_ref}" in b for b in sys_bodies)
    assert any(f"Linked ticket {t_ref} was resolved." in b for b in sys_bodies)

    # Cross-tenant isolation strictly returns 404
    cross_read = await c_other.post(
        f"/api/v1/conversations/{c2_id}/close",
        json={},
        headers=_csrf_headers(c_other, org_id=other_owner["organization_id"]),
    )
    assert cross_read.status_code == 404


@pytest.mark.asyncio
async def test_ai_reply_assistant_rag_acl_safety_internal_notes_fallback_and_rbac(
    ai_inbox_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        ai_inbox_env, email="owner-ai@example.com", full_name="Owner AI", org_name="AI Inbox Org"
    )
    km = await _invite_and_login_member(
        ai_inbox_env,
        owner,
        email="km-ai@example.com",
        full_name="Knowledge Manager",
        role_slug="ai_knowledge_manager",
    )
    mgr = await _invite_and_login_member(
        ai_inbox_env,
        owner,
        email="mgr-ai@example.com",
        full_name="Support Manager",
        role_slug="support_manager",
    )
    agent = await _invite_and_login_member(
        ai_inbox_env,
        owner,
        email="agent-ai@example.com",
        full_name="Agent AI",
        role_slug="support_agent",
    )
    other_agent = await _invite_and_login_member(
        ai_inbox_env,
        owner,
        email="agent2-ai@example.com",
        full_name="Other Agent AI",
        role_slug="support_agent",
    )
    viewer = await _invite_and_login_member(
        ai_inbox_env,
        owner,
        email="viewer-ai@example.com",
        full_name="Viewer AI",
        role_slug="analyst_viewer",
    )

    org_id = owner["organization_id"]
    org_uuid = UUID(org_id)
    settings: Settings = ai_inbox_env["settings"]
    fake_llm: FakeLLMProvider = ai_inbox_env["fake_llm"]

    # Create workspace public collection + manager-only restricted collection
    pub_col = await km["client"].post(
        "/api/v1/knowledge/collections",
        json={"name": "Workspace Docs", "visibility": "workspace"},
        headers=_csrf_headers(km["client"], org_id=org_id),
    )
    assert pub_col.status_code == 201
    pub_col_id = UUID(pub_col.json()["id"])

    priv_col = await km["client"].post(
        "/api/v1/knowledge/collections",
        json={
            "name": "Manager Billing Playbooks",
            "visibility": "restricted",
            "allowed_role_ids": [mgr["role_id"]],
        },
        headers=_csrf_headers(km["client"], org_id=org_id),
    )
    assert priv_col.status_code == 201
    priv_col_id = UUID(priv_col.json()["id"])

    async with ai_inbox_env["session_factory"]() as session:
        rbac_repo = RbacRepository(session)
        km_membership = await rbac_repo.get_membership_for_user_in_organization(
            UUID(km["user"]["id"]), org_uuid
        )
        km_ctx = TenantContext(
            organization_id=org_uuid,
            actor_id=UUID(km["user"]["id"]),
            roles=("ai_knowledge_manager",),
            permissions=AuthorizationService.resolve_organization_permissions(km_membership),
        )
        ksvc = KnowledgeService(
            session,
            settings,
            embedding_provider=ai_inbox_env["fake_embed"],
            vector_store=ai_inbox_env["vector_store"],
        )
        pub_src, _, _ = await ksvc.create_manual_source(
            tenant=km_ctx,
            name="SAML Certificate Rotation Guide",
            content=(
                "Rotate your SAML certificate in Workspace Security settings with zero downtime. "
                "Uptime SLA is 99.95%."
            ),
            collection_id=pub_col_id,
            process_now=True,
        )
        assert pub_src.status == "indexed"

        priv_src, _, _ = await ksvc.create_manual_source(
            tenant=km_ctx,
            name="Restricted Refund Approval Policy",
            content=(
                "Refund credit exceptions above billing tier caps require manager approval."
            ),
            collection_id=priv_col_id,
            process_now=True,
        )
        assert priv_src.status == "indexed"

    # Create conversation assigned to agent + add sensitive internal note
    conv_res = await owner["client"].post(
        "/api/v1/conversations",
        json={
            "customer": {"display_name": "Acme Buyer", "email": "buyer@acme.example"},
            "subject": "SAML SSO certificate rotation steps",
            "priority": "high",
            "assigned_user_id": agent["user"]["id"],
            "initial_message": (
                "How do I rotate our SAML SSO certificate without downtime and what is the SLA?"
            ),
            "initial_sender": "customer",
        },
        headers=_csrf_headers(owner["client"], org_id=org_id),
    )
    assert conv_res.status_code == 201
    conv_id = conv_res.json()["conversation"]["id"]

    note_res = await agent["client"].post(
        f"/api/v1/conversations/{conv_id}/notes",
        json={"body": "INTERNAL_SECRET_DO_NOT_LEAK_TOKEN_9988"},
        headers=_csrf_headers(agent["client"], org_id=org_id),
    )
    assert note_res.status_code == 201

    # 1. With GEMINI_API_KEY unconfigured & fake_llm disabled -> honest provider_unavailable
    fake_llm.enabled = False
    unconf_res = await agent["client"].post(
        f"/api/v1/conversations/{conv_id}/ai-suggestions",
        json={"style": "concise"},
        headers=_csrf_headers(agent["client"], org_id=org_id),
    )
    assert unconf_res.status_code == 200, unconf_res.text
    unconf = unconf_res.json()
    assert unconf["status"] == "provider_unavailable"
    assert unconf["suggested_reply"] is None
    assert len(unconf["citations"]) >= 1

    # Verify NO message was auto-sent
    conv_chk = await agent["client"].get(
        f"/api/v1/conversations/{conv_id}", headers={"X-Organization-Id": org_id}
    )
    assert conv_chk.json()["messages_total"] == 2
    assert conv_chk.json()["conversation"]["ai_participated"] is False

    # 2. Enable fake_llm -> real grounded draft + internal note NEVER passed to LLM
    fake_llm.enabled = True
    gen_res = await agent["client"].post(
        f"/api/v1/conversations/{conv_id}/ai-suggestions",
        json={"style": "concise", "guidance": "Keep instructions direct."},
        headers=_csrf_headers(agent["client"], org_id=org_id),
    )
    assert gen_res.status_code == 200, gen_res.text
    draft = gen_res.json()
    assert draft["status"] == "generated"
    assert "SAML" in draft["suggested_reply"]
    assert draft["citations"][0]["document_title"] == "SAML Certificate Rotation Guide"
    assert fake_llm.calls, "Expected LLM provider call for grounded draft"
    all_prompt_text = "\n".join(m.content for m in fake_llm.calls[-1])
    assert "INTERNAL_SECRET_DO_NOT_LEAK_TOKEN_9988" not in all_prompt_text

    # Conversation must STILL remain untouched without auto-sending
    conv_chk2 = await agent["client"].get(
        f"/api/v1/conversations/{conv_id}", headers={"X-Organization-Id": org_id}
    )
    assert conv_chk2.json()["messages_total"] == 2
    assert conv_chk2.json()["conversation"]["ai_participated"] is False

    # 3. Edit draft + mark inserted + human sends reply linked to draft + submit feedback
    edited_text = (
        "Hi Acme team — upload the rotated SAML cert in Security Settings cleanly."
    )
    patch_draft = await agent["client"].patch(
        f"/api/v1/conversations/{conv_id}/ai-suggestions/{draft['id']}",
        json={"edited_reply": edited_text, "mark_inserted": True},
        headers=_csrf_headers(agent["client"], org_id=org_id),
    )
    assert patch_draft.status_code == 200
    assert patch_draft.json()["edited_reply"] == edited_text
    assert patch_draft.json()["inserted_at"] is not None

    send_res = await agent["client"].post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={"body": edited_text, "source_ai_draft_id": draft["id"]},
        headers=_csrf_headers(agent["client"], org_id=org_id),
    )
    assert send_res.status_code == 201, send_res.text
    sent_msg_id = send_res.json()["id"]
    assert send_res.json()["message_metadata"]["source_ai_draft_id"] == draft["id"]
    assert send_res.json()["message_metadata"]["edited_from_ai_draft"] is True

    fb_res = await agent["client"].post(
        f"/api/v1/conversations/{conv_id}/ai-suggestions/{draft['id']}/feedback",
        json={"feedback": "helpful", "note": "Verified accurate steps."},
        headers=_csrf_headers(agent["client"], org_id=org_id),
    )
    assert fb_res.status_code == 200
    assert fb_res.json()["feedback"] == "helpful"

    async with ai_inbox_env["session_factory"]() as session:
        persisted_draft = await session.get(ConversationAIDraft, UUID(draft["id"]))
        assert persisted_draft is not None
        assert str(persisted_draft.sent_message_id) == sent_msg_id
        assert persisted_draft.edited_before_send is True
        exec_events = (
            await session.scalars(
                select(AIExecutionEvent).where(AIExecutionEvent.conversation_id == UUID(conv_id))
            )
        ).all()
        assert any(
            e.status == "success" and e.source_context == "inbox_ai_suggest" for e in exec_events
        )

    # 4. LLM runtime failure -> persisted 'failed' state cleanly without HTTP 500
    fake_llm.fail_next = True
    fail_res = await agent["client"].post(
        f"/api/v1/conversations/{conv_id}/ai-suggestions",
        json={"style": "detailed"},
        headers=_csrf_headers(agent["client"], org_id=org_id),
    )
    assert fail_res.status_code == 200
    assert fail_res.json()["status"] == "failed"
    assert fail_res.json()["suggested_reply"] is None

    # 5. Restricted knowledge ACL + insufficient_evidence fallback
    calls_before_restricted = len(fake_llm.calls)
    priv_conv = await owner["client"].post(
        "/api/v1/conversations",
        json={
            "customer": {"display_name": "Refund User", "email": "refund@acme.example"},
            "subject": "Billing refund credit policy",
            "assigned_user_id": agent["user"]["id"],
            "initial_message": "Can we approve refund billing credit?",
            "initial_sender": "customer",
        },
        headers=_csrf_headers(owner["client"], org_id=org_id),
    )
    assert priv_conv.status_code == 201
    priv_conv_id = priv_conv.json()["conversation"]["id"]

    # Restricted collection is filtered out by ACLs -> insufficient_evidence without calling LLM
    low_ev = await agent["client"].post(
        f"/api/v1/conversations/{priv_conv_id}/ai-suggestions",
        json={"style": "concise"},
        headers=_csrf_headers(agent["client"], org_id=org_id),
    )
    assert low_ev.status_code == 200
    assert low_ev.json()["status"] == "insufficient_evidence"
    assert low_ev.json()["suggested_reply"] is None
    assert len(fake_llm.calls) == calls_before_restricted  # Never invoke LLM without evidence

    # Manager DOES have access to restricted Manager Billing Playbooks collection
    mgr_ev = await mgr["client"].post(
        f"/api/v1/conversations/{priv_conv_id}/ai-suggestions",
        json={"style": "concise"},
        headers=_csrf_headers(mgr["client"], org_id=org_id),
    )
    assert mgr_ev.status_code == 200
    assert mgr_ev.json()["status"] == "generated"
    assert mgr_ev.json()["citations"][0]["document_title"] == "Restricted Refund Approval Policy"

    # 6. RBAC: other_agent gets 404 on unassigned conv; viewer lists but gets 403 on generate
    other_gen = await other_agent["client"].post(
        f"/api/v1/conversations/{conv_id}/ai-suggestions",
        json={},
        headers=_csrf_headers(other_agent["client"], org_id=org_id),
    )
    assert other_gen.status_code == 404

    viewer_list = await viewer["client"].get(
        f"/api/v1/conversations/{conv_id}/ai-suggestions",
        headers={"X-Organization-Id": org_id},
    )
    assert viewer_list.status_code == 200
    assert len(viewer_list.json()["items"]) >= 1

    viewer_post = await viewer["client"].post(
        f"/api/v1/conversations/{conv_id}/ai-suggestions",
        json={},
        headers=_csrf_headers(viewer["client"], org_id=org_id),
    )
    assert viewer_post.status_code == 403

    # 7. Rate limit enforcement on repeated AI draft calls -> 429 on burst limit
    await ai_suggest_rate_limiter.reset_local()
    ai_inbox_env["redis"]._data.clear()
    for idx in range(20):
        ok_resp = await agent["client"].post(
            f"/api/v1/conversations/{conv_id}/ai-suggestions",
            json={"style": "concise"},
            headers=_csrf_headers(agent["client"], org_id=org_id),
        )
        assert ok_resp.status_code == 200, f"Expected 200 at iteration {idx}, got {ok_resp.text}"
    throttled = await agent["client"].post(
        f"/api/v1/conversations/{conv_id}/ai-suggestions",
        json={"style": "concise"},
        headers=_csrf_headers(agent["client"], org_id=org_id),
    )
    assert throttled.status_code == 429
