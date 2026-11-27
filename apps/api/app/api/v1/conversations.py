"""Authenticated Inbox, Conversation lifecycle, Messages, Assignments, Tags & Channel API."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth
from app.core.config import Settings, get_settings
from app.core.csrf import enforce_csrf_protection
from app.core.exceptions import AuthorizationError
from app.core.security import TenantContext
from app.db.session import get_db
from app.schemas.inbox import (
    ApplyConversationTagsRequest,
    ChannelInboundMessageRequest,
    ConversationAIDraftFeedbackRequest,
    ConversationAIDraftItem,
    ConversationAIDraftsListResponse,
    ConversationAIDraftUpdateRequest,
    ConversationAISuggestRequest,
    ConversationAssignmentHistoryResponse,
    ConversationAssignRequest,
    ConversationCloseRequest,
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationEscalateRequest,
    ConversationFiltersMetadataResponse,
    ConversationListResponse,
    ConversationMarkReadRequest,
    ConversationMessageItem,
    ConversationMessagesListResponse,
    ConversationQueuesResponse,
    ConversationReopenRequest,
    ConversationResolveRequest,
    ConversationSummary,
    ConversationTagCreateRequest,
    ConversationTagItem,
    ConversationTagsListResponse,
    ConversationUnassignRequest,
    ConversationUpdateRequest,
    MessageCreateRequest,
)
from app.services.conversation_ai_service import ConversationAIService
from app.services.conversation_service import ConversationService

router = APIRouter()


def _require_tenant(auth_ctx: AuthenticatedContext) -> TenantContext:
    if auth_ctx.tenant is None:
        raise AuthorizationError("An active organization workspace is required.")
    return auth_ctx.tenant


# ---------------------------------------------------------------------------
# Inbox Queues, Filter Metadata, Listing & Detail
# ---------------------------------------------------------------------------


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    summary="List organization conversations scoped by queue, filters, and RBAC",
)
async def list_conversations(
    queue: str = Query(default="all"),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    assigned_to: str | None = Query(default=None),
    tag_id: UUID | None = Query(default=None),
    customer_id: UUID | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    search: str | None = Query(default=None, max_length=160),
    sort: str = Query(default="last_activity_desc"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationListResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).list_conversations(
        tenant=tenant,
        queue=queue,
        status_filter=status_filter,
        priority_filter=priority,
        channel_filter=channel,
        assigned_user_filter=assigned_to,
        tag_id_filter=tag_id,
        customer_id_filter=customer_id,
        search=search,
        sort_by=sort,
        limit=limit,
        offset=offset,
        date_from=date_from,
        date_to=date_to,
    )


@router.get(
    "/conversations/queues",
    response_model=ConversationQueuesResponse,
    summary="Return real RBAC-scoped conversation counts per inbox queue",
)
async def get_conversation_queues(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationQueuesResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).get_queues(tenant=tenant)


@router.get(
    "/conversations/filters",
    response_model=ConversationFiltersMetadataResponse,
    summary="Return genuinely operational channels, statuses, priorities, tags, and agents",
)
async def get_conversation_filters(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationFiltersMetadataResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).get_filters_metadata(tenant=tenant)


@router.post(
    "/conversations",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create a new conversation with safe customer resolution and initial message",
)
async def create_conversation(
    payload: ConversationCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).create_conversation(
        tenant=tenant, payload=payload
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Inspect a permitted conversation workspace detail",
)
async def get_conversation_detail(
    conversation_id: UUID,
    mark_read: bool = Query(default=True),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).get_conversation_detail(
        tenant=tenant, conversation_id=conversation_id, mark_read=mark_read
    )


@router.post(
    "/conversations/{conversation_id}/read",
    response_model=ConversationSummary,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Mark a conversation read for the current actor",
)
async def mark_conversation_read(
    conversation_id: UUID,
    payload: ConversationMarkReadRequest | None = None,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationSummary:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).mark_conversation_read(
        tenant=tenant, conversation_id=conversation_id, payload=payload
    )


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Update conversation subject, priority, open/pending status, or metadata",
)
async def update_conversation(
    conversation_id: UUID,
    payload: ConversationUpdateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).update_conversation(
        tenant=tenant, conversation_id=conversation_id, payload=payload
    )


# ---------------------------------------------------------------------------
# Lifecycle Transitions: Resolve, Reopen, Escalate
# ---------------------------------------------------------------------------


@router.post(
    "/conversations/{conversation_id}/resolve",
    response_model=ConversationDetailResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Resolve a conversation with explicit human or verified AI attribution",
)
async def resolve_conversation(
    conversation_id: UUID,
    payload: ConversationResolveRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).resolve_conversation(
        tenant=tenant, conversation_id=conversation_id, payload=payload
    )


@router.post(
    "/conversations/{conversation_id}/close",
    response_model=ConversationDetailResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Explicitly close a concluded conversation",
)
async def close_conversation(
    conversation_id: UUID,
    payload: ConversationCloseRequest | None = None,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).close_conversation(
        tenant=tenant,
        conversation_id=conversation_id,
        payload=payload or ConversationCloseRequest(),
    )


@router.post(
    "/conversations/{conversation_id}/reopen",
    response_model=ConversationDetailResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Reopen a previously resolved conversation cleanly",
)
async def reopen_conversation(
    conversation_id: UUID,
    payload: ConversationReopenRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).reopen_conversation(
        tenant=tenant, conversation_id=conversation_id, payload=payload
    )


@router.post(
    "/conversations/{conversation_id}/escalate",
    response_model=ConversationDetailResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Escalate conversation for urgent or specialist human handling",
)
async def escalate_conversation(
    conversation_id: UUID,
    payload: ConversationEscalateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).escalate_conversation(
        tenant=tenant, conversation_id=conversation_id, payload=payload
    )


# ---------------------------------------------------------------------------
# AI-Assisted Reply Suggestions & Citations
# ---------------------------------------------------------------------------


@router.get(
    "/conversations/{conversation_id}/ai-suggestions",
    response_model=ConversationAIDraftsListResponse,
    summary="List persisted RAG-grounded AI reply drafts and verified citations",
)
async def list_conversation_ai_suggestions(
    conversation_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationAIDraftsListResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationAIService(db, settings).list_drafts(
        tenant=tenant, conversation_id=conversation_id
    )


@router.post(
    "/conversations/{conversation_id}/ai-suggestions",
    response_model=ConversationAIDraftItem,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Generate an agent-reviewed RAG-grounded AI reply draft (never auto-sent)",
)
async def create_conversation_ai_suggestion(
    conversation_id: UUID,
    payload: ConversationAISuggestRequest | None = None,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationAIDraftItem:
    tenant = _require_tenant(auth_ctx)
    return await ConversationAIService(db, settings).generate_suggestion(
        tenant=tenant,
        conversation_id=conversation_id,
        payload=payload or ConversationAISuggestRequest(),
    )


@router.patch(
    "/conversations/{conversation_id}/ai-suggestions/{draft_id}",
    response_model=ConversationAIDraftItem,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Save edits or record insertion of an AI reply draft into the composer",
)
async def update_conversation_ai_suggestion(
    conversation_id: UUID,
    draft_id: UUID,
    payload: ConversationAIDraftUpdateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationAIDraftItem:
    tenant = _require_tenant(auth_ctx)
    return await ConversationAIService(db, settings).update_draft(
        tenant=tenant,
        conversation_id=conversation_id,
        draft_id=draft_id,
        payload=payload,
    )


@router.post(
    "/conversations/{conversation_id}/ai-suggestions/{draft_id}/feedback",
    response_model=ConversationAIDraftItem,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Record helpful or not_helpful agent feedback on an AI reply draft",
)
async def feedback_conversation_ai_suggestion(
    conversation_id: UUID,
    draft_id: UUID,
    payload: ConversationAIDraftFeedbackRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationAIDraftItem:
    tenant = _require_tenant(auth_ctx)
    return await ConversationAIService(db, settings).submit_feedback(
        tenant=tenant,
        conversation_id=conversation_id,
        draft_id=draft_id,
        payload=payload,
    )


# ---------------------------------------------------------------------------
# Messages & Internal Notes
# ---------------------------------------------------------------------------


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationMessagesListResponse,
    summary="List chronological messages (filtering internal notes by permission)",
)
async def list_conversation_messages(
    conversation_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationMessagesListResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).list_messages(
        tenant=tenant, conversation_id=conversation_id, limit=limit, offset=offset
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationMessageItem,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Send a customer-visible agent reply through the conversation's channel adapter",
)
async def send_conversation_reply(
    conversation_id: UUID,
    payload: MessageCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationMessageItem:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).send_reply(
        tenant=tenant,
        conversation_id=conversation_id,
        payload=payload,
        header_idempotency_key=idempotency_key,
    )


@router.post(
    "/conversations/{conversation_id}/notes",
    response_model=ConversationMessageItem,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Add an internal-only team note never routed to customer channels",
)
async def add_conversation_internal_note(
    conversation_id: UUID,
    payload: MessageCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationMessageItem:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).add_internal_note(
        tenant=tenant,
        conversation_id=conversation_id,
        payload=payload,
        header_idempotency_key=idempotency_key,
    )


# ---------------------------------------------------------------------------
# Assignments & History
# ---------------------------------------------------------------------------


@router.post(
    "/conversations/{conversation_id}/assign",
    response_model=ConversationDetailResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Assign or reassign a conversation to an organization agent or role queue",
)
async def assign_conversation(
    conversation_id: UUID,
    payload: ConversationAssignRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).assign_conversation(
        tenant=tenant, conversation_id=conversation_id, payload=payload
    )


@router.post(
    "/conversations/{conversation_id}/unassign",
    response_model=ConversationDetailResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Unassign a conversation back to the unassigned queue",
)
async def unassign_conversation(
    conversation_id: UUID,
    payload: ConversationUnassignRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).unassign_conversation(
        tenant=tenant, conversation_id=conversation_id, payload=payload
    )


@router.get(
    "/conversations/{conversation_id}/assignment-history",
    response_model=ConversationAssignmentHistoryResponse,
    summary="Retrieve full immutable assignment audit history for a conversation",
)
async def get_conversation_assignment_history(
    conversation_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationAssignmentHistoryResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).get_assignment_history(
        tenant=tenant, conversation_id=conversation_id
    )


# ---------------------------------------------------------------------------
# Conversation Tags & Channel Ingestion
# ---------------------------------------------------------------------------


@router.get(
    "/conversation-tags",
    response_model=ConversationTagsListResponse,
    summary="List reusable organization conversation tags",
)
async def list_conversation_tags(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationTagsListResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).list_tags(tenant=tenant)


@router.post(
    "/conversation-tags",
    response_model=ConversationTagItem,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create a new organization conversation tag",
)
async def create_conversation_tag(
    payload: ConversationTagCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationTagItem:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).create_tag(tenant=tenant, payload=payload)


@router.post(
    "/conversations/{conversation_id}/tags",
    response_model=ConversationDetailResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Apply existing organization tags to a conversation",
)
async def apply_conversation_tags(
    conversation_id: UUID,
    payload: ApplyConversationTagsRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).add_tags_to_conversation(
        tenant=tenant, conversation_id=conversation_id, tag_ids=payload.tag_ids
    )


@router.delete(
    "/conversations/{conversation_id}/tags/{tag_id}",
    response_model=ConversationDetailResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Remove a tag from a conversation",
)
async def remove_conversation_tag(
    conversation_id: UUID,
    tag_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    return await ConversationService(db, settings).remove_tag_from_conversation(
        tenant=tenant, conversation_id=conversation_id, tag_id=tag_id
    )


@router.post(
    "/channels/{channel}/inbound",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Ingest an inbound customer message via a genuinely operational channel adapter",
)
async def ingest_inbound_channel_message(
    channel: str,
    payload: ChannelInboundMessageRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    tenant = _require_tenant(auth_ctx)
    if idempotency_key and not payload.idempotency_key:
        payload = payload.model_copy(update={"idempotency_key": idempotency_key.strip()})
    return await ConversationService(db, settings).ingest_channel_inbound(
        tenant=tenant, channel=channel, payload=payload
    )
