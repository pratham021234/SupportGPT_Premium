"""Tenant-scoped SQLAlchemy models for Enterprise Tickets, SLAs, Business Hours & Escalations."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TenantScopedMixin, TimestampMixin


class BusinessHoursCalendar(Base, TimestampMixin, TenantScopedMixin):
    """Organization-scoped IANA timezone business hours schedule."""

    __tablename__ = "business_hours_calendars"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_bh_calendars_org_name"),
        Index("ix_bh_calendars_org_default", "organization_id", "is_default", "is_active"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Keys "0".."6" (Monday=0 .. Sunday=6) -> list of {"start": "HH:MM", "end": "HH:MM"}
    weekly_schedule: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    holidays: Mapped[list[CalendarHoliday]] = relationship(
        back_populates="calendar", cascade="all, delete-orphan"
    )


class CalendarHoliday(Base, TimestampMixin, TenantScopedMixin):
    """Holiday closure or exceptional custom working hours for a calendar date."""

    __tablename__ = "calendar_holidays"
    __table_args__ = (
        UniqueConstraint("calendar_id", "holiday_date", name="uq_cal_holidays_cal_date"),
        Index("ix_cal_holidays_org_cal_date", "organization_id", "calendar_id", "holiday_date"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    calendar_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_hours_calendars.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    override_intervals: Mapped[list[dict[str, str]]] = mapped_column(
        JSON, nullable=False, default=list
    )

    calendar: Mapped[BusinessHoursCalendar] = relationship(back_populates="holidays")


class SlaPolicy(Base, TimestampMixin, TenantScopedMixin):
    """Organization-scoped SLA response and resolution policy configuration."""

    __tablename__ = "sla_policies"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_sla_policies_org_name"),
        Index("ix_sla_policies_org_active_prio", "organization_id", "is_active", "priority"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    priority: Mapped[str | None] = mapped_column(String(24), nullable=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    first_response_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resolution_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    warning_threshold_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=80)
    timing_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="business_hours")
    pause_on_pending: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    pause_on_on_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reopen_sla_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="restart_resolution"
    )
    calendar_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_hours_calendars.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    calendar: Mapped[BusinessHoursCalendar | None] = relationship()


class TicketSequence(Base):
    """Per-organization atomic sequence counter for tenant-isolated TKT-XXXXXX numbering."""

    __tablename__ = "ticket_sequences"

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        primary_key=True,
    )
    next_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class Ticket(Base, TimestampMixin, TenantScopedMixin):
    """Enterprise tracked issue record with ownership, lifecycle, CRM & SLA links."""

    __tablename__ = "tickets"
    __table_args__ = (
        UniqueConstraint("organization_id", "sequence_number", name="uq_tickets_org_sequence"),
        UniqueConstraint("organization_id", "reference_code", name="uq_tickets_org_ref_code"),
        Index(
            "uq_tickets_org_idempotency",
            "organization_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
            sqlite_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_tickets_org_status_updated", "organization_id", "status", "updated_at"),
        Index(
            "ix_tickets_org_assigned_status",
            "organization_id",
            "assigned_user_id",
            "status",
        ),
        Index("ix_tickets_org_customer_created", "organization_id", "customer_id", "created_at"),
        Index("ix_tickets_org_priority_status", "organization_id", "priority", "status"),
        Index("ix_tickets_org_created", "organization_id", "created_at"),
        Index("ix_tickets_org_resolved_at", "organization_id", "resolved_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    primary_conversation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_code: Mapped[str] = mapped_column(String(32), nullable=False)
    subject: Mapped[str] = mapped_column(String(280), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="new")
    priority: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")
    category: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    subcategory: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="workspace")
    assigned_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assigned_role_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("roles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    resolution_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    first_response_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopen_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    custom_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    conversation_links: Mapped[list[TicketConversationLink]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan"
    )
    comments: Mapped[list[TicketComment]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan"
    )
    sla_executions: Mapped[list[SlaExecutionRecord]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan"
    )


class TicketConversationLink(Base, TimestampMixin, TenantScopedMixin):
    """Explicit many-to-many link associating conversations with tracked tickets."""

    __tablename__ = "ticket_conversation_links"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "ticket_id",
            "conversation_id",
            name="uq_ticket_conv_links_org_ticket_conv",
        ),
        Index("ix_ticket_conv_links_org_conv", "organization_id", "conversation_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticket_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conversation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    link_type: Mapped[str] = mapped_column(String(24), nullable=False, default="related")
    linked_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    ticket: Mapped[Ticket] = relationship(back_populates="conversation_links")


class TicketComment(Base, TimestampMixin, TenantScopedMixin):
    """Immutable sequence-ordered ticket reply, internal note, or system comment."""

    __tablename__ = "ticket_comments"
    __table_args__ = (
        UniqueConstraint("ticket_id", "comment_sequence", name="uq_ticket_comments_ticket_seq"),
        Index(
            "uq_ticket_comments_idempotency",
            "organization_id",
            "ticket_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
            sqlite_where=text("idempotency_key IS NOT NULL"),
        ),
        Index(
            "ix_ticket_comments_ticket_vis_seq",
            "ticket_id",
            "visibility",
            "comment_sequence",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticket_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    comment_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    author_type: Mapped[str] = mapped_column(String(24), nullable=False)
    author_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    author_customer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    visibility: Mapped[str] = mapped_column(String(24), nullable=False, default="internal")
    delivery_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="internal_only"
    )
    delivery_detail: Mapped[str | None] = mapped_column(String(280), nullable=True)
    counts_for_first_response: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    linked_conversation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    comment_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    ticket: Mapped[Ticket] = relationship(back_populates="comments")


class TicketAssignmentHistory(Base, TenantScopedMixin):
    """Immutable audit trail of agent and team role assignments on tickets."""

    __tablename__ = "ticket_assignment_history"
    __table_args__ = (
        Index(
            "ix_ticket_assign_history_org_ticket_created",
            "organization_id",
            "ticket_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticket_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    previous_assigned_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    new_assigned_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    previous_assigned_role_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("roles.id", ondelete="SET NULL"), nullable=True
    )
    new_assigned_role_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("roles.id", ondelete="SET NULL"), nullable=True
    )
    assigned_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        index=True,
    )


class TicketEvent(Base, TenantScopedMixin):
    """Immutable lifecycle, SLA, link, and transition timeline event on a ticket."""

    __tablename__ = "ticket_events"
    __table_args__ = (
        Index(
            "ix_ticket_events_org_ticket_created",
            "organization_id",
            "ticket_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticket_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_type: Mapped[str] = mapped_column(String(24), nullable=False, default="user")
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    event_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        index=True,
    )


class SlaExecutionRecord(Base, TimestampMixin, TenantScopedMixin):
    """Independent explainable SLA clock snapshot (first_response or resolution) per ticket."""

    __tablename__ = "sla_execution_records"
    __table_args__ = (
        UniqueConstraint(
            "ticket_id", "clock_type", "cycle_number", name="uq_sla_exec_ticket_clock_cycle"
        ),
        Index("ix_sla_exec_org_state_due", "organization_id", "state", "calculated_due_at"),
        Index("ix_sla_exec_state_warning", "state", "warning_at"),
        Index("ix_sla_exec_state_due", "state", "calculated_due_at"),
        Index("ix_sla_exec_org_breached_at", "organization_id", "breached_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticket_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    clock_type: Mapped[str] = mapped_column(String(24), nullable=False)
    cycle_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    policy_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sla_policies.id", ondelete="SET NULL"), nullable=True
    )
    policy_name: Mapped[str] = mapped_column(String(160), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    calendar_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_hours_calendars.id", ondelete="SET NULL"),
        nullable=True,
    )
    calendar_timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    timing_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    target_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    warning_threshold_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=80)
    pause_on_pending: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    pause_on_on_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reopen_sla_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="restart_resolution"
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    active_since_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    warning_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    calculated_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    remaining_seconds_at_pause: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_paused_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_triggered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    breached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    recalculation_history: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    ticket: Mapped[Ticket] = relationship(back_populates="sla_executions")


class EscalationRule(Base, TimestampMixin, TenantScopedMixin):
    """Configurable tenant-scoped SLA warning and breach escalation rule."""

    __tablename__ = "escalation_rules"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_escalation_rules_org_name"),
        Index(
            "ix_escalation_rules_org_active_trig", "organization_id", "is_active", "trigger_type"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False, default="sla_breach")
    clock_type: Mapped[str] = mapped_column(String(24), nullable=False, default="any")
    delay_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    priority_filter: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    category_filter: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    action_type: Mapped[str] = mapped_column(String(32), nullable=False, default="raise_priority")
    target_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    target_role_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("roles.id", ondelete="SET NULL"), nullable=True
    )
    target_priority: Mapped[str | None] = mapped_column(String(24), nullable=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class EscalationExecution(Base, TimestampMixin, TenantScopedMixin):
    """Idempotent execution ledger ensuring bounded retries and zero duplicate escalations."""

    __tablename__ = "escalation_executions"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "escalation_rule_id",
            "sla_execution_id",
            name="uq_escalation_exec_org_rule_sla",
        ),
        Index(
            "ix_escalation_exec_org_status_retry",
            "organization_id",
            "status",
            "next_retry_at",
        ),
        Index("ix_escalation_exec_ticket", "organization_id", "ticket_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    escalation_rule_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("escalation_rules.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sla_execution_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sla_execution_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticket_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    action_summary: Mapped[str | None] = mapped_column(String(500), nullable=True)
    outcome_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
