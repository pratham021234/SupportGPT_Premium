"""create contact_messages table

Revision ID: 0001_contact_messages
Revises:
Create Date: 2026-11-26 21:25:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_contact_messages"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "contact_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("work_email", sa.String(length=320), nullable=False),
        sa.Column("company", sa.String(length=160), nullable=False),
        sa.Column("enquiry_type", sa.String(length=32), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("submission_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("delivery_status", sa.String(length=40), nullable=False),
        sa.Column("client_ip_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contact_messages")),
    )
    op.create_index(
        op.f("ix_contact_messages_enquiry_type"),
        "contact_messages",
        ["enquiry_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_contact_messages_submission_fingerprint"),
        "contact_messages",
        ["submission_fingerprint"],
        unique=False,
    )
    op.create_index(
        op.f("ix_contact_messages_work_email"),
        "contact_messages",
        ["work_email"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_contact_messages_work_email"), table_name="contact_messages")
    op.drop_index(
        op.f("ix_contact_messages_submission_fingerprint"),
        table_name="contact_messages",
    )
    op.drop_index(op.f("ix_contact_messages_enquiry_type"), table_name="contact_messages")
    op.drop_table("contact_messages")
