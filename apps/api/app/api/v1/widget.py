"""Admin configuration & public customer-facing endpoints for the embeddable support widget."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth
from app.core.config import Settings, get_settings
from app.core.csrf import enforce_csrf_protection
from app.core.exceptions import AuthorizationError, NotFoundError
from app.core.security import TenantContext
from app.db.session import get_db, get_session_factory
from app.repositories.widget_repository import WidgetRepository
from app.schemas.widget import (
    UpdateWidgetAdminConfigRequest,
    WidgetAdminConfigResponse,
    WidgetConversationItem,
    WidgetConversationListResponse,
    WidgetCreateTicketRequest,
    WidgetHandoffRequest,
    WidgetPublicBootstrapResponse,
    WidgetSendMessageRequest,
    WidgetSendMessageResponse,
    WidgetSessionInitRequest,
    WidgetSessionResponse,
    WidgetSessionRevokeResponse,
    WidgetStartConversationRequest,
    WidgetTicketResponse,
)
from app.services.realtime_broker import inbox_realtime_broker
from app.services.widget_service import WidgetService

router = APIRouter()


def _require_tenant(auth_ctx: AuthenticatedContext) -> TenantContext:
    if auth_ctx.tenant is None:
        raise AuthorizationError("An active organization workspace is required.")
    return auth_ctx.tenant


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


def _extract_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip() or None
    return request.client.host if request.client else None


# ---------------------------------------------------------------------------
# Authenticated Organization Admin Widget Settings
# ---------------------------------------------------------------------------


@router.get(
    "/settings/widget",
    response_model=WidgetAdminConfigResponse,
    summary="Read organization support widget configuration and install snippet",
)
async def get_widget_settings(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetAdminConfigResponse:
    tenant = _require_tenant(auth_ctx)
    return await WidgetService(db, settings).get_admin_widget_config(tenant=tenant)


@router.put(
    "/settings/widget",
    response_model=WidgetAdminConfigResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Update organization support widget customization, AI grounding, and domain allowlist",
)
async def update_widget_settings(
    payload: UpdateWidgetAdminConfigRequest,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetAdminConfigResponse:
    tenant = _require_tenant(auth_ctx)
    return await WidgetService(db, settings).update_admin_widget_config(
        tenant=tenant,
        payload=payload,
        request_id=request.headers.get("x-request-id"),
    )


@router.post(
    "/settings/widget/sessions/{session_id}/revoke",
    response_model=WidgetSessionRevokeResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Revoke a tenant widget visitor session immediately",
)
async def admin_revoke_widget_session(
    session_id: UUID,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetSessionRevokeResponse:
    tenant = _require_tenant(auth_ctx)
    return await WidgetService(db, settings).admin_revoke_visitor_session(
        tenant=tenant,
        session_id=session_id,
        request_id=request.headers.get("x-request-id"),
    )


# ---------------------------------------------------------------------------
# Public Customer Widget Runtime APIs
# ---------------------------------------------------------------------------


@router.get(
    "/widget/bootstrap/{widget_id}",
    response_model=WidgetPublicBootstrapResponse,
    summary="Load public non-sensitive widget appearance and runtime availability",
)
async def bootstrap_public_widget(
    widget_id: str,
    request: Request,
    origin: str | None = Query(default=None, max_length=512),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetPublicBootstrapResponse:
    return await WidgetService(db, settings).bootstrap_widget(
        widget_id=widget_id,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
        host_origin=origin,
    )


@router.post(
    "/widget/sessions",
    response_model=WidgetSessionResponse,
    summary="Create or safely restore an expiring signed visitor session",
)
async def init_widget_session(
    payload: WidgetSessionInitRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetSessionResponse:
    return await WidgetService(db, settings).init_or_restore_session(
        payload=payload,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
        client_ip=_extract_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


@router.post(
    "/widget/sessions/rotate",
    response_model=WidgetSessionResponse,
    summary="Rotate the active visitor session token and invalidate the prior token",
)
async def rotate_widget_session(
    request: Request,
    host_origin: str | None = Query(default=None, max_length=512),
    session_token: str | None = Header(default=None, alias="X-Widget-Session"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetSessionResponse:
    return await WidgetService(db, settings).rotate_visitor_session(
        session_token=session_token,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
        host_origin=host_origin,
    )


@router.post(
    "/widget/sessions/revoke",
    response_model=WidgetSessionRevokeResponse,
    summary="Revoke the active visitor session immediately on the server",
)
async def revoke_widget_session(
    request: Request,
    host_origin: str | None = Query(default=None, max_length=512),
    session_token: str | None = Header(default=None, alias="X-Widget-Session"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetSessionRevokeResponse:
    return await WidgetService(db, settings).revoke_visitor_session(
        session_token=session_token,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
        host_origin=host_origin,
    )


@router.get(
    "/widget/conversations",
    response_model=WidgetConversationListResponse,
    summary="List conversations belonging exclusively to the current widget visitor session",
)
async def list_widget_conversations(
    request: Request,
    host_origin: str | None = Query(default=None, max_length=512),
    session_token: str | None = Header(default=None, alias="X-Widget-Session"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetConversationListResponse:
    return await WidgetService(db, settings).list_visitor_conversations(
        session_token=session_token,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
        host_origin=host_origin,
    )


@router.post(
    "/widget/conversations",
    response_model=WidgetSendMessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new widget support conversation and optionally generate a grounded AI reply",
)
async def start_widget_conversation(
    payload: WidgetStartConversationRequest,
    request: Request,
    session_token: str | None = Header(default=None, alias="X-Widget-Session"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetSendMessageResponse:
    return await WidgetService(db, settings).start_conversation(
        session_token=session_token,
        payload=payload,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
    )


@router.get(
    "/widget/conversations/{conversation_id}",
    response_model=WidgetConversationItem,
    summary="Retrieve a visitor-owned conversation and customer-safe public message history",
)
async def get_widget_conversation(
    conversation_id: UUID,
    request: Request,
    host_origin: str | None = Query(default=None, max_length=512),
    session_token: str | None = Header(default=None, alias="X-Widget-Session"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetConversationItem:
    return await WidgetService(db, settings).get_visitor_conversation(
        session_token=session_token,
        conversation_id=conversation_id,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
        host_origin=host_origin,
    )


@router.post(
    "/widget/conversations/{conversation_id}/messages",
    response_model=WidgetSendMessageResponse,
    summary="Send a customer reply in the widget and receive a grounded AI response when active",
)
async def send_widget_message(
    conversation_id: UUID,
    payload: WidgetSendMessageRequest,
    request: Request,
    session_token: str | None = Header(default=None, alias="X-Widget-Session"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetSendMessageResponse:
    return await WidgetService(db, settings).send_visitor_message(
        session_token=session_token,
        conversation_id=conversation_id,
        payload=payload,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
    )


@router.post(
    "/widget/conversations/{conversation_id}/handoff",
    response_model=WidgetConversationItem,
    summary="Transfer a widget conversation from AI assistance to human support",
)
async def request_widget_handoff(
    conversation_id: UUID,
    payload: WidgetHandoffRequest,
    request: Request,
    session_token: str | None = Header(default=None, alias="X-Widget-Session"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetConversationItem:
    return await WidgetService(db, settings).request_human_handoff(
        session_token=session_token,
        conversation_id=conversation_id,
        payload=payload,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
    )


@router.post(
    "/widget/conversations/{conversation_id}/ticket",
    response_model=WidgetTicketResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Open a tracked support ticket linked to the active widget conversation",
)
async def create_ticket_from_widget(
    conversation_id: UUID,
    payload: WidgetCreateTicketRequest,
    request: Request,
    session_token: str | None = Header(default=None, alias="X-Widget-Session"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetTicketResponse:
    return await WidgetService(db, settings).create_ticket_from_conversation(
        session_token=session_token,
        conversation_id=conversation_id,
        payload=payload,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
    )


@router.post(
    "/widget/conversations/{conversation_id}/close",
    response_model=WidgetConversationItem,
    summary="End an active widget conversation cleanly from the visitor side",
)
async def close_widget_conversation(
    conversation_id: UUID,
    request: Request,
    host_origin: str | None = Query(default=None, max_length=512),
    session_token: str | None = Header(default=None, alias="X-Widget-Session"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> WidgetConversationItem:
    return await WidgetService(db, settings).close_visitor_conversation(
        session_token=session_token,
        conversation_id=conversation_id,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
        host_origin=host_origin,
    )


@router.get(
    "/widget/conversations/{conversation_id}/events",
    summary="Stream customer-visible real-time messages and status changes for a widget chat",
)
async def stream_widget_conversation_events(
    conversation_id: UUID,
    request: Request,
    host_origin: str | None = Query(default=None, max_length=512),
    session_token_query: str | None = Query(default=None, alias="session_token"),
    session_token_header: str | None = Header(default=None, alias="X-Widget-Session"),
    max_events: int | None = Query(default=None, ge=1, le=200),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    resolved_token = session_token_header or session_token_query
    widget, visitor_session = await WidgetService(db, settings).verify_visitor_session_token(
        session_token=resolved_token,
        header_origin=request.headers.get("origin"),
        header_referer=request.headers.get("referer"),
        host_origin=host_origin,
    )
    conv = await WidgetRepository(db).get_visitor_conversation(
        organization_id=widget.organization_id,
        visitor_session=visitor_session,
        conversation_id=conversation_id,
    )
    if conv is None:
        raise NotFoundError("Conversation not found.", code="conversation_not_found")

    session_factory = _make_session_provider(request)
    stream = inbox_realtime_broker.stream_widget_visitor_events(
        organization_id=widget.organization_id,
        visitor_session_id=visitor_session.id,
        conversation_id=conv.id,
        settings=settings,
        session_factory=session_factory,
        max_events=max_events,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
