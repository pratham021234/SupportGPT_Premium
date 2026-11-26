"""Backend tests for Prompt 4 onboarding, invitations, knowledge ingestion, and readiness."""

from __future__ import annotations

import io
import socket
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import docx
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
from app.models.knowledge import KnowledgeDocument, KnowledgeSource
from app.models.organization_membership import OrganizationMembership
from app.models.rbac_audit_event import RbacAuditEvent
from app.models.role import Role
from app.models.team_invitation import TeamInvitation
from app.models.user import User
from app.models.user_role_assignment import UserRoleAssignment
from app.services import email_service
from app.services.email_service import EmailDeliveryResult
from app.services.rbac_seed import ensure_rbac_seeded

ORIGIN_HEADER = "http://localhost:3000"


class MailRecorder:
    """In-memory email capturer extracting verification and invitation links."""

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
        return EmailDeliveryResult(sent=True, status="sent", detail="Mock SMTP delivered.")

    def last_token(self) -> str:
        text = self.messages[-1]["text_body"]
        for line in text.splitlines():
            if "http" in line and ": " in line:
                url = line.split(": ", 1)[1].strip()
                token = parse_qs(urlparse(url).query).get("token", [""])[0]
                if token:
                    return token
        raise AssertionError("Token URL not found in captured email body.")


@pytest.fixture
async def onboarding_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> AsyncIterator[dict[str, Any]]:
    """Isolated FastAPI app, SQLite async DB, temp file storage, and mocked SMTP."""
    await rate_limiter.reset_local()
    recorder = MailRecorder()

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
        SECRET_KEY="test-only-onboarding-secret-key-at-least-thirty-two",
        FRONTEND_PUBLIC_URL=ORIGIN_HEADER,
        CORS_ORIGINS=[ORIGIN_HEADER],
        TRUSTED_ORIGINS=[ORIGIN_HEADER],
        KNOWLEDGE_STORAGE_DIR=str(tmp_path / "knowledge"),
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

    base_client = _new_client()
    yield {
        "app": app,
        "client": base_client,
        "new_client": _new_client,
        "session_factory": session_factory,
        "recorder": recorder,
        "storage_dir": tmp_path / "knowledge",
    }

    for client in created_clients:
        await client.aclose()
    await engine.dispose()


async def _register_owner_client(
    env: dict[str, Any],
    *,
    email: str,
    full_name: str,
    org_name: str,
    password: str = "CorrectHorseBatteryStaple!",
) -> tuple[AsyncClient, dict[str, Any], str]:
    client: AsyncClient = env["new_client"]()
    recorder: MailRecorder = env["recorder"]

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "work_email": email,
            "organization_name": org_name,
            "password": password,
            "confirm_password": password,
            "accept_terms": True,
        },
        headers={"Origin": ORIGIN_HEADER},
    )
    assert reg.status_code == 201, reg.text
    ver = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": recorder.last_token()},
        headers={"Origin": ORIGIN_HEADER},
    )
    assert ver.status_code == 200, ver.text

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "remember_me": False},
        headers={"Origin": ORIGIN_HEADER},
    )
    assert login.status_code == 200, login.text
    body = login.json()
    return client, body["user"], body["csrf_token"]


async def _add_member_with_role(
    env: dict[str, Any],
    *,
    organization_id: UUID,
    email: str,
    full_name: str,
    role_slug: str,
    password: str = "CorrectHorseBatteryStaple!",
) -> tuple[User, AsyncClient, str]:
    sf: async_sessionmaker[AsyncSession] = env["session_factory"]
    async with sf() as session:
        user = User(
            full_name=full_name,
            email=email.lower(),
            password_hash=hash_password(password),
            is_email_verified=True,
            email_verified_at=datetime.now(UTC),
            status="active",
            terms_accepted_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()

        role = await session.scalar(
            select(Role).where(Role.slug == role_slug, Role.organization_id.is_(None)).limit(1)
        )
        assert role is not None
        membership = OrganizationMembership(
            user_id=user.id,
            organization_id=organization_id,
            role=role_slug,
            status="active",
            is_default=True,
        )
        session.add(membership)
        await session.flush()
        session.add(UserRoleAssignment(membership_id=membership.id, role_id=role.id))
        await session.commit()

    client: AsyncClient = env["new_client"]()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "remember_me": False},
        headers={"Origin": ORIGIN_HEADER},
    )
    assert login.status_code == 200, login.text
    return user, client, login.json()["csrf_token"]


