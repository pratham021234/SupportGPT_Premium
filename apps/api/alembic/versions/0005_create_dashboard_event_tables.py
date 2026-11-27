"""create operational_events and ai_execution_events tables for dashboard metrics

Revision ID: 0005_dashboard_events
Revises: 0004_onboarding_tables
Create Date: 2026-11-27 01:05:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_dashboard_events"
down_revision: str | Sequence[str] | None = "0004_onboarding_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "operational_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("outcome", sa.String(length=24), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("subject_type", sa.String(length=60), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=True),
        sa.Column("summary", sa.String(length=320), nullable=False),
        sa.Column("event_metadata", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_operational_events_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_operational_events_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_operational_events_workspace_id_workspaces"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_operational_events")),
    )
    op.create_index(
        op.f("ix_operational_events_actor_user_id"),
        "operational_events",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_operational_events_category"),
        "operational_events",
        ["category"],
        unique=False,
    )
    op.create_index(
        op.f("ix_operational_events_created_at"),
        "operational_events",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_operational_events_event_type"),
        "operational_events",
        ["event_type"],
        unique=False,
    )
    op.create_index(
        "ix_operational_events_org_category_created",
        "operational_events",
        ["organization_id", "category", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_operational_events_org_created",
        "operational_events",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_operational_events_organization_id"),
        "operational_events",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_operational_events_workspace_id"),
        "operational_events",
        ["workspace_id"],
        unique=False,
    )

    op.create_table(
        "ai_execution_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=True),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("source_context", sa.String(length=40), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("retrieval_status", sa.String(length=40), nullable=False),
        sa.Column("retrieved_chunks_count", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("escalated", sa.Boolean(), nullable=False),
        sa.Column("refused_due_to_insufficient_evidence", sa.Boolean(), nullable=False),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_ai_execution_events_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_ai_execution_events_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_ai_execution_events_workspace_id_workspaces"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_execution_events")),
    )
    op.create_index(
        op.f("ix_ai_execution_events_actor_user_id"),
        "ai_execution_events",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_execution_events_conversation_id"),
        "ai_execution_events",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_execution_events_created_at"),
        "ai_execution_events",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_ai_execution_events_org_created",
        "ai_execution_events",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_ai_execution_events_org_status_created",
        "ai_execution_events",
        ["organization_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_execution_events_organization_id"),
        "ai_execution_events",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_execution_events_status"),
        "ai_execution_events",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_execution_events_workspace_id"),
        "ai_execution_events",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_ai_execution_events_workspace_id"), table_name="ai_execution_events")
    op.drop_index(op.f("ix_ai_execution_events_status"), table_name="ai_execution_events")
    op.drop_index(op.f("ix_ai_execution_events_organization_id"), table_name="ai_execution_events")
    op.drop_index("ix_ai_execution_events_org_status_created", table_name="ai_execution_events")
    op.drop_index("ix_ai_execution_events_org_created", table_name="ai_execution_events")
    op.drop_index(op.f("ix_ai_execution_events_created_at"), table_name="ai_execution_events")
    op.drop_index(op.f("ix_ai_execution_events_conversation_id"), table_name="ai_execution_events")
    op.drop_index(op.f("ix_ai_execution_events_actor_user_id"), table_name="ai_execution_events")
    op.drop_table("ai_execution_events")

    op.drop_index(op.f("ix_operational_events_workspace_id"), table_name="operational_events")
    op.drop_index(op.f("ix_operational_events_organization_id"), table_name="operational_events")
    op.drop_index("ix_operational_events_org_created", table_name="operational_events")
    op.drop_index("ix_operational_events_org_category_created", table_name="operational_events")
    op.drop_index(op.f("ix_operational_events_event_type"), table_name="operational_events")
    op.drop_index(op.f("ix_operational_events_created_at"), table_name="operational_events")
    op.drop_index(op.f("ix_operational_events_category"), table_name="operational_events")
    op.drop_index(op.f("ix_operational_events_actor_user_id"), table_name="operational_events")
    op.drop_table("operational_events")
