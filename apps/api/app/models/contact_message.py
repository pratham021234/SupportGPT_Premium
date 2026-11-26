"""Public contact enquiry persistence model."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class ContactMessage(Base, TimestampMixin):
    """Stores verified public contact enquiries submitted through /api/v1/contact."""

    __tablename__ = "contact_messages"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    work_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    company: Mapped[str] = mapped_column(String(160), nullable=False)
    enquiry_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    submission_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    delivery_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="persisted_email_unconfigured",
    )
    client_ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