def _headers(csrf_token: str) -> dict[str, str]:
    return {"Origin": ORIGIN_HEADER, "X-CSRF-Token": csrf_token}


def _make_docx_bytes(paragraph: str) -> bytes:
    document = docx.Document()
    document.add_paragraph(paragraph)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_onboarding_persistence_resume_concurrency_and_validation(
    onboarding_env: dict[str, Any],
) -> None:
    """Onboarding initializes cleanly, enforces concurrency locks, and resumes after re-login."""
    owner_client, owner_profile, owner_csrf = await _register_owner_client(
        onboarding_env,
        email="owner@northstar.example",
        full_name="Elena Vance",
        org_name="Northstar Support",
    )
    org_id = UUID(owner_profile["current_organization"]["id"])

    init_state = (await owner_client.get("/api/v1/onboarding")).json()
    assert init_state["status"] == "not_started"
    assert init_state["current_step"] == "welcome"
    assert init_state["completed_steps"] == []

    started = await owner_client.post(
        "/api/v1/onboarding/start",
        json={"expected_version": init_state["version"]},
        headers=_headers(owner_csrf),
    )
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"
    assert started.json()["current_step"] == "organization_profile"

    # Mandatory organization_profile cannot be marked complete solely via progress API
    prog_resp = await owner_client.patch(
        "/api/v1/onboarding/progress",
        json={"current_step": "organization_profile", "mark_reviewed": True},
        headers=_headers(owner_csrf),
    )
    assert prog_resp.status_code == 200
    assert "organization_profile" not in prog_resp.json()["completed_steps"]

    # Reject SSRF website URL inside organization profile
    bad_site = await owner_client.put(
        "/api/v1/onboarding/organization-profile",
        json={
            "name": "Northstar Global",
            "website_url": "http://127.0.0.1:8080/internal",
            "country": "United States",
            "timezone": "America/New_York",
            "default_language": "en",
            "support_email": "help@northstar.example",
        },
        headers=_headers(owner_csrf),
    )
    assert bad_site.status_code == 400

    # Save valid profile cleanly
    prof_state = (await owner_client.get("/api/v1/onboarding/organization-profile")).json()
    saved_prof = await owner_client.put(
        "/api/v1/onboarding/organization-profile",
        json={
            "name": "Northstar Enterprise",
            "website_url": "https://northstar.example",
            "industry": "Developer Tools",
            "company_size": "51-200",
            "country": "United States",
            "timezone": "America/New_York",
            "default_language": "en",
            "support_email": "Support@Northstar.Example",
            "description": "Enterprise observability platform.",
            "expected_version": prof_state["onboarding_version"],
        },
        headers=_headers(owner_csrf),
    )
    assert saved_prof.status_code == 200
    assert saved_prof.json()["support_email"] == "support@northstar.example"

    # Optimistic concurrency protection blocks stale expected_version overwrites
    stale_save = await owner_client.put(
        "/api/v1/onboarding/organization-profile",
        json={
            "name": "Stale Overwrite",
            "country": "Canada",
            "timezone": "UTC",
            "default_language": "en",
            "support_email": "stale@northstar.example",
            "expected_version": prof_state["onboarding_version"],
        },
        headers=_headers(owner_csrf),
    )
    assert stale_save.status_code == 409
    assert stale_save.json()["error"]["code"] == "onboarding_version_conflict"

    # Second session / re-login & Admin member see consistent persisted organization progress
    _, admin_client, _ = await _add_member_with_role(
        onboarding_env,
        organization_id=org_id,
        email="admin@northstar.example",
        full_name="Alex Admin",
        role_slug="admin",
    )
    resumed = (await admin_client.get("/api/v1/onboarding")).json()
    assert resumed["organization_name"] == "Northstar Enterprise"
    assert "organization_profile" in resumed["completed_steps"]
    assert resumed["current_step"] == "workspace_setup"


