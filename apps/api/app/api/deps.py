"""FastAPI dependencies for authenticated session and tenant resolution."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, AuthorizationError
from app.core.security import TenantContext
from app.db.session import get_db
from app.models.auth_session import AuthSession
from app.models.user import User
from app.schemas.auth import UserProfile
from app.services.auth_service import AuthService
from app.services.authorization_service import AuthorizationService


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

    selected_org = profile.current_organization
    requested_org_header = request.headers.get("X-Organization-Id")
    if requested_org_header:
        try:
            requested_org_id = UUID(requested_org_header.strip())
        except ValueError as exc:
            raise AppError(
                "Invalid X-Organization-Id header.",
                code="invalid_organization_header",
                status_code=400,
            ) from exc

        selected_org = next(
            (m for m in profile.memberships if m.id == requested_org_id and m.status == "active"),
            None,
        )
        if selected_org is None:
            raise AuthorizationError("Access denied for requested organization.")
        profile = profile.model_copy(update={"current_organization": selected_org})

    tenant: TenantContext | None = None
    if selected_org is not None:
        roles = tuple(selected_org.roles) if selected_org.roles else (selected_org.role,)
        tenant = TenantContext(
            organization_id=selected_org.id,
            actor_id=user.id,
            roles=roles,
            permissions=frozenset(selected_org.effective_permissions),
        )

    return AuthenticatedContext(
        user=user,
        session=auth_session,
        profile=profile,
        tenant=tenant,
    )


async def get_optional_auth(
    request: Request,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedContext | None:
    """Resolve authenticated context when present, or None for public invitation inspect."""
    access_token = request.cookies.get(settings.ACCESS_COOKIE_NAME)
    if not access_token:
        return None
    try:
        return await get_current_auth(request=request, settings=settings, db=db)
    except AppError:
        return None


def require_permissions(
    *required_permissions: str,
) -> Callable[[AuthenticatedContext], Coroutine[Any, Any, AuthenticatedContext]]:
    """FastAPI dependency enforcing all specified organization RBAC permissions."""

    async def _dependency(
        auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    ) -> AuthenticatedContext:
        if auth_ctx.tenant is None:
            raise AuthorizationError("An active organization workspace is required.")
        if not AuthorizationService.has_all_permissions(
            auth_ctx.tenant.permissions,
            required_permissions,
        ):
            raise AuthorizationError(
                f"Missing required permission: {', '.join(required_permissions)}."
            )
        return auth_ctx

    return _dependency


def require_any_permission(
    *candidate_permissions: str,
) -> Callable[[AuthenticatedContext], Coroutine[Any, Any, AuthenticatedContext]]:
    """FastAPI dependency enforcing at least one of the specified organization permissions."""

    async def _dependency(
        auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    ) -> AuthenticatedContext:
        if auth_ctx.tenant is None:
            raise AuthorizationError("An active organization workspace is required.")
        if not AuthorizationService.has_any_permission(
            auth_ctx.tenant.permissions,
            candidate_permissions,
        ):
            raise AuthorizationError("Insufficient organization permissions for this operation.")
        return auth_ctx

    return _dependency


def require_platform_permissions(
    *required_permissions: str,
) -> Callable[[AuthenticatedContext], Coroutine[Any, Any, AuthenticatedContext]]:
    """FastAPI dependency enforcing isolated platform-level permissions."""

    async def _dependency(
        auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    ) -> AuthenticatedContext:
        if not AuthorizationService.has_all_permissions(
            auth_ctx.profile.platform_permissions,
            required_permissions,
        ):
            raise AuthorizationError("Platform administration authorization is required.")
        return auth_ctx

    return _dependency
