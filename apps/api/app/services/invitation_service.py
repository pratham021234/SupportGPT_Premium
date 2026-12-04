"""Secure team invitation lifecycle, role delegation, email dispatch, and acceptance."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, AuthorizationError, ConflictError
from app.core.passwords import hash_password
from app.core.rate_limit import rate_limiter
from app.core.rbac import OWNER_ROLE_SLUG
from app.core.security import TenantContext
from app.core.tokens import (
    create_access_token,
    create_csrf_token,
    generate_one_time_token,
    hash_token,
    issue_refresh_token,
)
from app.models.auth_audit_event import AuthenticationAuditEvent
from app.models.auth_session import AuthSession
from app.models.organization_membership import OrganizationMembership
from app.models.team_invitation import TeamInvitation
from app.models.user import User
from app.models.user_role_assignment import UserRoleAssignment
from app.repositories.auth_repository import AuthRepository
from app.repositories.onboarding_repository import OnboardingRepository
from app.repositories.rbac_repository import RbacRepository
from app.schemas.auth import AuthSessionResponse
from app.schemas.onboarding import (
    AcceptInvitationNewUserRequest,
    InvitationInspectResponse,
    TeamInvitationBatchResponse,
    TeamInvitationCreateRequest,
    TeamInvitationResponse,
    TeamInvitationsListResponse,
)
from app.schemas.rbac import RoleSummaryResponse
from app.services.auth_service import _build_user_profile
from app.services.authorization_service import AuthorizationService
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.email_service import AuthEmailService
from app.services.rbac_seed import ensure_rbac_seeded


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _mask_email(email: str) -> str:
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    masked_local = "*" if len(local) <= 1 else f"{local[0]}{'*' * min(4, len(local) - 1)}"
    return f"{masked_local}@{domain}"


def _hash_ip(ip_address: str | None) -> str | None:
    if not ip_address:
        return None
    return hashlib.sha256(ip_address.strip().encode("utf-8")).hexdigest()[:32]


def _to_invitation_response(inv: TeamInvitation) -> TeamInvitationResponse:
    return TeamInvitationResponse(
        id=inv.id,
        organization_id=inv.organization_id,
        email=inv.email,
        role_ids=[UUID(rid) for rid in inv.role_ids],
        role_names=list(inv.role_names),
        status=inv.status,  # type: ignore[arg-type]
        expires_at=inv.expires_at,
        accepted_at=inv.accepted_at,
        revoked_at=inv.revoked_at,
        last_sent_at=inv.last_sent_at,
        delivery_status=inv.delivery_status,
        created_at=inv.created_at,
    )


class TeamInvitationService:
    """Manages team invitations inside organization boundaries using RBAC delegation checks."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        email_service: AuthEmailService | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._repo = OnboardingRepository(session)
        self._rbac_repo = RbacRepository(session)
        self._auth_repo = AuthRepository(session)
        self._authz = AuthorizationService(session)
        self._email_service = email_service or AuthEmailService(settings)

    async def _expire_stale_pending(
        self,
        invitations: list[TeamInvitation],
        *,
        organization_id: UUID,
    ) -> bool:
        now = datetime.now(UTC)
        changed = False
        for inv in invitations:
            if inv.status == "pending" and _ensure_utc(inv.expires_at) <= now:
                inv.status = "expired"
                changed = True
                self._repo.add_audit_event(
                    organization_id=organization_id,
                    actor_user_id=None,
                    action="invitation.expired",
                    target_type="team_invitation",
                    target_id=inv.id,
                    event_metadata={"email": inv.email},
                )
        if changed:
            await self._session.commit()
        return changed

    async def list_invitations(self, *, tenant: TenantContext) -> TeamInvitationsListResponse:
        if not self._authz.has_any_permission(
            tenant.permissions, ("members.read", "members.manage")
        ):
            raise AuthorizationError("Missing permission to inspect team invitations.")

        await ensure_rbac_seeded(self._session)
        invitations = await self._repo.list_invitations(tenant.organization_id)
        await self._expire_stale_pending(invitations, organization_id=tenant.organization_id)

        org_roles = await self._rbac_repo.list_roles_for_organization(tenant.organization_id)
        counts = await self._rbac_repo.get_role_member_counts(tenant.organization_id)
        delegatable_roles: list[RoleSummaryResponse] = []
        for role in org_roles:
            if role.slug == OWNER_ROLE_SLUG:
                continue
            if not self._authz.can_assign_role(tenant.permissions, role):
                continue
            perm_keys = sorted(self._authz.role_permission_keys(role))
            delegatable_roles.append(
                RoleSummaryResponse(
                    id=role.id,
                    organization_id=role.organization_id,
                    slug=role.slug,
                    name=role.name,
                    description=role.description,
                    is_system=role.is_system,
                    permission_count=len(perm_keys),
                    member_count=counts.get(role.id, 0),
                    delegatable=True,
                    can_edit=False,
                    can_delete=False,
                    permissions=perm_keys,
                )
            )

        return TeamInvitationsListResponse(
            invitations=[_to_invitation_response(i) for i in invitations],
            delegatable_roles=delegatable_roles,
            total=len(invitations),
        )

    async def _validate_invitable_roles(
        self,
        *,
        tenant: TenantContext,
        role_ids: list[UUID],
    ) -> list[tuple[UUID, str]]:
        roles = await self._rbac_repo.get_roles_for_organization_by_ids(
            role_ids, tenant.organization_id
        )
        found = {role.id: role for role in roles}
        if len(found) != len(set(role_ids)):
            raise AppError(
                "One or more selected roles do not exist in this organization.",
                code="not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        ordered: list[tuple[UUID, str]] = []
        for rid in dict.fromkeys(role_ids):
            role = found[rid]
            if role.slug == OWNER_ROLE_SLUG:
                raise AuthorizationError(
                    "Organization Owner privileges cannot be granted via team invitations."
                )
            if not self._authz.can_assign_role(tenant.permissions, role):
                raise AuthorizationError(
                    f"Cannot invite member with role '{role.name}' outside your authority."
                )
            ordered.append((role.id, role.name))
        return ordered

    async def create_invitations(
        self,
        *,
        tenant: TenantContext,
        inviter: User,
        payload: TeamInvitationCreateRequest,
        request_id: str | None = None,
    ) -> TeamInvitationBatchResponse:
        if not self._authz.has_all_permissions(
            tenant.permissions, ("members.manage", "roles.assign")
        ):
            raise AuthorizationError(
                "Permissions members.manage and roles.assign are required to send invitations."
            )

        await ensure_rbac_seeded(self._session)
        org = await self._repo.get_organization(tenant.organization_id)
        if org is None:
            raise AppError("Organization not found.", code="not_found", status_code=404)

        validated_roles = await self._validate_invitable_roles(
            tenant=tenant, role_ids=payload.role_ids
        )
        role_id_strs = [str(rid) for rid, _ in validated_roles]
        role_names = [rname for _, rname in validated_roles]

        now = datetime.now(UTC)
        expires_at = now + timedelta(hours=self._settings.INVITATION_EXPIRE_HOURS)
        staged: list[tuple[TeamInvitation, str]] = []

        for email in payload.emails:
            existing_member = await self._repo.get_membership_by_email(
                tenant.organization_id, email
            )
            if existing_member is not None:
                raise ConflictError(
                    f"{email} is already a member of this organization.",
                    code="already_organization_member",
                )

            existing_pending = await self._repo.get_pending_invitation_for_email(
                tenant.organization_id, email
            )
            if existing_pending is not None:
                if _ensure_utc(existing_pending.expires_at) <= now:
                    existing_pending.status = "expired"
                    self._repo.add_audit_event(
                        organization_id=tenant.organization_id,
                        actor_user_id=None,
                        action="invitation.expired",
                        target_type="team_invitation",
                        target_id=existing_pending.id,
                        request_id=request_id,
                        event_metadata={"email": existing_pending.email},
                    )
                    await self._session.flush()
                else:
                    raise ConflictError(
                        f"An active pending invitation already exists for {email}.",
                        code="duplicate_pending_invitation",
                    )

            raw_token, token_hash = generate_one_time_token()
            inv = TeamInvitation(
                organization_id=tenant.organization_id,
                email=email,
                role_ids=role_id_strs,
                role_names=role_names,
                token_hash=token_hash,
                status="pending",
                invited_by_user_id=inviter.id,
                expires_at=expires_at,
            )
            self._session.add(inv)
            await self._session.flush()

            self._repo.add_audit_event(
                organization_id=tenant.organization_id,
                actor_user_id=inviter.id,
                action="invitation.created",
                target_type="team_invitation",
                target_id=inv.id,
                request_id=request_id,
                event_metadata={"email": email, "role_ids": role_id_strs},
            )
            self._repo.add_operational_event(
                organization_id=tenant.organization_id,
                event_type="team.invitation.sent",
                category="team",
                outcome="info",
                actor_user_id=inviter.id,
                subject_type="team_invitation",
                subject_id=inv.id,
                summary=f"Invited collaborator ({', '.join(role_names)}) to organization.",
                event_metadata={"roles": role_names},
            )
            staged.append((inv, raw_token))

        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=inviter.id
        )
        if onboarding.status == "not_started":
            onboarding.status = "in_progress"
        completed = list(onboarding.completed_steps)
        if "team_invitations" not in completed:
            completed.append("team_invitations")
            onboarding.completed_steps = completed
        self._repo.assert_and_bump_version(
            onboarding, expected_version=None, actor_user_id=inviter.id
        )

        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                "A pending invitation already exists for one of the submitted email addresses.",
                code="duplicate_pending_invitation",
            ) from exc

        sent_count = 0
        dev_outbox_count = 0
        for inv, raw_token in staged:
            delivery = await self._email_service.send_team_invitation_email(
                recipient_email=inv.email,
                organization_name=org.name,
                inviter_name=inviter.full_name,
                role_names=role_names,
                raw_token=raw_token,
                expires_in_hours=self._settings.INVITATION_EXPIRE_HOURS,
            )
            inv.last_sent_at = datetime.now(UTC)
            inv.delivery_status = delivery.status
            if delivery.sent:
                sent_count += 1
            elif delivery.status == "dev_outbox":
                dev_outbox_count += 1

        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)

        if sent_count == len(staged):
            message = f"Sent {sent_count} team invitation(s)."
        elif dev_outbox_count > 0:
            message = (
                f"Created {len(staged)} invitation(s). Outbound email is unconfigured; development "
                "preview emails were written to apps/api/.dev_outbox."
            )
        elif not self._settings.is_email_delivery_configured:
            message = (
                f"Created {len(staged)} invitation(s), but email delivery could not run because "
                "outbound email delivery is not configured."
            )
        else:
            message = (
                f"Created {len(staged)} invitation(s), but email delivery failed. "
                "You can resend below."
            )

        return TeamInvitationBatchResponse(
            invitations=[_to_invitation_response(inv) for inv, _ in staged],
            message=message,
        )

    async def resend_invitation(
        self,
        *,
        tenant: TenantContext,
        inviter: User,
        invitation_id: UUID,
        request_id: str | None = None,
    ) -> TeamInvitationResponse:
        if not self._authz.has_all_permissions(
            tenant.permissions, ("members.manage", "roles.assign")
        ):
            raise AuthorizationError(
                "Permissions members.manage and roles.assign are required to resend invitations."
            )

        await ensure_rbac_seeded(self._session)
        inv = await self._repo.get_invitation_for_org(invitation_id, tenant.organization_id)
        if inv is None:
            raise AppError("Invitation not found.", code="not_found", status_code=404)
        if inv.status in {"accepted", "revoked"}:
            raise ConflictError(
                f"Cannot resend an invitation that has already been {inv.status}.",
                code="invitation_not_resendable",
            )

        await self._validate_invitable_roles(
            tenant=tenant,
            role_ids=[UUID(rid) for rid in inv.role_ids],
        )

        org = await self._repo.get_organization(tenant.organization_id)
        org_name = org.name if org else "SupportGPT"

        now = datetime.now(UTC)
        raw_token, token_hash = generate_one_time_token()
        inv.token_hash = token_hash
        inv.status = "pending"
        inv.expires_at = now + timedelta(hours=self._settings.INVITATION_EXPIRE_HOURS)

        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=inviter.id,
            action="invitation.resent",
            target_type="team_invitation",
            target_id=inv.id,
            request_id=request_id,
            event_metadata={"email": inv.email},
        )
        await self._session.commit()

        delivery = await self._email_service.send_team_invitation_email(
            recipient_email=inv.email,
            organization_name=org_name,
            inviter_name=inviter.full_name,
            role_names=list(inv.role_names),
            raw_token=raw_token,
            expires_in_hours=self._settings.INVITATION_EXPIRE_HOURS,
        )
        inv.last_sent_at = datetime.now(UTC)
        inv.delivery_status = delivery.status
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        return _to_invitation_response(inv)

    async def revoke_invitation(
        self,
        *,
        tenant: TenantContext,
        actor_user_id: UUID,
        invitation_id: UUID,
        request_id: str | None = None,
    ) -> TeamInvitationResponse:
        if not self._authz.has_permission(tenant.permissions, "members.manage"):
            raise AuthorizationError("Missing required permission members.manage.")

        inv = await self._repo.get_invitation_for_org(invitation_id, tenant.organization_id)
        if inv is None:
            raise AppError("Invitation not found.", code="not_found", status_code=404)
        if inv.status == "accepted":
            raise ConflictError(
                "Accepted invitations cannot be revoked.",
                code="invitation_already_accepted",
            )
        if inv.status == "revoked":
            raise ConflictError(
                "Invitation has already been revoked.",
                code="invitation_already_revoked",
            )

        inv.status = "revoked"
        inv.revoked_at = datetime.now(UTC)
        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=actor_user_id,
            action="invitation.revoked",
            target_type="team_invitation",
            target_id=inv.id,
            request_id=request_id,
            event_metadata={"email": inv.email},
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        return _to_invitation_response(inv)

    async def _load_and_check_token(
        self,
        *,
        raw_token: str,
        client_ip: str | None,
    ) -> TeamInvitation:
        ip_hash = _hash_ip(client_ip)
        await rate_limiter.enforce(
            key=f"invitations:token:ip:{ip_hash or 'anon'}",
            max_requests=25,
            window_seconds=600,
            allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
        )

        token_hash = hash_token(raw_token)
        inv = await self._repo.get_invitation_by_token_hash(token_hash)
        if inv is None:
            raise AppError(
                "This invitation link is invalid.",
                code="invalid_invitation_token",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        now = datetime.now(UTC)
        if inv.status == "pending" and _ensure_utc(inv.expires_at) <= now:
            inv.status = "expired"
            self._repo.add_audit_event(
                organization_id=inv.organization_id,
                actor_user_id=None,
                action="invitation.expired",
                target_type="team_invitation",
                target_id=inv.id,
                event_metadata={"email": inv.email},
            )
            await self._session.commit()

        return inv

    async def inspect_token(
        self,
        *,
        raw_token: str,
        current_user: User | None,
        client_ip: str | None,
    ) -> InvitationInspectResponse:
        inv = await self._load_and_check_token(raw_token=raw_token, client_ip=client_ip)
        org = await self._repo.get_organization(inv.organization_id)
        matches = (
            current_user.email.lower() == inv.email.lower() if current_user is not None else None
        )
        return InvitationInspectResponse(
            organization_name=org.name if org else "SupportGPT Workspace",
            role_names=list(inv.role_names),
            email_masked=_mask_email(inv.email),
            status=inv.status,  # type: ignore[arg-type]
            valid=inv.status == "pending",
            expires_at=inv.expires_at,
            email_matches_current_user=matches,
        )

    async def _attach_membership_and_roles(
        self,
        *,
        inv: TeamInvitation,
        user: User,
        request_id: str | None,
    ) -> None:
        await ensure_rbac_seeded(self._session)
        existing_membership = await self._repo.get_membership_by_email(
            inv.organization_id, inv.email
        )
        if existing_membership is not None:
            raise ConflictError(
                "This account is already a member of the organization.",
                code="already_organization_member",
            )

        role_uuids = [UUID(rid) for rid in inv.role_ids]
        roles = await self._rbac_repo.get_roles_for_organization_by_ids(
            role_uuids, inv.organization_id
        )
        valid_roles = [r for r in roles if r.slug != OWNER_ROLE_SLUG]
        if not valid_roles:
            raise AppError(
                "Invited roles are no longer valid in this organization.",
                code="invalid_invitation_roles",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        user_with_memberships = await self._auth_repo.get_user_by_id(user.id)
        has_existing_default = bool(
            user_with_memberships and any(m.is_default for m in user_with_memberships.memberships)
        )

        membership = OrganizationMembership(
            user_id=user.id,
            organization_id=inv.organization_id,
            role=valid_roles[0].slug,
            status="active",
            is_default=not has_existing_default,
        )
        self._session.add(membership)
        await self._session.flush()

        for role in valid_roles:
            self._session.add(
                UserRoleAssignment(
                    membership_id=membership.id,
                    role_id=role.id,
                    assigned_by_user_id=inv.invited_by_user_id,
                )
            )

        now = datetime.now(UTC)
        inv.status = "accepted"
        inv.accepted_at = now
        inv.accepted_by_user_id = user.id

        self._repo.add_audit_event(
            organization_id=inv.organization_id,
            actor_user_id=user.id,
            action="invitation.accepted",
            target_type="team_invitation",
            target_id=inv.id,
            request_id=request_id,
            event_metadata={
                "email": inv.email,
                "roles": [r.slug for r in valid_roles],
            },
        )
        self._repo.add_operational_event(
            organization_id=inv.organization_id,
            event_type="team.invitation.accepted",
            category="team",
            outcome="success",
            actor_user_id=user.id,
            subject_type="organization_membership",
            subject_id=membership.id,
            summary=(
                f"{user.full_name} joined the team ({', '.join(r.name for r in valid_roles)})."
            ),
            event_metadata={"roles": [r.slug for r in valid_roles]},
        )

    def _assert_pending_usable(self, inv: TeamInvitation) -> None:
        if inv.status == "accepted":
            raise AppError(
                "This invitation has already been accepted.",
                code="invitation_already_used",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if inv.status == "revoked":
            raise AppError(
                "This invitation has been revoked by an administrator.",
                code="invitation_revoked",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if inv.status == "expired":
            raise AppError(
                "This invitation has expired.",
                code="invitation_expired",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    async def accept_authenticated(
        self,
        *,
        raw_token: str,
        current_user: User,
        client_ip: str | None,
        request_id: str | None = None,
    ) -> dict[str, str]:
        inv = await self._load_and_check_token(raw_token=raw_token, client_ip=client_ip)
        self._assert_pending_usable(inv)

        if current_user.email.lower() != inv.email.lower():
            raise AuthorizationError(
                "Signed-in email address does not match this invitation. "
                "Sign in as the invited account."
            )
        if not current_user.is_email_verified:
            raise AuthorizationError("Verify your email address before accepting invitations.")
        if current_user.status == "disabled":
            raise AuthorizationError("This user account is disabled.")

        await self._attach_membership_and_roles(inv=inv, user=current_user, request_id=request_id)
        await self._session.commit()
        org = await self._repo.get_organization(inv.organization_id)
        return {
            "organization_id": str(inv.organization_id),
            "organization_name": org.name if org else "SupportGPT",
            "message": "Invitation accepted. Organization membership is now active.",
        }

    async def accept_new_user(
        self,
        *,
        payload: AcceptInvitationNewUserRequest,
        client_ip: str | None,
        user_agent: str | None,
        request_id: str | None = None,
    ) -> tuple[AuthSessionResponse, str, str, str]:
        inv = await self._load_and_check_token(raw_token=payload.token, client_ip=client_ip)
        self._assert_pending_usable(inv)

        existing_user = await self._auth_repo.get_user_by_email(inv.email)
        if existing_user is not None:
            raise ConflictError(
                "An account already exists for this invited email. "
                "Sign in with that account to accept.",
                code="account_exists_authentication_required",
            )

        now = datetime.now(UTC)
        user = User(
            full_name=payload.full_name,
            email=inv.email.lower(),
            password_hash=hash_password(payload.password),
            is_email_verified=True,
            email_verified_at=now,
            status="active",
            terms_accepted_at=now,
            last_login_at=now,
        )
        self._session.add(user)
        await self._session.flush()

        await self._attach_membership_and_roles(inv=inv, user=user, request_id=request_id)

        session_expires = now + timedelta(days=self._settings.REFRESH_SESSION_EXPIRE_DAYS)
        auth_session = AuthSession(
            user_id=user.id,
            organization_id=inv.organization_id,
            refresh_token_hash="pending",
            token_generation=1,
            remember_me=False,
            device_label="Invited Account Sign-Up",
            user_agent=user_agent[:512] if user_agent else None,
            ip_address_masked=None,
            expires_at=session_expires,
            last_active_at=now,
        )
        self._session.add(auth_session)
        await self._session.flush()

        refresh_raw, refresh_hash = issue_refresh_token(
            session_id=auth_session.id,
            generation=1,
            settings=self._settings,
        )
        auth_session.refresh_token_hash = refresh_hash

        self._session.add(
            AuthenticationAuditEvent(
                user_id=user.id,
                event_type="invite_signup_accepted",
                outcome="success",
                ip_hash=_hash_ip(client_ip),
                user_agent=user_agent[:512] if user_agent else None,
                event_metadata={"organization_id": str(inv.organization_id)},
            )
        )
        user_id = user.id
        org_id = inv.organization_id
        session_id = auth_session.id
        await self._session.commit()
        self._session.expire_all()

        loaded_user = await self._auth_repo.get_user_by_id(user_id)
        if loaded_user is None:  # pragma: no cover
            raise RuntimeError("Newly created user could not be loaded.")
        platform_assignments = await self._auth_repo.get_active_platform_assignments(
            user_id=user_id, now=now
        )
        profile = _build_user_profile(
            loaded_user,
            active_org_id=org_id,
            platform_assignments=platform_assignments,
        )
        access_token = create_access_token(
            user_id=user_id,
            session_id=session_id,
            organization_id=org_id,
            settings=self._settings,
        )
        csrf_token = create_csrf_token(self._settings)
        return (
            AuthSessionResponse(
                user=profile,
                session_id=session_id,
                csrf_token=csrf_token,
                expires_at=session_expires,
            ),
            access_token,
            refresh_raw,
            csrf_token,
        )