@pytest.mark.asyncio
async def test_onboarding_rbac_boundaries_and_cross_tenant_isolation(
    onboarding_env: dict[str, Any],
) -> None:
    """Enforce backend permissions per role and isolate tenants from cross-org inspection."""
    owner_a, profile_a, csrf_a = await _register_owner_client(
        onboarding_env,
        email="ownera@alpha.example",
        full_name="Owner Alpha",
        org_name="Alpha Org",
    )
    owner_b, _, csrf_b = await _register_owner_client(
        onboarding_env,
        email="ownerb@beta.example",
        full_name="Owner Beta",
        org_name="Beta Org",
    )
    org_a_id = UUID(profile_a["current_organization"]["id"])

    _, agent_client, agent_csrf = await _add_member_with_role(
        onboarding_env,
        organization_id=org_a_id,
        email="agent@alpha.example",
        full_name="Agent Alpha",
        role_slug="support_agent",
    )
    _, analyst_client, analyst_csrf = await _add_member_with_role(
        onboarding_env,
        organization_id=org_a_id,
        email="analyst@alpha.example",
        full_name="Analyst Alpha",
        role_slug="analyst_viewer",
    )
    _, ai_mgr_client, ai_mgr_csrf = await _add_member_with_role(
        onboarding_env,
        organization_id=org_a_id,
        email="aimgr@alpha.example",
        full_name="AI Mgr Alpha",
        role_slug="ai_knowledge_manager",
    )

    # Support Agent cannot view or mutate administrative onboarding endpoints
    assert (await agent_client.get("/api/v1/onboarding")).status_code == 403
    assert (
        await agent_client.put(
            "/api/v1/onboarding/workspace",
            json={"name": "Nope", "default_language": "en", "timezone": "UTC"},
            headers=_headers(agent_csrf),
        )
    ).status_code == 403

    # Analyst / Viewer is strictly read-only
    assert (await analyst_client.get("/api/v1/onboarding")).status_code == 200
    assert (
        await analyst_client.put(
            "/api/v1/onboarding/organization-profile",
            json={
                "name": "Bypass",
                "country": "US",
                "timezone": "UTC",
                "default_language": "en",
                "support_email": "x@alpha.example",
            },
            headers=_headers(analyst_csrf),
        )
    ).status_code == 403

    # AI / Knowledge Manager CAN add knowledge & configure AI, CANNOT edit workspace or invite
    faq_ok = await ai_mgr_client.post(
        "/api/v1/onboarding/knowledge-sources/faq",
        json={
            "name": "SLA Guarantees",
            "question": "What are enterprise response SLAs?",
            "answer": "Enterprise workspaces receive 4-hour response SLAs during business hours.",
        },
        headers=_headers(ai_mgr_csrf),
    )
    assert faq_ok.status_code == 201
    source_a_id = faq_ok.json()["id"]

    roles_a = (await owner_a.get("/api/v1/rbac/roles")).json()["roles"]
    agent_role_id = next(r["id"] for r in roles_a if r["slug"] == "support_agent")
    assert (
        await ai_mgr_client.post(
            "/api/v1/onboarding/invitations",
            json={"emails": ["new@alpha.example"], "role_ids": [agent_role_id]},
            headers=_headers(ai_mgr_csrf),
        )
    ).status_code == 403

    # Cross-tenant isolation: Org B Owner gets 404 on Org A knowledge source ID
    assert (
        await owner_b.patch(
            f"/api/v1/onboarding/knowledge-sources/{source_a_id}",
            json={"action": "disable"},
            headers=_headers(csrf_b),
        )
    ).status_code == 404
    assert (
        await owner_b.delete(
            f"/api/v1/onboarding/knowledge-sources/{source_a_id}",
            headers=_headers(csrf_b),
        )
    ).status_code == 404
    assert csrf_a


