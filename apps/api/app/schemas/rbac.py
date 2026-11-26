"""Pydantic schemas for enterprise RBAC, memberships, policies, audits, and platform domain."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9_-]+")
_VALID_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,78}[a-z0-9]?$")


def _dedupe_preserving_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in values:
        cleaned = raw.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def _dedupe_uuids(values: list[UUID]) -> list[UUID]:
    seen: set[UUID] = set()
    result: list[UUID] = []
    for item in values:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


class PermissionDefinitionResponse(BaseModel):
    """Canonical organization permission metadata with actor delegation hint."""

    id: UUID | None = None
    key: str
    resource: str
    action: str
    access_level: Literal["read", "write", "manage"]
    description: str
    delegatable: bool = False


class PermissionCatalogResponse(BaseModel):
    """Full organization permission catalog grouped by ordered categories."""

    permissions: list[PermissionDefinitionResponse]
    categories: list[str]


class RoleSummaryResponse(BaseModel):
    """System role template or organization custom role summary."""

    id: UUID
    organization_id: UUID | None = None
    slug: str
    name: str
    description: str
    is_system: bool
    permission_count: int
    member_count: int
    delegatable: bool
    can_edit: bool
    can_delete: bool
    permissions: list[str]


class RoleDetailResponse(RoleSummaryResponse):
    """Detailed role view including resolved permission definitions."""

    permission_details: list[PermissionDefinitionResponse]
    created_at: datetime | None = None
    updated_at: datetime | None = None


class RolesListResponse(BaseModel):
    """Roles visible to an organization along with actor effective permissions."""

    roles: list[RoleSummaryResponse]
    actor_permissions: list[str]


class CreateCustomRoleRequest(BaseModel):
    """Create a custom organization-scoped RBAC role."""

    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=80)
    description: str = Field(default="", max_length=500)
    permissions: list[str] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Role name must be at least 2 characters.")
        return cleaned

    @field_validator("slug")
    @classmethod
    def _clean_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not cleaned:
            return None
        if not _VALID_SLUG_RE.match(cleaned):
            raise ValueError(
                "Role slug may only contain lowercase letters, numbers, hyphens, and underscores."
            )
        return cleaned

    @field_validator("description")
    @classmethod
    def _clean_description(cls, value: str) -> str:
        return value.strip()

    @field_validator("permissions")
    @classmethod
    def _clean_permissions(cls, value: list[str]) -> list[str]:
        deduped = _dedupe_preserving_order(value)
        if not deduped:
            raise ValueError("Select at least one permission for the custom role.")
        return deduped


def slugify_role_name(name: str) -> str:
    """Derive a clean slug from a custom role display name."""
    candidate = _SLUG_CLEAN_RE.sub("_", name.strip().lower()).strip("_-")
    if len(candidate) < 2:
        candidate = f"custom_{candidate or 'role'}"
    return candidate[:80]


class UpdateCustomRoleRequest(BaseModel):
    """Update a custom organization-scoped RBAC role."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    permissions: list[str] | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Role name must be at least 2 characters.")
        return cleaned

    @field_validator("description")
    @classmethod
    def _clean_description(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("permissions")
    @classmethod
    def _clean_permissions(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        deduped = _dedupe_preserving_order(value)
        if not deduped:
            raise ValueError("A custom role must retain at least one permission.")
        return deduped


class AssignedRoleBadge(BaseModel):
    """Role attached to an organization membership."""

    id: UUID
    slug: str
    name: str
    is_system: bool
    assigned_at: datetime | None = None


class OrganizationMemberResponse(BaseModel):
    """Organization member summary with multi-role assignments and permissions."""

    membership_id: UUID
    user_id: UUID
    full_name: str
    email: str
    user_status: str
    membership_status: str
    is_email_verified: bool
    is_default: bool
    roles: list[AssignedRoleBadge]
    effective_permissions: list[str]
    created_at: datetime
    updated_at: datetime


class OrganizationMembersListResponse(BaseModel):
    """Organization membership directory."""

    organization_id: UUID
    organization_name: str
    members: list[OrganizationMemberResponse]
    total: int
    delegatable_role_ids: list[UUID]


class AssignMemberRolesRequest(BaseModel):
    """Replace the set of roles assigned to an organization member."""

    role_ids: list[UUID] = Field(min_length=1)

    @field_validator("role_ids")
    @classmethod
    def _clean_role_ids(cls, value: list[UUID]) -> list[UUID]:
        deduped = _dedupe_uuids(value)
        if not deduped:
            raise ValueError("Select at least one role.")
        return deduped


class AddMemberRolesRequest(BaseModel):
    """Add one or more roles to an existing organization member."""

    role_ids: list[UUID] = Field(min_length=1)

    @field_validator("role_ids")
    @classmethod
    def _clean_role_ids(cls, value: list[UUID]) -> list[UUID]:
        deduped = _dedupe_uuids(value)
        if not deduped:
            raise ValueError("Provide at least one role ID.")
        return deduped


class UpdateMemberStatusRequest(BaseModel):
    """Activate or suspend an organization membership."""

    status: Literal["active", "suspended"]


class ResourceAccessCheckRequest(BaseModel):
    """Request payload to evaluate tenant + resource-level access control."""

    resource_type: str = Field(min_length=2, max_length=60)
    action: str = Field(min_length=2, max_length=60)
    organization_id: UUID | None = None
    resource_id: UUID | None = None
    assigned_user_ids: list[UUID] = Field(default_factory=list)
    owner_user_id: UUID | None = None
    team_ids: list[UUID] = Field(default_factory=list)


class ResourceAccessCheckResponse(BaseModel):
    """Decision output from the backend authorization engine."""

    allowed: bool
    reason: str
    matched_policy_id: UUID | None = None
    required_permission: str | None = None


class CreateResourceAccessPolicyRequest(BaseModel):
    """Create a tenant-scoped allow or deny resource access policy."""

    resource_type: str = Field(min_length=2, max_length=60)
    action: str = Field(min_length=2, max_length=60)
    effect: Literal["allow", "deny"] = "allow"
    scope: Literal["assigned", "owned", "organization", "specific_resource"] = "assigned"
    subject_type: Literal["membership", "role", "user"]
    subject_id: UUID
    conditions: dict[str, Any] | None = None


class ResourceAccessPolicyResponse(BaseModel):
    """Saved tenant resource access policy."""

    id: UUID
    organization_id: UUID
    resource_type: str
    action: str
    effect: str
    scope: str
    subject_type: str
    subject_id: UUID
    conditions: dict[str, Any] | None = None
    is_active: bool
    created_at: datetime


class RbacAuditEventResponse(BaseModel):
    """Immutable organization RBAC audit event record."""

    id: UUID
    organization_id: UUID
    actor_user_id: UUID | None = None
    action: str
    target_type: str
    target_id: UUID | None = None
    request_id: str | None = None
    event_metadata: dict[str, Any] | None = None
    created_at: datetime


class RbacAuditLogsListResponse(BaseModel):
    """Paginated/bounded list of organization RBAC audit events."""

    events: list[RbacAuditEventResponse]
    total: int


class PlatformPermissionResponse(BaseModel):
    """Canonical isolated platform permission definition."""

    key: str
    resource: str
    action: str
    description: str


class PlatformRoleSummary(BaseModel):
    """Isolated platform role definition."""

    id: UUID
    slug: str
    name: str
    description: str
    permissions: list[str]


class PlatformRoleAssignmentRequest(BaseModel):
    """Provision a platform role to a user with explicit justification."""

    user_id: UUID
    platform_role_slug: str = Field(default="super_admin", min_length=2, max_length=80)
    justification: str = Field(min_length=5, max_length=500)
    expires_at: datetime | None = None


class PlatformRoleAssignmentResponse(BaseModel):
    """Active or historical platform role grant."""

    id: UUID
    user_id: UUID
    platform_role_slug: str
    granted_by_user_id: UUID | None = None
    justification: str | None = None
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime


class PlatformAuditEventResponse(BaseModel):
    """Immutable isolated platform authorization audit log entry."""

    id: UUID
    actor_user_id: UUID | None = None
    action: str
    target_type: str
    target_id: UUID | None = None
    organization_id: UUID | None = None
    justification: str | None = None
    request_id: str | None = None
    event_metadata: dict[str, Any] | None = None
    created_at: datetime


class PlatformAuditLogsListResponse(BaseModel):
    """List of isolated platform audit trail entries."""

    events: list[PlatformAuditEventResponse]
    total: int
