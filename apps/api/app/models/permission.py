"""Granular RBAC permission catalog ORM model."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Permission(Base, TimestampMixin):
    """Canonical organization-scoped permission definition (resource.action)."""

    __tablename__ = "permissions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    key: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    resource: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    access_level: Mapped[str] = mapped_column(String(24), nullable=False, default="read")
    description: Mapped[str] = mapped_column(String(500), nullable=False)
