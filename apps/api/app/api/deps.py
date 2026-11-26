"""FastAPI dependencies for authenticated session and tenant resolution."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import TenantContext
from app.db.session import get_db
from app.models.auth_session import AuthSession
from app.models.user import User
from app.schemas.auth import UserProfile
from app.services.auth_service import AuthService


@dataclass(frozen=True, slots=True)
class AuthenticatedContext:
    """Verified backend authentication & workspace membership context."""

    user: User
    session: AuthSession
    profile: UserProfile
    tenant: TenantContext | None


async def get_current_auth(
    request: Request,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedContext:
    """Resolve and validate the current authenticated session from HttpOnly cookie."""
    access_token = request.cookies.get(settings.ACCESS_COOKIE_NAME)
    service = AuthService(session=db, settings=settings)
    user, auth_session, profile = await service.resolve_active_session(access_token)

    tenant: TenantContext | None = None
    if profile.current_organization is not None:
        tenant = TenantContext(
            organization_id=profile.current_organization.id,
            actor_id=user.id,
            roles=(profile.current_organization.role,),
            permissions=frozenset(),
        )

    return AuthenticatedContext(
        user=user,
        session=auth_session,
        profile=profile,
        tenant=tenant,
    )
