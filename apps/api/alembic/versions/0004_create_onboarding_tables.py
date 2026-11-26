"""create onboarding workflow, workspace, invitation, knowledge source, and setup config tables

Revision ID: 0004_onboarding_tables
Revises: 0003_rbac_tables
Create Date: 2026-11-27 00:10:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_onboarding_tables"
down_revision: str | Sequence[str] | None = "0003_rbac_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("organizations", sa.Column("website_url", sa.String(length=320), nullable=True))
    op.add_column("organizations", sa.Column("industry", sa.String(length=120), nullable=True))
    op.add_column("organizations", sa.Column("company_size", sa.String(length=64), nullable=True))
    op.add_column("organizations", sa.Column("country", sa.String(length=120), nullable=True))
    op.add_column("organizations", sa.Column("timezone", sa.String(length=64), nullable=True))
    op.add_column(
        "organizations", sa.Column("default_language", sa.String(length=32), nullable=True)
    )
    op.add_column("organizations", sa.Column("support_email", sa.String(length=320), nullable=True))
    op.add_column(
        "organizations", sa.Column("description", sa.String(length=1000), nullable=True)
    )

    op.create_table(
        "workspaces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=180), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=False),
        sa.Column("default_language", sa.String(length=32), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("default_support_settings", sa.JSON(), nullable=False),
        sa.Column("branding_config", sa.JSON(), nullable=False),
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
            name=op.f("fk_workspaces_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspaces")),
        sa.UniqueConstraint("organization_id", "slug", name="uq_workspaces_org_slug"),
    )
    op.create_index(
        op.f("ix_workspaces_organization_id"), "workspaces", ["organization_id"], unique=False
    )

    op.create_table(
        "organization_onboardings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("current_step", sa.String(length=64), nullable=False),
        sa.Column("completed_steps", sa.JSON(), nullable=False),
        sa.Column("step_payloads", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("started_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("last_updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("completed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
            ["completed_by_user_id"],
            ["users.id"],
            name=op.f("fk_organization_onboardings_completed_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["last_updated_by_user_id"],
            ["users.id"],
            name=op.f("fk_organization_onboardings_last_updated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_organization_onboardings_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["started_by_user_id"],
            ["users.id"],
            name=op.f("fk_organization_onboardings_started_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_onboardings")),
    )
    op.create_index(
        op.f("ix_organization_onboardings_organization_id"),
        "organization_onboardings",
        ["organization_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_organization_onboardings_status"),
        "organization_onboardings",
        ["status"],
        unique=False,
    )

    op.create_table(
        "team_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("role_ids", sa.JSON(), nullable=False),
        sa.Column("role_names", sa.JSON(), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("invited_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("accepted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivery_status", sa.String(length=32), nullable=True),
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
            ["accepted_by_user_id"],
            ["users.id"],
            name=op.f("fk_team_invitations_accepted_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["users.id"],
            name=op.f("fk_team_invitations_invited_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_team_invitations_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_team_invitations")),
    )
    op.create_index(op.f("ix_team_invitations_email"), "team_invitations", ["email"], unique=False)
    op.create_index(
        op.f("ix_team_invitations_organization_id"),
        "team_invitations",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_team_invitations_status"), "team_invitations", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_team_invitations_token_hash"), "team_invitations", ["token_hash"], unique=True
    )
    op.create_index(
        "uq_team_invitations_org_email_pending",
        "team_invitations",
        ["organization_id", "email"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
        sqlite_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "knowledge_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=True),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("mime_type", sa.String(length=120), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("storage_path", sa.String(length=500), nullable=True),
        sa.Column("content_hash", sa.String(length=128), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("source_metadata", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_knowledge_sources_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_knowledge_sources_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_knowledge_sources_workspace_id_workspaces"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_sources")),
    )
    op.create_index(
        op.f("ix_knowledge_sources_content_hash"),
        "knowledge_sources",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_sources_organization_id"),
        "knowledge_sources",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_sources_source_type"), "knowledge_sources", ["source_type"], unique=False
    )
    op.create_index(
        op.f("ix_knowledge_sources_status"), "knowledge_sources", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_knowledge_sources_workspace_id"),
        "knowledge_sources",
        ["workspace_id"],
        unique=False,
    )

    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=128), nullable=False),
        sa.Column("token_estimate", sa.Integer(), nullable=False),
        sa.Column("doc_metadata", sa.JSON(), nullable=False),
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
            name=op.f("fk_knowledge_documents_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["knowledge_sources.id"],
            name=op.f("fk_knowledge_documents_source_id_knowledge_sources"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_documents")),
    )
    op.create_index(
        op.f("ix_knowledge_documents_content_hash"),
        "knowledge_documents",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_documents_organization_id"),
        "knowledge_documents",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_documents_source_id"), "knowledge_documents", ["source_id"], unique=False
    )

    op.create_table(
        "ai_agent_configs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("agent_name", sa.String(length=120), nullable=False),
        sa.Column("agent_description", sa.String(length=600), nullable=False),
        sa.Column("welcome_message", sa.Text(), nullable=False),
        sa.Column("tone", sa.String(length=32), nullable=False),
        sa.Column("supported_language", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("selected_source_ids", sa.JSON(), nullable=False),
        sa.Column("response_behavior", sa.String(length=40), nullable=False),
        sa.Column("insufficient_evidence_behavior", sa.String(length=40), nullable=False),
        sa.Column("fallback_message", sa.Text(), nullable=False),
        sa.Column("human_escalation_enabled", sa.Boolean(), nullable=False),
        sa.Column("escalation_trigger_mode", sa.String(length=40), nullable=False),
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
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_ai_agent_configs_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_agent_configs_updated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_agent_configs")),
    )
    op.create_index(
        op.f("ix_ai_agent_configs_organization_id"),
        "ai_agent_configs",
        ["organization_id"],
        unique=True,
    )

    op.create_table(
        "human_support_configs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("support_mode", sa.String(length=40), nullable=False),
        sa.Column("human_support_enabled", sa.Boolean(), nullable=False),
        sa.Column("availability_status", sa.String(length=40), nullable=False),
        sa.Column("support_email", sa.String(length=320), nullable=True),
        sa.Column("contact_instructions", sa.String(length=600), nullable=False),
        sa.Column("default_escalation_message", sa.Text(), nullable=False),
        sa.Column("escalation_triggers", sa.JSON(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("business_hours", sa.JSON(), nullable=False),
        sa.Column("assignment_mode", sa.String(length=40), nullable=False),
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
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_human_support_configs_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name=op.f("fk_human_support_configs_updated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_human_support_configs")),
    )
    op.create_index(
        op.f("ix_human_support_configs_organization_id"),
        "human_support_configs",
        ["organization_id"],
        unique=True,
    )

    op.create_table(
        "widget_configs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("public_widget_key", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("primary_color", sa.String(length=16), nullable=False),
        sa.Column("launcher_position", sa.String(length=24), nullable=False),
        sa.Column("greeting_message", sa.String(length=500), nullable=False),
        sa.Column("assistant_avatar_initial", sa.String(length=4), nullable=False),
        sa.Column("appearance", sa.String(length=16), nullable=False),
        sa.Column("welcome_suggestions", sa.JSON(), nullable=False),
        sa.Column("language", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("allowed_domains", sa.JSON(), nullable=False),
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
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_widget_configs_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name=op.f("fk_widget_configs_updated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_widget_configs")),
    )
    op.create_index(
        op.f("ix_widget_configs_organization_id"),
        "widget_configs",
        ["organization_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_widget_configs_public_widget_key"),
        "widget_configs",
        ["public_widget_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_widget_configs_public_widget_key"), table_name="widget_configs")
    op.drop_index(op.f("ix_widget_configs_organization_id"), table_name="widget_configs")
    op.drop_table("widget_configs")

    op.drop_index(
        op.f("ix_human_support_configs_organization_id"), table_name="human_support_configs"
    )
    op.drop_table("human_support_configs")

    op.drop_index(op.f("ix_ai_agent_configs_organization_id"), table_name="ai_agent_configs")
    op.drop_table("ai_agent_configs")

    op.drop_index(op.f("ix_knowledge_documents_source_id"), table_name="knowledge_documents")
    op.drop_index(op.f("ix_knowledge_documents_organization_id"), table_name="knowledge_documents")
    op.drop_index(op.f("ix_knowledge_documents_content_hash"), table_name="knowledge_documents")
    op.drop_table("knowledge_documents")

    op.drop_index(op.f("ix_knowledge_sources_workspace_id"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_status"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_source_type"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_organization_id"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_content_hash"), table_name="knowledge_sources")
    op.drop_table("knowledge_sources")

    op.drop_index("uq_team_invitations_org_email_pending", table_name="team_invitations")
    op.drop_index(op.f("ix_team_invitations_token_hash"), table_name="team_invitations")
    op.drop_index(op.f("ix_team_invitations_status"), table_name="team_invitations")
    op.drop_index(op.f("ix_team_invitations_organization_id"), table_name="team_invitations")
    op.drop_index(op.f("ix_team_invitations_email"), table_name="team_invitations")
    op.drop_table("team_invitations")

    op.drop_index(
        op.f("ix_organization_onboardings_status"), table_name="organization_onboardings"
    )
    op.drop_index(
        op.f("ix_organization_onboardings_organization_id"),
        table_name="organization_onboardings",
    )
    op.drop_table("organization_onboardings")

    op.drop_index(op.f("ix_workspaces_organization_id"), table_name="workspaces")
    op.drop_table("workspaces")

    op.drop_column("organizations", "description")
    op.drop_column("organizations", "support_email")
    op.drop_column("organizations", "default_language")
    op.drop_column("organizations", "timezone")
    op.drop_column("organizations", "country")
    op.drop_column("organizations", "company_size")
    op.drop_column("organizations", "industry")
    op.drop_column("organizations", "website_url")
