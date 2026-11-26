"""Persistence repository for authentication, organizations, tokens, and sessions."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.auth_audit_event import AuthenticationAuditEvent
from app.models.auth_session import AuthSession
from app.models.email_verification_token import EmailVerificationToken
from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership
from app.models.password_reset_token import PasswordResetToken
from app.models.user import User


class AuthRepository:
    """Encapsulates SQL queries for identity, tenancy bootstrap, tokens, and sessions."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_user_by_email(self, email: str) -> User | None:
        stmt = (
            select(User)
            .options(
                selectinload(User.memberships).selectinload(OrganizationMembership.organization)
            )
            .where(User.email == email.lower())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        stmt = (
            select(User)
            .options(
                selectinload(User.memberships).selectinload(OrganizationMembership.organization)
            )
            .where(User.id == user_id)
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def organization_slug_exists(self, slug: str) -> bool:
        stmt = select(Organization.id).where(Organization.slug == slug).limit(1)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def create_registration_bundle(
        self,
        *,
        user: User,
        organization: Organization,
        membership: OrganizationMembership,
        verification_token: EmailVerificationToken,
        audit_event: AuthenticationAuditEvent,
    ) -> None:
        """Stage user, organization, owner membership, token, and audit inside one transaction."""
        self._session.add(user)
        await self._session.flush()

        organization.created_by_user_id = user.id
        self._session.add(organization)
        await self._session.flush()

        membership.user_id = user.id
        membership.organization_id = organization.id
        self._session.add(membership)

        verification_token.user_id = user.id
        self._session.add(verification_token)

        audit_event.user_id = user.id
        self._session.add(audit_event)
        await self._session.flush()

    async def get_verification_token_by_hash(
        self, token_hash: str
    ) -> EmailVerificationToken | None:
        stmt = (
            select(EmailVerificationToken)
            .where(EmailVerificationToken.token_hash == token_hash)
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def revoke_pending_verification_tokens(
        self,
        *,
        user_id: UUID,
        revoked_at: datetime,
        exclude_token_id: UUID | None = None,
    ) -> None:
        stmt = (
            update(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user_id,
                EmailVerificationToken.consumed_at.is_(None),
                EmailVerificationToken.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        if exclude_token_id is not None:
            stmt = stmt.where(EmailVerificationToken.id != exclude_token_id)
        await self._session.execute(stmt)

    async def create_verification_token(self, token: EmailVerificationToken) -> None:
        self._session.add(token)

    async def get_reset_token_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        stmt = (
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash).limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def revoke_pending_reset_tokens(
        self,
        *,
        user_id: UUID,
        revoked_at: datetime,
        exclude_token_id: UUID | None = None,
    ) -> None:
        stmt = (
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user_id,
                PasswordResetToken.consumed_at.is_(None),
                PasswordResetToken.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        if exclude_token_id is not None:
            stmt = stmt.where(PasswordResetToken.id != exclude_token_id)
        await self._session.execute(stmt)

    async def create_reset_token(self, token: PasswordResetToken) -> None:
        self._session.add(token)

    async def create_session(self, auth_session: AuthSession) -> None:
        self._session.add(auth_session)

    async def get_session_by_id(self, session_id: UUID) -> AuthSession | None:
        stmt = select(AuthSession).where(AuthSession.id == session_id).limit(1)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_session_by_id(
        self, *, session_id: UUID, user_id: UUID
    ) -> AuthSession | None:
        stmt = (
            select(AuthSession)
            .where(AuthSession.id == session_id, AuthSession.user_id == user_id)
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_active_sessions(self, *, user_id: UUID, now: datetime) -> list[AuthSession]:
        stmt = (
            select(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
            .order_by(AuthSession.last_active_at.desc(), AuthSession.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def revoke_all_user_sessions(
        self,
        *,
        user_id: UUID,
        revoked_at: datetime,
        reason: str,
        exclude_session_id: UUID | None = None,
    ) -> int:
        stmt = (
            update(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at, revocation_reason=reason)
        )
        if exclude_session_id is not None:
            stmt = stmt.where(AuthSession.id != exclude_session_id)
        result = await self._session.execute(stmt)
        return int(getattr(result, "rowcount", 0) or 0)

    def add_audit_event(
        self,
        *,
        event_type: str,
        outcome: str,
        user_id: UUID | None = None,
        session_id: UUID | None = None,
        ip_hash: str | None = None,
        user_agent: str | None = None,
        event_metadata: dict[str, Any] | None = None,
    ) -> None:
        self._session.add(
            AuthenticationAuditEvent(
                user_id=user_id,
                session_id=session_id,
                event_type=event_type,
                outcome=outcome,
                ip_hash=ip_hash,
                user_agent=user_agent[:512] if user_agent else None,
                event_metadata=event_metadata,
            )
        )
