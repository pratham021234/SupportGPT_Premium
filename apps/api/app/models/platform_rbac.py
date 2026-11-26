"""Isolated platform-level Super Admin roles, permissions, and assignments."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class PlatformPermission(Base, TimestampMixin):
    """Global platform-domain permission isolated from tenant permissions."""

    __tablename__ = "platform_permissions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    key: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    resource: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)


class PlatformRole(Base, TimestampMixin):
    """Platform-domain role (e.g., super_admin) independent of organizations."""

    __tablename__ = "platform_roles"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    role_permissions: Mapped[list[PlatformRolePermission]] = relationship(
        "PlatformRolePermission",
        back_populates="platform_role",
        cascade="all, delete-orphan",
    )


class PlatformRolePermission(Base):
    """Maps platform permissions onto platform roles."""

    __tablename__ = "platform_role_permissions"
    __table_args__ = (
        UniqueConstraint(
            "platform_role_id",
            "platform_permission_id",
            name="uq_platform_role_perms",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    platform_role_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platform_roles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    platform_permission_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platform_permissions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    platform_role: Mapped[PlatformRole] = relationship(
        "PlatformRole",
        back_populates="role_permissions",
    )
    platform_permission: Mapped[PlatformPermission] = relationship("PlatformPermission")


class PlatformRoleAssignment(Base, TimestampMixin):
    """Grants a platform role to a provisioned user account with optional expiry."""

    __tablename__ = "platform_role_assignments"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "platform_role_id",
            name="uq_platform_role_assignments_user_role",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    platform_role_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platform_roles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    granted_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    justification: Mapped[str | None] = mapped_column(String(500), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    platform_role: Mapped[PlatformRole] = relationship("PlatformRole")
