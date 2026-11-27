"""Prompt 10 integration & security tests for the embeddable customer support widget."""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import AsyncIterator, Sequence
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
from app.models.widget import WidgetVisitorSession
from app.repositories.rbac_repository import RbacRepository
from app.services import email_service, retrieval_service, widget_ai_service
from app.services.authorization_service import AuthorizationService
from app.services.email_service import EmailDeliveryResult
from app.services.knowledge_service import KnowledgeService
from app.services.rbac_seed import ensure_rbac_seeded
from app.services.realtime_broker import inbox_realtime_broker
from app.services.widget_service import (
    widget_message_rate_limiter,
    widget_session_rate_limiter,
)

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
            1.0 if ("cfo" in lower or "restricted" in lower or "salary" in lower) else 0.05,
            0.25,
        ]
        return base + [0.0] * 61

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
            raise LLMExecutionError("Simulated Gemini outage.")
        return AIResponse(
            content=(
                "To rotate your SAML certificate safely, upload the secondary X.509 certificate "
                "in Workspace Security settings prior to expiration."
            ),
            provider=self.provider_name,
            model=model or "gemini-2.5-flash",
            finish_reason="stop",
            trace_metadata={"widget_rag": True},
        )


@pytest.fixture
async def widget_env(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    await rate_limiter.reset_local()
    await widget_session_rate_limiter.reset_local()
    await widget_message_rate_limiter.reset_local()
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
        SECRET_KEY="test-only-widget-secret-key-at-least-thirty-two-chars",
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
        WIDGET_SESSION_RATE_LIMIT_MAX_REQUESTS=12,
        WIDGET_SESSION_RATE_LIMIT_WINDOW_SECONDS=300,
        WIDGET_MESSAGE_RATE_LIMIT_MAX_REQUESTS=15,
        WIDGET_MESSAGE_RATE_LIMIT_WINDOW_SECONDS=60,
    )

    vector_store = QdrantVectorStore(settings, client=fake_qdrant)
    monkeypatch.setattr(retrieval_service, "get_embedding_provider", lambda _s: fake_embed)
    monkeypatch.setattr(
        retrieval_service,
        "QdrantVectorStore",
        lambda _s, client=None: vector_store,
    )
    monkeypatch.setattr(widget_ai_service, "get_embedding_provider", lambda _s: fake_embed)
    monkeypatch.setattr(
        widget_ai_service,
        "QdrantVectorStore",
        lambda _s, client=None: vector_store,
    )

    real_get_llm = widget_ai_service.get_llm_provider

    def _resolve_llm(s: Settings, *, provider_name: str | None = None) -> Any:
        if fake_llm.enabled:
            return fake_llm
        return real_get_llm(s, provider_name=provider_name)

    monkeypatch.setattr(widget_ai_service, "get_llm_provider", _resolve_llm)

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


