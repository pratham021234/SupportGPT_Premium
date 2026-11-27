"""create enterprise tickets, SLA policies, business hours calendars, and escalation engine tables

Revision ID: 0007_tickets_sla_escalations
Revises: 0006_inbox_crm_tables
Create Date: 2026-11-27 13:20:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core.rbac import PERMISSION_BY_KEY, SYSTEM_ROLE_TEMPLATES, deterministic_rbac_id

revision: str = "0007_tickets_sla_escalations"
down_revision: str | Sequence[str] | None = "0006_inbox_crm_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_PERMISSION_KEYS: tuple[str, ...] = (
    "tickets.read_all",
    "tickets.read_assigned",
    "tickets.reply",
    "tickets.internal_note",
    "tickets.resolve",
    "tickets.close",
    "tickets.reopen",
    "tickets.export",
    "sla.read",
    "sla.manage",
    "escalations.read",
    "escalations.manage",
)


def upgrade() -> None:
    op.create_table(
        "business_hours_calendars",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("weekly_schedule", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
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
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_business_hours_calendars_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_business_hours_calendars_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_hours_calendars")),
        sa.UniqueConstraint("organization_id", "name", name="uq_bh_calendars_org_name"),
    )
    op.create_index(
        "ix_bh_calendars_org_default",
        "business_hours_calendars",
        ["organization_id", "is_default", "is_active"],
        unique=False,
    )
    op.create_index(
        op.f("ix_business_hours_calendars_organization_id"),
        "business_hours_calendars",
        ["organization_id"],
        unique=False,
    )

    op.create_table(
        "calendar_holidays",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("calendar_id", sa.Uuid(), nullable=False),
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("is_closed", sa.Boolean(), nullable=False),
        sa.Column("override_intervals", sa.JSON(), nullable=False),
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
            ["calendar_id"],
            ["business_hours_calendars.id"],
            name=op.f("fk_calendar_holidays_calendar_id_business_hours_calendars"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_calendar_holidays_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calendar_holidays")),
        sa.UniqueConstraint("calendar_id", "holiday_date", name="uq_cal_holidays_cal_date"),
    )
    op.create_index(
        "ix_cal_holidays_org_cal_date",
        "calendar_holidays",
        ["organization_id", "calendar_id", "holiday_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_calendar_holidays_calendar_id"),
        "calendar_holidays",
        ["calendar_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_calendar_holidays_organization_id"),
        "calendar_holidays",
        ["organization_id"],
        unique=False,
    )

    op.create_table(
        "sla_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("priority", sa.String(length=24), nullable=True),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("first_response_minutes", sa.Integer(), nullable=True),
        sa.Column("resolution_minutes", sa.Integer(), nullable=False),
        sa.Column("warning_threshold_percent", sa.Integer(), nullable=False),
        sa.Column("timing_mode", sa.String(length=24), nullable=False),
        sa.Column("pause_on_pending", sa.Boolean(), nullable=False),
        sa.Column("pause_on_on_hold", sa.Boolean(), nullable=False),
        sa.Column("reopen_sla_mode", sa.String(length=32), nullable=False),
        sa.Column("calendar_id", sa.Uuid(), nullable=True),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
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
            ["calendar_id"],
            ["business_hours_calendars.id"],
            name=op.f("fk_sla_policies_calendar_id_business_hours_calendars"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_sla_policies_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_sla_policies_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name=op.f("fk_sla_policies_updated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sla_policies")),
        sa.UniqueConstraint("organization_id", "name", name="uq_sla_policies_org_name"),
    )
    op.create_index(
        "ix_sla_policies_org_active_prio",
        "sla_policies",
        ["organization_id", "is_active", "priority"],
        unique=False,
    )
    op.create_index(
        op.f("ix_sla_policies_calendar_id"), "sla_policies", ["calendar_id"], unique=False
    )
    op.create_index(
        op.f("ix_sla_policies_organization_id"), "sla_policies", ["organization_id"], unique=False
    )

    op.create_table(
        "ticket_sequences",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("next_number", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_ticket_sequences_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("organization_id", name=op.f("pk_ticket_sequences")),
    )

    op.create_table(
        "tickets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("primary_conversation_id", sa.Uuid(), nullable=True),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("reference_code", sa.String(length=32), nullable=False),
        sa.Column("subject", sa.String(length=280), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("priority", sa.String(length=24), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("subcategory", sa.String(length=80), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("assigned_user_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_role_id", sa.Uuid(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("resolution_summary", sa.Text(), nullable=True),
        sa.Column("resolution_code", sa.String(length=64), nullable=True),
        sa.Column("resolved_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("first_response_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopen_count", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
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
            name=op.f("fk_tickets_assigned_role_id_roles"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_user_id"],
            ["users.id"],
            name=op.f("fk_tickets_assigned_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_tickets_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_tickets_customer_id_customers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_tickets_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["primary_conversation_id"],
            ["conversations.id"],
            name=op.f("fk_tickets_primary_conversation_id_conversations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by_user_id"],
            ["users.id"],
            name=op.f("fk_tickets_resolved_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tickets")),
        sa.UniqueConstraint("organization_id", "reference_code", name="uq_tickets_org_ref_code"),
        sa.UniqueConstraint("organization_id", "sequence_number", name="uq_tickets_org_sequence"),
    )
    op.create_index("ix_tickets_org_assigned_status", "tickets", ["organization_id", "assigned_user_id", "status"], unique=False)
    op.create_index("ix_tickets_org_customer_created", "tickets", ["organization_id", "customer_id", "created_at"], unique=False)
    op.create_index("ix_tickets_org_priority_status", "tickets", ["organization_id", "priority", "status"], unique=False)
    op.create_index("ix_tickets_org_status_updated", "tickets", ["organization_id", "status", "updated_at"], unique=False)
    op.create_index(op.f("ix_tickets_assigned_role_id"), "tickets", ["assigned_role_id"], unique=False)
    op.create_index(op.f("ix_tickets_assigned_user_id"), "tickets", ["assigned_user_id"], unique=False)
    op.create_index(op.f("ix_tickets_category"), "tickets", ["category"], unique=False)
    op.create_index(op.f("ix_tickets_created_by_user_id"), "tickets", ["created_by_user_id"], unique=False)
    op.create_index(op.f("ix_tickets_customer_id"), "tickets", ["customer_id"], unique=False)
    op.create_index(op.f("ix_tickets_organization_id"), "tickets", ["organization_id"], unique=False)
    op.create_index(op.f("ix_tickets_primary_conversation_id"), "tickets", ["primary_conversation_id"], unique=False)
    op.create_index(
        "uq_tickets_org_idempotency",
        "tickets",
        ["organization_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "ticket_conversation_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("link_type", sa.String(length=24), nullable=False),
        sa.Column("linked_by_user_id", sa.Uuid(), nullable=True),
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
            name=op.f("fk_ticket_conversation_links_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["linked_by_user_id"],
            ["users.id"],
            name=op.f("fk_ticket_conversation_links_linked_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_ticket_conversation_links_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name=op.f("fk_ticket_conversation_links_ticket_id_tickets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ticket_conversation_links")),
        sa.UniqueConstraint(
            "organization_id",
            "ticket_id",
            "conversation_id",
            name="uq_ticket_conv_links_org_ticket_conv",
        ),
    )
    op.create_index("ix_ticket_conv_links_org_conv", "ticket_conversation_links", ["organization_id", "conversation_id"], unique=False)
    op.create_index(op.f("ix_ticket_conversation_links_conversation_id"), "ticket_conversation_links", ["conversation_id"], unique=False)
    op.create_index(op.f("ix_ticket_conversation_links_organization_id"), "ticket_conversation_links", ["organization_id"], unique=False)
    op.create_index(op.f("ix_ticket_conversation_links_ticket_id"), "ticket_conversation_links", ["ticket_id"], unique=False)

    op.create_table(
        "ticket_comments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("comment_sequence", sa.Integer(), nullable=False),
        sa.Column("author_type", sa.String(length=24), nullable=False),
        sa.Column("author_user_id", sa.Uuid(), nullable=True),
        sa.Column("author_customer_id", sa.Uuid(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("visibility", sa.String(length=24), nullable=False),
        sa.Column("delivery_status", sa.String(length=32), nullable=False),
        sa.Column("delivery_detail", sa.String(length=280), nullable=True),
        sa.Column("counts_for_first_response", sa.Boolean(), nullable=False),
        sa.Column("linked_conversation_id", sa.Uuid(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("comment_metadata", sa.JSON(), nullable=False),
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
            ["author_customer_id"],
            ["customers.id"],
            name=op.f("fk_ticket_comments_author_customer_id_customers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["users.id"],
            name=op.f("fk_ticket_comments_author_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["linked_conversation_id"],
            ["conversations.id"],
            name=op.f("fk_ticket_comments_linked_conversation_id_conversations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_ticket_comments_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name=op.f("fk_ticket_comments_ticket_id_tickets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ticket_comments")),
        sa.UniqueConstraint("ticket_id", "comment_sequence", name="uq_ticket_comments_ticket_seq"),
    )
    op.create_index("ix_ticket_comments_ticket_vis_seq", "ticket_comments", ["ticket_id", "visibility", "comment_sequence"], unique=False)
    op.create_index(op.f("ix_ticket_comments_organization_id"), "ticket_comments", ["organization_id"], unique=False)
    op.create_index(op.f("ix_ticket_comments_ticket_id"), "ticket_comments", ["ticket_id"], unique=False)
    op.create_index(
        "uq_ticket_comments_idempotency",
        "ticket_comments",
        ["organization_id", "ticket_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "ticket_assignment_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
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
            name=op.f("fk_ticket_assignment_history_assigned_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["new_assigned_role_id"],
            ["roles.id"],
            name=op.f("fk_ticket_assignment_history_new_assigned_role_id_roles"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["new_assigned_user_id"],
            ["users.id"],
            name=op.f("fk_ticket_assignment_history_new_assigned_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_ticket_assignment_history_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["previous_assigned_role_id"],
            ["roles.id"],
            name=op.f("fk_ticket_assignment_history_previous_assigned_role_id_roles"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["previous_assigned_user_id"],
            ["users.id"],
            name=op.f("fk_ticket_assignment_history_previous_assigned_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name=op.f("fk_ticket_assignment_history_ticket_id_tickets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ticket_assignment_history")),
    )
    op.create_index("ix_ticket_assign_history_org_ticket_created", "ticket_assignment_history", ["organization_id", "ticket_id", "created_at"], unique=False)
    op.create_index(op.f("ix_ticket_assignment_history_created_at"), "ticket_assignment_history", ["created_at"], unique=False)
    op.create_index(op.f("ix_ticket_assignment_history_organization_id"), "ticket_assignment_history", ["organization_id"], unique=False)
    op.create_index(op.f("ix_ticket_assignment_history_ticket_id"), "ticket_assignment_history", ["ticket_id"], unique=False)

    op.create_table(
        "ticket_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor_type", sa.String(length=24), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("summary", sa.String(length=500), nullable=False),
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
            name=op.f("fk_ticket_events_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_ticket_events_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name=op.f("fk_ticket_events_ticket_id_tickets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ticket_events")),
    )
    op.create_index("ix_ticket_events_org_ticket_created", "ticket_events", ["organization_id", "ticket_id", "created_at"], unique=False)
    op.create_index(op.f("ix_ticket_events_created_at"), "ticket_events", ["created_at"], unique=False)
    op.create_index(op.f("ix_ticket_events_event_type"), "ticket_events", ["event_type"], unique=False)
    op.create_index(op.f("ix_ticket_events_organization_id"), "ticket_events", ["organization_id"], unique=False)
    op.create_index(op.f("ix_ticket_events_ticket_id"), "ticket_events", ["ticket_id"], unique=False)

    op.create_table(
        "sla_execution_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("clock_type", sa.String(length=24), nullable=False),
        sa.Column("cycle_number", sa.Integer(), nullable=False),
        sa.Column("policy_id", sa.Uuid(), nullable=True),
        sa.Column("policy_name", sa.String(length=160), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("calendar_id", sa.Uuid(), nullable=True),
        sa.Column("calendar_timezone", sa.String(length=64), nullable=False),
        sa.Column("timing_mode", sa.String(length=24), nullable=False),
        sa.Column("target_minutes", sa.Integer(), nullable=False),
        sa.Column("warning_threshold_percent", sa.Integer(), nullable=False),
        sa.Column("pause_on_pending", sa.Boolean(), nullable=False),
        sa.Column("pause_on_on_hold", sa.Boolean(), nullable=False),
        sa.Column("reopen_sla_mode", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("active_since_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("warning_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("calculated_due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("remaining_seconds_at_pause", sa.Integer(), nullable=True),
        sa.Column("total_paused_seconds", sa.Integer(), nullable=False),
        sa.Column("warning_triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("breached_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("state", sa.String(length=24), nullable=False),
        sa.Column("recalculation_history", sa.JSON(), nullable=False),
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
            ["calendar_id"],
            ["business_hours_calendars.id"],
            name=op.f("fk_sla_execution_records_calendar_id_business_hours_calendars"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_sla_execution_records_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["policy_id"],
            ["sla_policies.id"],
            name=op.f("fk_sla_execution_records_policy_id_sla_policies"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name=op.f("fk_sla_execution_records_ticket_id_tickets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sla_execution_records")),
        sa.UniqueConstraint(
            "ticket_id", "clock_type", "cycle_number", name="uq_sla_exec_ticket_clock_cycle"
        ),
    )
    op.create_index("ix_sla_exec_org_state_due", "sla_execution_records", ["organization_id", "state", "calculated_due_at"], unique=False)
    op.create_index("ix_sla_exec_state_due", "sla_execution_records", ["state", "calculated_due_at"], unique=False)
    op.create_index("ix_sla_exec_state_warning", "sla_execution_records", ["state", "warning_at"], unique=False)
    op.create_index(op.f("ix_sla_execution_records_organization_id"), "sla_execution_records", ["organization_id"], unique=False)
    op.create_index(op.f("ix_sla_execution_records_ticket_id"), "sla_execution_records", ["ticket_id"], unique=False)

    op.create_table(
        "escalation_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("trigger_type", sa.String(length=32), nullable=False),
        sa.Column("clock_type", sa.String(length=24), nullable=False),
        sa.Column("delay_minutes", sa.Integer(), nullable=False),
        sa.Column("priority_filter", sa.JSON(), nullable=False),
        sa.Column("category_filter", sa.JSON(), nullable=False),
        sa.Column("action_type", sa.String(length=32), nullable=False),
        sa.Column("target_user_id", sa.Uuid(), nullable=True),
        sa.Column("target_role_id", sa.Uuid(), nullable=True),
        sa.Column("target_priority", sa.String(length=24), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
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
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_escalation_rules_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_escalation_rules_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_role_id"],
            ["roles.id"],
            name=op.f("fk_escalation_rules_target_role_id_roles"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["target_user_id"],
            ["users.id"],
            name=op.f("fk_escalation_rules_target_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_escalation_rules")),
        sa.UniqueConstraint("organization_id", "name", name="uq_escalation_rules_org_name"),
    )
    op.create_index("ix_escalation_rules_org_active_trig", "escalation_rules", ["organization_id", "is_active", "trigger_type"], unique=False)
    op.create_index(op.f("ix_escalation_rules_organization_id"), "escalation_rules", ["organization_id"], unique=False)

    op.create_table(
        "escalation_executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("escalation_rule_id", sa.Uuid(), nullable=False),
        sa.Column("sla_execution_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("action_summary", sa.String(length=500), nullable=True),
        sa.Column("outcome_metadata", sa.JSON(), nullable=False),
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
            ["escalation_rule_id"],
            ["escalation_rules.id"],
            name=op.f("fk_escalation_executions_escalation_rule_id_escalation_rules"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_escalation_executions_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["sla_execution_id"],
            ["sla_execution_records.id"],
            name=op.f("fk_escalation_executions_sla_execution_id_sla_execution_records"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name=op.f("fk_escalation_executions_ticket_id_tickets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_escalation_executions")),
        sa.UniqueConstraint(
            "organization_id",
            "escalation_rule_id",
            "sla_execution_id",
            name="uq_escalation_exec_org_rule_sla",
        ),
    )
    op.create_index("ix_escalation_exec_org_status_retry", "escalation_executions", ["organization_id", "status", "next_retry_at"], unique=False)
    op.create_index("ix_escalation_exec_ticket", "escalation_executions", ["organization_id", "ticket_id", "created_at"], unique=False)
    op.create_index(op.f("ix_escalation_executions_escalation_rule_id"), "escalation_executions", ["escalation_rule_id"], unique=False)
    op.create_index(op.f("ix_escalation_executions_organization_id"), "escalation_executions", ["organization_id"], unique=False)
    op.create_index(op.f("ix_escalation_executions_sla_execution_id"), "escalation_executions", ["sla_execution_id"], unique=False)
    op.create_index(op.f("ix_escalation_executions_ticket_id"), "escalation_executions", ["ticket_id"], unique=False)

    # Idempotently seed Prompt 7 RBAC permissions & system role attachments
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

    op.drop_index(op.f("ix_escalation_executions_ticket_id"), table_name="escalation_executions")
    op.drop_index(op.f("ix_escalation_executions_sla_execution_id"), table_name="escalation_executions")
    op.drop_index(op.f("ix_escalation_executions_organization_id"), table_name="escalation_executions")
    op.drop_index(op.f("ix_escalation_executions_escalation_rule_id"), table_name="escalation_executions")
    op.drop_index("ix_escalation_exec_ticket", table_name="escalation_executions")
    op.drop_index("ix_escalation_exec_org_status_retry", table_name="escalation_executions")
    op.drop_table("escalation_executions")

    op.drop_index(op.f("ix_escalation_rules_organization_id"), table_name="escalation_rules")
    op.drop_index("ix_escalation_rules_org_active_trig", table_name="escalation_rules")
    op.drop_table("escalation_rules")

    op.drop_index(op.f("ix_sla_execution_records_ticket_id"), table_name="sla_execution_records")
    op.drop_index(op.f("ix_sla_execution_records_organization_id"), table_name="sla_execution_records")
    op.drop_index("ix_sla_exec_state_warning", table_name="sla_execution_records")
    op.drop_index("ix_sla_exec_state_due", table_name="sla_execution_records")
    op.drop_index("ix_sla_exec_org_state_due", table_name="sla_execution_records")
    op.drop_table("sla_execution_records")

    op.drop_index(op.f("ix_ticket_events_ticket_id"), table_name="ticket_events")
    op.drop_index(op.f("ix_ticket_events_organization_id"), table_name="ticket_events")
    op.drop_index(op.f("ix_ticket_events_event_type"), table_name="ticket_events")
    op.drop_index(op.f("ix_ticket_events_created_at"), table_name="ticket_events")
    op.drop_index("ix_ticket_events_org_ticket_created", table_name="ticket_events")
    op.drop_table("ticket_events")

    op.drop_index(op.f("ix_ticket_assignment_history_ticket_id"), table_name="ticket_assignment_history")
    op.drop_index(op.f("ix_ticket_assignment_history_organization_id"), table_name="ticket_assignment_history")
    op.drop_index(op.f("ix_ticket_assignment_history_created_at"), table_name="ticket_assignment_history")
    op.drop_index("ix_ticket_assign_history_org_ticket_created", table_name="ticket_assignment_history")
    op.drop_table("ticket_assignment_history")

    op.drop_index("uq_ticket_comments_idempotency", table_name="ticket_comments")
    op.drop_index(op.f("ix_ticket_comments_ticket_id"), table_name="ticket_comments")
    op.drop_index(op.f("ix_ticket_comments_organization_id"), table_name="ticket_comments")
    op.drop_index("ix_ticket_comments_ticket_vis_seq", table_name="ticket_comments")
    op.drop_table("ticket_comments")

    op.drop_index(op.f("ix_ticket_conversation_links_ticket_id"), table_name="ticket_conversation_links")
    op.drop_index(op.f("ix_ticket_conversation_links_organization_id"), table_name="ticket_conversation_links")
    op.drop_index(op.f("ix_ticket_conversation_links_conversation_id"), table_name="ticket_conversation_links")
    op.drop_index("ix_ticket_conv_links_org_conv", table_name="ticket_conversation_links")
    op.drop_table("ticket_conversation_links")

    op.drop_index("uq_tickets_org_idempotency", table_name="tickets")
    op.drop_index(op.f("ix_tickets_primary_conversation_id"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_organization_id"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_customer_id"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_created_by_user_id"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_category"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_assigned_user_id"), table_name="tickets")
    op.drop_index(op.f("ix_tickets_assigned_role_id"), table_name="tickets")
    op.drop_index("ix_tickets_org_status_updated", table_name="tickets")
    op.drop_index("ix_tickets_org_priority_status", table_name="tickets")
    op.drop_index("ix_tickets_org_customer_created", table_name="tickets")
    op.drop_index("ix_tickets_org_assigned_status", table_name="tickets")
    op.drop_table("tickets")

    op.drop_table("ticket_sequences")

    op.drop_index(op.f("ix_sla_policies_organization_id"), table_name="sla_policies")
    op.drop_index(op.f("ix_sla_policies_calendar_id"), table_name="sla_policies")
    op.drop_index("ix_sla_policies_org_active_prio", table_name="sla_policies")
    op.drop_table("sla_policies")

    op.drop_index(op.f("ix_calendar_holidays_organization_id"), table_name="calendar_holidays")
    op.drop_index(op.f("ix_calendar_holidays_calendar_id"), table_name="calendar_holidays")
    op.drop_index("ix_cal_holidays_org_cal_date", table_name="calendar_holidays")
    op.drop_table("calendar_holidays")

    op.drop_index(op.f("ix_business_hours_calendars_organization_id"), table_name="business_hours_calendars")
    op.drop_index("ix_bh_calendars_org_default", table_name="business_hours_calendars")
    op.drop_table("business_hours_calendars")
