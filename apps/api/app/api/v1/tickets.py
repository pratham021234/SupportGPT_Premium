"""Authenticated Enterprise Tickets, Lifecycle, Comments, Links, Export & Ticket API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth
from app.core.config import Settings, get_settings
from app.core.csrf import enforce_csrf_protection
from app.core.exceptions import AuthorizationError
from app.core.security import TenantContext
from app.db.session import get_db
from app.schemas.inbox import ConversationTicketLinkRequest
from app.schemas.tickets import (
    LinkedConversationBrief,
    LinkedTicketBrief,
    TicketAssignRequest,
    TicketCloseRequest,
    TicketCommentCreateRequest,
    TicketCommentItem,
    TicketCommentsListResponse,
    TicketCreateRequest,
    TicketDetailResponse,
    TicketFiltersMetadataResponse,
    TicketFromConversationRequest,
    TicketLinkConversationRequest,
    TicketQueuesResponse,
    TicketReopenRequest,
    TicketResolveRequest,
    TicketsListResponse,
    TicketSummary,
    TicketTransitionRequest,
    TicketUpdateRequest,
)
from app.services.ticket_service import TicketService

router = APIRouter()


def _require_tenant(auth_ctx: AuthenticatedContext) -> TenantContext:
    if auth_ctx.tenant is None:
        raise AuthorizationError("An active organization workspace is required.")
    return auth_ctx.tenant


@router.get(
    "/tickets",
    response_model=TicketsListResponse,
    summary="List organization tickets scoped by queue, filters, and RBAC",
)
async def list_tickets(
    queue: str = Query(default="all"),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    category: str | None = Query(default=None),
    assigned_to: str | None = Query(default=None),
    customer_id: UUID | None = Query(default=None),
    source: str | None = Query(default=None),
    sla_state: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=160),
    sort: str = Query(default="updated_desc"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketsListResponse:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).list_tickets(
        tenant=tenant,
        queue=queue,
        status_filter=status_filter,
        priority_filter=priority,
        category_filter=category,
        assignee_filter=assigned_to,
        customer_id_filter=customer_id,
        source_filter=source,
        sla_state_filter=sla_state,
        search=search,
        sort_by=sort,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/tickets",
    response_model=TicketDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create a new support ticket and initialize matching SLA clocks",
)
async def create_ticket(
    payload: TicketCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).create_ticket(
        tenant=tenant,
        payload=payload,
        header_idempotency_key=idempotency_key,
    )


@router.get(
    "/tickets/queues",
    response_model=TicketQueuesResponse,
    summary="Return real RBAC-scoped counts per ticket queue",
)
async def get_ticket_queues(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketQueuesResponse:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).get_queues(tenant=tenant)


@router.get(
    "/tickets/filters",
    response_model=TicketFiltersMetadataResponse,
    summary="Return valid ticket filter statuses, priorities, categories, agents & roles",
)
async def get_ticket_filters(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketFiltersMetadataResponse:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).get_filters_metadata(tenant=tenant)


@router.get(
    "/tickets/export",
    summary="Export permitted organization tickets as sanitized CSV (requires tickets.export)",
)
async def export_tickets_csv(
    queue: str = Query(default="all"),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    sla_state: str | None = Query(default=None),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> Response:
    tenant = _require_tenant(auth_ctx)
    csv_data = await TicketService(db, settings).export_tickets_csv(
        tenant=tenant,
        queue=queue,
        status_filter=status_filter,
        priority_filter=priority,
        sla_state_filter=sla_state,
    )
    return Response(
        content=csv_data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="tickets.csv"'},
    )


@router.get(
    "/tickets/{ticket_id}",
    response_model=TicketDetailResponse,
    summary="Fetch complete ticket detail, SLA clocks, comments, history & timeline",
)
async def get_ticket_detail(
    ticket_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).get_ticket_detail(tenant=tenant, ticket_id=ticket_id)


@router.patch(
    "/tickets/{ticket_id}",
    response_model=TicketSummary,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Update ticket metadata or non-terminal status",
)
async def update_ticket(
    ticket_id: UUID,
    payload: TicketUpdateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketSummary:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).update_ticket(
        tenant=tenant, ticket_id=ticket_id, payload=payload
    )


@router.post(
    "/tickets/{ticket_id}/assign",
    response_model=TicketSummary,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Assign, reassign, or unassign a ticket to a team member or role",
)
async def assign_ticket(
    ticket_id: UUID,
    payload: TicketAssignRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketSummary:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).assign_ticket(
        tenant=tenant, ticket_id=ticket_id, payload=payload
    )


@router.post(
    "/tickets/{ticket_id}/transition",
    response_model=TicketSummary,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Transition ticket status with strict state machine & SLA pause/resume hooks",
)
async def transition_ticket_status(
    ticket_id: UUID,
    payload: TicketTransitionRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketSummary:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).transition_status(
        tenant=tenant, ticket_id=ticket_id, payload=payload
    )


@router.post(
    "/tickets/{ticket_id}/resolve",
    response_model=TicketSummary,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Resolve ticket with mandatory resolution summary & SLA completion",
)
async def resolve_ticket(
    ticket_id: UUID,
    payload: TicketResolveRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketSummary:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).resolve_ticket(
        tenant=tenant, ticket_id=ticket_id, payload=payload
    )


@router.post(
    "/tickets/{ticket_id}/close",
    response_model=TicketSummary,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Close ticket permanently until explicitly reopened",
)
async def close_ticket(
    ticket_id: UUID,
    payload: TicketCloseRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketSummary:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).close_ticket(
        tenant=tenant, ticket_id=ticket_id, payload=payload
    )


@router.post(
    "/tickets/{ticket_id}/reopen",
    response_model=TicketSummary,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Reopen a resolved or closed ticket preserving history & launching new SLA cycle",
)
async def reopen_ticket(
    ticket_id: UUID,
    payload: TicketReopenRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketSummary:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).reopen_ticket(
        tenant=tenant, ticket_id=ticket_id, payload=payload
    )


@router.get(
    "/tickets/{ticket_id}/comments",
    response_model=TicketCommentsListResponse,
    summary="List paginated ticket comments & internal notes (respecting note privacy)",
)
async def list_ticket_comments(
    ticket_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketCommentsListResponse:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).list_comments(
        tenant=tenant, ticket_id=ticket_id, limit=limit, offset=offset
    )


@router.post(
    "/tickets/{ticket_id}/comments",
    response_model=TicketCommentItem,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Post a customer-visible agent reply on a ticket with honest channel delivery",
)
async def post_ticket_reply(
    ticket_id: UUID,
    payload: TicketCommentCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketCommentItem:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).add_comment(
        tenant=tenant,
        ticket_id=ticket_id,
        payload=payload,
        visibility="public",
        header_idempotency_key=idempotency_key,
    )


@router.post(
    "/tickets/{ticket_id}/notes",
    response_model=TicketCommentItem,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Add an internal-only note on a ticket (never triggers FRT SLA or delivery)",
)
async def post_ticket_internal_note(
    ticket_id: UUID,
    payload: TicketCommentCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketCommentItem:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).add_comment(
        tenant=tenant,
        ticket_id=ticket_id,
        payload=payload,
        visibility="internal",
        header_idempotency_key=idempotency_key,
    )


@router.post(
    "/tickets/{ticket_id}/links/conversations",
    response_model=list[LinkedConversationBrief],
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Link an additional customer conversation to an existing ticket",
)
async def link_conversation_to_ticket(
    ticket_id: UUID,
    payload: TicketLinkConversationRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> list[LinkedConversationBrief]:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).link_conversation(
        tenant=tenant, ticket_id=ticket_id, payload=payload
    )


@router.delete(
    "/tickets/{ticket_id}/links/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Unlink a conversation from a ticket",
)
async def unlink_conversation_from_ticket(
    ticket_id: UUID,
    conversation_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> None:
    tenant = _require_tenant(auth_ctx)
    await TicketService(db, settings).unlink_conversation(
        tenant=tenant, ticket_id=ticket_id, conversation_id=conversation_id
    )


# ---------------------------------------------------------------------------
# Conversation <-> Ticket Endpoints (Inbox Integration)
# ---------------------------------------------------------------------------


@router.get(
    "/conversations/{conversation_id}/tickets",
    response_model=list[LinkedTicketBrief],
    summary="List tickets linked to a conversation within actor RBAC scope",
)
async def list_conversation_linked_tickets(
    conversation_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> list[LinkedTicketBrief]:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).list_linked_tickets_for_conversation(
        tenant=tenant, conversation_id=conversation_id
    )


@router.post(
    "/conversations/{conversation_id}/tickets",
    response_model=TicketDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create a tracked ticket directly from an active conversation",
)
async def create_ticket_from_conversation(
    conversation_id: UUID,
    payload: TicketFromConversationRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> TicketDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await TicketService(db, settings).create_ticket_from_conversation(
        tenant=tenant,
        conversation_id=conversation_id,
        payload=payload,
        header_idempotency_key=idempotency_key,
    )


@router.post(
    "/conversations/{conversation_id}/tickets/link",
    response_model=list[LinkedTicketBrief],
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Link an existing customer ticket directly to a conversation",
)
async def link_existing_ticket_to_conversation(
    conversation_id: UUID,
    payload: ConversationTicketLinkRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> list[LinkedTicketBrief]:
    tenant = _require_tenant(auth_ctx)
    service = TicketService(db, settings)
    await service.link_conversation(
        tenant=tenant,
        ticket_id=payload.ticket_id,
        payload=TicketLinkConversationRequest(
            conversation_id=conversation_id,
            link_type=payload.link_type,
            expected_version=payload.expected_version,
        ),
    )
    return await service.list_linked_tickets_for_conversation(
        tenant=tenant, conversation_id=conversation_id
    )
