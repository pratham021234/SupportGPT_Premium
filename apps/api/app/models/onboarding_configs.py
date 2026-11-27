"""Persisted AI agent, human support, and chat widget onboarding configuration models."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TenantScopedMixin, TimestampMixin


class AIAgentConfig(Base, TimestampMixin, TenantScopedMixin):
    """Organization-scoped initial AI support agent behavior and provider configuration."""

    __tablename__ = "ai_agent_configs"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    agent_name: Mapped[str] = mapped_column(String(120), nullable=False)
    agent_description: Mapped[str] = mapped_column(String(600), nullable=False, default="")
    welcome_message: Mapped[str] = mapped_column(Text, nullable=False)
    tone: Mapped[str] = mapped_column(String(32), nullable=False, default="professional")
    supported_language: Mapped[str] = mapped_column(String(32), nullable=False, default="en")
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="gemini")
    model_name: Mapped[str] = mapped_column(String(120), nullable=False, default="gemini-2.5-flash")
    selected_source_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    response_behavior: Mapped[str] = mapped_column(
        String(40), nullable=False, default="strict_grounded"
    )
    insufficient_evidence_behavior: Mapped[str] = mapped_column(
        String(40), nullable=False, default="refuse_and_clarify"
    )
    fallback_message: Mapped[str] = mapped_column(Text, nullable=False)
    human_escalation_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    escalation_trigger_mode: Mapped[str] = mapped_column(String(40), nullable=False, default="both")
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class HumanSupportConfig(Base, TimestampMixin, TenantScopedMixin):
    """Organization-scoped human support routing, escalation, and availability settings."""

    __tablename__ = "human_support_configs"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    support_mode: Mapped[str] = mapped_column(
        String(40), nullable=False, default="ai_with_human_handoff"
    )
    human_support_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    availability_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="unconfigured"
    )
    support_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    contact_instructions: Mapped[str] = mapped_column(String(600), nullable=False, default="")
    default_escalation_message: Mapped[str] = mapped_column(Text, nullable=False)
    escalation_triggers: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    business_hours: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    assignment_mode: Mapped[str] = mapped_column(
        String(40), nullable=False, default="unassigned_queue"
    )
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class WidgetConfig(Base, TimestampMixin, TenantScopedMixin):
    """Organization-scoped chat widget appearance, greeting, suggestions, and allowed domains."""

    __tablename__ = "widget_configs"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    public_widget_key: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    primary_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#1D4ED8")
    launcher_position: Mapped[str] = mapped_column(
        String(24), nullable=False, default="bottom-right"
    )
    greeting_message: Mapped[str] = mapped_column(String(500), nullable=False)
    assistant_avatar_initial: Mapped[str] = mapped_column(String(4), nullable=False, default="S")
    appearance: Mapped[str] = mapped_column(String(16), nullable=False, default="light")
    welcome_suggestions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    language: Mapped[str] = mapped_column(String(32), nullable=False, default="en")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    allowed_domains: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    brand_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    welcome_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    company_logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    human_handoff_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ticket_escalation_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    offline_message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=(
            "Our support team is currently offline. Leave your message and email "
            "so we can follow up."
        ),
    )
    business_hours_calendar_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_hours_calendars.id", ondelete="SET NULL"),
        nullable=True,
    )
    enforce_business_hours: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    selected_collection_ids: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    collect_visitor_name: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    collect_visitor_email: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    require_visitor_email: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
