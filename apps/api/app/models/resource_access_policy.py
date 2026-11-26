"""Resource-level access policy ORM model for scoped tenant authorization."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, Boolean, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class ResourceAccessPolicy(Base, TimestampMixin):
    """Explicit allow/deny resource access rule scoped to an organization."""

    __tablename__ = "resource_access_policies"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    resource_type: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    effect: Mapped[str] = mapped_column(String(16), nullable=False, default="allow")
    scope: Mapped[str] = mapped_column(String(32), nullable=False, default="assigned")
    subject_type: Mapped[str] = mapped_column(String(24), nullable=False)
    subject_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), index=True, nullable=False)
    conditions: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