@pytest.mark.asyncio
async def test_team_invitations_security_delegation_expiry_and_acceptance(
    onboarding_env: dict[str, Any],
) -> None:
    """Test invitation token hashing, role delegation, expiry, revoke, and single-use accept."""
    sf: async_sessionmaker[AsyncSession] = onboarding_env["session_factory"]
    recorder: MailRecorder = onboarding_env["recorder"]

    owner_client, owner_profile, owner_csrf = await _register_owner_client(
        onboarding_env,
        email="owner@teamtest.example",
        full_name="Owner Team",
        org_name="TeamTest Corp",
    )
    org_id = UUID(owner_profile["current_organization"]["id"])
    _, admin_client, admin_csrf = await _add_member_with_role(
        onboarding_env,
        organization_id=org_id,
        email="admin@teamtest.example",
        full_name="Admin Team",
        role_slug="admin",
    )

    roles = (await owner_client.get("/api/v1/rbac/roles")).json()["roles"]
    by_slug = {r["slug"]: r for r in roles}
    owner_role_id = by_slug["owner"]["id"]
    agent_role_id = by_slug["support_agent"]["id"]

    # Never allow granting Organization Owner via invitations
    owner_invite_blocked = await owner_client.post(
        "/api/v1/onboarding/invitations",
        json={"emails": ["escalate@teamtest.example"], "role_ids": [owner_role_id]},
        headers=_headers(owner_csrf),
    )
    assert owner_invite_blocked.status_code == 403

    # Admin cannot invite with a custom role containing billing.manage
    billing_custom = (
        await owner_client.post(
            "/api/v1/rbac/roles",
            json={"name": "Billing Auditor", "permissions": ["billing.manage"]},
            headers=_headers(owner_csrf),
        )
    ).json()
    admin_esc_blocked = await admin_client.post(
        "/api/v1/onboarding/invitations",
        json={"emails": ["b@teamtest.example"], "role_ids": [billing_custom["id"]]},
        headers=_headers(admin_csrf),
    )
    assert admin_esc_blocked.status_code == 403

    # Cannot invite existing org member
    dup_member = await owner_client.post(
        "/api/v1/onboarding/invitations",
        json={"emails": ["admin@teamtest.example"], "role_ids": [agent_role_id]},
        headers=_headers(owner_csrf),
    )
    assert dup_member.status_code == 409
    assert dup_member.json()["error"]["code"] == "already_organization_member"

    # Valid invite stores hashed token and blocks duplicate pending invite
    inv_resp = await owner_client.post(
        "/api/v1/onboarding/invitations",
        json={"emails": ["newagent@teamtest.example"], "role_ids": [agent_role_id]},
        headers=_headers(owner_csrf),
    )
    assert inv_resp.status_code == 201
    inv_item = inv_resp.json()["invitations"][0]
    first_token = recorder.last_token()

    async with sf() as session:
        db_inv = await session.scalar(
            select(TeamInvitation).where(TeamInvitation.id == UUID(inv_item["id"]))
        )
        assert db_inv is not None
        assert db_inv.token_hash != first_token
        assert first_token not in recorder.messages[-1]["subject"]

    dup_pending = await owner_client.post(
        "/api/v1/onboarding/invitations",
        json={"emails": ["newagent@teamtest.example"], "role_ids": [agent_role_id]},
        headers=_headers(owner_csrf),
    )
    assert dup_pending.status_code == 409
    assert dup_pending.json()["error"]["code"] == "duplicate_pending_invitation"

    # Resend rotates token so the first token becomes invalid immediately
    resend_resp = await owner_client.post(
        f"/api/v1/onboarding/invitations/{inv_item['id']}/resend",
        headers=_headers(owner_csrf),
    )
    assert resend_resp.status_code == 200
    second_token = recorder.last_token()
    assert second_token != first_token

    base_client: AsyncClient = onboarding_env["client"]
    assert (
        await base_client.get(f"/api/v1/invitations/inspect?token={first_token}")
    ).status_code == 400

    # New-user acceptance creates account, membership, roles, sets cookies, and is single-use
    accept_client: AsyncClient = onboarding_env["new_client"]()
    new_user_accept = await accept_client.post(
        "/api/v1/invitations/accept-new-user",
        json={
            "token": second_token,
            "full_name": "Jordan Agent",
            "password": "CorrectHorseBatteryStaple!",
            "confirm_password": "CorrectHorseBatteryStaple!",
            "accept_terms": True,
        },
        headers={"Origin": ORIGIN_HEADER},
    )
    assert new_user_accept.status_code == 200
    accepted_user = new_user_accept.json()["user"]
    assert accepted_user["current_organization"]["roles"] == ["support_agent"]

    # Replay fails cleanly
    replay = await base_client.post(
        "/api/v1/invitations/accept-new-user",
        json={
            "token": second_token,
            "full_name": "Replay User",
            "password": "CorrectHorseBatteryStaple!",
            "confirm_password": "CorrectHorseBatteryStaple!",
            "accept_terms": True,
        },
        headers={"Origin": ORIGIN_HEADER},
    )
    assert replay.status_code == 400
    assert replay.json()["error"]["code"] == "invitation_already_used"

    # Existing user in Org B invited into TeamTest Corp must sign in rather than register
    other_org_client, _, other_csrf = await _register_owner_client(
        onboarding_env,
        email="multi@other.example",
        full_name="Multi Org User",
        org_name="Other Org",
    )
    cross_inv = await owner_client.post(
        "/api/v1/onboarding/invitations",
        json={"emails": ["multi@other.example"], "role_ids": [agent_role_id]},
        headers=_headers(owner_csrf),
    )
    assert cross_inv.status_code == 201
    cross_token = recorder.last_token()

    # Existing user cannot re-register via accept-new-user
    must_login = await base_client.post(
        "/api/v1/invitations/accept-new-user",
        json={
            "token": cross_token,
            "full_name": "Multi Spoof",
            "password": "CorrectHorseBatteryStaple!",
            "confirm_password": "CorrectHorseBatteryStaple!",
            "accept_terms": True,
        },
        headers={"Origin": ORIGIN_HEADER},
    )
    assert must_login.status_code == 409
    assert must_login.json()["error"]["code"] == "account_exists_authentication_required"

    # Wrong authenticated user (admin) cannot hijack someone else's invitation token
    wrong_user_accept = await admin_client.post(
        "/api/v1/invitations/accept",
        json={"token": cross_token},
        headers=_headers(admin_csrf),
    )
    assert wrong_user_accept.status_code == 403

    # Matching authenticated user accepts cleanly
    match_accept = await other_org_client.post(
        "/api/v1/invitations/accept",
        json={"token": cross_token},
        headers=_headers(other_csrf),
    )
    assert match_accept.status_code == 200
    me_after = (await other_org_client.get("/api/v1/auth/me")).json()
    assert len(me_after["memberships"]) == 2

    # Expired & Revoked states
    exp_inv = (
        await owner_client.post(
            "/api/v1/onboarding/invitations",
            json={"emails": ["expired@teamtest.example"], "role_ids": [agent_role_id]},
            headers=_headers(owner_csrf),
        )
    ).json()["invitations"][0]
    exp_token = recorder.last_token()
    async with sf() as session:
        row = await session.scalar(
            select(TeamInvitation).where(TeamInvitation.id == UUID(exp_inv["id"]))
        )
        assert row is not None
        row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        await session.commit()

    insp_exp = (await base_client.get(f"/api/v1/invitations/inspect?token={exp_token}")).json()
    assert insp_exp["status"] == "expired"
    assert insp_exp["valid"] is False

    rev_inv = (
        await owner_client.post(
            "/api/v1/onboarding/invitations",
            json={"emails": ["revoked@teamtest.example"], "role_ids": [agent_role_id]},
            headers=_headers(owner_csrf),
        )
    ).json()["invitations"][0]
    rev_token = recorder.last_token()
    revoked = await owner_client.post(
        f"/api/v1/onboarding/invitations/{rev_inv['id']}/revoke",
        headers=_headers(owner_csrf),
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"
    assert (await base_client.get(f"/api/v1/invitations/inspect?token={rev_token}")).json()[
        "status"
    ] == "revoked"


@pytest.mark.asyncio
async def test_knowledge_sources_validation_ssrf_and_honest_dependencies(
    onboarding_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Validate file parsing, duplicate hashes, SSRF blocks, and honest non-indexed states."""
    sf: async_sessionmaker[AsyncSession] = onboarding_env["session_factory"]
    owner_client, profile, csrf = await _register_owner_client(
        onboarding_env,
        email="knowledge@kcorp.example",
        full_name="Kate Knowledge",
        org_name="KCorp",
    )
    org_id = UUID(profile["current_organization"]["id"])

    # Valid DOCX upload -> parses chunks cleanly, stays 'pending' (NOT falsely 'indexed')
    docx_bytes = _make_docx_bytes("Enterprise refund window is 30 days after purchase date.")
    up_ok = await owner_client.post(
        "/api/v1/onboarding/knowledge-sources/upload",
        data={"name": "Refund Policy"},
        files={
            "file": (
                "refund_policy.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=_headers(csrf),
    )
    assert up_ok.status_code == 201, up_ok.text
    src_data = up_ok.json()
    assert src_data["status"] == "pending"
    assert src_data["chunk_count"] >= 1

    # Retrying when Redis/Qdrant unavailable fails honestly instead of faking indexed status
    retry_resp = await owner_client.patch(
        f"/api/v1/onboarding/knowledge-sources/{src_data['id']}",
        json={"action": "retry"},
        headers=_headers(csrf),
    )
    assert retry_resp.status_code == 200
    assert retry_resp.json()["status"] == "failed"
    assert retry_resp.json()["error_message"]

    # Rejects unsafe executable upload & binary spoofed PDF
    bad_ext = await owner_client.post(
        "/api/v1/onboarding/knowledge-sources/upload",
        files={"file": ("payload.exe", b"MZ...", "application/octet-stream")},
        headers=_headers(csrf),
    )
    assert bad_ext.status_code == 400
    bad_pdf = await owner_client.post(
        "/api/v1/onboarding/knowledge-sources/upload",
        files={"file": ("fake.pdf", b"not-a-pdf", "application/pdf")},
        headers=_headers(csrf),
    )
    assert bad_pdf.status_code == 400

    # Rejects SSRF local/metadata/private IP URLs and private DNS resolution
    for unsafe_url in (
        "http://localhost:8000/secret",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/internal",
        "file:///etc/passwd",
    ):
        ssrf_resp = await owner_client.post(
            "/api/v1/onboarding/knowledge-sources/website",
            json={"name": "Bad SSRF", "source_url": unsafe_url},
            headers=_headers(csrf),
        )
        assert ssrf_resp.status_code == 400, unsafe_url

    def _private_dns(*_args: Any, **_kwargs: Any) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.10.20", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", _private_dns)
    dns_ssrf = await owner_client.post(
        "/api/v1/onboarding/knowledge-sources/website",
        json={"name": "DNS Rebind", "source_url": "https://rebind.evil.example/docs"},
        headers=_headers(csrf),
    )
    assert dns_ssrf.status_code == 400
    assert dns_ssrf.json()["error"]["code"] == "ssrf_blocked_host"

    # Delete source cleanly removes DB document chunks & staged file
    del_resp = await owner_client.delete(
        f"/api/v1/onboarding/knowledge-sources/{src_data['id']}",
        headers=_headers(csrf),
    )
    assert del_resp.status_code == 200
    async with sf() as session:
        remaining = list(
            (
                await session.scalars(
                    select(KnowledgeSource).where(KnowledgeSource.organization_id == org_id)
                )
            ).all()
        )
        docs = list(
            (
                await session.scalars(
                    select(KnowledgeDocument).where(KnowledgeDocument.organization_id == org_id)
                )
            ).all()
        )
        assert remaining == []
        assert docs == []


@pytest.mark.asyncio
async def test_setup_completion_blocking_readiness_and_test_agent_honesty(
    onboarding_env: dict[str, Any],
) -> None:
    """Backend blocks incomplete setup completion, tests AI honestly, and audits completion."""
    sf: async_sessionmaker[AsyncSession] = onboarding_env["session_factory"]
    owner_client, profile, csrf = await _register_owner_client(
        onboarding_env,
        email="launch@rocket.example",
        full_name="Leo Launch",
        org_name="Rocket Labs",
    )
    org_id = UUID(profile["current_organization"]["id"])

    # Cannot bypass incomplete steps by calling complete directly
    premature = await owner_client.post(
        "/api/v1/onboarding/complete",
        json={},
        headers=_headers(csrf),
    )
    assert premature.status_code == 409
    assert premature.json()["error"]["code"] == "onboarding_requirements_incomplete"

    # Configure Organization Profile
    assert (
        await owner_client.put(
            "/api/v1/onboarding/organization-profile",
            json={
                "name": "Rocket Labs Inc",
                "country": "United Kingdom",
                "timezone": "Europe/London",
                "default_language": "en",
                "support_email": "support@rocket.example",
            },
            headers=_headers(csrf),
        )
    ).status_code == 200

    # Configure Default Workspace
    assert (
        await owner_client.put(
            "/api/v1/onboarding/workspace",
            json={
                "name": "Rocket UK Support",
                "description": "Primary support queue",
                "default_language": "en",
                "timezone": "Europe/London",
                "default_support_settings": {"auto_greet": True},
                "branding_config": {"accent_color": "#1D4ED8"},
            },
            headers=_headers(csrf),
        )
    ).status_code == 200

    # Invalid AI model & conflicting human support rejected cleanly
    assert (
        await owner_client.put(
            "/api/v1/onboarding/ai-config",
            json={
                "agent_name": "Bot",
                "welcome_message": "Hello world",
                "supported_language": "en",
                "provider": "gemini",
                "model_name": "invented-model-9000",
                "fallback_message": "Please hold for an agent.",
            },
            headers=_headers(csrf),
        )
    ).status_code == 400

    # Valid AI Config
    assert (
        await owner_client.put(
            "/api/v1/onboarding/ai-config",
            json={
                "agent_name": "Rocket Assistant",
                "agent_description": "Grounded product specialist",
                "welcome_message": "Hello from Rocket Support!",
                "tone": "professional",
                "supported_language": "en",
                "provider": "gemini",
                "model_name": "gemini-2.5-flash",
                "selected_source_ids": [],
                "response_behavior": "strict_grounded",
                "insufficient_evidence_behavior": "refuse_and_clarify",
                "fallback_message": "We could not find verified docs for that request.",
                "human_escalation_enabled": True,
                "escalation_trigger_mode": "both",
            },
            headers=_headers(csrf),
        )
    ).status_code == 200

    # Test Agent without GEMINI_API_KEY truthfully reports missing credentials
    test_resp = await owner_client.post(
        "/api/v1/onboarding/test-agent",
        json={"question": "How do I configure SSO?"},
        headers=_headers(csrf),
    )
    assert test_resp.status_code == 200
    tbody = test_resp.json()
    assert tbody["executed"] is False
    assert tbody["provider_ready"] is False
    assert tbody["answer"] is None
    assert tbody["error"]

    # Human support validation + save
    assert (
        await owner_client.put(
            "/api/v1/onboarding/human-support",
            json={
                "support_mode": "ai_only",
                "human_support_enabled": True,
                "default_escalation_message": "Transferring...",
                "timezone": "UTC",
            },
            headers=_headers(csrf),
        )
    ).status_code == 400

    assert (
        await owner_client.put(
            "/api/v1/onboarding/human-support",
            json={
                "support_mode": "ai_with_human_handoff",
                "human_support_enabled": True,
                "availability_status": "configured_business_hours",
                "support_email": "humans@rocket.example",
                "default_escalation_message": "Routing you to human support.",
                "escalation_triggers": ["low_evidence"],
                "timezone": "Europe/London",
                "business_hours": {"days": ["Mon", "Fri"], "start": "09:00", "end": "17:00"},
                "assignment_mode": "unassigned_queue",
            },
            headers=_headers(csrf),
        )
    ).status_code == 200

    # Widget validation & save
    assert (
        await owner_client.put(
            "/api/v1/onboarding/widget",
            json={
                "display_name": "<script>alert(1)</script>",
                "primary_color": "not-hex",
                "greeting_message": "Hi there",
                "language": "en",
            },
            headers=_headers(csrf),
        )
    ).status_code == 422

    assert (
        await owner_client.put(
            "/api/v1/onboarding/widget",
            json={
                "display_name": "Rocket Help",
                "primary_color": "#1D4ED8",
                "launcher_position": "bottom-right",
                "greeting_message": "Hi! Ask Rocket Labs anything.",
                "assistant_avatar_initial": "R",
                "appearance": "light",
                "welcome_suggestions": ["Getting started", "Billing"],
                "language": "en",
                "enabled": True,
                "allowed_domains": ["app.rocket.example"],
            },
            headers=_headers(csrf),
        )
    ).status_code == 200

    # Install prep reflects persisted public widget key and pending runtime truthfully
    install_data = (await owner_client.get("/api/v1/onboarding/install")).json()
    assert install_data["public_widget_key"].startswith("wgt_")
    assert install_data["widget_runtime_status"] == "pending_implementation"

    # Setup checks pass while production_ready remains False due to missing live dependencies
    readiness = (await owner_client.get("/api/v1/onboarding/readiness")).json()
    assert readiness["can_complete_setup"] is True
    assert readiness["production_ready"] is False

    blocked_go_live = await owner_client.post(
        "/api/v1/onboarding/complete",
        json={"require_production_ready": True},
        headers=_headers(csrf),
    )
    assert blocked_go_live.status_code == 409
    assert blocked_go_live.json()["error"]["code"] == "production_dependencies_not_ready"

    completed = await owner_client.post(
        "/api/v1/onboarding/complete",
        json={"expected_version": readiness["onboarding"]["version"]},
        headers=_headers(csrf),
    )
    assert completed.status_code == 200
    cbody = completed.json()
    assert cbody["onboarding"]["status"] == "completed"
    assert cbody["onboarding"]["completed_at"] is not None
    assert cbody["production_ready"] is False

    async with sf() as session:
        events = list(
            (
                await session.scalars(
                    select(RbacAuditEvent).where(RbacAuditEvent.organization_id == org_id)
                )
            ).all()
        )
        actions = {ev.action for ev in events}
        assert "onboarding.organization_profile.updated" in actions
        assert "onboarding.workspace.updated" in actions
        assert "onboarding.ai_config.updated" in actions
        assert "onboarding.widget_config.updated" in actions
        assert "onboarding.completed" in actions
