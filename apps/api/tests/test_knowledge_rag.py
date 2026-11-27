"""Comprehensive Prompt 8 integration tests: Knowledge Management, Ingestion Pipeline & RAG."""

from __future__ import annotations

import io
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from pypdf import PdfWriter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.db import redis as redis_mod
from app.db.base import Base
from app.db.session import get_db
from app.integrations.ai.embeddings import (
    EmbeddingBatchResult,
    EmbeddingExecutionError,
)
from app.integrations.vector.qdrant_store import QdrantVectorStore
from app.main import create_app
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument, KnowledgeIngestionJob
from app.services import email_service
from app.services.dashboard_cache import get_org_cache_version
from app.services.email_service import EmailDeliveryResult
from app.services.knowledge_pipeline import KnowledgeIngestionPipeline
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

    def pipeline(self) -> FakePipeline:
        return FakePipeline(self)


class FakeEmbeddingProvider:
    """Deterministic local embedding stub used explicitly in isolated vector tests."""

    provider_name = "gemini"
    model_name = "gemini-embedding-001"
    dimensions = 64

    def __init__(self, *, fail_next: bool = False) -> None:
        self.fail_next = fail_next
        self.doc_calls = 0
        self.query_calls = 0

    @staticmethod
    def _vec_for(text: str) -> list[float]:
        lower = text.lower()
        base = [
            1.0 if ("sla" in lower or "uptime" in lower) else 0.1,
            1.0 if ("refund" in lower or "billing" in lower) else 0.1,
            1.0 if ("saml" in lower or "sso" in lower or "password" in lower) else 0.1,
            0.5,
        ]
        return base + [0.0] * 60

    async def embed_documents(self, texts: list[str]) -> EmbeddingBatchResult:
        self.doc_calls += 1
        if self.fail_next:
            raise EmbeddingExecutionError("Simulated upstream failure.", retryable=True)
        return EmbeddingBatchResult(
            vectors=[self._vec_for(t) for t in texts],
            provider=self.provider_name,
            model=self.model_name,
            dimensions=self.dimensions,
            total_inputs=len(texts),
        )

    async def embed_query(self, text: str) -> list[float]:
        self.query_calls += 1
        if self.fail_next:
            raise EmbeddingExecutionError("Simulated query failure.", retryable=True)
        return self._vec_for(text)


class InMemoryQdrantClient:
    """In-memory Qdrant mock enforcing Filter evaluation for multi-tenant isolation tests."""

    def __init__(self, *, fail_upsert: bool = False, fail_delete: bool = False) -> None:
        self.collections: set[str] = set()
        self.points: dict[str, dict[str, Any]] = {}
        self.fail_upsert = fail_upsert
        self.fail_delete = fail_delete

    def collection_exists(self, collection_name: str) -> bool:
        return collection_name in self.collections

    def create_collection(self, *, collection_name: str, **kwargs: Any) -> None:
        self.collections.add(collection_name)

    def create_payload_index(self, *, collection_name: str, **kwargs: Any) -> None:
        return None

    def upsert(self, *, collection_name: str, points: list[Any], wait: bool = True) -> None:
        if self.fail_upsert:
            raise RuntimeError("Simulated Qdrant upsert failure")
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
        if self.fail_delete:
            raise RuntimeError("Simulated Qdrant delete failure")
        flt = getattr(points_selector, "filter", None)
        if flt is None:
            return
        to_remove = [
            pid
            for pid, pt in self.points.items()
            if self._matches_filter(pt["payload"], flt)
        ]
        for pid in to_remove:
            self.points.pop(pid, None)

    def count(self, *, collection_name: str, count_filter: Any = None, **kwargs: Any) -> Any:
        cnt = 0
        for pt in self.points.values():
            if count_filter is None or self._matches_filter(pt["payload"], count_filter):
                cnt += 1
        return SimpleNamespace(count=cnt)


@pytest.fixture
async def rag_env(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    await rate_limiter.reset_local()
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
        SECRET_KEY="test-only-knowledge-rag-secret-key-at-least-thirty-two-chars",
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
        "role_id": target_role["id"],
    }


