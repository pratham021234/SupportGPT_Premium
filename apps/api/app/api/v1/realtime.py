"""Authenticated Server-Sent Events (SSE) endpoint & real-time transport status."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth
from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError
from app.core.security import TenantContext
from app.db.session import get_db, get_session_factory
from app.services.authorization_service import AuthorizationService
from app.services.realtime_broker import inbox_realtime_broker

router = APIRouter(prefix="/realtime")


def _resolve_verified_tenant(
    auth_ctx: AuthenticatedContext, organization_id: UUID | None
) -> TenantContext:
    if organization_id is None:
        if auth_ctx.tenant is None:
            raise AuthorizationError("An active organization workspace is required.")
        tenant = auth_ctx.tenant
    else:
        matched = next(
            (
                m
                for m in auth_ctx.profile.memberships
                if m.id == organization_id and m.status == "active"
            ),
            None,
        )
        if matched is None:
            raise AuthorizationError("Access denied for requested organization.")
        roles = tuple(matched.roles) if matched.roles else (matched.role,)
        tenant = TenantContext(
            organization_id=matched.id,
            actor_id=auth_ctx.user.id,
            roles=roles,
            permissions=frozenset(matched.effective_permissions),
        )

    if not AuthorizationService.has_any_permission(
        tenant.permissions,
        (
            "conversations.read",
            "conversations.read_all",
            "conversations.read_assigned",
            "customers.read",
            "customers.read_all",
        ),
    ):
        raise AuthorizationError("Insufficient permissions for real-time inbox notifications.")
    return tenant


def _make_session_provider(request: Request) -> Any:
    override = request.app.dependency_overrides.get(get_db)
    if override is None:
        return get_session_factory()

    @asynccontextmanager
    async def _override_cm() -> AsyncIterator[AsyncSession]:
        agen = override()
        db = await agen.__anext__()
        try:
            yield db
        finally:
            await agen.aclose()

    return _override_cm


@router.get(
    "/status",
    summary="Report truthful real-time event transport and Redis Pub/Sub readiness",
)
async def get_realtime_status(
    organization_id: UUID | None = Query(default=None),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    tenant = _resolve_verified_tenant(auth_ctx, organization_id)
    info = await inbox_realtime_broker.inspect_transport(settings)
    info["organization_id"] = str(tenant.organization_id)
    return info


@router.get(
    "/inbox/events",
    summary="Subscribe to authenticated, RBAC-scoped real-time inbox SSE stream",
)
async def stream_inbox_events(
    request: Request,
    organization_id: UUID | None = Query(default=None),
    max_events: int | None = Query(default=None, ge=1, le=50),
    heartbeat_seconds: float = Query(default=15.0, ge=1.0, le=60.0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    tenant = _resolve_verified_tenant(auth_ctx, organization_id)
    session_provider = _make_session_provider(request)
    stream = inbox_realtime_broker.stream_authorized_events(
        tenant=tenant,
        settings=settings,
        session_factory=session_provider,
        heartbeat_seconds=heartbeat_seconds,
        max_events=max_events,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