def _update_payload(resp_json: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    w = resp_json["widget"]
    base = {
        "display_name": w["display_name"],
        "brand_name": w["brand_name"],
        "primary_color": w["primary_color"],
        "launcher_position": w["launcher_position"],
        "appearance": w["appearance"],
        "greeting_message": w["greeting_message"],
        "welcome_message": w["welcome_message"],
        "offline_message": w["offline_message"],
        "assistant_avatar_initial": w["assistant_avatar_initial"],
        "company_logo_url": w["company_logo_url"],
        "welcome_suggestions": w["welcome_suggestions"],
        "language": w["language"],
        "enabled": w["enabled"],
        "ai_enabled": w["ai_enabled"],
        "human_handoff_enabled": w["human_handoff_enabled"],
        "ticket_escalation_enabled": w["ticket_escalation_enabled"],
        "allowed_domains": w["allowed_domains"],
        "selected_collection_ids": w["selected_collection_ids"],
        "business_hours_calendar_id": w["business_hours_calendar_id"],
        "enforce_business_hours": w["enforce_business_hours"],
        "collect_visitor_name": w["collect_visitor_name"],
        "collect_visitor_email": w["collect_visitor_email"],
        "require_visitor_email": w["require_visitor_email"],
        "expected_version": w["version"],
    }
    base.update(overrides)
    return base


@pytest.mark.asyncio
async def test_widget_admin_settings_rbac_validation_and_restricted_collections(
    widget_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        widget_env,
        email="owner-w1@example.com",
        full_name="Owner Widget",
        org_name="Widget Corp",
    )
    agent = await _invite_and_login_member(
        widget_env,
        owner,
        email="agent-w1@example.com",
        full_name="Agent Widget",
        role_slug="support_agent",
    )
    mgr = await _invite_and_login_member(
        widget_env,
        owner,
        email="mgr-w1@example.com",
        full_name="Manager Widget",
        role_slug="support_manager",
    )
    km = await _invite_and_login_member(
        widget_env,
        owner,
        email="km-w1@example.com",
        full_name="Knowledge Widget",
        role_slug="ai_knowledge_manager",
    )

    org_id = owner["organization_id"]
    c_owner: AsyncClient = owner["client"]
    c_agent: AsyncClient = agent["client"]
    c_mgr: AsyncClient = mgr["client"]
    c_km: AsyncClient = km["client"]

    # Create workspace collection and restricted collection
    pub_col = await c_km.post(
        "/api/v1/knowledge/collections",
        json={"name": "Public Docs", "visibility": "workspace"},
        headers=_csrf_headers(c_km, org_id=org_id),
    )
    assert pub_col.status_code == 201
    pub_id = pub_col.json()["id"]

    priv_col = await c_km.post(
        "/api/v1/knowledge/collections",
        json={
            "name": "Internal Restricted Docs",
            "visibility": "restricted",
            "allowed_role_ids": [mgr["role_id"]],
        },
        headers=_csrf_headers(c_km, org_id=org_id),
    )
    assert priv_col.status_code == 201
    priv_id = priv_col.json()["id"]

    # Support agent lacks widget.read & widget.manage
    assert (
        await c_agent.get("/api/v1/settings/widget", headers={"X-Organization-Id": org_id})
    ).status_code == 403

    # Support manager has widget.read (GET 200), but NOT widget.manage (PUT 403)
    mgr_get = await c_mgr.get("/api/v1/settings/widget", headers={"X-Organization-Id": org_id})
    assert mgr_get.status_code == 200
    assert (
        await c_mgr.put(
            "/api/v1/settings/widget",
            json=_update_payload(mgr_get.json()),
            headers=_csrf_headers(c_mgr, org_id=org_id),
        )
    ).status_code == 403

    # Owner inspects snippet & sees ONLY workspace collection in available_collections
    owner_get = await c_owner.get("/api/v1/settings/widget", headers={"X-Organization-Id": org_id})
    assert owner_get.status_code == 200
    body = owner_get.json()
    widget_key = body["widget"]["public_widget_key"]
    assert widget_key.startswith("wgt_")
    assert f'data-widget-id="{widget_key}"' in body["embed_script_html"]
    avail_ids = {c["id"] for c in body["available_collections"]}
    assert pub_id in avail_ids
    assert priv_id not in avail_ids

    # Restricted collection selection is blocked
    bad_col_res = await c_owner.put(
        "/api/v1/settings/widget",
        json=_update_payload(body, selected_collection_ids=[priv_id]),
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert bad_col_res.status_code == 400
    assert bad_col_res.json()["error"]["code"] == "restricted_collection_not_allowed"

    # Global wildcard or protocol smuggling in allowed_domains rejected
    bad_dom_res = await c_owner.put(
        "/api/v1/settings/widget",
        json=_update_payload(body, allowed_domains=["*"]),
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert bad_dom_res.status_code == 422

    # Valid save persists and bumps version
    save_res = await c_owner.put(
        "/api/v1/settings/widget",
        json=_update_payload(
            body,
            display_name="Widget Support AI",
            brand_name="Widget Brand",
            primary_color="#0F766E",
            selected_collection_ids=[pub_id],
            allowed_domains=["help.widget.example", "*.docs.widget.example"],
        ),
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert save_res.status_code == 200, save_res.text
    saved = save_res.json()
    assert saved["widget"]["version"] == body["widget"]["version"] + 1
    assert saved["widget"]["selected_collection_ids"] == [pub_id]

    # Stale version triggers optimistic conflict 409
    stale_res = await c_owner.put(
        "/api/v1/settings/widget",
        json=_update_payload(body, brand_name="Stale Update"),
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert stale_res.status_code == 409


@pytest.mark.asyncio
async def test_widget_bootstrap_domain_allowlist_anti_spoofing_and_disable(
    widget_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        widget_env,
        email="owner-dom@example.com",
        full_name="Owner Domain",
        org_name="Domain Lock Corp",
    )
    org_id = owner["organization_id"]
    c_owner: AsyncClient = owner["client"]
    pub: AsyncClient = widget_env["new_client"]()

    cfg_res = await c_owner.get("/api/v1/settings/widget", headers={"X-Organization-Id": org_id})
    cfg = cfg_res.json()
    widget_key = cfg["widget"]["public_widget_key"]

    upd = await c_owner.put(
        "/api/v1/settings/widget",
        json=_update_payload(cfg, allowed_domains=["help.acme.example", "*.docs.acme.example"]),
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert upd.status_code == 200
    upd_cfg = upd.json()

    # Exact & wildcard domain matches pass without leaking internal org/user/chunk IDs
    ok_exact = await pub.get(
        f"/api/v1/widget/bootstrap/{widget_key}?origin=https://help.acme.example"
    )
    assert ok_exact.status_code == 200
    boot_data = ok_exact.json()
    assert boot_data["widget_id"] == widget_key
    assert "organization_id" not in boot_data
    assert "selected_collection_ids" not in boot_data

    ok_sub = await pub.get(
        f"/api/v1/widget/bootstrap/{widget_key}?origin=https://portal.docs.acme.example"
    )
    assert ok_sub.status_code == 200

    # Hosted app iframe origin can relay valid host_origin
    ok_frame = await pub.get(
        f"/api/v1/widget/bootstrap/{widget_key}?origin=https://help.acme.example",
        headers={"Origin": ORIGIN_HEADER},
    )
    assert ok_frame.status_code == 200

    # Suffix attack, unlisted origin, missing origin, and external header spoofing are rejected
    assert (
        await pub.get(f"/api/v1/widget/bootstrap/{widget_key}?origin=https://evil-acme.example")
    ).status_code == 403
    assert (await pub.get(f"/api/v1/widget/bootstrap/{widget_key}")).status_code == 403
    assert (
        await pub.get(
            f"/api/v1/widget/bootstrap/{widget_key}?origin=https://help.acme.example",
            headers={"Origin": "https://attacker.example"},
        )
    ).status_code == 403

    # Disabling widget blocks new sessions cleanly
    dis = await c_owner.put(
        "/api/v1/settings/widget",
        json=_update_payload(upd_cfg, enabled=False),
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert dis.status_code == 200
    boot_disabled = await pub.get(
        f"/api/v1/widget/bootstrap/{widget_key}?origin=https://help.acme.example"
    )
    assert boot_disabled.status_code == 200
    assert boot_disabled.json()["enabled"] is False
    sess_disabled = await pub.post(
        "/api/v1/widget/sessions",
        json={"widget_id": widget_key, "host_origin": "https://help.acme.example"},
    )
    assert sess_disabled.status_code == 403


@pytest.mark.asyncio
async def test_widget_session_restoration_expiry_visitor_and_tenant_isolation(
    widget_env: dict[str, Any],
) -> None:
    owner_a = await _register_owner(
        widget_env, email="owner-ta@example.com", full_name="Owner A", org_name="Tenant Alpha"
    )
    owner_b = await _register_owner(
        widget_env, email="owner-tb@example.com", full_name="Owner B", org_name="Tenant Beta"
    )

    cfg_a = (
        await owner_a["client"].get(
            "/api/v1/settings/widget", headers={"X-Organization-Id": owner_a["organization_id"]}
        )
    ).json()
    cfg_b = (
        await owner_b["client"].get(
            "/api/v1/settings/widget", headers={"X-Organization-Id": owner_b["organization_id"]}
        )
    ).json()
    wkey_a = cfg_a["widget"]["public_widget_key"]
    wkey_b = cfg_b["widget"]["public_widget_key"]

    pub: AsyncClient = widget_env["new_client"]()

    # Visitor A starts session & conversation on Tenant Alpha
    s1 = (
        await pub.post(
            "/api/v1/widget/sessions",
            json={
                "widget_id": wkey_a,
                "visitor_name": "Visitor One",
                "visitor_email": "shared@user.com",
            },
        )
    ).json()
    token_a1 = s1["session_token"]

    # Restoration returns same visitor_id & restored=True
    s1_restored = (
        await pub.post(
            "/api/v1/widget/sessions",
            json={"widget_id": wkey_a, "session_token": token_a1},
        )
    ).json()
    assert s1_restored["restored"] is True
    assert s1_restored["visitor_id"] == s1["visitor_id"]

    conv_a1_res = await pub.post(
        "/api/v1/widget/conversations",
        json={"message": "Hello from visitor one!"},
        headers={"X-Widget-Session": token_a1},
    )
    assert conv_a1_res.status_code == 201
    conv_a1_id = conv_a1_res.json()["conversation"]["id"]

    # Visitor B on SAME widget (even supplying same email!) must NOT see Visitor A's chat
    s2 = (
        await pub.post(
            "/api/v1/widget/sessions",
            json={
                "widget_id": wkey_a,
                "visitor_name": "Visitor Two",
                "visitor_email": "shared@user.com",
            },
        )
    ).json()
    token_a2 = s2["session_token"]

    list_a2 = await pub.get("/api/v1/widget/conversations", headers={"X-Widget-Session": token_a2})
    assert list_a2.status_code == 200
    assert list_a2.json()["items"] == []

    # Direct access, message, handoff, ticket, SSE by Visitor B on Visitor A's ID -> 404
    assert (
        await pub.get(
            f"/api/v1/widget/conversations/{conv_a1_id}",
            headers={"X-Widget-Session": token_a2},
        )
    ).status_code == 404
    assert (
        await pub.post(
            f"/api/v1/widget/conversations/{conv_a1_id}/messages",
            json={"body": "snooping"},
            headers={"X-Widget-Session": token_a2},
        )
    ).status_code == 404
    assert (
        await pub.post(
            f"/api/v1/widget/conversations/{conv_a1_id}/handoff",
            json={},
            headers={"X-Widget-Session": token_a2},
        )
    ).status_code == 404
    assert (
        await pub.get(
            f"/api/v1/widget/conversations/{conv_a1_id}/events",
            headers={"X-Widget-Session": token_a2},
        )
    ).status_code == 404

    # Cross-tenant token for Tenant B cannot read Tenant A conversation, nor restore on widget A
    s_b = (await pub.post("/api/v1/widget/sessions", json={"widget_id": wkey_b})).json()
    assert (
        await pub.get(
            f"/api/v1/widget/conversations/{conv_a1_id}",
            headers={"X-Widget-Session": s_b["session_token"]},
        )
    ).status_code == 404

    # Invalid / expired token rejected
    assert (
        await pub.get(
            "/api/v1/widget/conversations",
            headers={"X-Widget-Session": "tampered.jwt.token"},
        )
    ).status_code == 401

    async with widget_env["session_factory"]() as db:
        row = await db.scalar(
            select(WidgetVisitorSession).where(
                WidgetVisitorSession.public_visitor_id == s1["visitor_id"]
            )
        )
        assert row is not None
        row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
        await db.commit()

    exp_res = await pub.get("/api/v1/widget/conversations", headers={"X-Widget-Session": token_a1})
    assert exp_res.status_code == 401
    assert exp_res.json()["error"]["code"] == "widget_session_expired"


@pytest.mark.asyncio
async def test_widget_rag_ai_citations_restricted_acl_and_honest_fallbacks(
    widget_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        widget_env, email="owner-rag@example.com", full_name="Owner RAG", org_name="RAG Widget Inc"
    )
    mgr = await _invite_and_login_member(
        widget_env,
        owner,
        email="mgr-rag@example.com",
        full_name="Mgr RAG",
        role_slug="support_manager",
    )
    km = await _invite_and_login_member(
        widget_env,
        owner,
        email="km-rag@example.com",
        full_name="KM RAG",
        role_slug="ai_knowledge_manager",
    )

    org_id = owner["organization_id"]
    org_uuid = UUID(org_id)
    settings: Settings = widget_env["settings"]
    fake_llm: FakeLLMProvider = widget_env["fake_llm"]

    pub_col = (
        await km["client"].post(
            "/api/v1/knowledge/collections",
            json={"name": "Customer Guides", "visibility": "workspace"},
            headers=_csrf_headers(km["client"], org_id=org_id),
        )
    ).json()
    priv_col = (
        await km["client"].post(
            "/api/v1/knowledge/collections",
            json={
                "name": "Executive Only Docs",
                "visibility": "restricted",
                "allowed_role_ids": [mgr["role_id"]],
            },
            headers=_csrf_headers(km["client"], org_id=org_id),
        )
    ).json()

    async with widget_env["session_factory"]() as session:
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
            embedding_provider=widget_env["fake_embed"],
            vector_store=widget_env["vector_store"],
        )
        pub_src, _, _ = await ksvc.create_manual_source(
            tenant=km_ctx,
            name="SAML Rotation Handbook",
            content="Rotate your SAML certificate in Workspace Security settings cleanly.",
            collection_id=UUID(pub_col["id"]),
            process_now=True,
        )
        assert pub_src.status == "indexed"

        priv_src, _, _ = await ksvc.create_manual_source(
            tenant=km_ctx,
            name="CFO Secret Salary Policy",
            content="Restricted salary compensation tiers require CFO signature.",
            collection_id=UUID(priv_col["id"]),
            process_now=True,
        )
        assert priv_src.status == "indexed"

    # Configure widget with public collection selected
    cfg = (
        await owner["client"].get("/api/v1/settings/widget", headers={"X-Organization-Id": org_id})
    ).json()
    wkey = cfg["widget"]["public_widget_key"]
    assert (
        await owner["client"].put(
            "/api/v1/settings/widget",
            json=_update_payload(cfg, selected_collection_ids=[pub_col["id"]]),
            headers=_csrf_headers(owner["client"], org_id=org_id),
        )
    ).status_code == 200

    pub: AsyncClient = widget_env["new_client"]()
    sess = (await pub.post("/api/v1/widget/sessions", json={"widget_id": wkey})).json()
    token = sess["session_token"]

    # 1. Grounded question succeeds with customer-safe citations (no chunk_id leaked)
    fake_llm.enabled = True
    ans_res = await pub.post(
        "/api/v1/widget/conversations",
        json={"message": "How do I rotate my SAML SSO certificate?"},
        headers={"X-Widget-Session": token},
    )
    assert ans_res.status_code == 201, ans_res.text
    ai_msg = ans_res.json()["ai_message"]
    assert ai_msg is not None
    assert ai_msg["ai_status"] == "grounded"
    assert len(ai_msg["citations"]) >= 1
    assert ai_msg["citations"][0]["title"] == "SAML Rotation Handbook"
    assert "chunk_id" not in ai_msg["citations"][0]
    conv_id = ans_res.json()["conversation"]["id"]

    # 2. Querying about restricted CFO content must NEVER expose restricted collection docs!
    restricted_res = await pub.post(
        f"/api/v1/widget/conversations/{conv_id}/messages",
        json={"body": "Tell me about the CFO salary restricted policy."},
        headers={"X-Widget-Session": token},
    )
    assert restricted_res.status_code == 200
    restricted_ai = restricted_res.json()["ai_message"]
    assert restricted_ai is not None
    assert restricted_ai["ai_status"] == "insufficient_evidence"
    assert restricted_ai["citations"] == []
    assert restricted_ai["can_request_human"] is True
    assert "CFO Secret Salary Policy" not in restricted_ai["body"]

    # 3. Simulated provider outage degrades honestly without 500 or fabricated citations
    fake_llm.fail_next = True
    outage_res = await pub.post(
        f"/api/v1/widget/conversations/{conv_id}/messages",
        json={"body": "Where is SAML certificate rotation again?"},
        headers={"X-Widget-Session": token},
    )
    assert outage_res.status_code == 200
    outage_ai = outage_res.json()["ai_message"]
    assert outage_ai is not None
    assert outage_ai["ai_status"] == "provider_unavailable"
    assert outage_ai["can_request_human"] is True

    async with widget_env["session_factory"]() as db:
        events = list(
            (
                await db.scalars(
                    select(AIExecutionEvent).where(
                        AIExecutionEvent.organization_id == org_uuid,
                        AIExecutionEvent.source_context == "widget_chat",
                    )
                )
            ).all()
        )
        assert {e.status for e in events} >= {"succeeded", "insufficient_evidence", "failed"}


@pytest.mark.asyncio
async def test_widget_handoff_agent_reply_internal_note_privacy_ticket_and_sse(
    widget_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        widget_env, email="owner-ho@example.com", full_name="Maya Handoff", org_name="Handoff Org"
    )
    org_id = owner["organization_id"]
    c_owner: AsyncClient = owner["client"]
    fake_llm: FakeLLMProvider = widget_env["fake_llm"]
    fake_llm.enabled = True

    cfg = (
        await c_owner.get("/api/v1/settings/widget", headers={"X-Organization-Id": org_id})
    ).json()
    wkey = cfg["widget"]["public_widget_key"]

    pub: AsyncClient = widget_env["new_client"]()
    sess = (
        await pub.post(
            "/api/v1/widget/sessions",
            json={
                "widget_id": wkey,
                "visitor_name": "Elena Visitor",
                "visitor_email": "elena@site.com",
            },
        )
    ).json()
    token = sess["session_token"]

    start = await pub.post(
        "/api/v1/widget/conversations",
        json={"message": "Need help connecting my account"},
        headers={"X-Widget-Session": token},
    )
    assert start.status_code == 201
    conv_id = start.json()["conversation"]["id"]

    # Visitor requests human handoff
    ho_res = await pub.post(
        f"/api/v1/widget/conversations/{conv_id}/handoff",
        json={"reason": "Billing invoice adjustment"},
        headers={"X-Widget-Session": token},
    )
    assert ho_res.status_code == 200
    assert ho_res.json()["is_escalated"] is True

    # Follow-up customer message after escalation does NOT trigger AI auto-reply
    followup = await pub.post(
        f"/api/v1/widget/conversations/{conv_id}/messages",
        json={"body": "Here is my invoice number #404."},
        headers={"X-Widget-Session": token},
    )
    assert followup.status_code == 200
    assert followup.json()["ai_message"] is None

    # Agent verifies widget conversation appears in Inbox with channel="support_widget"
    inbox_conv = await c_owner.get(
        f"/api/v1/conversations/{conv_id}", headers={"X-Organization-Id": org_id}
    )
    assert inbox_conv.status_code == 200
    assert inbox_conv.json()["conversation"]["channel"] == "support_widget"

    # Agent posts INTERNAL note and then PUBLIC reply while visitor streams SSE live
    internal_note = await c_owner.post(
        f"/api/v1/conversations/{conv_id}/notes",
        json={"body": "PRIVATE_AGENT_NOTE_NEVER_VISIBLE_IN_WIDGET"},
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert internal_note.status_code == 201

    connected_event = asyncio.Event()
    orig_widget_stream = inbox_realtime_broker.stream_widget_visitor_events

    async def _wrapped_widget_stream(*args: Any, **kwargs: Any) -> AsyncIterator[str]:
        async for frame in orig_widget_stream(*args, **kwargs):
            if "event: connected" in frame:
                connected_event.set()
            yield frame

    async def _publish_agent_reply_when_ready() -> None:
        await asyncio.wait_for(connected_event.wait(), timeout=5.0)
        # First emit an internal note event (visitor stream must ignore visibility="internal")
        await inbox_realtime_broker.publish(
            inbox_realtime_broker.build_event(
                event_type="message.created",
                organization_id=UUID(org_id),
                conversation_id=UUID(conv_id),
                visibility="internal",
                payload={"message_id": str(internal_note.json()["id"])},
            ),
            widget_env["settings"],
        )
        # Now send actual public agent reply from Inbox -> triggers real widget SSE delivery
        agent_reply = await c_owner.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"body": "Human agent Maya reply visible to Elena!"},
            headers=_csrf_headers(c_owner, org_id=org_id),
        )
        assert agent_reply.status_code == 201

    inbox_realtime_broker.stream_widget_visitor_events = (  # type: ignore[method-assign]
        _wrapped_widget_stream
    )
    received_frames: list[str] = []
    try:
        pub_task = asyncio.create_task(_publish_agent_reply_when_ready())
        async with pub.stream(
            "GET",
            f"/api/v1/widget/conversations/{conv_id}/events?max_events=1&session_token={token}",
        ) as resp:
            assert resp.status_code == 200
            async for chunk in resp.aiter_text():
                received_frames.append(chunk)
        await pub_task
    finally:
        inbox_realtime_broker.stream_widget_visitor_events = (  # type: ignore[method-assign]
            orig_widget_stream
        )

    joined_sse = "".join(received_frames)
    assert "event: connected" in joined_sse
    assert "Human agent Maya reply visible to Elena!" in joined_sse
    assert "PRIVATE_AGENT_NOTE_NEVER_VISIBLE_IN_WIDGET" not in joined_sse

    # Visitor conversation fetch also includes agent reply and excludes internal note
    conv_after = (
        await pub.get(
            f"/api/v1/widget/conversations/{conv_id}",
            headers={"X-Widget-Session": token},
        )
    ).json()
    bodies = [m["body"] for m in conv_after["messages"]]
    assert "Human agent Maya reply visible to Elena!" in bodies
    assert "PRIVATE_AGENT_NOTE_NEVER_VISIBLE_IN_WIDGET" not in bodies

    # Visitor creates tracked support ticket from widget conversation (idempotent on repeat)
    t1 = await pub.post(
        f"/api/v1/widget/conversations/{conv_id}/ticket",
        json={"subject": "Invoice #404 adjustment", "description": "Please credit overcharge."},
        headers={"X-Widget-Session": token},
    )
    assert t1.status_code == 201
    ref_code = t1.json()["ticket_reference_code"]
    assert ref_code.startswith("TKT-")

    t2 = await pub.post(
        f"/api/v1/widget/conversations/{conv_id}/ticket",
        json={"subject": "Duplicate attempt"},
        headers={"X-Widget-Session": token},
    )
    assert t2.status_code == 201
    assert t2.json()["ticket_reference_code"] == ref_code

    # Visitor can close conversation and gets 409 if posting afterwards
    closed_res = await pub.post(
        f"/api/v1/widget/conversations/{conv_id}/close",
        headers={"X-Widget-Session": token},
    )
    assert closed_res.status_code == 200
    assert closed_res.json()["status"] == "closed"
    assert (
        await pub.post(
            f"/api/v1/widget/conversations/{conv_id}/messages",
            json={"body": "after close"},
            headers={"X-Widget-Session": token},
        )
    ).status_code == 409


@pytest.mark.asyncio
async def test_widget_business_hours_offline_state_and_rate_limiting(
    widget_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        widget_env, email="owner-bh@example.com", full_name="Owner BH", org_name="Hours Org"
    )
    org_id = owner["organization_id"]
    c_owner: AsyncClient = owner["client"]

    # Create valid UTC calendar and close today via full-day holiday for offline check
    valid_week = {str(d): [{"start": "09:00", "end": "17:00"}] if d < 5 else [] for d in range(7)}
    cal_res = await c_owner.post(
        "/api/v1/sla/calendars",
        json={
            "name": "Closed Holiday Calendar",
            "timezone": "UTC",
            "weekly_schedule": valid_week,
        },
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert cal_res.status_code == 201, cal_res.text
    cal_id = cal_res.json()["id"]

    holiday_res = await c_owner.post(
        f"/api/v1/sla/calendars/{cal_id}/holidays",
        json={
            "holiday_date": datetime.now(UTC).date().isoformat(),
            "name": "Company Closed Holiday",
            "is_closed": True,
            "override_intervals": [],
        },
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert holiday_res.status_code == 201, holiday_res.text

    cfg = (
        await c_owner.get("/api/v1/settings/widget", headers={"X-Organization-Id": org_id})
    ).json()
    wkey = cfg["widget"]["public_widget_key"]

    upd = await c_owner.put(
        "/api/v1/settings/widget",
        json=_update_payload(
            cfg,
            business_hours_calendar_id=cal_id,
            enforce_business_hours=True,
            offline_message="Agents are asleep until 09:00 UTC.",
        ),
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert upd.status_code == 200
    assert upd.json()["currently_open"] is False

    pub: AsyncClient = widget_env["new_client"]()
    boot = await pub.get(f"/api/v1/widget/bootstrap/{wkey}")
    assert boot.status_code == 200
    assert boot.json()["is_online"] is False
    assert boot.json()["offline_message"] == "Agents are asleep until 09:00 UTC."

    # Enforce session rate limit cleanly (limit = 12 in widget_env)
    await widget_session_rate_limiter.reset_local()
    await widget_env["redis"].delete(f"rate_limit:widget_session:{wkey}:127.0.0.1")
    for _ in range(12):
        ok = await pub.post("/api/v1/widget/sessions", json={"widget_id": wkey})
        assert ok.status_code == 200
    blocked = await pub.post("/api/v1/widget/sessions", json={"widget_id": wkey})
    assert blocked.status_code == 429


def _encode_jwt_segment(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


@pytest.mark.asyncio
async def test_widget_audit_session_revocation_token_rotation_replay_and_spoofing(
    widget_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        widget_env,
        email="owner-rot@example.com",
        full_name="Owner Rotate",
        org_name="Rotate Org",
    )
    agent = await _invite_and_login_member(
        widget_env,
        owner,
        email="agent-rot@example.com",
        full_name="Agent Rotate",
        role_slug="support_agent",
    )
    other_owner = await _register_owner(
        widget_env,
        email="other-rot@example.com",
        full_name="Other Owner",
        org_name="Other Rotate Org",
    )
    org_id = owner["organization_id"]
    c_owner: AsyncClient = owner["client"]
    c_agent: AsyncClient = agent["client"]
    c_other: AsyncClient = other_owner["client"]

    cfg = (
        await c_owner.get("/api/v1/settings/widget", headers={"X-Organization-Id": org_id})
    ).json()
    wkey = cfg["widget"]["public_widget_key"]

    pub: AsyncClient = widget_env["new_client"]()
    s1 = (
        await pub.post(
            "/api/v1/widget/sessions",
            json={"widget_id": wkey, "visitor_name": "Token Tester"},
        )
    ).json()
    token_1 = s1["session_token"]
    vis_1 = s1["visitor_id"]

    conv_res = await pub.post(
        "/api/v1/widget/conversations",
        json={"message": "Audit session lock check"},
        headers={"X-Widget-Session": token_1},
    )
    assert conv_res.status_code == 201
    conv_id = conv_res.json()["conversation"]["id"]

    # 1. Supplying visitor_id alone (no signed token) NEVER restores S1
    no_tok = (
        await pub.post(
            "/api/v1/widget/sessions",
            json={"widget_id": wkey, "visitor_id": vis_1},
        )
    ).json()
    assert no_tok["restored"] is False
    assert no_tok["visitor_id"] != vis_1

    # 2. Supplying mismatched visitor_id alongside S1's token refuses silent restore of S1
    mismatch = (
        await pub.post(
            "/api/v1/widget/sessions",
            json={"widget_id": wkey, "visitor_id": "vis_spoofed_other", "session_token": token_1},
        )
    ).json()
    assert mismatch["restored"] is False
    assert mismatch["visitor_id"] != vis_1

    # 3. Unsigned alg=none, payload-tampered, and 'ver'-stripped tokens are rejected (401)
    header_none = _encode_jwt_segment({"alg": "none", "typ": "JWT"})
    payload_raw = token_1.split(".")[1]
    padded = payload_raw + "=" * (-len(payload_raw) % 4)
    decoded_claims = json.loads(base64.urlsafe_b64decode(padded))
    unsigned_tok = f"{header_none}.{payload_raw}."
    assert (
        await pub.get("/api/v1/widget/conversations", headers={"X-Widget-Session": unsigned_tok})
    ).status_code == 401

    stripped_ver_claims = dict(decoded_claims)
    stripped_ver_claims.pop("ver", None)
    tok_parts = token_1.split(".")
    stripped_tok = f"{tok_parts[0]}.{_encode_jwt_segment(stripped_ver_claims)}.{tok_parts[2]}"
    assert (
        await pub.get("/api/v1/widget/conversations", headers={"X-Widget-Session": stripped_tok})
    ).status_code == 401

    # 4. Token rotation invalidates replay of superseded tokens cleanly
    rot_res = await pub.post(
        "/api/v1/widget/sessions/rotate",
        headers={"X-Widget-Session": token_1},
    )
    assert rot_res.status_code == 200
    token_2 = rot_res.json()["session_token"]
    assert token_2 != token_1
    assert rot_res.json()["visitor_id"] == vis_1

    # Replay of token_1 MUST fail 401, while token_2 continues reading conv_1
    assert (
        await pub.get(
            f"/api/v1/widget/conversations/{conv_id}",
            headers={"X-Widget-Session": token_1},
        )
    ).status_code == 401
    assert (
        await pub.get(
            f"/api/v1/widget/conversations/{conv_id}",
            headers={"X-Widget-Session": token_2},
        )
    ).status_code == 200

    # Rotation via POST /widget/sessions { rotate: true } also invalidates token_2
    rot2_res = await pub.post(
        "/api/v1/widget/sessions",
        json={"widget_id": wkey, "session_token": token_2, "rotate": True},
    )
    assert rot2_res.status_code == 200
    token_3 = rot2_res.json()["session_token"]
    assert token_3 != token_2
    assert (
        await pub.get("/api/v1/widget/conversations", headers={"X-Widget-Session": token_2})
    ).status_code == 401

    # 5. Visitor-initiated revocation invalidates session server-side immediately
    rev_res = await pub.post(
        "/api/v1/widget/sessions/revoke",
        headers={"X-Widget-Session": token_3},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "revoked"
    assert (
        await pub.get(
            f"/api/v1/widget/conversations/{conv_id}",
            headers={"X-Widget-Session": token_3},
        )
    ).status_code == 401
    assert (
        await pub.get(
            f"/api/v1/widget/conversations/{conv_id}/events",
            headers={"X-Widget-Session": token_3},
        )
    ).status_code == 401
    # Cannot restore revoked token
    post_rev_restore = (
        await pub.post(
            "/api/v1/widget/sessions",
            json={"widget_id": wkey, "session_token": token_3},
        )
    ).json()
    assert post_rev_restore["restored"] is False

    # 6. Admin revocation enforces RBAC + tenant boundaries and revokes target session
    s2 = (await pub.post("/api/v1/widget/sessions", json={"widget_id": wkey})).json()
    token_s2 = s2["session_token"]
    async with widget_env["session_factory"]() as db:
        sess_row = await db.scalar(
            select(WidgetVisitorSession).where(
                WidgetVisitorSession.public_visitor_id == s2["visitor_id"]
            )
        )
        assert sess_row is not None
        target_session_id = str(sess_row.id)

    assert (
        await c_agent.post(
            f"/api/v1/settings/widget/sessions/{target_session_id}/revoke",
            headers=_csrf_headers(c_agent, org_id=org_id),
        )
    ).status_code == 403
    assert (
        await c_other.post(
            f"/api/v1/settings/widget/sessions/{target_session_id}/revoke",
            headers=_csrf_headers(c_other, org_id=other_owner["organization_id"]),
        )
    ).status_code == 404

    adm_rev = await c_owner.post(
        f"/api/v1/settings/widget/sessions/{target_session_id}/revoke",
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert adm_rev.status_code == 200
    assert (
        await pub.get("/api/v1/widget/conversations", headers={"X-Widget-Session": token_s2})
    ).status_code == 401


@pytest.mark.asyncio
async def test_widget_audit_cors_preflight_referer_spoofing_and_scheme_smuggling(
    widget_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        widget_env,
        email="owner-cors@example.com",
        full_name="Owner CORS",
        org_name="CORS Org",
    )
    org_id = owner["organization_id"]
    c_owner: AsyncClient = owner["client"]
    pub: AsyncClient = widget_env["new_client"]()

    cfg = (
        await c_owner.get("/api/v1/settings/widget", headers={"X-Organization-Id": org_id})
    ).json()
    wkey = cfg["widget"]["public_widget_key"]

    upd = await c_owner.put(
        "/api/v1/settings/widget",
        json=_update_payload(
            cfg,
            allowed_domains=["help.acme.example", "*.docs.acme.example", "localhost:3000"],
        ),
        headers=_csrf_headers(c_owner, org_id=org_id),
    )
    assert upd.status_code == 200

    # 1. Script bootstrap OPTIONS + GET emit uncredentialed CORS only if approved
    pre = await pub.options(
        f"/api/v1/widget/bootstrap/{wkey}",
        headers={
            "Origin": "https://help.acme.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert pre.status_code == 204
    assert pre.headers.get("access-control-allow-origin") == "https://help.acme.example"
    assert "access-control-allow-credentials" not in {k.lower() for k in pre.headers}

    boot_ok = await pub.get(
        f"/api/v1/widget/bootstrap/{wkey}?origin=https://help.acme.example",
        headers={"Origin": "https://help.acme.example"},
    )
    assert boot_ok.status_code == 200
    assert boot_ok.headers.get("access-control-allow-origin") == "https://help.acme.example"
    assert "access-control-allow-credentials" not in {k.lower() for k in boot_ok.headers}

    # Disallowed Origin does NOT receive Access-Control-Allow-Origin and fails 403
    boot_bad = await pub.get(
        f"/api/v1/widget/bootstrap/{wkey}?origin=https://evil.example",
        headers={"Origin": "https://evil.example"},
    )
    assert boot_bad.status_code == 403
    assert boot_bad.headers.get("access-control-allow-origin") is None

    # 2. CORSMiddleware allows X-Widget-Session on preflight for hosted app origin
    sess_pre = await pub.options(
        "/api/v1/widget/conversations",
        headers={
            "Origin": ORIGIN_HEADER,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "X-Widget-Session",
        },
    )
    assert sess_pre.status_code == 200
    allowed_hdrs = sess_pre.headers.get("access-control-allow-headers", "").lower()
    assert "x-widget-session" in allowed_hdrs

    # 3. Reject opaque 'Origin: null' sandboxed iframe bypass & mismatched Referer spoofing
    assert (
        await pub.get(
            f"/api/v1/widget/bootstrap/{wkey}?origin=https://help.acme.example",
            headers={"Origin": "null"},
        )
    ).status_code == 403
    assert (
        await pub.get(
            f"/api/v1/widget/bootstrap/{wkey}?origin=https://help.acme.example",
            headers={"Referer": "https://evil.example/embed.html"},
        )
    ).status_code == 403

    # 4. Reject javascript: URI scheme smuggling, accept trailing DNS dot, enforce port pinning
    assert (
        await pub.get(
            f"/api/v1/widget/bootstrap/{wkey}?origin=javascript://help.acme.example/%0aalert(1)"
        )
    ).status_code == 403
    assert (
        await pub.get(f"/api/v1/widget/bootstrap/{wkey}?origin=https://help.acme.example.")
    ).status_code == 200
    assert (
        await pub.get(f"/api/v1/widget/bootstrap/{wkey}?origin=http://localhost:3000")
    ).status_code == 200
    assert (
        await pub.get(f"/api/v1/widget/bootstrap/{wkey}?origin=http://localhost:9999")
    ).status_code == 403