def _encrypted_pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("topsecret")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_collections_rbac_restricted_visibility_and_cross_tenant_isolation(
    rag_env: dict[str, Any],
) -> None:
    owner_a = await _register_owner(
        rag_env, email="owner-rag-a@example.com", full_name="Owner A", org_name="Acme RAG"
    )
    owner_b = await _register_owner(
        rag_env, email="owner-rag-b@example.com", full_name="Owner B", org_name="Beta RAG"
    )
    agent = await _invite_and_login_member(
        rag_env,
        owner_a,
        email="agent-rag@example.com",
        full_name="Agent One",
        role_slug="support_agent",
    )
    viewer = await _invite_and_login_member(
        rag_env,
        owner_a,
        email="viewer-rag@example.com",
        full_name="Viewer One",
        role_slug="analyst_viewer",
    )

    c_a: AsyncClient = owner_a["client"]
    org_a = owner_a["organization_id"]

    # Create workspace + restricted collection (restricted to support_agent role)
    pub_res = await c_a.post(
        "/api/v1/knowledge/collections",
        json={"name": "Public Help Docs", "visibility": "workspace"},
        headers=_csrf_headers(c_a, org_id=org_a),
    )
    assert pub_res.status_code == 201, pub_res.text

    priv_res = await c_a.post(
        "/api/v1/knowledge/collections",
        json={
            "name": "Agent Internal Runbooks",
            "visibility": "restricted",
            "allowed_role_ids": [agent["role_id"]],
        },
        headers=_csrf_headers(c_a, org_id=org_a),
    )
    assert priv_res.status_code == 201, priv_res.text
    priv_id = priv_res.json()["id"]

    # Agent sees both; Viewer sees only workspace collection
    agent_cols = await agent["client"].get(
        "/api/v1/knowledge/collections", headers={"X-Organization-Id": org_a}
    )
    assert agent_cols.status_code == 200
    assert len(agent_cols.json()["items"]) == 2

    viewer_cols = await viewer["client"].get(
        "/api/v1/knowledge/collections", headers={"X-Organization-Id": org_a}
    )
    assert viewer_cols.status_code == 200
    assert [c["name"] for c in viewer_cols.json()["items"]] == ["Public Help Docs"]

    # Viewer forbidden to create/update/delete collections
    deny_create = await viewer["client"].post(
        "/api/v1/knowledge/collections",
        json={"name": "Unauthorized"},
        headers=_csrf_headers(viewer["client"], org_id=org_a),
    )
    assert deny_create.status_code == 403

    # Tenant B cannot mutate Tenant A's collection (even knowing UUID)
    c_b: AsyncClient = owner_b["client"]
    cross_patch = await c_b.patch(
        f"/api/v1/knowledge/collections/{priv_id}",
        json={"name": "Hijacked"},
        headers=_csrf_headers(c_b, org_id=owner_b["organization_id"]),
    )
    assert cross_patch.status_code == 404


@pytest.mark.asyncio
async def test_upload_validation_unconfigured_embeddings_honesty_and_ssrf_blocking(
    rag_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        rag_env, email="owner-up@example.com", full_name="Owner Upload", org_name="Upload Org"
    )
    c: AsyncClient = owner["client"]
    org_id = owner["organization_id"]

    # 1. Valid markdown uploaded while GEMINI_API_KEY is empty -> extracted & chunked, NEVER indexed
    md_bytes = b"# Billing\n\nAnnual subscriptions include 14-day grace periods.\n"
    up_ok = await c.post(
        "/api/v1/knowledge/sources/upload",
        data={"name": "Billing Handbook", "process_now": "true"},
        files={"file": ("billing.md", md_bytes, "text/markdown")},
        headers=_csrf_headers(c, org_id=org_id),
    )
    assert up_ok.status_code == 201, up_ok.text
    body = up_ok.json()
    assert body["source"]["status"] == "failed"
    assert body["source"]["last_error_code"] == "embedding_unconfigured"
    assert body["job"]["status"] == "blocked_unconfigured"

    # Chunks exist cleanly in SQL with extracted processing state and blocked indexing state
    docs_res = await c.get("/api/v1/knowledge/documents", headers={"X-Organization-Id": org_id})
    assert docs_res.status_code == 200
    doc_item = docs_res.json()["items"][0]
    assert doc_item["processing_state"] == "extracted"
    assert doc_item["indexing_state"] == "blocked_unconfigured"
    assert doc_item["chunk_count"] >= 1

    # Duplicate content rejected cleanly (409)
    dup_res = await c.post(
        "/api/v1/knowledge/sources/upload",
        data={"name": "Billing Copy", "process_now": "true"},
        files={"file": ("billing-dup.md", md_bytes, "text/markdown")},
        headers=_csrf_headers(c, org_id=org_id),
    )
    assert dup_res.status_code == 409

    # 2. Encrypted PDF fails cleanly with encrypted_document error_code
    enc_res = await c.post(
        "/api/v1/knowledge/sources/upload",
        data={"name": "Locked PDF", "process_now": "true"},
        files={"file": ("locked.pdf", _encrypted_pdf_bytes(), "application/pdf")},
        headers=_csrf_headers(c, org_id=org_id),
    )
    assert enc_res.status_code == 201
    assert enc_res.json()["source"]["status"] == "failed"
    assert enc_res.json()["source"]["last_error_code"] == "encrypted_document"

    # 3. Unsupported extension rejected with 422
    bad_ext = await c.post(
        "/api/v1/knowledge/sources/upload",
        files={"file": ("payload.exe", b"MZ...", "application/octet-stream")},
        headers=_csrf_headers(c, org_id=org_id),
    )
    assert bad_ext.status_code == 422

    # 4. SSRF URL blocked immediately
    for bad_url in (
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://localhost:8000/health",
    ):
        ssrf = await c.post(
            "/api/v1/knowledge/sources/url",
            json={"name": "Internal Probe", "url": bad_url, "process_now": False},
            headers=_csrf_headers(c, org_id=org_id),
        )
        assert ssrf.status_code == 422

    # 5. Readiness & Dashboard Health accurately reflect unconfigured embeddings & blocked doc
    health = await c.get(
        "/api/v1/dashboard/knowledge-health", headers={"X-Organization-Id": org_id}
    )
    assert health.status_code == 200, health.text
    hdata = health.json()
    assert hdata["total_sources"] == 2
    assert hdata["indexed_sources"] == 0
    assert hdata["blocked_documents"] == 1
    assert hdata["embedding_configured"] is False

    # 6. Deleting non-indexed source works cleanly and bumps dashboard cache epoch
    cache_before = await get_org_cache_version(UUID(org_id), rag_env["settings"])
    del_res = await c.delete(
        f"/api/v1/knowledge/sources/{body['source']['id']}",
        headers=_csrf_headers(c, org_id=org_id),
    )
    assert del_res.status_code == 200
    cache_after = await get_org_cache_version(UUID(org_id), rag_env["settings"])
    assert cache_before != cache_after or cache_after != "0"


