"""Comprehensive automated tests for Enterprise RBAC, delegation, isolation, and Platform domain."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.passwords import hash_password
from app.core.rate_limit import rate_limiter
from app.core.rbac import ALL_ORG_PERMISSION_KEYS, ALL_PLATFORM_PERMISSION_KEYS
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.organization_membership import OrganizationMembership
from app.models.platform_rbac import PlatformRole, PlatformRoleAssignment
from app.models.rbac_audit_event import RbacAuditEvent
from app.models.role import Role
from app.models.user import User
from app.models.user_role_assignment import UserRoleAssignment
from app.services import email_service
from app.services.email_service import EmailDeliveryResult
from app.services.rbac_seed import ensure_rbac_seeded

ORIGIN_HEADER = "http://localhost:3000"


class MailRecorder:
    """In-memory transactional email capturer for registration/verification flows."""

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


@pytest.fixture
async def rbac_env(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[dict[str, Any]]:
    """Isolated FastAPI app with seeded SQLite in-memory database."""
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
        SECRET_KEY="test-only-rbac-secret-key-at-least-thirty-two-chars",
        FRONTEND_PUBLIC_URL=ORIGIN_HEADER,
        CORS_ORIGINS=[ORIGIN_HEADER],
        TRUSTED_ORIGINS=[ORIGIN_HEADER],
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
    }

    for client in created_clients:
        await client.aclose()
    await engine.dispose()


async def _register_verify_login(
    app_env: dict[str, Any],
    *,
    email: str,
    full_name: str,
    org_name: str,
    password: str = "CorrectHorseBatteryStaple!",
) -> tuple[AsyncClient, dict[str, Any], str]:
    """Create a new verified org owner via real auth endpoints and return dedicated client."""
    client: AsyncClient = app_env["new_client"]()
    recorder: MailRecorder = app_env["recorder"]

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
    token = recorder.last_token()

    ver = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": token},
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


async def _create_verified_user_client(
    app_env: dict[str, Any],
    *,
    email: str,
    full_name: str,
    password: str = "CorrectHorseBatteryStaple!",
) -> tuple[User, AsyncClient, str]:
    """Insert an active verified user record (without owning an org) and log in."""
    session_factory: async_sessionmaker[AsyncSession] = app_env["session_factory"]
    async with session_factory() as session:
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
        await session.commit()
        await session.refresh(user)

    transport = None
    _ = transport
    client: AsyncClient = app_env["new_client"]()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "remember_me": False},
        headers={"Origin": ORIGIN_HEADER},
    )
    assert login.status_code == 200, login.text
    return user, client, login.json()["csrf_token"]


async def _add_org_member_with_roles(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    user_id: UUID,
    organization_id: UUID,
    role_slugs: list[str],
    status_value: str = "active",
    is_default: bool = True,
) -> OrganizationMembership:
    async with session_factory() as session:
        roles = list(
            (
                await session.scalars(
                    select(Role).where(
                        Role.slug.in_(role_slugs),
                        (Role.organization_id.is_(None))
                        | (Role.organization_id == organization_id),
                    )
                )
            ).all()
        )
        assert len(roles) == len(role_slugs)
        membership = OrganizationMembership(
            user_id=user_id,
            organization_id=organization_id,
            role=role_slugs[0],
            status=status_value,
            is_default=is_default,
        )
        session.add(membership)
        await session.flush()
        for role in roles:
            session.add(UserRoleAssignment(membership_id=membership.id, role_id=role.id))
        await session.commit()
        await session.refresh(membership)
        return membership


def _headers(csrf_token: str, org_id: str | None = None) -> dict[str, str]:
    result = {"Origin": ORIGIN_HEADER, "X-CSRF-Token": csrf_token}
    if org_id:
        result["X-Organization-Id"] = org_id
    return result


@pytest.mark.asyncio
async def test_owner_registration_bootstraps_rbac_and_me_profile(
    rbac_env: dict[str, Any],
) -> None:
    """Owner registration assigns Organization Owner role and exposes effective RBAC state."""
    base_client: AsyncClient = rbac_env["client"]
    unauth = await base_client.get("/api/v1/rbac/roles")
    assert unauth.status_code == 401

    owner_client, _, _ = await _register_verify_login(
        rbac_env,
        email="owner@northstar.example",
        full_name="Elena Vance",
        org_name="Northstar Support",
    )
    me_resp = await owner_client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    me = me_resp.json()
    current_org = me["current_organization"]
    assert current_org is not None
    assert current_org["roles"] == ["owner"]
    assert current_org["role_names"] == ["Organization Owner"]
    assert set(current_org["effective_permissions"]) == ALL_ORG_PERMISSION_KEYS
    assert me["is_platform_admin"] is False
    assert me["platform_roles"] == []
    assert me["platform_permissions"] == []

    roles_resp = await owner_client.get("/api/v1/rbac/roles")
    assert roles_resp.status_code == 200
    slugs = {r["slug"] for r in roles_resp.json()["roles"]}
    assert slugs == {
        "owner",
        "admin",
        "support_manager",
        "support_agent",
        "ai_knowledge_manager",
        "analyst_viewer",
    }


@pytest.mark.asyncio
async def test_multi_role_multi_org_isolation_and_duplicate_assignment(
    rbac_env: dict[str, Any],
) -> None:
    """Members can hold multiple roles per org, different roles across orgs, without duplicates."""
    session_factory = rbac_env["session_factory"]
    owner_a_client, owner_a_profile, owner_a_csrf = await _register_verify_login(
        rbac_env,
        email="ownera@alpha.example",
        full_name="Owner Alpha",
        org_name="Alpha Corp",
    )
    owner_b_client, owner_b_profile, _ = await _register_verify_login(
        rbac_env,
        email="ownerb@beta.example",
        full_name="Owner Beta",
        org_name="Beta Corp",
    )
    org_a_id = UUID(owner_a_profile["current_organization"]["id"])
    org_b_id = UUID(owner_b_profile["current_organization"]["id"])

    member_user, member_client, member_csrf = await _create_verified_user_client(
        rbac_env,
        email="maya@shared.example",
        full_name="Maya Lin",
    )
    membership_a = await _add_org_member_with_roles(
        session_factory,
        user_id=member_user.id,
        organization_id=org_a_id,
        role_slugs=["support_agent"],
        is_default=True,
    )
    await _add_org_member_with_roles(
        session_factory,
        user_id=member_user.id,
        organization_id=org_b_id,
        role_slugs=["analyst_viewer"],
        is_default=False,
    )

    roles_list = (await owner_a_client.get("/api/v1/rbac/roles")).json()["roles"]
    by_slug = {r["slug"]: r for r in roles_list}
    agent_role_id = by_slug["support_agent"]["id"]
    ai_role_id = by_slug["ai_knowledge_manager"]["id"]

    # Duplicate role assignment is cleanly blocked (409)
    dup_resp = await owner_a_client.post(
        f"/api/v1/rbac/members/{membership_a.id}/roles",
        json={"role_ids": [agent_role_id]},
        headers=_headers(owner_a_csrf),
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "duplicate_role_assignment"

    # Additive multi-role assignment succeeds
    add_resp = await owner_a_client.post(
        f"/api/v1/rbac/members/{membership_a.id}/roles",
        json={"role_ids": [ai_role_id]},
        headers=_headers(owner_a_csrf),
    )
    assert add_resp.status_code == 200
    updated_member = add_resp.json()
    assert {r["slug"] for r in updated_member["roles"]} == {
        "support_agent",
        "ai_knowledge_manager",
    }
    assert "knowledge.publish" in updated_member["effective_permissions"]
    assert "conversations.reply" in updated_member["effective_permissions"]

    # Invalid role UUID returns 404
    invalid_role_resp = await owner_a_client.post(
        f"/api/v1/rbac/members/{membership_a.id}/roles",
        json={"role_ids": [str(uuid4())]},
        headers=_headers(owner_a_csrf),
    )
    assert invalid_role_resp.status_code == 404

    # Maya holds different effective roles across Org A and Org B
    me_a = (
        await member_client.get(
            "/api/v1/auth/me",
            headers={"X-Organization-Id": str(org_a_id)},
        )
    ).json()
    assert set(me_a["current_organization"]["roles"]) == {
        "support_agent",
        "ai_knowledge_manager",
    }
    assert "knowledge.publish" in me_a["current_organization"]["effective_permissions"]

    me_b = (
        await member_client.get(
            "/api/v1/auth/me",
            headers={"X-Organization-Id": str(org_b_id)},
        )
    ).json()
    assert me_b["current_organization"]["roles"] == ["analyst_viewer"]
    assert "knowledge.publish" not in me_b["current_organization"]["effective_permissions"]
    assert "analytics.read" in me_b["current_organization"]["effective_permissions"]

    # Spoofing a non-member X-Organization-Id fails with 403
    bad_org = await member_client.get(
        "/api/v1/auth/me",
        headers={"X-Organization-Id": str(uuid4())},
    )
    assert bad_org.status_code == 403

    # Removing one role leaves the other active
    rem_one = await owner_a_client.delete(
        f"/api/v1/rbac/members/{membership_a.id}/roles/{ai_role_id}",
        headers=_headers(owner_a_csrf),
    )
    assert rem_one.status_code == 200
    assert [r["slug"] for r in rem_one.json()["roles"]] == ["support_agent"]

    # Removing the last remaining role is denied
    rem_last = await owner_a_client.delete(
        f"/api/v1/rbac/members/{membership_a.id}/roles/{agent_role_id}",
        headers=_headers(owner_a_csrf),
    )
    assert rem_last.status_code == 409
    assert rem_last.json()["error"]["code"] == "minimum_role_required"
    assert member_csrf


@pytest.mark.asyncio
async def test_default_deny_and_resource_level_authorization(
    rbac_env: dict[str, Any],
) -> None:
    """Default deny applies across permissions, conversation scope, and explicit deny policies."""
    session_factory = rbac_env["session_factory"]
    owner_client, owner_profile, owner_csrf = await _register_verify_login(
        rbac_env,
        email="owner@acme.example",
        full_name="Owner Acme",
        org_name="Acme Support",
    )
    org_id = UUID(owner_profile["current_organization"]["id"])

    agent_user, agent_client, agent_csrf = await _create_verified_user_client(
        rbac_env, email="agent@acme.example", full_name="Agent One"
    )
    await _add_org_member_with_roles(
        session_factory,
        user_id=agent_user.id,
        organization_id=org_id,
        role_slugs=["support_agent"],
    )

    analyst_user, analyst_client, analyst_csrf = await _create_verified_user_client(
        rbac_env, email="analyst@acme.example", full_name="Analyst One"
    )
    await _add_org_member_with_roles(
        session_factory,
        user_id=analyst_user.id,
        organization_id=org_id,
        role_slugs=["analyst_viewer"],
    )

    manager_user, manager_client, manager_csrf = await _create_verified_user_client(
        rbac_env, email="manager@acme.example", full_name="Manager One"
    )
    await _add_org_member_with_roles(
        session_factory,
        user_id=manager_user.id,
        organization_id=org_id,
        role_slugs=["support_manager"],
    )

    # Analyst default-deny checks on admin/sensitive endpoints
    assert (
        await analyst_client.post(
            "/api/v1/rbac/roles",
            json={"name": "Nope", "permissions": ["analytics.read"]},
            headers=_headers(analyst_csrf),
        )
    ).status_code == 403
    assert (await analyst_client.get("/api/v1/rbac/audit-logs")).status_code == 403

    # Analyst permitted on analytics.read & knowledge.read, denied on export & billing.read
    assert (
        await analyst_client.post(
            "/api/v1/rbac/authorization/check",
            json={"resource_type": "analytics", "action": "read"},
            headers=_headers(analyst_csrf),
        )
    ).json()["allowed"] is True
    assert (
        await analyst_client.post(
            "/api/v1/rbac/authorization/check",
            json={"resource_type": "analytics", "action": "export"},
            headers=_headers(analyst_csrf),
        )
    ).json()["allowed"] is False
    assert (
        await analyst_client.post(
            "/api/v1/rbac/authorization/check",
            json={"resource_type": "knowledge", "action": "read"},
            headers=_headers(analyst_csrf),
        )
    ).json()["allowed"] is True
    assert (
        await analyst_client.post(
            "/api/v1/rbac/authorization/check",
            json={"resource_type": "billing", "action": "read"},
            headers=_headers(analyst_csrf),
        )
    ).json()["allowed"] is False

    # Agent conversation scope: assigned vs unassigned
    conv_assigned = await agent_client.post(
        "/api/v1/rbac/authorization/check",
        json={
            "resource_type": "conversations",
            "action": "read",
            "resource_id": str(uuid4()),
            "assigned_user_ids": [str(agent_user.id)],
        },
        headers=_headers(agent_csrf),
    )
    assert conv_assigned.json()["allowed"] is True

    unassigned_conv_id = str(uuid4())
    conv_unassigned = await agent_client.post(
        "/api/v1/rbac/authorization/check",
        json={
            "resource_type": "conversations",
            "action": "read",
            "resource_id": unassigned_conv_id,
            "assigned_user_ids": [str(manager_user.id)],
        },
        headers=_headers(agent_csrf),
    )
    assert conv_unassigned.json()["allowed"] is False

    # Manager has conversations.read_all and can access unassigned conversation initially
    mgr_check_before = await manager_client.post(
        "/api/v1/rbac/authorization/check",
        json={
            "resource_type": "conversations",
            "action": "read",
            "resource_id": unassigned_conv_id,
            "assigned_user_ids": [str(agent_user.id)],
        },
        headers=_headers(manager_csrf),
    )
    assert mgr_check_before.json()["allowed"] is True

    # Explicit DENY ResourceAccessPolicy overrides Support Manager's read_all for that resource
    policy_resp = await owner_client.post(
        "/api/v1/rbac/policies",
        json={
            "resource_type": "conversations",
            "action": "read",
            "effect": "deny",
            "scope": "specific_resource",
            "subject_type": "user",
            "subject_id": str(manager_user.id),
            "conditions": {"resource_id": unassigned_conv_id},
        },
        headers=_headers(owner_csrf),
    )
    assert policy_resp.status_code == 201
    policy_id = policy_resp.json()["id"]

    mgr_check_after = await manager_client.post(
        "/api/v1/rbac/authorization/check",
        json={
            "resource_type": "conversations",
            "action": "read",
            "resource_id": unassigned_conv_id,
            "assigned_user_ids": [str(agent_user.id)],
        },
        headers=_headers(manager_csrf),
    )
    assert mgr_check_after.json()["allowed"] is False
    assert mgr_check_after.json()["matched_policy_id"] == policy_id


@pytest.mark.asyncio
async def test_delegation_safeguards_custom_role_lifecycle_and_system_protection(
    rbac_env: dict[str, Any],
) -> None:
    """Admins cannot delegate billing/owner privileges and system templates cannot be altered."""
    session_factory = rbac_env["session_factory"]
    owner_client, owner_profile, owner_csrf = await _register_verify_login(
        rbac_env,
        email="owner@delta.example",
        full_name="Owner Delta",
        org_name="Delta Inc",
    )
    org_id = UUID(owner_profile["current_organization"]["id"])

    admin_user, admin_client, admin_csrf = await _create_verified_user_client(
        rbac_env, email="admin@delta.example", full_name="Admin Delta"
    )
    await _add_org_member_with_roles(
        session_factory,
        user_id=admin_user.id,
        organization_id=org_id,
        role_slugs=["admin"],
    )

    staff_user, _, _ = await _create_verified_user_client(
        rbac_env, email="staff@delta.example", full_name="Staff Delta"
    )
    staff_membership = await _add_org_member_with_roles(
        session_factory,
        user_id=staff_user.id,
        organization_id=org_id,
        role_slugs=["analyst_viewer"],
    )

    roles_resp = (await owner_client.get("/api/v1/rbac/roles")).json()["roles"]
    by_slug = {r["slug"]: r for r in roles_resp}
    owner_role_id = by_slug["owner"]["id"]
    agent_role_id = by_slug["support_agent"]["id"]

    # Owner cannot mutate or delete system roles
    sys_patch = await owner_client.patch(
        f"/api/v1/rbac/roles/{agent_role_id}",
        json={"name": "Hacked Agent"},
        headers=_headers(owner_csrf),
    )
    assert sys_patch.status_code == 403
    assert sys_patch.json()["error"]["code"] == "system_role_immutable"

    sys_del = await owner_client.delete(
        f"/api/v1/rbac/roles/{agent_role_id}",
        headers=_headers(owner_csrf),
    )
    assert sys_del.status_code == 403

    # Admin cannot create a custom role containing billing.manage (held only by Owner)
    esc_create = await admin_client.post(
        "/api/v1/rbac/roles",
        json={
            "name": "Billing Escalation",
            "permissions": ["tickets.read", "billing.manage"],
        },
        headers=_headers(admin_csrf),
    )
    assert esc_create.status_code == 403

    # Admin cannot include platform permissions inside an org role
    plat_create = await admin_client.post(
        "/api/v1/rbac/roles",
        json={
            "name": "Platform Escalation",
            "permissions": ["platform.users.manage"],
        },
        headers=_headers(admin_csrf),
    )
    assert plat_create.status_code == 400
    assert plat_create.json()["error"]["code"] == "invalid_permissions"

    # Admin cannot assign Organization Owner role
    esc_assign = await admin_client.put(
        f"/api/v1/rbac/members/{staff_membership.id}/roles",
        json={"role_ids": [owner_role_id]},
        headers=_headers(admin_csrf),
    )
    assert esc_assign.status_code == 403

    # Admin cannot tamper with existing Owner membership
    members = (await owner_client.get("/api/v1/rbac/members")).json()["members"]
    owner_membership_id = next(
        m["membership_id"] for m in members if m["email"] == "owner@delta.example"
    )
    tamper_owner = await admin_client.patch(
        f"/api/v1/rbac/members/{owner_membership_id}/status",
        json={"status": "suspended"},
        headers=_headers(admin_csrf),
    )
    assert tamper_owner.status_code == 403

    # Admin CAN create, edit, assign, unassign, and delete a custom role within own authority
    created = await admin_client.post(
        "/api/v1/rbac/roles",
        json={
            "name": "QA Reviewer",
            "description": "Reviews conversations and AI traces.",
            "permissions": ["conversations.read_all", "ai.investigations.read"],
        },
        headers=_headers(admin_csrf),
    )
    assert created.status_code == 201
    custom_role = created.json()
    assert custom_role["slug"] == "qa_reviewer"

    updated = await admin_client.patch(
        f"/api/v1/rbac/roles/{custom_role['id']}",
        json={
            "permissions": [
                "conversations.read_all",
                "ai.investigations.read",
                "ai.evaluations.read",
            ]
        },
        headers=_headers(admin_csrf),
    )
    assert updated.status_code == 200
    assert updated.json()["permission_count"] == 3

    # Assign to staff member -> deleting while assigned fails (409)
    await admin_client.put(
        f"/api/v1/rbac/members/{staff_membership.id}/roles",
        json={"role_ids": [custom_role["id"], agent_role_id]},
        headers=_headers(admin_csrf),
    )
    del_in_use = await admin_client.delete(
        f"/api/v1/rbac/roles/{custom_role['id']}",
        headers=_headers(admin_csrf),
    )
    assert del_in_use.status_code == 409
    assert del_in_use.json()["error"]["code"] == "role_in_use"

    # Unassign custom role -> deletion now succeeds
    await admin_client.put(
        f"/api/v1/rbac/members/{staff_membership.id}/roles",
        json={"role_ids": [agent_role_id]},
        headers=_headers(admin_csrf),
    )
    del_ok = await admin_client.delete(
        f"/api/v1/rbac/roles/{custom_role['id']}",
        headers=_headers(admin_csrf),
    )
    assert del_ok.status_code == 200


@pytest.mark.asyncio
async def test_last_active_owner_protection(rbac_env: dict[str, Any]) -> None:
    """An organization cannot lose or suspend its last active Organization Owner."""
    session_factory = rbac_env["session_factory"]
    owner1_client, owner1_profile, owner1_csrf = await _register_verify_login(
        rbac_env,
        email="owner1@omega.example",
        full_name="Primary Owner",
        org_name="Omega Ops",
    )
    org_id = UUID(owner1_profile["current_organization"]["id"])

    owner2_user, owner2_client, owner2_csrf = await _create_verified_user_client(
        rbac_env, email="owner2@omega.example", full_name="Secondary Owner"
    )
    owner2_membership = await _add_org_member_with_roles(
        session_factory,
        user_id=owner2_user.id,
        organization_id=org_id,
        role_slugs=["owner"],
        status_value="suspended",
    )

    roles_payload = (await owner1_client.get("/api/v1/rbac/roles")).json()["roles"]
    roles = {r["slug"]: r["id"] for r in roles_payload}
    members = (await owner1_client.get("/api/v1/rbac/members")).json()["members"]
    owner1_membership_id = next(
        m["membership_id"] for m in members if m["email"] == "owner1@omega.example"
    )

    # Even though owner2 exists as SUSPENDED, owner1 is sole ACTIVE owner and cannot step down
    demote_blocked = await owner1_client.put(
        f"/api/v1/rbac/members/{owner1_membership_id}/roles",
        json={"role_ids": [roles["admin"]]},
        headers=_headers(owner1_csrf),
    )
    assert demote_blocked.status_code == 409
    assert demote_blocked.json()["error"]["code"] == "last_owner_protected"

    suspend_blocked = await owner1_client.patch(
        f"/api/v1/rbac/members/{owner1_membership_id}/status",
        json={"status": "suspended"},
        headers=_headers(owner1_csrf),
    )
    assert suspend_blocked.status_code == 409
    assert suspend_blocked.json()["error"]["code"] == "last_owner_protected"

    # Activate owner2 -> now 2 active owners exist -> owner1 CAN step down
    activate_resp = await owner1_client.patch(
        f"/api/v1/rbac/members/{owner2_membership.id}/status",
        json={"status": "active"},
        headers=_headers(owner1_csrf),
    )
    assert activate_resp.status_code == 200

    demote_ok = await owner1_client.put(
        f"/api/v1/rbac/members/{owner1_membership_id}/roles",
        json={"role_ids": [roles["admin"]]},
        headers=_headers(owner1_csrf),
    )
    assert demote_ok.status_code == 200

    # Now owner2 is the last active owner and is protected
    owner2_demote_blocked = await owner2_client.put(
        f"/api/v1/rbac/members/{owner2_membership.id}/roles",
        json={"role_ids": [roles["admin"]]},
        headers=_headers(owner2_csrf),
    )
    assert owner2_demote_blocked.status_code == 409


@pytest.mark.asyncio
async def test_cross_tenant_isolation_and_audit_trail(rbac_env: dict[str, Any]) -> None:
    """Org A cannot inspect or mutate Org B roles, memberships, or RBAC audit events."""
    client_a, _, csrf_a = await _register_verify_login(
        rbac_env,
        email="alpha@tenant-a.example",
        full_name="Tenant A Owner",
        org_name="Tenant A",
    )
    client_b, profile_b, csrf_b = await _register_verify_login(
        rbac_env,
        email="beta@tenant-b.example",
        full_name="Tenant B Owner",
        org_name="Tenant B",
    )
    org_b_id = UUID(profile_b["current_organization"]["id"])

    role_b = (
        await client_b.post(
            "/api/v1/rbac/roles",
            json={"name": "Beta Custom", "permissions": ["tickets.read"]},
            headers=_headers(csrf_b),
        )
    ).json()
    members_b = (await client_b.get("/api/v1/rbac/members")).json()["members"]
    member_b_id = members_b[0]["membership_id"]

    # Tenant A attempting to access or mutate Tenant B's IDs gets 404 (non-disclosing)
    assert (await client_a.get(f"/api/v1/rbac/roles/{role_b['id']}")).status_code == 404
    assert (
        await client_a.patch(
            f"/api/v1/rbac/roles/{role_b['id']}",
            json={"name": "Cross Tenant Tamper"},
            headers=_headers(csrf_a),
        )
    ).status_code == 404
    assert (
        await client_a.delete(
            f"/api/v1/rbac/roles/{role_b['id']}",
            headers=_headers(csrf_a),
        )
    ).status_code == 404
    assert (
        await client_a.patch(
            f"/api/v1/rbac/members/{member_b_id}/status",
            json={"status": "suspended"},
            headers=_headers(csrf_a),
        )
    ).status_code == 404

    # Audit trail isolation: Tenant A's audit log never exposes Tenant B events
    audits_a = (await client_a.get("/api/v1/rbac/audit-logs")).json()
    audits_b = (await client_b.get("/api/v1/rbac/audit-logs")).json()
    assert audits_a["total"] == 0
    assert audits_b["total"] >= 1
    assert all(UUID(ev["organization_id"]) == org_b_id for ev in audits_b["events"])

    # Direct DB check confirms Tenant B audit metadata was persisted
    session_factory: async_sessionmaker[AsyncSession] = rbac_env["session_factory"]
    async with session_factory() as session:
        db_events = list((await session.scalars(select(RbacAuditEvent))).all())
        assert len(db_events) >= 1
        assert db_events[0].action == "rbac.role.created"


@pytest.mark.asyncio
async def test_platform_super_admin_isolation_and_audit(rbac_env: dict[str, Any]) -> None:
    """Org owners cannot touch platform routes; Super Admins are audited separately."""
    session_factory: async_sessionmaker[AsyncSession] = rbac_env["session_factory"]
    owner_client, _, owner_csrf = await _register_verify_login(
        rbac_env,
        email="org-owner@tenant.example",
        full_name="Tenant Owner",
        org_name="Tenant Org",
    )
    super_user, super_client, super_csrf = await _create_verified_user_client(
        rbac_env, email="root@platform.example", full_name="Platform Root"
    )
    target_user, _, _ = await _create_verified_user_client(
        rbac_env, email="ops@platform.example", full_name="Platform Ops"
    )

    async with session_factory() as session:
        plat_role = await session.scalar(
            select(PlatformRole).where(PlatformRole.slug == "super_admin").limit(1)
        )
        assert plat_role is not None
        grant = PlatformRoleAssignment(
            user_id=super_user.id,
            platform_role_id=plat_role.id,
            justification="Initial platform operator provisioning.",
        )
        session.add(grant)
        await session.commit()
        grant_id = grant.id

    # Org owner (full 44 org perms) is blocked from ALL platform routes
    assert (await owner_client.get("/api/v1/platform/permissions")).status_code == 403
    assert (await owner_client.get("/api/v1/platform/roles")).status_code == 403
    assert (await owner_client.get("/api/v1/platform/audit-logs")).status_code == 403
    assert (
        await owner_client.post(
            "/api/v1/platform/role-assignments",
            json={
                "user_id": str(target_user.id),
                "platform_role_slug": "super_admin",
                "justification": "Attempted privilege escalation",
            },
            headers=_headers(owner_csrf),
        )
    ).status_code == 403

    # Platform Super Admin sees isolated platform role + 10 permissions in /auth/me
    me = (await super_client.get("/api/v1/auth/me")).json()
    assert me["is_platform_admin"] is True
    assert me["platform_roles"] == ["super_admin"]
    assert set(me["platform_permissions"]) == ALL_PLATFORM_PERMISSION_KEYS
    assert me["current_organization"] is None

    # Super Admin grants another operator platform access with recorded audit justification
    assign_resp = await super_client.post(
        "/api/v1/platform/role-assignments",
        json={
            "user_id": str(target_user.id),
            "platform_role_slug": "super_admin",
            "justification": "On-call security operator onboarding.",
        },
        headers=_headers(super_csrf),
    )
    assert assign_resp.status_code == 201

    audit_resp = await super_client.get("/api/v1/platform/audit-logs")
    assert audit_resp.status_code == 200
    events = audit_resp.json()["events"]
    assert len(events) >= 1
    assert events[0]["action"] == "platform.role.assigned"
    assert events[0]["justification"] == "On-call security operator onboarding."

    # Expiring the platform grant revokes platform access immediately
    async with session_factory() as session:
        db_grant = await session.scalar(
            select(PlatformRoleAssignment).where(PlatformRoleAssignment.id == grant_id)
        )
        assert db_grant is not None
        db_grant.expires_at = datetime.now(UTC) - timedelta(minutes=5)
        await session.commit()

    assert (await super_client.get("/api/v1/platform/roles")).status_code == 403
