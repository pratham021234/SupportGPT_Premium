"""Pydantic v2 request and response schemas for Enterprise Tickets, SLAs, and Escalations."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.inbox import (
    ActorBrief,
    ConversationCustomerBrief,
    CustomerCreateRequest,
    RoleBrief,
    _validate_custom_dict,
)

TicketStatus = Literal["new", "open", "pending", "on_hold", "resolved", "closed"]
TicketPriority = Literal["low", "medium", "high", "urgent"]
TicketSource = Literal["workspace", "conversation", "api", "manual"]
TicketQueueKey = Literal[
    "all",
    "my_tickets",
    "unassigned",
    "open",
    "pending",
    "high_priority",
    "sla_at_risk",
    "sla_breached",
]
SlaTimingMode = Literal["business_hours", "calendar_hours"]
SlaReopenMode = Literal["continue_paused", "restart_resolution"]
SlaClockState = Literal["active", "paused", "warning", "breached", "met", "cancelled"]
EscalationTriggerType = Literal["sla_warning", "sla_breach", "time_after_breach"]
EscalationClockFilter = Literal["any", "first_response", "resolution"]
EscalationActionType = Literal[
    "reassign", "raise_priority", "record_notification", "reassign_and_notify"
]

_HHMM_RE = re.compile(r"^([01]\d|2[0-4]):[0-5]\d$")


class StrictTicketSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


# ---------------------------------------------------------------------------
# Business Hours Calendars & Holidays
# ---------------------------------------------------------------------------


class WorkingIntervalSchema(StrictTicketSchema):
    start: str
    end: str

    @field_validator("start", "end")
    @classmethod
    def _validate_hhmm(cls, value: str) -> str:
        s = value.strip()
        if not _HHMM_RE.match(s):
            raise ValueError("Time must use HH:MM 24-hour format (e.g. 09:00 or 17:30).")
        if s.startswith("24:") and s != "24:00":
            raise ValueError("24:xx is only valid as 24:00.")
        return s


class BusinessCalendarCreateRequest(StrictTicketSchema):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    is_active: bool = True
    is_default: bool = False
    weekly_schedule: dict[str, list[WorkingIntervalSchema]]

    @field_validator("name", "description", "timezone")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class BusinessCalendarUpdateRequest(StrictTicketSchema):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    is_active: bool | None = None
    is_default: bool | None = None
    weekly_schedule: dict[str, list[WorkingIntervalSchema]] | None = None
    expected_version: int | None = Field(default=None, ge=1)


class CalendarHolidayCreateRequest(StrictTicketSchema):
    holiday_date: date
    name: str = Field(min_length=1, max_length=160)
    is_closed: bool = True
    override_intervals: list[WorkingIntervalSchema] = Field(default_factory=list)


class CalendarHolidayItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    calendar_id: UUID
    holiday_date: date
    name: str
    is_closed: bool
    override_intervals: list[dict[str, str]]
    created_at: datetime


class BusinessCalendarResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    description: str
    timezone: str
    is_active: bool
    is_default: bool
    weekly_schedule: dict[str, list[dict[str, str]]]
    version: int
    holidays: list[CalendarHolidayItem] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class BusinessCalendarsListResponse(BaseModel):
    items: list[BusinessCalendarResponse]


# ---------------------------------------------------------------------------
# SLA Policies, Clocks & Deadline Preview
# ---------------------------------------------------------------------------


class SlaPolicyCreateRequest(StrictTicketSchema):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=500)
    is_active: bool = True
    priority: TicketPriority | None = None
    category: str | None = Field(default=None, max_length=80)
    first_response_minutes: int | None = Field(default=None, ge=1, le=525600)
    resolution_minutes: int = Field(ge=1, le=525600)
    warning_threshold_percent: int = Field(default=80, ge=1, le=99)
    timing_mode: SlaTimingMode = "business_hours"
    pause_on_pending: bool = True
    pause_on_on_hold: bool = True
    reopen_sla_mode: SlaReopenMode = "restart_resolution"
    calendar_id: UUID | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None

    @field_validator("name", "description")
    @classmethod
    def _clean(cls, v: str) -> str:
        return v.strip()

    @field_validator("category")
    @classmethod
    def _clean_cat(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        return s or None

    @model_validator(mode="after")
    def _check_dates(self) -> SlaPolicyCreateRequest:
        if (
            self.effective_from is not None
            and self.effective_until is not None
            and self.effective_until <= self.effective_from
        ):
            raise ValueError("effective_until must be later than effective_from.")
        return self


class SlaPolicyUpdateRequest(StrictTicketSchema):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    priority: TicketPriority | None = None
    category: str | None = Field(default=None, max_length=80)
    first_response_minutes: int | None = Field(default=None, ge=1, le=525600)
    resolution_minutes: int | None = Field(default=None, ge=1, le=525600)
    warning_threshold_percent: int | None = Field(default=None, ge=1, le=99)
    timing_mode: SlaTimingMode | None = None
    pause_on_pending: bool | None = None
    pause_on_on_hold: bool | None = None
    reopen_sla_mode: SlaReopenMode | None = None
    calendar_id: UUID | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None


class SlaPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    description: str
    is_active: bool
    priority: TicketPriority | None
    category: str | None
    first_response_minutes: int | None
    resolution_minutes: int
    warning_threshold_percent: int
    timing_mode: SlaTimingMode
    pause_on_pending: bool
    pause_on_on_hold: bool
    reopen_sla_mode: SlaReopenMode
    calendar_id: UUID | None
    calendar_name: str | None = None
    effective_from: datetime | None
    effective_until: datetime | None
    policy_version: int
    created_at: datetime
    updated_at: datetime


class SlaPoliciesListResponse(BaseModel):
    items: list[SlaPolicyResponse]


class SlaDeadlinePreviewRequest(StrictTicketSchema):
    started_at: datetime | None = None
    policy_id: UUID | None = None
    priority: TicketPriority = "medium"
    category: str | None = Field(default=None, max_length=80)
    calendar_id: UUID | None = None
    timing_mode: SlaTimingMode | None = None
    first_response_minutes: int | None = Field(default=None, ge=1, le=525600)
    resolution_minutes: int | None = Field(default=None, ge=1, le=525600)
    warning_threshold_percent: int = Field(default=80, ge=1, le=99)


class SlaDeadlinePreviewResponse(BaseModel):
    matched_policy_id: UUID | None = None
    matched_policy_name: str | None = None
    calendar_id: UUID | None = None
    calendar_timezone: str
    timing_mode: SlaTimingMode
    started_at: datetime
    first_response_warning_at: datetime | None = None
    first_response_due_at: datetime | None = None
    resolution_warning_at: datetime
    resolution_due_at: datetime


class SlaExecutionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ticket_id: UUID
    clock_type: Literal["first_response", "resolution"]
    cycle_number: int
    policy_id: UUID | None
    policy_name: str
    policy_version: int
    calendar_id: UUID | None
    calendar_timezone: str
    timing_mode: SlaTimingMode
    target_minutes: int
    warning_threshold_percent: int
    pause_on_pending: bool
    pause_on_on_hold: bool
    reopen_sla_mode: SlaReopenMode
    started_at: datetime
    warning_at: datetime
    calculated_due_at: datetime
    completed_at: datetime | None
    paused_at: datetime | None
    total_paused_seconds: int
    warning_triggered_at: datetime | None
    breached_at: datetime | None
    state: SlaClockState
    recalculation_history: list[dict[str, Any]]
    version: int


class SlaExecutionsListResponse(BaseModel):
    items: list[SlaExecutionSummary]
    total: int
    limit: int
    offset: int
    has_more: bool


# ---------------------------------------------------------------------------
# Escalation Rules & Execution History
# ---------------------------------------------------------------------------


class EscalationRuleCreateRequest(StrictTicketSchema):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=500)
    is_active: bool = True
    trigger_type: EscalationTriggerType = "sla_breach"
    clock_type: EscalationClockFilter = "any"
    delay_minutes: int = Field(default=0, ge=0, le=10080)
    priority_filter: list[TicketPriority] = Field(default_factory=list)
    category_filter: list[str] = Field(default_factory=list)
    action_type: EscalationActionType = "raise_priority"
    target_user_id: UUID | None = None
    target_role_id: UUID | None = None
    target_priority: TicketPriority | None = None

    @model_validator(mode="after")
    def _validate_action_targets(self) -> EscalationRuleCreateRequest:
        if (
            self.action_type in {"reassign", "reassign_and_notify"}
            and self.target_user_id is None
            and self.target_role_id is None
        ):
            raise ValueError(
                "Reassignment escalations require target_user_id and/or target_role_id."
            )
        if self.trigger_type != "time_after_breach" and self.delay_minutes > 0:
            raise ValueError("delay_minutes only applies when trigger_type='time_after_breach'.")
        return self


class EscalationRuleUpdateRequest(StrictTicketSchema):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    trigger_type: EscalationTriggerType | None = None
    clock_type: EscalationClockFilter | None = None
    delay_minutes: int | None = Field(default=None, ge=0, le=10080)
    priority_filter: list[TicketPriority] | None = None
    category_filter: list[str] | None = None
    action_type: EscalationActionType | None = None
    target_user_id: UUID | None = None
    target_role_id: UUID | None = None
    target_priority: TicketPriority | None = None


class EscalationRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    description: str
    is_active: bool
    trigger_type: EscalationTriggerType
    clock_type: EscalationClockFilter
    delay_minutes: int
    priority_filter: list[str]
    category_filter: list[str]
    action_type: EscalationActionType
    target_user: ActorBrief | None = None
    target_role: RoleBrief | None = None
    target_priority: TicketPriority | None
    version: int
    created_at: datetime
    updated_at: datetime


class EscalationRulesListResponse(BaseModel):
    items: list[EscalationRuleResponse]


class EscalationExecutionResponse(BaseModel):
    id: UUID
    organization_id: UUID
    escalation_rule_id: UUID
    rule_name: str | None = None
    sla_execution_id: UUID
    ticket_id: UUID
    ticket_reference_code: str | None = None
    status: Literal["pending", "completed", "failed", "skipped"]
    attempt_count: int
    max_attempts: int
    next_retry_at: datetime | None
    executed_at: datetime | None
    last_error: str | None
    action_summary: str | None
    outcome_metadata: dict[str, Any]
    created_at: datetime


class EscalationExecutionsListResponse(BaseModel):
    items: list[EscalationExecutionResponse]
    total: int
    limit: int
    offset: int
    has_more: bool


class SlaRuntimeStatusResponse(BaseModel):
    redis_status: str
    celery_broker_configured: bool
    celery_workers_online: int | None = None
    worker_status: Literal["healthy", "unavailable", "not_verified"]
    beat_schedule_interval_seconds: int = 60
    notification_provider_configured: bool = False
    detail: str


class EscalationRunEvaluationResponse(BaseModel):
    execution_mode: str
    warnings_triggered: int
    breaches_detected: int
    escalations_completed: int
    escalations_failed: int
    escalations_retried: int


# ---------------------------------------------------------------------------
# Tickets, Comments, Events & Linked Conversations
# ---------------------------------------------------------------------------


class TicketCreateRequest(StrictTicketSchema):
    subject: str = Field(min_length=2, max_length=280)
    description: str = Field(min_length=1, max_length=20000)
    customer_id: UUID | None = None
    customer: CustomerCreateRequest | None = None
    conversation_id: UUID | None = None
    priority: TicketPriority = "medium"
    category: str | None = Field(default=None, max_length=80)
    subcategory: str | None = Field(default=None, max_length=80)
    source: TicketSource = "workspace"
    assigned_user_id: UUID | None = None
    assigned_role_id: UUID | None = None
    idempotency_key: str | None = Field(default=None, max_length=128)
    custom_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("subject", "description")
    @classmethod
    def _clean_req(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Field cannot be blank.")
        return s

    @field_validator("custom_metadata")
    @classmethod
    def _check_meta(cls, v: dict[str, Any]) -> dict[str, Any]:
        return _validate_custom_dict(v)


class TicketFromConversationRequest(StrictTicketSchema):
    subject: str | None = Field(default=None, max_length=280)
    description: str | None = Field(default=None, max_length=20000)
    priority: TicketPriority = "medium"
    category: str | None = Field(default=None, max_length=80)
    subcategory: str | None = Field(default=None, max_length=80)
    assigned_user_id: UUID | None = None
    assigned_role_id: UUID | None = None
    idempotency_key: str | None = Field(default=None, max_length=128)


class TicketUpdateRequest(StrictTicketSchema):
    subject: str | None = Field(default=None, min_length=2, max_length=280)
    description: str | None = Field(default=None, min_length=1, max_length=20000)
    priority: TicketPriority | None = None
    category: str | None = Field(default=None, max_length=80)
    subcategory: str | None = Field(default=None, max_length=80)
    status: Literal["new", "open", "pending", "on_hold"] | None = None
    reason: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class TicketTransitionRequest(StrictTicketSchema):
    target_status: Literal["new", "open", "pending", "on_hold"]
    reason: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class TicketAssignRequest(StrictTicketSchema):
    assigned_user_id: UUID | None = None
    assigned_role_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class TicketResolveRequest(StrictTicketSchema):
    resolution_summary: str = Field(min_length=2, max_length=4000)
    resolution_code: str | None = Field(default=None, max_length=64)
    expected_version: int | None = Field(default=None, ge=1)


class TicketCloseRequest(StrictTicketSchema):
    close_note: str | None = Field(default=None, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)


class TicketReopenRequest(StrictTicketSchema):
    reason: str = Field(min_length=2, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)


class TicketLinkConversationRequest(StrictTicketSchema):
    conversation_id: UUID
    link_type: Literal["primary", "related"] = "related"
    expected_version: int | None = Field(default=None, ge=1)


class TicketCommentCreateRequest(StrictTicketSchema):
    body: str = Field(min_length=1, max_length=15000)
    idempotency_key: str | None = Field(default=None, max_length=128)
    deliver_via_conversation_id: UUID | None = None

    @field_validator("body")
    @classmethod
    def _clean_body(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Comment body cannot be blank.")
        return s


class TicketCommentItem(BaseModel):
    id: UUID
    ticket_id: UUID
    comment_sequence: int
    author_type: Literal["agent", "customer", "ai", "system"]
    author_user: ActorBrief | None = None
    author_customer_id: UUID | None = None
    author_customer_name: str | None = None
    body: str
    visibility: Literal["public", "internal"]
    delivery_status: str
    delivery_detail: str | None
    counts_for_first_response: bool
    linked_conversation_id: UUID | None
    idempotency_key: str | None
    created_at: datetime


class TicketCommentsListResponse(BaseModel):
    ticket_id: UUID
    items: list[TicketCommentItem]
    total: int
    limit: int
    offset: int
    has_more: bool


class TicketAssignmentHistoryItem(BaseModel):
    id: UUID
    ticket_id: UUID
    action: str
    previous_assigned_user: ActorBrief | None = None
    new_assigned_user: ActorBrief | None = None
    previous_assigned_role: RoleBrief | None = None
    new_assigned_role: RoleBrief | None = None
    assigned_by_user: ActorBrief | None = None
    reason: str | None
    created_at: datetime


class TicketEventItem(BaseModel):
    id: UUID
    ticket_id: UUID
    event_type: str
    actor_type: str
    actor_user: ActorBrief | None = None
    summary: str
    event_metadata: dict[str, Any]
    created_at: datetime


class LinkedConversationBrief(BaseModel):
    id: UUID
    reference_code: str
    subject: str | None
    channel: str
    status: str
    link_type: str
    last_message_at: datetime | None


class LinkedTicketBrief(BaseModel):
    id: UUID
    reference_code: str
    subject: str
    status: TicketStatus
    priority: TicketPriority
    sla_overall_state: str | None = None
    created_at: datetime


class TicketSummary(BaseModel):
    id: UUID
    organization_id: UUID
    reference_code: str
    sequence_number: int
    subject: str
    description: str
    status: TicketStatus
    priority: TicketPriority
    category: str | None
    subcategory: str | None
    source: TicketSource
    customer: ConversationCustomerBrief
    primary_conversation_id: UUID | None
    assigned_user: ActorBrief | None = None
    assigned_role: RoleBrief | None = None
    created_by_user: ActorBrief | None = None
    resolution_summary: str | None
    resolution_code: str | None
    first_response_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    reopened_at: datetime | None
    reopen_count: int
    sla_summary_state: str = "no_policy"
    next_sla_due_at: datetime | None = None
    version: int
    created_at: datetime
    updated_at: datetime


class TicketDetailResponse(BaseModel):
    ticket: TicketSummary
    sla_executions: list[SlaExecutionSummary]
    linked_conversations: list[LinkedConversationBrief]
    comments: list[TicketCommentItem]
    comments_total: int
    comments_has_more: bool
    assignment_history: list[TicketAssignmentHistoryItem]
    events: list[TicketEventItem]
    permissions: dict[str, bool]


class TicketsListResponse(BaseModel):
    items: list[TicketSummary]
    total: int
    limit: int
    offset: int
    has_more: bool


class TicketQueueCount(BaseModel):
    key: TicketQueueKey
    label: str
    count: int


class TicketQueuesResponse(BaseModel):
    queues: list[TicketQueueCount]


class TicketFiltersMetadataResponse(BaseModel):
    statuses: list[str]
    priorities: list[str]
    sla_states: list[str]
    sources: list[str]
    categories: list[str]
    assignable_agents: list[ActorBrief]
    assignable_roles: list[RoleBrief]