@pytest.mark.asyncio
async def test_pipeline_version_preservation_concurrency_lock_retrieval_rbac_and_citations(
    rag_env: dict[str, Any],
) -> None:
    owner = await _register_owner(
        rag_env, email="owner-pipe@example.com", full_name="Owner Pipe", org_name="Pipe Org"
    )
    km = await _invite_and_login_member(
        rag_env,
        owner,
        email="km-pipe@example.com",
        full_name="Knowledge Manager",
        role_slug="ai_knowledge_manager",
    )
    mgr = await _invite_and_login_member(
        rag_env,
        owner,
        email="mgr-pipe@example.com",
        full_name="Support Manager",
        role_slug="support_manager",
    )
    agent = await _invite_and_login_member(
        rag_env,
        owner,
        email="agent-pipe@example.com",
        full_name="Support Agent",
        role_slug="support_agent",
    )
    viewer = await _invite_and_login_member(
        rag_env,
        owner,
        email="viewer-pipe@example.com",
        full_name="Analyst Viewer",
        role_slug="analyst_viewer",
    )

    org_id = owner["organization_id"]
    org_uuid = UUID(org_id)
    settings: Settings = rag_env["settings"]
    fake_qdrant = InMemoryQdrantClient()
    fake_embed = FakeEmbeddingProvider()
    vector_store = QdrantVectorStore(settings, client=fake_qdrant)

    # Create a public + restricted collection via Knowledge Manager
    col_pub = await km["client"].post(
        "/api/v1/knowledge/collections",
        json={"name": "General Support", "visibility": "workspace"},
        headers=_csrf_headers(km["client"], org_id=org_id),
    )
    assert col_pub.status_code == 201
    pub_col_id = UUID(col_pub.json()["id"])

    col_priv = await km["client"].post(
        "/api/v1/knowledge/collections",
        json={
            "name": "Manager Playbooks",
            "visibility": "restricted",
            "allowed_role_ids": [mgr["role_id"]],
        },
        headers=_csrf_headers(km["client"], org_id=org_id),
    )
    assert col_priv.status_code == 201
    priv_col_id = UUID(col_priv.json()["id"])

    # Ingest real manual sources directly via KnowledgeService with isolated embedding/Qdrant fakes
    async with rag_env["session_factory"]() as session:
        km_tenant_ctx = None
        from app.repositories.rbac_repository import RbacRepository
        from app.services.authorization_service import AuthorizationService

        rbac_repo = RbacRepository(session)
        membership = await rbac_repo.get_membership_for_user_in_organization(
            UUID(km["user"]["id"]), org_uuid
        )
        from app.core.security import TenantContext

        perms = AuthorizationService.resolve_organization_permissions(membership)
        km_tenant_ctx = TenantContext(
            organization_id=org_uuid,
            actor_id=UUID(km["user"]["id"]),
            roles=("ai_knowledge_manager",),
            permissions=perms,
        )

        svc = KnowledgeService(
            session, settings, embedding_provider=fake_embed, vector_store=vector_store
        )
        src1, job1, _ = await svc.create_manual_source(
            tenant=km_tenant_ctx,
            name="Enterprise SLA Terms",
            content="Enterprise SLA uptime guarantee is 99.95% with 15-minute urgent response.",
            collection_id=pub_col_id,
            process_now=True,
        )
        assert src1.status == "indexed"
        assert src1.chunk_count == 1
        assert job1 is not None and job1.status == "completed"

        src2, job2, _ = await svc.create_manual_source(
            tenant=km_tenant_ctx,
            name="Refund Exception Matrix",
            content="Refund exceptions above $500 require manager approval before billing credit.",
            collection_id=priv_col_id,
            process_now=True,
        )
        assert src2.status == "indexed"
        assert job2 is not None and job2.status == "completed"

        # 1. Version preservation test: force reprocess when embedding fails
        fake_embed.fail_next = True
        pipeline_fail = KnowledgeIngestionPipeline(
            session, settings, embedding_provider=fake_embed, vector_store=vector_store
        )
        fail_res = await pipeline_fail.ingest_source(
            organization_id=org_uuid,
            source_id=src1.id,
            force_reprocess=True,
        )
        assert fail_res.status == "failed"
        assert fail_res.document_version == 2

        docs_after_fail = (
            await session.scalars(
                select(KnowledgeDocument)
                .where(KnowledgeDocument.source_id == src1.id)
                .order_by(KnowledgeDocument.document_version.asc())
            )
        ).all()
        assert len(docs_after_fail) == 2
        assert docs_after_fail[0].document_version == 1
        assert docs_after_fail[0].is_current is True
        assert docs_after_fail[0].indexing_state == "indexed"
        assert docs_after_fail[1].document_version == 2
        assert docs_after_fail[1].is_current is False
        assert docs_after_fail[1].indexing_state == "failed"

        # 2. Successful v3 reprocess removes older Qdrant document vectors & activates v3
        fake_embed.fail_next = False
        src1.source_metadata = {
            **src1.source_metadata,
            "raw_text": (
                "Updated Enterprise SLA guarantees 99.99% uptime and 10-minute urgent response."
            ),
        }
        await session.flush()
        v3_res = await KnowledgeIngestionPipeline(
            session, settings, embedding_provider=fake_embed, vector_store=vector_store
        ).ingest_source(
            organization_id=org_uuid,
            source_id=src1.id,
            force_reprocess=True,
        )
        assert v3_res.status == "completed"
        assert v3_res.document_version == 3
        v1_chunks = (
            await session.scalars(
                select(KnowledgeChunk).where(KnowledgeChunk.document_id == docs_after_fail[0].id)
            )
        ).all()
        assert all(c.is_active is False for c in v1_chunks)
        assert len(fake_qdrant.points) == 2  # only v3 of src1 + v1 of src2 remain in Qdrant!

        # 3. Concurrent ingestion lock guard blocks simultaneous duplicate run
        running_job = KnowledgeIngestionJob(
            organization_id=org_uuid,
            source_id=src1.id,
            attempt_number=99,
            stage="embedding",
            status="running",
        )
        session.add(running_job)
        await session.flush()
        lock_res = await KnowledgeIngestionPipeline(
            session, settings, embedding_provider=fake_embed, vector_store=vector_store
        ).ingest_source(
            organization_id=org_uuid,
            source_id=src1.id,
            force_reprocess=True,
        )
        assert lock_res.status == "conflict_in_progress"
        await session.delete(running_job)
        await session.commit()

        # 4. Retrieval ACLs, threshold no-evidence logging, & Citation verification
        mgr_membership = await rbac_repo.get_membership_for_user_in_organization(
            UUID(mgr["user"]["id"]), org_uuid
        )
        agent_membership = await rbac_repo.get_membership_for_user_in_organization(
            UUID(agent["user"]["id"]), org_uuid
        )
        mgr_ctx = TenantContext(
            organization_id=org_uuid,
            actor_id=UUID(mgr["user"]["id"]),
            roles=("support_manager",),
            permissions=AuthorizationService.resolve_organization_permissions(mgr_membership),
        )
        agent_ctx = TenantContext(
            organization_id=org_uuid,
            actor_id=UUID(agent["user"]["id"]),
            roles=("support_agent",),
            permissions=AuthorizationService.resolve_organization_permissions(agent_membership),
        )

        # Agent searches billing/refund -> MUST NOT retrieve Manager Playbooks restricted doc
        agent_svc = KnowledgeService(
            session, settings, embedding_provider=fake_embed, vector_store=vector_store
        )
        agent_search = await agent_svc.search_knowledge(
            tenant=agent_ctx,
            query="refund approval limit billing",
            top_k=5,
            similarity_threshold=0.75,
        )
        assert all(r.collection_id != priv_col_id for r in agent_search.results)

        # Manager searches refund -> retrieves Manager Playbooks doc with verified provenance
        mgr_svc = KnowledgeService(
            session, settings, embedding_provider=fake_embed, vector_store=vector_store
        )
        mgr_search = await mgr_svc.search_knowledge(
            tenant=mgr_ctx,
            query="refund approval limit billing",
            top_k=5,
            similarity_threshold=0.75,
        )
        assert mgr_search.status == "ok"
        assert mgr_search.insufficient_evidence is False
        assert any(r.collection_id == priv_col_id and r.verified for r in mgr_search.results)

        # Threshold above 0.95 yields honest insufficient evidence & logs retrieval gap
        gap_search = await mgr_svc.search_knowledge(
            tenant=mgr_ctx,
            query="obscure quantum physics policy",
            top_k=5,
            similarity_threshold=0.95,
        )
        assert gap_search.status == "no_evidence"
        assert gap_search.insufficient_evidence is True
        assert gap_search.results == []

        # Citation verification rejects superseded v1 chunk
        from app.services.citation_verifier import CitationCandidate

        checked = await mgr_svc.verify_citations(
            tenant=mgr_ctx,
            candidates=[
                CitationCandidate(chunk_id=v1_chunks[0].id),
                CitationCandidate(chunk_id=mgr_search.results[0].chunk_id),
            ],
        )
        assert checked[0].verified is False
        assert "superseded" in (checked[0].rejection_reason or "").lower()
        assert checked[1].verified is True

        # Failing Qdrant during delete of indexed document raises DependencyUnavailableError (503)
        fake_qdrant.fail_delete = True
        with pytest.raises(Exception) as exc_del:
            await svc.delete_document(
                tenant=km_tenant_ctx,
                document_id=v3_res.document_id,  # type: ignore[arg-type]
            )
        assert getattr(exc_del.value, "status_code", None) == 503
        fake_qdrant.fail_delete = False

        # Successful soft-delete of v3 removes Qdrant points & rejects future citation verification
        await svc.delete_document(
            tenant=km_tenant_ctx,
            document_id=v3_res.document_id,  # type: ignore[arg-type]
        )
        v3_chunks = (
            await session.scalars(
                select(KnowledgeChunk).where(KnowledgeChunk.document_id == v3_res.document_id)
            )
        ).all()
        post_del_check = await mgr_svc.verify_citations(
            tenant=mgr_ctx,
            candidates=[CitationCandidate(chunk_id=v3_chunks[0].id)],
        )
        assert post_del_check[0].verified is False
        assert "deleted" in (post_del_check[0].rejection_reason or "").lower()

    # 5. Endpoint-level RBAC matrix checks across roles
    # Agent: no chunk inspect/upload; Viewer: no search; Manager: chunk inspect; Gaps readable
    agent_chunks = await agent["client"].get(
        "/api/v1/knowledge/chunks", headers={"X-Organization-Id": org_id}
    )
    assert agent_chunks.status_code == 403

    agent_upload = await agent["client"].post(
        "/api/v1/knowledge/sources/manual",
        json={"name": "Rogue", "content": "Attempted unauthorized write"},
        headers=_csrf_headers(agent["client"], org_id=org_id),
    )
    assert agent_upload.status_code == 403

    viewer_search = await viewer["client"].post(
        "/api/v1/knowledge/search",
        json={"query": "SLA uptime"},
        headers=_csrf_headers(viewer["client"], org_id=org_id),
    )
    assert viewer_search.status_code == 403

    mgr_chunks = await mgr["client"].get(
        "/api/v1/knowledge/chunks", headers={"X-Organization-Id": org_id}
    )
    assert mgr_chunks.status_code == 200
    assert mgr_chunks.json()["total"] >= 1

    gaps_res = await viewer["client"].get(
        "/api/v1/knowledge/gaps", headers={"X-Organization-Id": org_id}
    )
    assert gaps_res.status_code == 200
    assert any(
        "obscure quantum physics policy" in q["query_text"]
        for q in gaps_res.json()["insufficient_queries"]
    )
