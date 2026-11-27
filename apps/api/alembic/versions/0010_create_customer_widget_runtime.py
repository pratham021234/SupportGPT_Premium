"""create customer widget runtime columns, visitor sessions & widget RBAC permissions

Revision ID: 0010_customer_widget_runtime
Revises: 0009_conversation_ai_inbox
Create Date: 2026-11-27 20:50:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.core.rbac import PERMISSION_BY_KEY, SYSTEM_ROLE_TEMPLATES, deterministic_rbac_id

revision: str = "0010_customer_widget_runtime"
down_revision: str | Sequence[str] | None = "0009_conversation_ai_inbox"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_PERMISSION_KEYS: tuple[str, ...] = (
    "widget.read",
    "widget.manage",
)


def upgrade() -> None:
    op.add_column(
        "widget_configs",
        sa.Column("brand_name", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "widget_configs",
        sa.Column("welcome_message", sa.Text(), nullable=True),
    )
    op.add_column(
        "widget_configs",
        sa.Column("company_logo_url", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "widget_configs",
        sa.Column("ai_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column(
        "widget_configs",
        sa.Column(
            "human_handoff_enabled",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )
    op.add_column(
        "widget_configs",
        sa.Column(
            "ticket_escalation_enabled",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )
    op.add_column(
        "widget_configs",
        sa.Column(
            "offline_message",
            sa.Text(),
            server_default=(
                "Our support team is currently offline. Leave your message and email "
                "so we can follow up."
            ),
            nullable=False,
        ),
    )
    op.add_column(
        "widget_configs",
        sa.Column("business_hours_calendar_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "widget_configs",
        sa.Column(
            "enforce_business_hours",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "widget_configs",
        sa.Column(
            "selected_collection_ids",
            sa.JSON(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )
    op.add_column(
        "widget_configs",
        sa.Column(
            "collect_visitor_name",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )
    op.add_column(
        "widget_configs",
        sa.Column(
            "collect_visitor_email",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )
    op.add_column(
        "widget_configs",
        sa.Column(
            "require_visitor_email",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "widget_configs",
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.create_foreign_key(
        op.f("fk_widget_configs_business_hours_calendar_id_business_hours_calendars"),
        "widget_configs",
        "business_hours_calendars",
        ["business_hours_calendar_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "widget_visitor_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("widget_config_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("last_conversation_id", sa.Uuid(), nullable=True),
        sa.Column("public_visitor_id", sa.String(length=80), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("token_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default="active",
            nullable=False,
        ),
        sa.Column("origin_domain", sa.String(length=255), nullable=True),
        sa.Column("visitor_name", sa.String(length=160), nullable=True),
        sa.Column("visitor_email", sa.String(length=320), nullable=True),
        sa.Column("ip_prefix", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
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
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_widget_visitor_sessions_customer_id_customers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["last_conversation_id"],
            ["conversations.id"],
            name=op.f("fk_widget_visitor_sessions_last_conversation_id_conversations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_widget_visitor_sessions_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["widget_config_id"],
            ["widget_configs.id"],
            name=op.f("fk_widget_visitor_sessions_widget_config_id_widget_configs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_widget_visitor_sessions")),
        sa.UniqueConstraint(
            "organization_id",
            "public_visitor_id",
            name="uq_widget_visitor_sessions_org_visitor",
        ),
    )
    op.create_index(
        "ix_widget_visitor_sessions_token_hash",
        "widget_visitor_sessions",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        "ix_widget_visitor_sessions_widget_status",
        "widget_visitor_sessions",
        ["widget_config_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_widget_visitor_sessions_org_customer",
        "widget_visitor_sessions",
        ["organization_id", "customer_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_widget_visitor_sessions_organization_id"),
        "widget_visitor_sessions",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_widget_visitor_sessions_widget_config_id"),
        "widget_visitor_sessions",
        ["widget_config_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_widget_visitor_sessions_customer_id"),
        "widget_visitor_sessions",
        ["customer_id"],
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
        op.f("ix_widget_visitor_sessions_customer_id"),
        table_name="widget_visitor_sessions",
    )
    op.drop_index(
        op.f("ix_widget_visitor_sessions_widget_config_id"),
        table_name="widget_visitor_sessions",
    )
    op.drop_index(
        op.f("ix_widget_visitor_sessions_organization_id"),
        table_name="widget_visitor_sessions",
    )
    op.drop_index("ix_widget_visitor_sessions_org_customer", table_name="widget_visitor_sessions")
    op.drop_index("ix_widget_visitor_sessions_widget_status", table_name="widget_visitor_sessions")
    op.drop_index("ix_widget_visitor_sessions_token_hash", table_name="widget_visitor_sessions")
    op.drop_table("widget_visitor_sessions")

    op.drop_constraint(
        op.f("fk_widget_configs_business_hours_calendar_id_business_hours_calendars"),
        "widget_configs",
        type_="foreignkey",
    )
    op.drop_column("widget_configs", "version")
    op.drop_column("widget_configs", "require_visitor_email")
    op.drop_column("widget_configs", "collect_visitor_email")
    op.drop_column("widget_configs", "collect_visitor_name")
    op.drop_column("widget_configs", "selected_collection_ids")
    op.drop_column("widget_configs", "enforce_business_hours")
    op.drop_column("widget_configs", "business_hours_calendar_id")
    op.drop_column("widget_configs", "offline_message")
    op.drop_column("widget_configs", "ticket_escalation_enabled")
    op.drop_column("widget_configs", "human_handoff_enabled")
    op.drop_column("widget_configs", "ai_enabled")
    op.drop_column("widget_configs", "company_logo_url")
    op.drop_column("widget_configs", "welcome_message")
    op.drop_column("widget_configs", "brand_name")
