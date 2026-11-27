"""Tenant-scoped SQLAlchemy model for embeddable widget visitor identity and sessions."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TenantScopedMixin, TimestampMixin


class WidgetVisitorSession(Base, TimestampMixin, TenantScopedMixin):
    """Anonymous visitor session bound to an organization and widget configuration."""

    __tablename__ = "widget_visitor_sessions"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "public_visitor_id",
            name="uq_widget_visitor_sessions_org_visitor",
        ),
        Index("ix_widget_visitor_sessions_token_hash", "token_hash", unique=True),
        Index("ix_widget_visitor_sessions_widget_status", "widget_config_id", "status"),
        Index("ix_widget_visitor_sessions_org_customer", "organization_id", "customer_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    widget_config_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("widget_configs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    last_conversation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    public_visitor_id: Mapped[str] = mapped_column(String(80), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    origin_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    visitor_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    visitor_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    ip_prefix: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
