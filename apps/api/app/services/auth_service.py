"""Core authentication, verification, password reset, and session orchestration service."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, ConflictError, DependencyUnavailableError
from app.core.logging import get_logger
from app.core.passwords import hash_password, verify_dummy_password, verify_password
from app.core.rate_limit import rate_limiter
from app.core.security import mask_ip_address, parse_device_label
from app.core.tokens import (
    create_access_token,
    create_csrf_token,
    decode_access_token,
    generate_one_time_token,
    issue_refresh_token,
    parse_and_verify_refresh_token,
)
from app.models.auth_audit_event import AuthenticationAuditEvent
from app.models.auth_session import AuthSession
from app.models.email_verification_token import EmailVerificationToken
from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership
from app.models.password_reset_token import PasswordResetToken
from app.models.platform_rbac import PlatformRoleAssignment
from app.models.user import User
from app.repositories.auth_repository import AuthRepository
from app.schemas.auth import (
    AuthSessionResponse,
    ForgotPasswordRequest,
    GenericActionResponse,
    LoginRequest,
    OrganizationSummary,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SessionInfoResponse,
    SessionsListResponse,
    UserProfile,
    VerifyEmailRequest,
    VerifyEmailResponse,
)
from app.services.email_service import AuthEmailService
from app.services.rbac_seed import ensure_rbac_seeded

logger = get_logger(__name__)

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize SQLite/Postgres datetimes to timezone-aware UTC."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _hash_identifier(value: str | None) -> str | None:
    if not value:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _slugify_org_name(name: str) -> str:
    slug = _SLUG_CLEAN_RE.sub("-", name.lower()).strip("-")
    return (slug[:150] or "workspace").strip("-") or "workspace"


def _build_user_profile(
    user: User,
    active_org_id: UUID | None = None,
    platform_assignments: list[PlatformRoleAssignment] | None = None,
) -> UserProfile:
    active_memberships = [
        m for m in user.memberships if m.status == "active" and m.organization is not None
    ]
    summaries: list[OrganizationSummary] = []
    for membership in active_memberships:
        valid_assignments = [
            assignment
            for assignment in membership.role_assignments
            if assignment.role is not None
            and (
                assignment.role.organization_id is None
                or assignment.role.organization_id == membership.organization.id
            )
        ]
        role_slugs = [a.role.slug for a in valid_assignments]
        role_names = [a.role.name for a in valid_assignments]
        perm_keys = sorted(
            {
                rp.permission.key
                for a in valid_assignments
                for rp in a.role.role_permissions
                if rp.permission is not None
            }
        )
        primary_role = role_slugs[0] if role_slugs else membership.role
        summaries.append(
            OrganizationSummary(
                id=membership.organization.id,
                name=membership.organization.name,
                slug=membership.organization.slug,
                role=primary_role,
                roles=role_slugs,
                role_names=role_names,
                effective_permissions=perm_keys,
                status=membership.organization.status,
                is_default=membership.is_default,
            )
        )

    current_org: OrganizationSummary | None = None
    if active_org_id is not None:
        current_org = next((s for s in summaries if s.id == active_org_id), None)
    if current_org is None:
        current_org = next((s for s in summaries if s.is_default), None)
    if current_org is None and summaries:
        current_org = summaries[0]

    plat_roles: list[str] = []
    plat_perms: set[str] = set()
    for pa in platform_assignments or []:
        if pa.platform_role is not None:
            plat_roles.append(pa.platform_role.slug)
            for prp in pa.platform_role.role_permissions:
                if prp.platform_permission is not None:
                    plat_perms.add(prp.platform_permission.key)

    return UserProfile(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        is_email_verified=user.is_email_verified,
        status=user.status,
        memberships=summaries,
        current_organization=current_org,
        is_platform_admin=len(plat_roles) > 0,
        platform_roles=sorted(set(plat_roles)),
        platform_permissions=sorted(plat_perms),
    )


class AuthService:
    """Handles registration, verification, password lifecycle, and session security."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        email_service: AuthEmailService | None = None,
    ) -> None:
        self._session = session
        self._repo = AuthRepository(session)
        self._settings = settings
        self._email_service = email_service or AuthEmailService(settings)

    async def _unique_org_slug(self, org_name: str) -> str:
        base = _slugify_org_name(org_name)
        if not await self._repo.organization_slug_exists(base):
            return base
        for _ in range(8):
            candidate = f"{base}-{secrets.token_hex(3)}"
            if not await self._repo.organization_slug_exists(candidate):
                return candidate
        return f"{base}-{uuid4().hex[:8]}"

    async def register_organization_owner(
        self,
        payload: RegisterRequest,
        *,
        client_ip: str | None,
        user_agent: str | None,
    ) -> RegisterResponse:
        ip_hash = _hash_identifier(client_ip)
        await rate_limiter.enforce(
            key=f"auth:register:ip:{ip_hash or 'anon'}",
            max_requests=self._settings.REGISTER_RATE_LIMIT_MAX_REQUESTS,
            window_seconds=self._settings.REGISTER_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
        )

        existing = await self._repo.get_user_by_email(payload.work_email)
        if existing is not None:
            raise ConflictError(
                "An account with this work email already exists.",
                code="email_already_registered",
            )

        now = datetime.now(UTC)
        raw_token, token_hash = generate_one_time_token()
        expires_at = now + timedelta(hours=self._settings.EMAIL_VERIFICATION_EXPIRE_HOURS)

        try:
            owner_role = await ensure_rbac_seeded(self._session)
            org_slug = await self._unique_org_slug(payload.organization_name)
            user = User(
                full_name=payload.full_name,
                email=payload.work_email,
                password_hash=hash_password(payload.password),
                is_email_verified=False,
                status="pending_verification",
                terms_accepted_at=now,
            )
            organization = Organization(
                name=payload.organization_name,
                slug=org_slug,
                status="active",
            )
            membership = OrganizationMembership(
                role="owner",
                status="active",
                is_default=True,
            )
            verification_token = EmailVerificationToken(
                token_hash=token_hash,
                expires_at=expires_at,
            )
            audit_event = AuthenticationAuditEvent(
                event_type="register_success",
                outcome="success",
                ip_hash=ip_hash,
                user_agent=user_agent[:512] if user_agent else None,
                event_metadata={"role": "owner"},
            )
            await self._repo.create_registration_bundle(
                user=user,
                organization=organization,
                membership=membership,
                owner_role_id=owner_role.id,
                verification_token=verification_token,
                audit_event=audit_event,
            )
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                "An account with this work email already exists.",
                code="email_already_registered",
            ) from exc
        except SQLAlchemyError as exc:
            await self._session.rollback()
            logger.error("registration_db_failed", error_type=type(exc).__name__)
            raise DependencyUnavailableError(
                "Unable to complete registration right now because the database service "
                "is unavailable."
            ) from exc

        delivery = await self._email_service.send_verification_email(
            recipient_email=user.email,
            full_name=user.full_name,
            organization_name=organization.name,
            raw_token=raw_token,
        )

        self._repo.add_audit_event(
            event_type="verification_email_dispatch",
            outcome="success" if delivery.sent else "failure",
            user_id=user.id,
            ip_hash=ip_hash,
            user_agent=user_agent,
            event_metadata={"delivery_status": delivery.status},
        )
        try:
            await self._session.commit()
        except SQLAlchemyError:
            await self._session.rollback()

        if delivery.sent:
            msg = (
                "Account and workspace created. Please check your inbox and verify your email "
                "address before signing in."
            )
        elif delivery.status == "dev_outbox":
            msg = (
                "Account and workspace created. Outbound email is not configured; a "
                "development-only verification preview was written to apps/api/.dev_outbox."
            )
        elif delivery.status in {"smtp_unconfigured", "provider_unconfigured"}:
            msg = (
                "Account and workspace created, but the verification email could not be delivered "
                "because outbound email delivery is not configured. Configure your email provider "
                "and request a new verification link."
            )
        else:
            msg = (
                "Account and workspace created, but the verification email delivery request "
                "failed. Please request a new verification link shortly."
            )

        return RegisterResponse(
            user_id=user.id,
            email=user.email,
            organization_id=organization.id,
            organization_name=organization.name,
            verification_email_sent=delivery.sent,
            delivery_status=delivery.status,
            expires_in_hours=self._settings.EMAIL_VERIFICATION_EXPIRE_HOURS,
            message=msg,
        )

    async def verify_email(
        self,
        payload: VerifyEmailRequest,
        *,
        client_ip: str | None,
        user_agent: str | None,
    ) -> VerifyEmailResponse:
        ip_hash = _hash_identifier(client_ip)
        await rate_limiter.enforce(
            key=f"auth:verify_email:ip:{ip_hash or 'anon'}",
            max_requests=20,
            window_seconds=600,
            allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
        )

        from app.core.tokens import hash_token

        token_hash = hash_token(payload.token)
        record = await self._repo.get_verification_token_by_hash(token_hash)
        now = datetime.now(UTC)

        if record is None:
            raise AppError(
                "This verification link is invalid.",
                code="invalid_verification_token",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if record.consumed_at is not None or record.revoked_at is not None:
            raise AppError(
                "This verification link has already been used or superseded.",
                code="token_already_used",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if _ensure_utc(record.expires_at) <= now:
            raise AppError(
                "This verification link has expired. Request a fresh verification email.",
                code="token_expired",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        user = await self._repo.get_user_by_id(record.user_id)
        if user is None:
            raise AppError(
                "This verification link is invalid.",
                code="invalid_verification_token",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if user.status == "disabled":
            raise AppError(
                "This account is currently disabled.",
                code="account_disabled",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        record.consumed_at = now
        user.is_email_verified = True
        user.email_verified_at = now
        user.status = "active"

        await self._repo.revoke_pending_verification_tokens(
            user_id=user.id,
            revoked_at=now,
            exclude_token_id=record.id,
        )
        self._repo.add_audit_event(
            event_type="email_verified",
            outcome="success",
            user_id=user.id,
            ip_hash=ip_hash,
            user_agent=user_agent,
        )
        await self._session.commit()

        return VerifyEmailResponse(
            verified=True,
            email=user.email,
            message="Email address verified. You can now sign in to your workspace.",
        )

    async def resend_verification(
        self,
        payload: ResendVerificationRequest,
        *,
        client_ip: str | None,
        user_agent: str | None,
    ) -> GenericActionResponse:
        ip_hash = _hash_identifier(client_ip)
        email_hash = _hash_identifier(payload.email)
        await rate_limiter.enforce(
            key=f"auth:resend_verify:ip:{ip_hash or 'anon'}",
            max_requests=self._settings.RESEND_VERIFICATION_RATE_LIMIT_MAX_REQUESTS,
            window_seconds=self._settings.RESEND_VERIFICATION_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
        )
        await rate_limiter.enforce(
            key=f"auth:resend_verify:email:{email_hash}",
            max_requests=self._settings.RESEND_VERIFICATION_RATE_LIMIT_MAX_REQUESTS,
            window_seconds=self._settings.RESEND_VERIFICATION_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
        )

        user = await self._repo.get_user_by_email(payload.email)
        delivery_status: str | None = None

        if user is not None and not user.is_email_verified and user.status != "disabled":
            now = datetime.now(UTC)
            raw_token, token_hash = generate_one_time_token()
            await self._repo.revoke_pending_verification_tokens(user_id=user.id, revoked_at=now)
            await self._repo.create_verification_token(
                EmailVerificationToken(
                    user_id=user.id,
                    token_hash=token_hash,
                    expires_at=now
                    + timedelta(hours=self._settings.EMAIL_VERIFICATION_EXPIRE_HOURS),
                )
            )
            await self._session.commit()

            org_name = (
                user.memberships[0].organization.name
                if user.memberships and user.memberships[0].organization
                else "SupportGPT"
            )
            delivery = await self._email_service.send_verification_email(
                recipient_email=user.email,
                full_name=user.full_name,
                organization_name=org_name,
                raw_token=raw_token,
            )
            delivery_status = delivery.status
            self._repo.add_audit_event(
                event_type="verification_resent",
                outcome="success" if delivery.sent else "failure",
                user_id=user.id,
                ip_hash=ip_hash,
                user_agent=user_agent,
                event_metadata={"delivery_status": delivery.status},
            )
            await self._session.commit()

        return GenericActionResponse(
            message=(
                "If an unverified account matches that email address, a fresh verification email "
                "has been processed."
            ),
            email_delivery_configured=self._settings.is_email_delivery_configured,
            delivery_status=delivery_status,
        )

    async def login(
        self,
        payload: LoginRequest,
        *,
        client_ip: str | None,
        user_agent: str | None,
    ) -> tuple[AuthSessionResponse, str, str, str, bool]:
        ip_hash = _hash_identifier(client_ip)
        email_hash = _hash_identifier(payload.email)
        ip_key = f"auth:login:ip:{ip_hash or 'anon'}"
        email_key = f"auth:login:email:{email_hash}"

        await rate_limiter.is_blocked(
            key=ip_key,
            max_attempts=self._settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS * 3,
            window_seconds=self._settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
        )
        await rate_limiter.is_blocked(
            key=email_key,
            max_attempts=self._settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
            window_seconds=self._settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
        )

        user = await self._repo.get_user_by_email(payload.email)
        if user is None:
            verify_dummy_password(payload.password)
            await rate_limiter.check_and_increment_failure(
                key=ip_key,
                max_attempts=self._settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS * 3,
                window_seconds=self._settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
                allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
            )
            await rate_limiter.check_and_increment_failure(
                key=email_key,
                max_attempts=self._settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
                window_seconds=self._settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
                allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
            )
            self._repo.add_audit_event(
                event_type="login_failed",
                outcome="failure",
                ip_hash=ip_hash,
                user_agent=user_agent,
                event_metadata={"reason": "invalid_credentials"},
            )
            await self._session.commit()
            raise AppError(
                "Invalid email or password.",
                code="invalid_credentials",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        valid_pw, needs_rehash = verify_password(payload.password, user.password_hash)
        if not valid_pw:
            await rate_limiter.check_and_increment_failure(
                key=ip_key,
                max_attempts=self._settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS * 3,
                window_seconds=self._settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
                allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
            )
            await rate_limiter.check_and_increment_failure(
                key=email_key,
                max_attempts=self._settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
                window_seconds=self._settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
                allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
            )
            self._repo.add_audit_event(
                event_type="login_failed",
                outcome="failure",
                user_id=user.id,
                ip_hash=ip_hash,
                user_agent=user_agent,
                event_metadata={"reason": "invalid_credentials"},
            )
            await self._session.commit()
            raise AppError(
                "Invalid email or password.",
                code="invalid_credentials",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if user.status == "disabled":
            self._repo.add_audit_event(
                event_type="login_blocked",
                outcome="blocked",
                user_id=user.id,
                ip_hash=ip_hash,
                user_agent=user_agent,
                event_metadata={"reason": "account_disabled"},
            )
            await self._session.commit()
            raise AppError(
                "This account has been disabled.",
                code="account_disabled",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        if not user.is_email_verified:
            self._repo.add_audit_event(
                event_type="login_blocked",
                outcome="blocked",
                user_id=user.id,
                ip_hash=ip_hash,
                user_agent=user_agent,
                event_metadata={"reason": "email_not_verified"},
            )
            await self._session.commit()
            raise AppError(
                "Please verify your email address before signing in.",
                code="email_not_verified",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        await rate_limiter.clear(key=email_key)

        now = datetime.now(UTC)
        if needs_rehash:
            user.password_hash = hash_password(payload.password)
        user.last_login_at = now

        platform_assignments = await self._repo.get_active_platform_assignments(
            user_id=user.id, now=now
        )
        profile = _build_user_profile(user, platform_assignments=platform_assignments)
        current_org_id = profile.current_organization.id if profile.current_organization else None
        refresh_days = (
            self._settings.REMEMBER_ME_EXPIRE_DAYS
            if payload.remember_me
            else self._settings.REFRESH_SESSION_EXPIRE_DAYS
        )
        session_id = uuid4()
        expires_at = now + timedelta(days=refresh_days)
        raw_refresh, refresh_hash = issue_refresh_token(
            session_id=session_id,
            generation=1,
            settings=self._settings,
        )
        access_token = create_access_token(
            user_id=user.id,
            session_id=session_id,
            organization_id=current_org_id,
            settings=self._settings,
        )
        csrf_token = create_csrf_token(self._settings)

        auth_session = AuthSession(
            id=session_id,
            user_id=user.id,
            organization_id=current_org_id,
            refresh_token_hash=refresh_hash,
            token_generation=1,
            remember_me=payload.remember_me,
            user_agent=user_agent[:512] if user_agent else None,
            device_label=parse_device_label(user_agent),
            ip_address_masked=mask_ip_address(client_ip),
            ip_hash=ip_hash,
            last_active_at=now,
            expires_at=expires_at,
        )
        await self._repo.create_session(auth_session)
        self._repo.add_audit_event(
            event_type="login_success",
            outcome="success",
            user_id=user.id,
            session_id=session_id,
            ip_hash=ip_hash,
            user_agent=user_agent,
            event_metadata={"remember_me": payload.remember_me},
        )
        await self._session.commit()

        return (
            AuthSessionResponse(
                user=profile,
                session_id=session_id,
                csrf_token=csrf_token,
                expires_at=expires_at,
            ),
            access_token,
            raw_refresh,
            csrf_token,
            payload.remember_me,
        )

    async def refresh_session(
        self,
        raw_refresh_token: str | None,
        *,
        client_ip: str | None,
        user_agent: str | None,
    ) -> tuple[AuthSessionResponse, str, str, str, bool]:
        if not raw_refresh_token:
            raise AppError(
                "Refresh session token is missing.",
                code="session_missing",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        parsed = parse_and_verify_refresh_token(raw_refresh_token, self._settings)
        if parsed is None:
            raise AppError(
                "Invalid refresh session token.",
                code="session_invalid",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        auth_session = await self._repo.get_session_by_id(parsed.session_id)
        now = datetime.now(UTC)
        ip_hash = _hash_identifier(client_ip)

        if auth_session is None:
            raise AppError(
                "Session was not found.",
                code="session_invalid",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if auth_session.revoked_at is not None:
            raise AppError(
                "Session has been revoked.",
                code="session_revoked",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if _ensure_utc(auth_session.expires_at) <= now:
            auth_session.revoked_at = now
            auth_session.revocation_reason = "expired"
            await self._session.commit()
            raise AppError(
                "Session has expired. Please sign in again.",
                code="session_expired",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        # Detect replay of previously rotated refresh token or hash mismatch
        hash_matches = hmac.compare_digest(parsed.token_hash, auth_session.refresh_token_hash)
        if parsed.generation != auth_session.token_generation or not hash_matches:
            auth_session.revoked_at = now
            auth_session.revocation_reason = "token_reuse_detected"
            self._repo.add_audit_event(
                event_type="refresh_token_reuse_detected",
                outcome="blocked",
                user_id=auth_session.user_id,
                session_id=auth_session.id,
                ip_hash=ip_hash,
                user_agent=user_agent,
                event_metadata={
                    "presented_generation": parsed.generation,
                    "expected_generation": auth_session.token_generation,
                },
            )
            await self._session.commit()
            raise AppError(
                "Suspicious refresh token reuse detected. Session revoked.",
                code="token_reuse_detected",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        user = await self._repo.get_user_by_id(auth_session.user_id)
        if user is None or user.status != "active" or not user.is_email_verified:
            auth_session.revoked_at = now
            auth_session.revocation_reason = "account_inactive"
            await self._session.commit()
            raise AppError(
                "Account is inactive or unverified.",
                code="account_inactive",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        next_generation = auth_session.token_generation + 1
        new_refresh, new_refresh_hash = issue_refresh_token(
            session_id=auth_session.id,
            generation=next_generation,
            settings=self._settings,
        )
        platform_assignments = await self._repo.get_active_platform_assignments(
            user_id=user.id, now=now
        )
        profile = _build_user_profile(
            user,
            active_org_id=auth_session.organization_id,
            platform_assignments=platform_assignments,
        )
        current_org_id = profile.current_organization.id if profile.current_organization else None
        access_token = create_access_token(
            user_id=user.id,
            session_id=auth_session.id,
            organization_id=current_org_id,
            settings=self._settings,
        )
        csrf_token = create_csrf_token(self._settings)

        auth_session.token_generation = next_generation
        auth_session.refresh_token_hash = new_refresh_hash
        auth_session.last_active_at = now
        if user_agent:
            auth_session.user_agent = user_agent[:512]
            auth_session.device_label = parse_device_label(user_agent)

        self._repo.add_audit_event(
            event_type="token_refreshed",
            outcome="success",
            user_id=user.id,
            session_id=auth_session.id,
            ip_hash=ip_hash,
            user_agent=user_agent,
        )
        await self._session.commit()

        return (
            AuthSessionResponse(
                user=profile,
                session_id=auth_session.id,
                csrf_token=csrf_token,
                expires_at=_ensure_utc(auth_session.expires_at),
            ),
            access_token,
            new_refresh,
            csrf_token,
            auth_session.remember_me,
        )

    async def resolve_active_session(
        self,
        access_token: str | None,
    ) -> tuple[User, AuthSession, UserProfile]:
        if not access_token:
            raise AppError(
                "Authentication required.",
                code="unauthenticated",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        claims = decode_access_token(access_token, self._settings)
        if claims is None:
            raise AppError(
                "Access token is invalid or expired.",
                code="access_token_invalid",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        auth_session = await self._repo.get_session_by_id(claims.session_id)
        now = datetime.now(UTC)
        if (
            auth_session is None
            or auth_session.user_id != claims.user_id
            or auth_session.revoked_at is not None
            or _ensure_utc(auth_session.expires_at) <= now
        ):
            raise AppError(
                "Session is no longer active.",
                code="session_invalid",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        user = await self._repo.get_user_by_id(claims.user_id)
        if user is None or user.status != "active" or not user.is_email_verified:
            raise AppError(
                "User account is inactive or unverified.",
                code="account_inactive",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if (now - _ensure_utc(auth_session.last_active_at)) > timedelta(seconds=60):
            auth_session.last_active_at = now
            await self._session.commit()

        platform_assignments = await self._repo.get_active_platform_assignments(
            user_id=user.id, now=now
        )
        profile = _build_user_profile(
            user,
            active_org_id=auth_session.organization_id,
            platform_assignments=platform_assignments,
        )
        return (user, auth_session, profile)

    async def logout(
        self,
        *,
        access_token: str | None,
        raw_refresh_token: str | None,
        client_ip: str | None,
        user_agent: str | None,
    ) -> None:
        session_id: UUID | None = None
        if access_token:
            claims = decode_access_token(access_token, self._settings)
            if claims is not None:
                session_id = claims.session_id
        if session_id is None and raw_refresh_token:
            parsed = parse_and_verify_refresh_token(raw_refresh_token, self._settings)
            if parsed is not None:
                session_id = parsed.session_id

        if session_id is not None:
            auth_session = await self._repo.get_session_by_id(session_id)
            if auth_session is not None and auth_session.revoked_at is None:
                now = datetime.now(UTC)
                auth_session.revoked_at = now
                auth_session.revocation_reason = "logout"
                self._repo.add_audit_event(
                    event_type="logout",
                    outcome="success",
                    user_id=auth_session.user_id,
                    session_id=auth_session.id,
                    ip_hash=_hash_identifier(client_ip),
                    user_agent=user_agent,
                )
                await self._session.commit()

    async def logout_all(
        self,
        *,
        user: User,
        current_session: AuthSession,
        keep_current: bool,
        client_ip: str | None,
        user_agent: str | None,
    ) -> int:
        now = datetime.now(UTC)
        reason = "logout_other_sessions" if keep_current else "logout_all"
        revoked_count = await self._repo.revoke_all_user_sessions(
            user_id=user.id,
            revoked_at=now,
            reason=reason,
            exclude_session_id=current_session.id if keep_current else None,
        )
        self._repo.add_audit_event(
            event_type=reason,
            outcome="success",
            user_id=user.id,
            session_id=current_session.id,
            ip_hash=_hash_identifier(client_ip),
            user_agent=user_agent,
            event_metadata={"revoked_count": revoked_count},
        )
        await self._session.commit()
        return revoked_count

    async def list_sessions(
        self, *, user: User, current_session: AuthSession
    ) -> SessionsListResponse:
        now = datetime.now(UTC)
        rows = await self._repo.list_active_sessions(user_id=user.id, now=now)
        return SessionsListResponse(
            sessions=[
                SessionInfoResponse(
                    id=row.id,
                    is_current=(row.id == current_session.id),
                    device_label=row.device_label,
                    user_agent=row.user_agent,
                    ip_address_masked=row.ip_address_masked,
                    remember_me=row.remember_me,
                    created_at=_ensure_utc(row.created_at),
                    last_active_at=_ensure_utc(row.last_active_at),
                    expires_at=_ensure_utc(row.expires_at),
                )
                for row in rows
            ]
        )

    async def revoke_session(
        self,
        *,
        user: User,
        current_session: AuthSession,
        target_session_id: UUID,
        client_ip: str | None,
        user_agent: str | None,
    ) -> bool:
        """Revoke an owned session. Returns True if target was current session."""
        target = await self._repo.get_user_session_by_id(
            session_id=target_session_id,
            user_id=user.id,
        )
        if target is None or target.revoked_at is not None:
            raise AppError(
                "Session was not found.",
                code="session_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        now = datetime.now(UTC)
        target.revoked_at = now
        target.revocation_reason = "user_revoked"
        self._repo.add_audit_event(
            event_type="session_revoked",
            outcome="success",
            user_id=user.id,
            session_id=target.id,
            ip_hash=_hash_identifier(client_ip),
            user_agent=user_agent,
        )
        await self._session.commit()
        return target.id == current_session.id

    async def forgot_password(
        self,
        payload: ForgotPasswordRequest,
        *,
        client_ip: str | None,
        user_agent: str | None,
    ) -> GenericActionResponse:
        ip_hash = _hash_identifier(client_ip)
        email_hash = _hash_identifier(payload.email)
        await rate_limiter.enforce(
            key=f"auth:forgot_password:ip:{ip_hash or 'anon'}",
            max_requests=self._settings.PASSWORD_RESET_RATE_LIMIT_MAX_REQUESTS,
            window_seconds=self._settings.PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
        )
        await rate_limiter.enforce(
            key=f"auth:forgot_password:email:{email_hash}",
            max_requests=self._settings.PASSWORD_RESET_RATE_LIMIT_MAX_REQUESTS,
            window_seconds=self._settings.PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
        )

        user = await self._repo.get_user_by_email(payload.email)
        delivery_status: str | None = None

        if user is not None and user.status != "disabled":
            now = datetime.now(UTC)
            raw_token, token_hash = generate_one_time_token()
            await self._repo.revoke_pending_reset_tokens(user_id=user.id, revoked_at=now)
            await self._repo.create_reset_token(
                PasswordResetToken(
                    user_id=user.id,
                    token_hash=token_hash,
                    expires_at=now
                    + timedelta(minutes=self._settings.PASSWORD_RESET_EXPIRE_MINUTES),
                )
            )
            await self._session.commit()

            delivery = await self._email_service.send_password_reset_email(
                recipient_email=user.email,
                full_name=user.full_name,
                raw_token=raw_token,
            )
            delivery_status = delivery.status
            self._repo.add_audit_event(
                event_type="password_reset_requested",
                outcome="success" if delivery.sent else "failure",
                user_id=user.id,
                ip_hash=ip_hash,
                user_agent=user_agent,
                event_metadata={"delivery_status": delivery.status},
            )
            await self._session.commit()

        return GenericActionResponse(
            message=(
                "If an active account matches that email address, password reset instructions "
                "have been processed."
            ),
            email_delivery_configured=self._settings.is_email_delivery_configured,
            delivery_status=delivery_status,
        )

    async def reset_password(
        self,
        payload: ResetPasswordRequest,
        *,
        client_ip: str | None,
        user_agent: str | None,
    ) -> GenericActionResponse:
        ip_hash = _hash_identifier(client_ip)
        await rate_limiter.enforce(
            key=f"auth:reset_password:ip:{ip_hash or 'anon'}",
            max_requests=10,
            window_seconds=900,
            allow_memory_fallback=self._settings.allow_rate_limit_memory_fallback,
        )

        from app.core.tokens import hash_token

        token_hash = hash_token(payload.token)
        record = await self._repo.get_reset_token_by_hash(token_hash)
        now = datetime.now(UTC)

        if record is None:
            raise AppError(
                "This password reset link is invalid.",
                code="invalid_reset_token",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if record.consumed_at is not None or record.revoked_at is not None:
            raise AppError(
                "This password reset link has already been used.",
                code="token_already_used",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if _ensure_utc(record.expires_at) <= now:
            raise AppError(
                "This password reset link has expired. Request a new password reset.",
                code="token_expired",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        user = await self._repo.get_user_by_id(record.user_id)
        if user is None or user.status == "disabled":
            raise AppError(
                "This account cannot be reset right now.",
                code="invalid_reset_token",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        user.password_hash = hash_password(payload.new_password)
        record.consumed_at = now
        await self._repo.revoke_pending_reset_tokens(
            user_id=user.id,
            revoked_at=now,
            exclude_token_id=record.id,
        )
        revoked_sessions = await self._repo.revoke_all_user_sessions(
            user_id=user.id,
            revoked_at=now,
            reason="password_reset",
        )
        self._repo.add_audit_event(
            event_type="password_reset_completed",
            outcome="success",
            user_id=user.id,
            ip_hash=ip_hash,
            user_agent=user_agent,
            event_metadata={"revoked_sessions": revoked_sessions},
        )
        await self._session.commit()

        return GenericActionResponse(
            message=(
                "Your password has been updated and all existing sessions have been signed out. "
                "Please sign in with your new password."
            ),
        )
