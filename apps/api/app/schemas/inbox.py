"""Pydantic v2 request and response schemas for Customer CRM, Conversations, Inbox & Tags."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlparse
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

ConversationStatus = Literal["open", "pending", "resolved", "closed"]
ConversationPriority = Literal["low", "medium", "high", "urgent"]
ResolutionType = Literal["human_resolved", "ai_verified", "customer_closed"]
MessageSenderType = Literal["customer", "agent", "ai", "system"]
MessageVisibility = Literal["public", "internal"]
MessageContentFormat = Literal["plain_text", "markdown", "system_event"]
CustomerStatus = Literal["active", "archived", "blocked"]
InboxQueueKey = Literal[
    "all",
    "unassigned",
    "assigned_to_me",
    "open",
    "pending",
    "resolved",
    "closed",
    "high_priority",
    "escalated",
    "ai_handled",
]

_TAG_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_SAFE_ATTR_KEY_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_.\-]{0,63}$")
_PROTECTED_METADATA_KEYS = frozenset(
    {
        "id",
        "organization_id",
        "customer_id",
        "conversation_id",
        "email",
        "external_id",
        "status",
        "is_anonymous",
        "archived_at",
        "version",
        "assigned_user_id",
        "assigned_role_id",
        "resolution_type",
        "resolved_at",
        "resolved_by_user_id",
        "is_escalated",
    }
)


def _validate_custom_dict(value: dict[str, Any] | None) -> dict[str, Any]:
    if value is None:
        return {}
    if len(value) > 25:
        raise ValueError("Custom attributes cannot contain more than 25 entries.")
    cleaned: dict[str, Any] = {}
    for raw_k, raw_v in value.items():
        key = str(raw_k).strip()
        if not _SAFE_ATTR_KEY_RE.match(key):
            raise ValueError(f"Invalid attribute key '{key}'.")
        if key.lower() in _PROTECTED_METADATA_KEYS:
            raise ValueError(f"Attribute key '{key}' is reserved and cannot be overridden.")
        if raw_v is None or isinstance(raw_v, bool | int | float):
            cleaned[key] = raw_v
        elif isinstance(raw_v, str):
            trimmed = raw_v.strip()
            if len(trimmed) > 500:
                raise ValueError(f"Attribute '{key}' exceeds maximum length of 500 characters.")
            cleaned[key] = trimmed
        else:
            raise ValueError(f"Attribute '{key}' must be a scalar value (string, number, boolean).")
    return cleaned


def _validate_safe_url(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    if not trimmed:
        return None
    parsed = urlparse(trimmed)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must be a valid http or https address.")
    return trimmed


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


# ---------------------------------------------------------------------------
# Customers & CRM Schemas
# ---------------------------------------------------------------------------


class CustomerCreateRequest(StrictSchema):
    display_name: str | None = Field(default=None, max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    external_id: str | None = Field(default=None, max_length=160)
    avatar_url: str | None = Field(default=None, max_length=500)
    preferred_language: str | None = Field(default=None, max_length=32)
    company_name: str | None = Field(default=None, max_length=160)
    is_anonymous: bool = False
    custom_attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("email", mode="before")
    @classmethod
    def _clean_email(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("phone", "external_id", "display_name", "company_name", "preferred_language")
    @classmethod
    def _strip_optional(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        return stripped or None

    @field_validator("avatar_url")
    @classmethod
    def _check_avatar_url(cls, v: str | None) -> str | None:
        return _validate_safe_url(v)

    @field_validator("custom_attributes")
    @classmethod
    def _check_attrs(cls, v: dict[str, Any]) -> dict[str, Any]:
        return _validate_custom_dict(v)


class CustomerUpdateRequest(StrictSchema):
    display_name: str | None = Field(default=None, min_length=1, max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    external_id: str | None = Field(default=None, max_length=160)
    avatar_url: str | None = Field(default=None, max_length=500)
    preferred_language: str | None = Field(default=None, max_length=32)
    company_name: str | None = Field(default=None, max_length=160)
    status: CustomerStatus | None = None
    custom_attributes: dict[str, Any] | None = None
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("email", mode="before")
    @classmethod
    def _clean_email(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("avatar_url")
    @classmethod
    def _check_avatar_url(cls, v: str | None) -> str | None:
        return _validate_safe_url(v)

    @field_validator("custom_attributes")
    @classmethod
    def _check_attrs(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        return _validate_custom_dict(v) if v is not None else None


class CustomerSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    display_name: str
    email: str | None
    phone: str | None
    external_id: str | None
    avatar_url: str | None
    preferred_language: str | None
    company_name: str | None
    status: CustomerStatus
    is_anonymous: bool
    custom_attributes: dict[str, Any]
    total_conversations: int = 0
    open_conversations: int = 0
    first_seen_at: datetime
    last_seen_at: datetime
    version: int
    created_at: datetime
    updated_at: datetime


class CustomerListResponse(BaseModel):
    items: list[CustomerSummary]
    total: int
    limit: int
    offset: int
    has_more: bool


class CustomerActivityItem(BaseModel):
    id: UUID
    customer_id: UUID
    conversation_id: UUID | None
    event_type: str
    summary: str
    actor_user_id: UUID | None
    actor_name: str | None = None
    event_metadata: dict[str, Any]
    created_at: datetime


class CustomerActivityListResponse(BaseModel):
    customer_id: UUID
    items: list[CustomerActivityItem]
    total: int
    limit: int
    offset: int
    has_more: bool


# ---------------------------------------------------------------------------
# Tags & Assignment Schemas
# ---------------------------------------------------------------------------


class ConversationTagCreateRequest(StrictSchema):
    name: str = Field(min_length=1, max_length=60)
    color: str = Field(default="#1d4ed8", max_length=24)
    description: str = Field(default="", max_length=240)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Tag name is required.")
        return s

    @field_validator("color")
    @classmethod
    def _check_color(cls, v: str) -> str:
        s = v.strip()
        if not _TAG_COLOR_RE.match(s):
            raise ValueError("Color must be a 6-digit hex code such as #1d4ed8.")
        return s.lower()


class ConversationTagItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    slug: str
    color: str
    description: str
    created_at: datetime


class ConversationTagsListResponse(BaseModel):
    tags: list[ConversationTagItem]


class ApplyConversationTagsRequest(StrictSchema):
    tag_ids: list[UUID] = Field(min_length=1, max_length=20)


class ConversationAssignRequest(StrictSchema):
    assigned_user_id: UUID | None = None
    assigned_role_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class ConversationUnassignRequest(StrictSchema):
    unassign_user: bool = True
    unassign_team: bool = False
    reason: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class ActorBrief(BaseModel):
    id: UUID
    full_name: str
    email: str | None = None


class RoleBrief(BaseModel):
    id: UUID
    slug: str
    name: str


class ConversationAssignmentHistoryItem(BaseModel):
    id: UUID
    conversation_id: UUID
    action: Literal["assign", "reassign", "unassign"]
    previous_assigned_user: ActorBrief | None = None
    new_assigned_user: ActorBrief | None = None
    previous_assigned_role: RoleBrief | None = None
    new_assigned_role: RoleBrief | None = None
    assigned_by_user: ActorBrief | None = None
    reason: str | None
    created_at: datetime


class ConversationAssignmentHistoryResponse(BaseModel):
    conversation_id: UUID
    items: list[ConversationAssignmentHistoryItem]


# ---------------------------------------------------------------------------
# Messages & Notes Schemas
# ---------------------------------------------------------------------------


class MessageCreateRequest(StrictSchema):
    body: str = Field(min_length=1, max_length=10000)
    content_format: Literal["plain_text", "markdown"] = "plain_text"
    idempotency_key: str | None = Field(default=None, max_length=128)
    source_ai_draft_id: UUID | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("body")
    @classmethod
    def _clean_body(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Message body cannot be empty.")
        return s

    @field_validator("idempotency_key")
    @classmethod
    def _clean_idem(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        return s or None

    @field_validator("metadata")
    @classmethod
    def _check_meta(cls, v: dict[str, Any]) -> dict[str, Any]:
        return _validate_custom_dict(v)


class ChannelInboundMessageRequest(StrictSchema):
    conversation_id: UUID | None = None
    external_thread_id: str | None = Field(default=None, max_length=200)
    external_message_id: str | None = Field(default=None, max_length=200)
    idempotency_key: str | None = Field(default=None, max_length=128)
    subject: str | None = Field(default=None, max_length=280)
    body: str = Field(min_length=1, max_length=10000)
    priority: ConversationPriority = "medium"
    customer_id: UUID | None = None
    customer_external_id: str | None = Field(default=None, max_length=160)
    customer_email: EmailStr | None = None
    customer_phone: str | None = Field(default=None, max_length=40)
    customer_name: str | None = Field(default=None, max_length=160)
    customer_company: str | None = Field(default=None, max_length=160)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("body")
    @classmethod
    def _clean_body(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Inbound message body cannot be empty.")
        return s

    @field_validator("metadata")
    @classmethod
    def _check_meta(cls, v: dict[str, Any]) -> dict[str, Any]:
        return _validate_custom_dict(v)


class ConversationMessageItem(BaseModel):
    id: UUID
    conversation_id: UUID
    message_sequence: int
    sender_type: MessageSenderType
    sender_user: ActorBrief | None = None
    sender_customer_id: UUID | None = None
    sender_customer_name: str | None = None
    body: str
    content_format: MessageContentFormat
    visibility: MessageVisibility
    delivery_status: str
    external_message_id: str | None
    idempotency_key: str | None
    message_metadata: dict[str, Any]
    edited_at: datetime | None
    deleted_at: datetime | None
    created_at: datetime


class ConversationMessagesListResponse(BaseModel):
    conversation_id: UUID
    items: list[ConversationMessageItem]
    total: int
    limit: int
    offset: int
    has_more: bool


# ---------------------------------------------------------------------------
# Conversation Lifecycle & Inbox Schemas
# ---------------------------------------------------------------------------


class ConversationCreateRequest(StrictSchema):
    customer_id: UUID | None = None
    customer: CustomerCreateRequest | None = None
    subject: str | None = Field(default=None, max_length=280)
    channel: str = Field(default="workspace_inbox", max_length=32)
    priority: ConversationPriority = "medium"
    assigned_user_id: UUID | None = None
    assigned_role_id: UUID | None = None
    initial_message: str = Field(min_length=1, max_length=10000)
    initial_sender: Literal["customer", "agent"] = "customer"
    tag_ids: list[UUID] = Field(default_factory=list, max_length=20)
    external_thread_id: str | None = Field(default=None, max_length=200)
    external_message_id: str | None = Field(default=None, max_length=200)
    idempotency_key: str | None = Field(default=None, max_length=128)
    custom_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("initial_message")
    @classmethod
    def _clean_initial(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Initial message body cannot be empty.")
        return s

    @field_validator("subject")
    @classmethod
    def _clean_subject(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        return s or None

    @field_validator("custom_metadata")
    @classmethod
    def _check_meta(cls, v: dict[str, Any]) -> dict[str, Any]:
        return _validate_custom_dict(v)


class ConversationUpdateRequest(StrictSchema):
    subject: str | None = Field(default=None, max_length=280)
    status: Literal["open", "pending"] | None = None
    priority: ConversationPriority | None = None
    custom_metadata: dict[str, Any] | None = None
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("custom_metadata")
    @classmethod
    def _check_meta(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        return _validate_custom_dict(v) if v is not None else None


class ConversationResolveRequest(StrictSchema):
    resolution_type: ResolutionType = "human_resolved"
    resolution_note: str | None = Field(default=None, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)


class ConversationReopenRequest(StrictSchema):
    reason: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class ConversationCloseRequest(StrictSchema):
    reason: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class ConversationMarkReadRequest(StrictSchema):
    last_read_sequence: int | None = Field(default=None, ge=0)


class ConversationTicketLinkRequest(StrictSchema):
    ticket_id: UUID
    link_type: Literal["primary", "related"] = "related"
    expected_version: int | None = Field(default=None, ge=1)


class ConversationEscalateRequest(StrictSchema):
    reason: str = Field(min_length=3, max_length=500)
    assigned_user_id: UUID | None = None
    assigned_role_id: UUID | None = None
    priority: ConversationPriority | None = None
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 3:
            raise ValueError("Escalation reason must be at least 3 characters.")
        return s


class ConversationCustomerBrief(BaseModel):
    id: UUID
    display_name: str
    email: str | None
    phone: str | None
    company_name: str | None
    status: CustomerStatus
    is_anonymous: bool


class ConversationSummary(BaseModel):
    id: UUID
    organization_id: UUID
    reference_code: str
    sequence_number: int
    subject: str | None
    channel: str
    status: ConversationStatus
    priority: ConversationPriority
    customer: ConversationCustomerBrief
    assigned_user: ActorBrief | None = None
    assigned_role: RoleBrief | None = None
    tags: list[ConversationTagItem] = Field(default_factory=list)
    last_message_at: datetime | None
    last_message_preview: str | None
    first_customer_message_at: datetime | None
    first_human_response_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None = None
    reopened_at: datetime | None
    resolution_type: ResolutionType | None
    is_escalated: bool
    escalation_reason: str | None
    ai_participated: bool
    human_participated: bool
    unread_count: int = 0
    last_read_sequence: int | None = None
    latest_message_sequence: int = 0
    version: int
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(BaseModel):
    conversation: ConversationSummary
    messages: list[ConversationMessageItem]
    messages_total: int
    messages_has_more: bool
    assignment_history: list[ConversationAssignmentHistoryItem]
    permissions: dict[str, bool]


class ConversationListResponse(BaseModel):
    items: list[ConversationSummary]
    total: int
    limit: int
    offset: int
    has_more: bool


class ConversationQueueCount(BaseModel):
    key: InboxQueueKey
    label: str
    count: int


class ConversationQueuesResponse(BaseModel):
    queues: list[ConversationQueueCount]


class ChannelFilterOption(BaseModel):
    key: str
    label: str
    status: Literal["operational", "planned"]
    operational: bool


class ConversationFiltersMetadataResponse(BaseModel):
    statuses: list[str]
    priorities: list[str]
    channels: list[ChannelFilterOption]
    tags: list[ConversationTagItem]
    assignable_agents: list[ActorBrief]
    assignable_roles: list[RoleBrief]


# ---------------------------------------------------------------------------
# AI-Assisted Reply Drafts & Grounded Citations
# ---------------------------------------------------------------------------

ConversationAIStyle = Literal["concise", "detailed"]
ConversationAIDraftStatus = Literal[
    "generated",
    "insufficient_evidence",
    "provider_unavailable",
    "failed",
]
ConversationAIFeedbackValue = Literal["helpful", "not_helpful"]


class ConversationAICitationItem(BaseModel):
    rank: int
    chunk_id: UUID
    document_id: UUID
    document_title: str
    source_name: str | None = None
    collection_id: UUID | None = None
    section_heading: str | None = None
    page_number: int | None = None
    similarity_score: float
    excerpt: str
    verification_status: str = "verified"


class ConversationAISuggestRequest(StrictSchema):
    style: ConversationAIStyle = "concise"
    guidance: str | None = Field(default=None, max_length=500)
    regenerate_from_draft_id: UUID | None = None
    include_citations: bool = True

    @field_validator("guidance")
    @classmethod
    def _clean_guidance(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        return s or None


class ConversationAIDraftUpdateRequest(StrictSchema):
    edited_reply: str | None = Field(default=None, max_length=10000)
    mark_inserted: bool = False

    @field_validator("edited_reply")
    @classmethod
    def _clean_edited_reply(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not s:
            raise ValueError("Edited reply draft cannot be empty.")
        return s


class ConversationAIDraftFeedbackRequest(StrictSchema):
    feedback: ConversationAIFeedbackValue
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        return s or None


class ConversationAIDraftItem(BaseModel):
    id: UUID
    organization_id: UUID
    conversation_id: UUID
    source_customer_message_id: UUID | None = None
    requested_by_user_id: UUID | None = None
    style: ConversationAIStyle
    status: ConversationAIDraftStatus
    suggested_reply: str | None = None
    edited_reply: str | None = None
    provider: str | None = None
    model_name: str | None = None
    prompt_version: str
    retrieval_log_id: UUID | None = None
    citations: list[ConversationAICitationItem] = Field(default_factory=list)
    citations_visible: bool = True
    latency_ms: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    feedback: ConversationAIFeedbackValue | None = None
    feedback_note: str | None = None
    feedback_at: datetime | None = None
    inserted_at: datetime | None = None
    sent_message_id: UUID | None = None
    sent_at: datetime | None = None
    edited_before_send: bool = False
    created_at: datetime
    updated_at: datetime


class ConversationAIDraftsListResponse(BaseModel):
    conversation_id: UUID
    items: list[ConversationAIDraftItem]
