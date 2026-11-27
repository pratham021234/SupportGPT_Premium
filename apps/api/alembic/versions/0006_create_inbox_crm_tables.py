"""create customer CRM, conversations, messages, assignment history, tags, and activity tables

Revision ID: 0006_inbox_crm_tables
Revises: 0005_dashboard_events
Create Date: 2026-11-27 12:20:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core.rbac import PERMISSION_BY_KEY, SYSTEM_ROLE_TEMPLATES, deterministic_rbac_id

revision: str = "0006_inbox_crm_tables"
down_revision: str | Sequence[str] | None = "0005_dashboard_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_PERMISSION_KEYS: tuple[str, ...] = (
    "conversations.create",
    "conversations.reassign",
    "conversations.resolve",
    "conversations.reopen",
    "conversations.manage_tags",
    "customers.read_all",
    "customers.update",
)


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=40), nullable=True),
        sa.Column("external_id", sa.String(length=160), nullable=True),
        sa.Column("avatar_url", sa.String(length=500), nullable=True),
        sa.Column("preferred_language", sa.String(length=32), nullable=True),
        sa.Column("company_name", sa.String(length=160), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("is_anonymous", sa.Boolean(), nullable=False),
        sa.Column("custom_attributes", sa.JSON(), nullable=False),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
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
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_customers_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
    )
    op.create_index(op.f("ix_customers_organization_id"), "customers", ["organization_id"], unique=False)
    op.create_index("ix_customers_org_phone", "customers", ["organization_id", "phone"], unique=False)
    op.create_index(
        "ix_customers_org_status_last_seen",
        "customers",
        ["organization_id", "status", "last_seen_at"],
        unique=False,
    )
    op.create_index(
        "uq_customers_org_email_active",
        "customers",
        ["organization_id", "email"],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL AND archived_at IS NULL"),
    )
    op.create_index(
        "uq_customers_org_external_id_active",
        "customers",
        ["organization_id", "external_id"],
        unique=True,
        postgresql_where=sa.text("external_id IS NOT NULL AND archived_at IS NULL"),
    )

    op.create_table(
        "conversation_sequences",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("next_number", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_conversation_sequences_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("organization_id", name=op.f("pk_conversation_sequences")),
    )

    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("reference_code", sa.String(length=32), nullable=False),
        sa.Column("subject", sa.String(length=280), nullable=True),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=24), nullable=False),
        sa.Column("assigned_user_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_role_id", sa.Uuid(), nullable=True),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_message_preview", sa.String(length=280), nullable=True),
        sa.Column("last_public_message_preview", sa.String(length=280), nullable=True),
        sa.Column("first_customer_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_human_response_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_type", sa.String(length=32), nullable=True),
        sa.Column("resolved_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("is_escalated", sa.Boolean(), nullable=False),
        sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("escalation_reason", sa.String(length=500), nullable=True),
        sa.Column("escalated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("ai_participated", sa.Boolean(), nullable=False),
        sa.Column("human_participated", sa.Boolean(), nullable=False),
        sa.Column("external_thread_id", sa.String(length=200), nullable=True),
        sa.Column("custom_metadata", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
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
            ["assigned_role_id"],
            ["roles.id"],
            name=op.f("fk_conversations_assigned_role_id_roles"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_user_id"],
            ["users.id"],
            name=op.f("fk_conversations_assigned_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_conversations_customer_id_customers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["escalated_by_user_id"],
            ["users.id"],
            name=op.f("fk_conversations_escalated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_conversations_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by_user_id"],
            ["users.id"],
            name=op.f("fk_conversations_resolved_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
        sa.UniqueConstraint("organization_id", "reference_code", name="uq_conversations_org_ref"),
        sa.UniqueConstraint(
            "organization_id", "sequence_number", name="uq_conversations_org_sequence"
        ),
    )
    op.create_index(
        op.f("ix_conversations_assigned_role_id"),
        "conversations",
        ["assigned_role_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversations_assigned_user_id"),
        "conversations",
        ["assigned_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversations_customer_id"), "conversations", ["customer_id"], unique=False
    )
    op.create_index(
        op.f("ix_conversations_last_message_at"),
        "conversations",
        ["last_message_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversations_organization_id"),
        "conversations",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        "ix_conversations_org_assigned_status",
        "conversations",
        ["organization_id", "assigned_user_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_conversations_org_customer_created",
        "conversations",
        ["organization_id", "customer_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_conversations_org_priority_status",
        "conversations",
        ["organization_id", "priority", "status"],
        unique=False,
    )
    op.create_index(
        "ix_conversations_org_status_last_msg",
        "conversations",
        ["organization_id", "status", "last_message_at"],
        unique=False,
    )
    op.create_index(
        "uq_conversations_org_channel_ext_thread",
        "conversations",
        ["organization_id", "channel", "external_thread_id"],
        unique=True,
        postgresql_where=sa.text("external_thread_id IS NOT NULL"),
    )

    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("message_sequence", sa.Integer(), nullable=False),
        sa.Column("sender_type", sa.String(length=24), nullable=False),
        sa.Column("sender_user_id", sa.Uuid(), nullable=True),
        sa.Column("sender_customer_id", sa.Uuid(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("content_format", sa.String(length=24), nullable=False),
        sa.Column("visibility", sa.String(length=24), nullable=False),
        sa.Column("delivery_status", sa.String(length=24), nullable=False),
        sa.Column("external_message_id", sa.String(length=200), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("message_metadata", sa.JSON(), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_conversation_messages_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_conversation_messages_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["sender_customer_id"],
            ["customers.id"],
            name=op.f("fk_conversation_messages_sender_customer_id_customers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["sender_user_id"],
            ["users.id"],
            name=op.f("fk_conversation_messages_sender_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_messages")),
        sa.UniqueConstraint(
            "conversation_id", "message_sequence", name="uq_conversation_messages_conv_seq"
        ),
    )
    op.create_index(
        "ix_conversation_messages_conv_vis_seq",
        "conversation_messages",
        ["conversation_id", "visibility", "message_sequence"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_messages_conversation_id"),
        "conversation_messages",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_messages_organization_id"),
        "conversation_messages",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_messages_sender_customer_id"),
        "conversation_messages",
        ["sender_customer_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_messages_sender_user_id"),
        "conversation_messages",
        ["sender_user_id"],
        unique=False,
    )
    op.create_index(
        "uq_conversation_messages_ext_id",
        "conversation_messages",
        ["organization_id", "conversation_id", "external_message_id"],
        unique=True,
        postgresql_where=sa.text("external_message_id IS NOT NULL"),
    )
    op.create_index(
        "uq_conversation_messages_idempotency",
        "conversation_messages",
        ["organization_id", "conversation_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "conversation_assignment_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("previous_assigned_user_id", sa.Uuid(), nullable=True),
        sa.Column("new_assigned_user_id", sa.Uuid(), nullable=True),
        sa.Column("previous_assigned_role_id", sa.Uuid(), nullable=True),
        sa.Column("new_assigned_role_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by_user_id"],
            ["users.id"],
            name=op.f("fk_conversation_assignment_history_assigned_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_assignment_history_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["new_assigned_role_id"],
            ["roles.id"],
            name=op.f("fk_conversation_assignment_history_new_assigned_role_id_roles"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["new_assigned_user_id"],
            ["users.id"],
            name=op.f("fk_conversation_assignment_history_new_assigned_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_conversation_assignment_history_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["previous_assigned_role_id"],
            ["roles.id"],
            name=op.f("fk_conversation_assignment_history_previous_assigned_role_id_roles"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["previous_assigned_user_id"],
            ["users.id"],
            name=op.f("fk_conversation_assignment_history_previous_assigned_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_assignment_history")),
    )
    op.create_index(
        "ix_conv_assign_history_org_conv_created",
        "conversation_assignment_history",
        ["organization_id", "conversation_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_assignment_history_conversation_id"),
        "conversation_assignment_history",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_assignment_history_created_at"),
        "conversation_assignment_history",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_assignment_history_organization_id"),
        "conversation_assignment_history",
        ["organization_id"],
        unique=False,
    )

    op.create_table(
        "conversation_tags",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("color", sa.String(length=24), nullable=False),
        sa.Column("description", sa.String(length=240), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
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
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_conversation_tags_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_conversation_tags_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_tags")),
        sa.UniqueConstraint("organization_id", "slug", name="uq_conversation_tags_org_slug"),
    )
    op.create_index(
        op.f("ix_conversation_tags_organization_id"),
        "conversation_tags",
        ["organization_id"],
        unique=False,
    )

    op.create_table(
        "conversation_tag_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("tag_id", sa.Uuid(), nullable=False),
        sa.Column("added_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["added_by_user_id"],
            ["users.id"],
            name=op.f("fk_conversation_tag_links_added_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_tag_links_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_conversation_tag_links_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tag_id"],
            ["conversation_tags.id"],
            name=op.f("fk_conversation_tag_links_tag_id_conversation_tags"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_tag_links")),
        sa.UniqueConstraint("conversation_id", "tag_id", name="uq_conversation_tag_links_conv_tag"),
    )
    op.create_index(
        op.f("ix_conversation_tag_links_conversation_id"),
        "conversation_tag_links",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_tag_links_organization_id"),
        "conversation_tag_links",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_tag_links_tag_id"),
        "conversation_tag_links",
        ["tag_id"],
        unique=False,
    )

    op.create_table(
        "customer_activity_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.String(length=320), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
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
            name=op.f("fk_customer_activity_events_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_customer_activity_events_conversation_id_conversations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_customer_activity_events_customer_id_customers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_customer_activity_events_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_activity_events")),
    )
    op.create_index(
        "ix_cust_activity_org_cust_created",
        "customer_activity_events",
        ["organization_id", "customer_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customer_activity_events_conversation_id"),
        "customer_activity_events",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customer_activity_events_created_at"),
        "customer_activity_events",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customer_activity_events_customer_id"),
        "customer_activity_events",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customer_activity_events_event_type"),
        "customer_activity_events",
        ["event_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customer_activity_events_organization_id"),
        "customer_activity_events",
        ["organization_id"],
        unique=False,
    )

    # Idempotently seed Prompt 6 RBAC permissions & system role attachments (safe on both upgraded & fresh DBs)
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
            sa.text("DELETE FROM role_permissions WHERE permission_id = CAST(:pid AS UUID)").bindparams(
                pid=perm_id
            )
        )
        op.execute(
            sa.text("DELETE FROM permissions WHERE id = CAST(:pid AS UUID)").bindparams(pid=perm_id)
        )

    op.drop_index(op.f("ix_customer_activity_events_organization_id"), table_name="customer_activity_events")
    op.drop_index(op.f("ix_customer_activity_events_event_type"), table_name="customer_activity_events")
    op.drop_index(op.f("ix_customer_activity_events_customer_id"), table_name="customer_activity_events")
    op.drop_index(op.f("ix_customer_activity_events_created_at"), table_name="customer_activity_events")
    op.drop_index(op.f("ix_customer_activity_events_conversation_id"), table_name="customer_activity_events")
    op.drop_index("ix_cust_activity_org_cust_created", table_name="customer_activity_events")
    op.drop_table("customer_activity_events")

    op.drop_index(op.f("ix_conversation_tag_links_tag_id"), table_name="conversation_tag_links")
    op.drop_index(op.f("ix_conversation_tag_links_organization_id"), table_name="conversation_tag_links")
    op.drop_index(op.f("ix_conversation_tag_links_conversation_id"), table_name="conversation_tag_links")
    op.drop_table("conversation_tag_links")

    op.drop_index(op.f("ix_conversation_tags_organization_id"), table_name="conversation_tags")
    op.drop_table("conversation_tags")

    op.drop_index(op.f("ix_conversation_assignment_history_organization_id"), table_name="conversation_assignment_history")
    op.drop_index(op.f("ix_conversation_assignment_history_created_at"), table_name="conversation_assignment_history")
    op.drop_index(op.f("ix_conversation_assignment_history_conversation_id"), table_name="conversation_assignment_history")
    op.drop_index("ix_conv_assign_history_org_conv_created", table_name="conversation_assignment_history")
    op.drop_table("conversation_assignment_history")

    op.drop_index("uq_conversation_messages_idempotency", table_name="conversation_messages")
    op.drop_index("uq_conversation_messages_ext_id", table_name="conversation_messages")
    op.drop_index(op.f("ix_conversation_messages_sender_user_id"), table_name="conversation_messages")
    op.drop_index(op.f("ix_conversation_messages_sender_customer_id"), table_name="conversation_messages")
    op.drop_index(op.f("ix_conversation_messages_organization_id"), table_name="conversation_messages")
    op.drop_index(op.f("ix_conversation_messages_conversation_id"), table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_conv_vis_seq", table_name="conversation_messages")
    op.drop_table("conversation_messages")

    op.drop_index("uq_conversations_org_channel_ext_thread", table_name="conversations")
    op.drop_index("ix_conversations_org_status_last_msg", table_name="conversations")
    op.drop_index("ix_conversations_org_priority_status", table_name="conversations")
    op.drop_index("ix_conversations_org_customer_created", table_name="conversations")
    op.drop_index("ix_conversations_org_assigned_status", table_name="conversations")
    op.drop_index(op.f("ix_conversations_organization_id"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_last_message_at"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_customer_id"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_assigned_user_id"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_assigned_role_id"), table_name="conversations")
    op.drop_table("conversations")

    op.drop_table("conversation_sequences")

    op.drop_index("uq_customers_org_external_id_active", table_name="customers")
    op.drop_index("uq_customers_org_email_active", table_name="customers")
    op.drop_index("ix_customers_org_status_last_seen", table_name="customers")
    op.drop_index("ix_customers_org_phone", table_name="customers")
    op.drop_index(op.f("ix_customers_organization_id"), table_name="customers")
    op.drop_table("customers")
