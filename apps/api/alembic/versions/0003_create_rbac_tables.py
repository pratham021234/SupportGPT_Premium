"""create RBAC roles, permissions, assignments, policies, platform RBAC, and audit tables

Revision ID: 0003_rbac_tables
Revises: 0002_auth_tables
Create Date: 2026-11-26 23:28:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core.rbac import (
    ORGANIZATION_PERMISSIONS,
    OWNER_ROLE_SLUG,
    PLATFORM_PERMISSIONS,
    PLATFORM_ROLE_TEMPLATES,
    SYSTEM_ROLE_TEMPLATES,
    deterministic_rbac_id,
)

revision: str = "0003_rbac_tables"
down_revision: str | Sequence[str] | None = "0002_auth_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    permissions_table = op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("resource", sa.String(length=60), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("access_level", sa.String(length=24), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_permissions")),
    )
    op.create_index(op.f("ix_permissions_key"), "permissions", ["key"], unique=True)
    op.create_index(op.f("ix_permissions_resource"), "permissions", ["resource"], unique=False)

    roles_table = op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=True),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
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
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_roles_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_roles_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            name=op.f("fk_roles_updated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("organization_id", "slug", name="uq_roles_org_slug"),
    )
    op.create_index(op.f("ix_roles_organization_id"), "roles", ["organization_id"], unique=False)
    op.create_index(op.f("ix_roles_slug"), "roles", ["slug"], unique=False)
    op.create_index(
        "uq_roles_system_slug",
        "roles",
        ["slug"],
        unique=True,
        postgresql_where=sa.text("organization_id IS NULL"),
    )

    role_permissions_table = op.create_table(
        "role_permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permissions.id"],
            name=op.f("fk_role_permissions_permission_id_permissions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name=op.f("fk_role_permissions_role_id_roles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_role_permissions")),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_role_perm"),
    )
    op.create_index(
        op.f("ix_role_permissions_permission_id"),
        "role_permissions",
        ["permission_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_role_permissions_role_id"), "role_permissions", ["role_id"], unique=False
    )

    op.create_table(
        "user_role_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("membership_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_by_user_id", sa.Uuid(), nullable=True),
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
            ["assigned_by_user_id"],
            ["users.id"],
            name=op.f("fk_user_role_assignments_assigned_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["membership_id"],
            ["organization_memberships.id"],
            name=op.f("fk_user_role_assignments_membership_id_organization_memberships"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name=op.f("fk_user_role_assignments_role_id_roles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_role_assignments")),
        sa.UniqueConstraint(
            "membership_id",
            "role_id",
            name="uq_user_role_assignments_membership_role",
        ),
    )
    op.create_index(
        op.f("ix_user_role_assignments_membership_id"),
        "user_role_assignments",
        ["membership_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_role_assignments_role_id"),
        "user_role_assignments",
        ["role_id"],
        unique=False,
    )

    op.create_table(
        "resource_access_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("resource_type", sa.String(length=60), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("effect", sa.String(length=16), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("subject_type", sa.String(length=24), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("conditions", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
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
            name=op.f("fk_resource_access_policies_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_resource_access_policies_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_resource_access_policies")),
    )
    op.create_index(
        op.f("ix_resource_access_policies_organization_id"),
        "resource_access_policies",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_resource_access_policies_resource_type"),
        "resource_access_policies",
        ["resource_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_resource_access_policies_subject_id"),
        "resource_access_policies",
        ["subject_id"],
        unique=False,
    )

    platform_permissions_table = op.create_table(
        "platform_permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("resource", sa.String(length=60), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_permissions")),
    )
    op.create_index(
        op.f("ix_platform_permissions_key"), "platform_permissions", ["key"], unique=True
    )
    op.create_index(
        op.f("ix_platform_permissions_resource"),
        "platform_permissions",
        ["resource"],
        unique=False,
    )

    platform_roles_table = op.create_table(
        "platform_roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_roles")),
    )
    op.create_index(op.f("ix_platform_roles_slug"), "platform_roles", ["slug"], unique=True)

    platform_role_permissions_table = op.create_table(
        "platform_role_permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("platform_role_id", sa.Uuid(), nullable=False),
        sa.Column("platform_permission_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["platform_permission_id"],
            ["platform_permissions.id"],
            name=op.f("fk_platform_role_permissions_platform_permission_id_platform_permissions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["platform_role_id"],
            ["platform_roles.id"],
            name=op.f("fk_platform_role_permissions_platform_role_id_platform_roles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_role_permissions")),
        sa.UniqueConstraint(
            "platform_role_id",
            "platform_permission_id",
            name="uq_platform_role_perms",
        ),
    )
    op.create_index(
        op.f("ix_platform_role_permissions_platform_permission_id"),
        "platform_role_permissions",
        ["platform_permission_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_platform_role_permissions_platform_role_id"),
        "platform_role_permissions",
        ["platform_role_id"],
        unique=False,
    )

    op.create_table(
        "platform_role_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("platform_role_id", sa.Uuid(), nullable=False),
        sa.Column("granted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("justification", sa.String(length=500), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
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
            ["granted_by_user_id"],
            ["users.id"],
            name=op.f("fk_platform_role_assignments_granted_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["platform_role_id"],
            ["platform_roles.id"],
            name=op.f("fk_platform_role_assignments_platform_role_id_platform_roles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_platform_role_assignments_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_role_assignments")),
        sa.UniqueConstraint(
            "user_id",
            "platform_role_id",
            name="uq_platform_role_assignments_user_role",
        ),
    )
    op.create_index(
        op.f("ix_platform_role_assignments_platform_role_id"),
        "platform_role_assignments",
        ["platform_role_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_platform_role_assignments_user_id"),
        "platform_role_assignments",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "rbac_audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("target_type", sa.String(length=60), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.Column("event_metadata", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_rbac_audit_events_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_rbac_audit_events_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rbac_audit_events")),
    )
    op.create_index(op.f("ix_rbac_audit_events_action"), "rbac_audit_events", ["action"], unique=False)
    op.create_index(
        op.f("ix_rbac_audit_events_actor_user_id"),
        "rbac_audit_events",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_rbac_audit_events_created_at"), "rbac_audit_events", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_rbac_audit_events_organization_id"),
        "rbac_audit_events",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_rbac_audit_events_target_id"), "rbac_audit_events", ["target_id"], unique=False
    )

    op.create_table(
        "platform_audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("target_type", sa.String(length=60), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("organization_id", sa.Uuid(), nullable=True),
        sa.Column("justification", sa.String(length=500), nullable=True),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.Column("event_metadata", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_platform_audit_events_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_platform_audit_events_organization_id_organizations"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_audit_events")),
    )
    op.create_index(
        op.f("ix_platform_audit_events_action"), "platform_audit_events", ["action"], unique=False
    )
    op.create_index(
        op.f("ix_platform_audit_events_actor_user_id"),
        "platform_audit_events",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_platform_audit_events_created_at"),
        "platform_audit_events",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_platform_audit_events_organization_id"),
        "platform_audit_events",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_platform_audit_events_target_id"),
        "platform_audit_events",
        ["target_id"],
        unique=False,
    )

    # Seed canonical permissions, system templates, and platform RBAC registry
    op.bulk_insert(
        permissions_table,
        [
            {
                "id": deterministic_rbac_id("perm", p.key),
                "key": p.key,
                "resource": p.resource,
                "action": p.action,
                "access_level": p.access_level,
                "description": p.description,
            }
            for p in ORGANIZATION_PERMISSIONS
        ],
    )
    op.bulk_insert(
        roles_table,
        [
            {
                "id": deterministic_rbac_id("role", r.slug),
                "organization_id": None,
                "slug": r.slug,
                "name": r.name,
                "description": r.description,
                "is_system": True,
                "created_by_user_id": None,
                "updated_by_user_id": None,
            }
            for r in SYSTEM_ROLE_TEMPLATES
        ],
    )
    op.bulk_insert(
        role_permissions_table,
        [
            {
                "id": deterministic_rbac_id("role_perm", f"{r.slug}:{perm_key}"),
                "role_id": deterministic_rbac_id("role", r.slug),
                "permission_id": deterministic_rbac_id("perm", perm_key),
            }
            for r in SYSTEM_ROLE_TEMPLATES
            for perm_key in sorted(r.permissions)
        ],
    )
    op.bulk_insert(
        platform_permissions_table,
        [
            {
                "id": deterministic_rbac_id("plat_perm", p.key),
                "key": p.key,
                "resource": p.resource,
                "action": p.action,
                "description": p.description,
            }
            for p in PLATFORM_PERMISSIONS
        ],
    )
    op.bulk_insert(
        platform_roles_table,
        [
            {
                "id": deterministic_rbac_id("plat_role", pr.slug),
                "slug": pr.slug,
                "name": pr.name,
                "description": pr.description,
                "is_system": True,
            }
            for pr in PLATFORM_ROLE_TEMPLATES
        ],
    )
    op.bulk_insert(
        platform_role_permissions_table,
        [
            {
                "id": deterministic_rbac_id("plat_role_perm", f"{pr.slug}:{perm_key}"),
                "platform_role_id": deterministic_rbac_id("plat_role", pr.slug),
                "platform_permission_id": deterministic_rbac_id("plat_perm", perm_key),
            }
            for pr in PLATFORM_ROLE_TEMPLATES
            for perm_key in sorted(pr.permissions)
        ],
    )

    # Safely backfill any pre-existing owner memberships created in Prompt 2
    owner_role_id = str(deterministic_rbac_id("role", OWNER_ROLE_SLUG))
    op.execute(
        sa.text(
            f"""
            INSERT INTO user_role_assignments (id, membership_id, role_id, assigned_by_user_id)
            SELECT om.id, om.id, CAST('{owner_role_id}' AS UUID), om.user_id
            FROM organization_memberships om
            WHERE om.role = 'owner'
              AND NOT EXISTS (
                  SELECT 1 FROM user_role_assignments ura
                  WHERE ura.membership_id = om.id
                    AND ura.role_id = CAST('{owner_role_id}' AS UUID)
              )
            """
        )
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_platform_audit_events_target_id"), table_name="platform_audit_events")
    op.drop_index(
        op.f("ix_platform_audit_events_organization_id"), table_name="platform_audit_events"
    )
    op.drop_index(op.f("ix_platform_audit_events_created_at"), table_name="platform_audit_events")
    op.drop_index(
        op.f("ix_platform_audit_events_actor_user_id"), table_name="platform_audit_events"
    )
    op.drop_index(op.f("ix_platform_audit_events_action"), table_name="platform_audit_events")
    op.drop_table("platform_audit_events")

    op.drop_index(op.f("ix_rbac_audit_events_target_id"), table_name="rbac_audit_events")
    op.drop_index(op.f("ix_rbac_audit_events_organization_id"), table_name="rbac_audit_events")
    op.drop_index(op.f("ix_rbac_audit_events_created_at"), table_name="rbac_audit_events")
    op.drop_index(op.f("ix_rbac_audit_events_actor_user_id"), table_name="rbac_audit_events")
    op.drop_index(op.f("ix_rbac_audit_events_action"), table_name="rbac_audit_events")
    op.drop_table("rbac_audit_events")

    op.drop_index(
        op.f("ix_platform_role_assignments_user_id"), table_name="platform_role_assignments"
    )
    op.drop_index(
        op.f("ix_platform_role_assignments_platform_role_id"),
        table_name="platform_role_assignments",
    )
    op.drop_table("platform_role_assignments")

    op.drop_index(
        op.f("ix_platform_role_permissions_platform_role_id"),
        table_name="platform_role_permissions",
    )
    op.drop_index(
        op.f("ix_platform_role_permissions_platform_permission_id"),
        table_name="platform_role_permissions",
    )
    op.drop_table("platform_role_permissions")

    op.drop_index(op.f("ix_platform_roles_slug"), table_name="platform_roles")
    op.drop_table("platform_roles")

    op.drop_index(op.f("ix_platform_permissions_resource"), table_name="platform_permissions")
    op.drop_index(op.f("ix_platform_permissions_key"), table_name="platform_permissions")
    op.drop_table("platform_permissions")

    op.drop_index(
        op.f("ix_resource_access_policies_subject_id"), table_name="resource_access_policies"
    )
    op.drop_index(
        op.f("ix_resource_access_policies_resource_type"), table_name="resource_access_policies"
    )
    op.drop_index(
        op.f("ix_resource_access_policies_organization_id"),
        table_name="resource_access_policies",
    )
    op.drop_table("resource_access_policies")

    op.drop_index(op.f("ix_user_role_assignments_role_id"), table_name="user_role_assignments")
    op.drop_index(
        op.f("ix_user_role_assignments_membership_id"), table_name="user_role_assignments"
    )
    op.drop_table("user_role_assignments")

    op.drop_index(op.f("ix_role_permissions_role_id"), table_name="role_permissions")
    op.drop_index(op.f("ix_role_permissions_permission_id"), table_name="role_permissions")
    op.drop_table("role_permissions")

    op.drop_index("uq_roles_system_slug", table_name="roles")
    op.drop_index(op.f("ix_roles_slug"), table_name="roles")
    op.drop_index(op.f("ix_roles_organization_id"), table_name="roles")
    op.drop_table("roles")

    op.drop_index(op.f("ix_permissions_resource"), table_name="permissions")
    op.drop_index(op.f("ix_permissions_key"), table_name="permissions")
    op.drop_table("permissions")
