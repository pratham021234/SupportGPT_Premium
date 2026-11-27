"""create conversation read states, AI reply drafts & AI inbox RBAC permissions

Revision ID: 0009_conversation_ai_inbox
Revises: 0008_enterprise_knowledge_rag
Create Date: 2026-11-27 17:20:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.core.rbac import PERMISSION_BY_KEY, SYSTEM_ROLE_TEMPLATES, deterministic_rbac_id

revision: str = "0009_conversation_ai_inbox"
down_revision: str | Sequence[str] | None = "0008_enterprise_knowledge_rag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_PERMISSION_KEYS: tuple[str, ...] = (
    "conversations.ai_suggest",
    "conversations.ai_citations",
)


def upgrade() -> None:
    op.create_table(
        "conversation_read_states",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("last_read_sequence", sa.Integer(), nullable=False),
        sa.Column(
            "last_read_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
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
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_read_states_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_conversation_read_states_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_conversation_read_states_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_read_states")),
        sa.UniqueConstraint(
            "conversation_id",
            "user_id",
            name="uq_conversation_read_states_conv_user",
        ),
    )
    op.create_index(
        "ix_conv_read_states_org_user",
        "conversation_read_states",
        ["organization_id", "user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_read_states_conversation_id"),
        "conversation_read_states",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_read_states_organization_id"),
        "conversation_read_states",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_read_states_user_id"),
        "conversation_read_states",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "conversation_ai_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("source_customer_message_id", sa.Uuid(), nullable=True),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("style", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("suggested_reply", sa.Text(), nullable=True),
        sa.Column("edited_reply", sa.Text(), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=True),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column("prompt_version", sa.String(length=48), nullable=False),
        sa.Column("retrieval_log_id", sa.Uuid(), nullable=True),
        sa.Column("citations_json", sa.JSON(), nullable=False),
        sa.Column("retrieved_chunk_ids", sa.JSON(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("feedback", sa.String(length=24), nullable=True),
        sa.Column("feedback_note", sa.String(length=500), nullable=True),
        sa.Column("feedback_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("feedback_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("inserted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_message_id", sa.Uuid(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("edited_before_send", sa.Boolean(), nullable=False),
        sa.Column("draft_metadata", sa.JSON(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_ai_drafts_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["feedback_by_user_id"],
            ["users.id"],
            name=op.f("fk_conversation_ai_drafts_feedback_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_conversation_ai_drafts_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_conversation_ai_drafts_requested_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["sent_message_id"],
            ["conversation_messages.id"],
            name=op.f("fk_conversation_ai_drafts_sent_message_id_conversation_messages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_customer_message_id"],
            ["conversation_messages.id"],
            name=op.f("fk_conversation_ai_drafts_source_customer_message_id_conversation_messages"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_ai_drafts")),
    )
    op.create_index(
        "ix_conv_ai_drafts_org_conv_created",
        "conversation_ai_drafts",
        ["organization_id", "conversation_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_ai_drafts_conversation_id"),
        "conversation_ai_drafts",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_ai_drafts_organization_id"),
        "conversation_ai_drafts",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_ai_drafts_requested_by_user_id"),
        "conversation_ai_drafts",
        ["requested_by_user_id"],
        unique=False,
    )

    for perm_key in _NEW_PERMISSION_KEYS:
        pdef = PERMISSION_BY_KEY[perm_key]
        perm_id = str(deterministic_rbac_id("perm", pdef.key))
        op.execute(
            sa.text(
                """
                INSERT INTO permissions (id, key, resource, action, access_level, description)
                VALUES (CAST(:pid AS UUID), :key, :resource, :action, :access_level, :description)
                ON CONFLICT (key) DO NOTHING
                """
            ).bindparams(
                pid=perm_id,
                key=pdef.key,
                resource=pdef.resource,
                action=pdef.action,
                access_level=pdef.access_level,
                description=pdef.description,
            )
        )

    for rdef in SYSTEM_ROLE_TEMPLATES:
        role_id = str(deterministic_rbac_id("role", rdef.slug))
        for perm_key in _NEW_PERMISSION_KEYS:
            if perm_key in rdef.permissions:
                rp_id = str(deterministic_rbac_id("role_perm", f"{rdef.slug}:{perm_key}"))
                perm_id = str(deterministic_rbac_id("perm", perm_key))
                op.execute(
                    sa.text(
                        """
                        INSERT INTO role_permissions (id, role_id, permission_id)
                        SELECT CAST(:rpid AS UUID), CAST(:rid AS UUID), CAST(:pid AS UUID)
                        WHERE EXISTS (SELECT 1 FROM roles WHERE id = CAST(:rid AS UUID))
                          AND NOT EXISTS (
                              SELECT 1 FROM role_permissions
                              WHERE role_id = CAST(:rid AS UUID)
                                AND permission_id = CAST(:pid AS UUID)
                          )
                        """
                    ).bindparams(rpid=rp_id, rid=role_id, pid=perm_id)
                )


def downgrade() -> None:
    for perm_key in _NEW_PERMISSION_KEYS:
        perm_id = str(deterministic_rbac_id("perm", perm_key))
        op.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE permission_id = CAST(:pid AS UUID)"
            ).bindparams(pid=perm_id)
        )
        op.execute(
            sa.text("DELETE FROM permissions WHERE id = CAST(:pid AS UUID)").bindparams(pid=perm_id)
        )

    op.drop_index(
        op.f("ix_conversation_ai_drafts_requested_by_user_id"),
        table_name="conversation_ai_drafts",
    )
    op.drop_index(
        op.f("ix_conversation_ai_drafts_organization_id"),
        table_name="conversation_ai_drafts",
    )
    op.drop_index(
        op.f("ix_conversation_ai_drafts_conversation_id"),
        table_name="conversation_ai_drafts",
    )
    op.drop_index("ix_conv_ai_drafts_org_conv_created", table_name="conversation_ai_drafts")
    op.drop_table("conversation_ai_drafts")

    op.drop_index(
        op.f("ix_conversation_read_states_user_id"),
        table_name="conversation_read_states",
    )
    op.drop_index(
        op.f("ix_conversation_read_states_organization_id"),
        table_name="conversation_read_states",
    )
    op.drop_index(
        op.f("ix_conversation_read_states_conversation_id"),
        table_name="conversation_read_states",
    )
    op.drop_index("ix_conv_read_states_org_user", table_name="conversation_read_states")
    op.drop_table("conversation_read_states")
