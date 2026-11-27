"""add enterprise analytics indexes, conversation reopen_count & granular analytics RBAC permissions

Revision ID: 0011_enterprise_analytics
Revises: 0010_customer_widget_runtime
Create Date: 2026-11-27 22:40:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.core.rbac import PERMISSION_BY_KEY, SYSTEM_ROLE_TEMPLATES, deterministic_rbac_id

revision: str = "0011_enterprise_analytics"
down_revision: str | Sequence[str] | None = "0010_customer_widget_runtime"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_PERMISSION_KEYS: tuple[str, ...] = (
    "analytics.view",
    "analytics.view_conversations",
    "analytics.view_performance",
    "analytics.view_sla",
    "analytics.view_agents",
    "analytics.view_tickets",
    "analytics.view_ai",
    "analytics.view_knowledge",
)


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column(
            "reopen_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_conversations_org_created",
        "conversations",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_conversations_org_resolved_at",
        "conversations",
        ["organization_id", "resolved_at"],
        unique=False,
    )
    op.create_index(
        "ix_conversations_org_reopened_at",
        "conversations",
        ["organization_id", "reopened_at"],
        unique=False,
    )
    op.create_index(
        "ix_conv_ai_drafts_org_status_created",
        "conversation_ai_drafts",
        ["organization_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_tickets_org_created",
        "tickets",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_tickets_org_resolved_at",
        "tickets",
        ["organization_id", "resolved_at"],
        unique=False,
    )
    op.create_index(
        "ix_sla_exec_org_breached_at",
        "sla_execution_records",
        ["organization_id", "breached_at"],
        unique=False,
    )
    op.create_index(
        "ix_ai_execution_events_org_context_created",
        "ai_execution_events",
        ["organization_id", "source_context", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_knowledge_retrieval_org_created",
        "knowledge_retrieval_logs",
        ["organization_id", "created_at"],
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
        "ix_knowledge_retrieval_org_created",
        table_name="knowledge_retrieval_logs",
    )
    op.drop_index(
        "ix_ai_execution_events_org_context_created",
        table_name="ai_execution_events",
    )
    op.drop_index(
        "ix_sla_exec_org_breached_at",
        table_name="sla_execution_records",
    )
    op.drop_index(
        "ix_tickets_org_resolved_at",
        table_name="tickets",
    )
    op.drop_index(
        "ix_tickets_org_created",
        table_name="tickets",
    )
    op.drop_index(
        "ix_conv_ai_drafts_org_status_created",
        table_name="conversation_ai_drafts",
    )
    op.drop_index(
        "ix_conversations_org_reopened_at",
        table_name="conversations",
    )
    op.drop_index(
        "ix_conversations_org_resolved_at",
        table_name="conversations",
    )
    op.drop_index(
        "ix_conversations_org_created",
        table_name="conversations",
    )
    op.drop_column("conversations", "reopen_count")
