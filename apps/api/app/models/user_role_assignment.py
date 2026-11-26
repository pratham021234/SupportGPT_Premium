"""Membership-scoped multi-role assignment ORM model."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.organization_membership import OrganizationMembership
    from app.models.role import Role


class UserRoleAssignment(Base, TimestampMixin):
    """Assigns one or more roles strictly within a user's organization membership."""

    __tablename__ = "user_role_assignments"
    __table_args__ = (
        UniqueConstraint(
            "membership_id",
            "role_id",
            name="uq_user_role_assignments_membership_role",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    membership_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_memberships.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    assigned_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    membership: Mapped[OrganizationMembership] = relationship(
        "OrganizationMembership",
        back_populates="role_assignments",
    )
    role: Mapped[Role] = relationship("Role")
