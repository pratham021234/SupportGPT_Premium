"""Centralized, default-deny backend RBAC and resource-level authorization engine."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import ALL_ORG_PERMISSION_KEYS, ALL_PLATFORM_PERMISSION_KEYS
from app.core.security import TenantContext
from app.models.organization_membership import OrganizationMembership
from app.models.platform_rbac import PlatformRoleAssignment
from app.models.resource_access_policy import ResourceAccessPolicy
from app.models.role import Role
from app.repositories.rbac_repository import RbacRepository


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


@dataclass(frozen=True, slots=True)
class ResourceContext:
    """Target resource attributes evaluated during fine-grained authorization checks."""

    organization_id: UUID
    resource_type: str
    action: str
    resource_id: UUID | None = None
    owner_user_id: UUID | None = None
    assigned_user_ids: frozenset[UUID] = frozenset()
    team_ids: frozenset[UUID] = frozenset()


@dataclass(frozen=True, slots=True)
class AccessDecision:
    """Auditable authorization evaluation result (default deny)."""

    allowed: bool
    reason: str
    matched_policy_id: UUID | None = None
    required_permission: str | None = None


class AuthorizationService:
    """Authoritative backend policy evaluator for organization and platform access."""

    def __init__(self, session: AsyncSession | None = None) -> None:
        self._session = session

    @staticmethod
    def resolve_organization_roles(membership: OrganizationMembership | None) -> list[Role]:
        """Return valid organization roles bound strictly to the membership's organization."""
        if membership is None or membership.status != "active":
            return []
        if membership.organization is not None and membership.organization.status != "active":
            return []

        roles: list[Role] = []
        for assignment in membership.role_assignments:
            role = assignment.role
            if role is None:
                continue
            if role.organization_id is None or role.organization_id == membership.organization_id:
                roles.append(role)
        return roles

    @classmethod
    def resolve_organization_permissions(
        cls,
        membership: OrganizationMembership | None,
    ) -> frozenset[str]:
        """Aggregate unique valid organization permissions across all assigned roles."""
        roles = cls.resolve_organization_roles(membership)
        if not roles:
            return frozenset()
        granted: set[str] = set()
        for role in roles:
            for rp in role.role_permissions:
                if rp.permission is not None and rp.permission.key in ALL_ORG_PERMISSION_KEYS:
                    granted.add(rp.permission.key)
        return frozenset(granted)

    @staticmethod
    def resolve_platform_permissions(
        assignments: Sequence[PlatformRoleAssignment],
    ) -> tuple[list[str], frozenset[str]]:
        """Resolve active, unexpired isolated platform roles and permissions."""
        now = datetime.now(UTC)
        role_slugs: set[str] = set()
        perms: set[str] = set()
        for assignment in assignments:
            if assignment.revoked_at is not None:
                continue
            if assignment.expires_at is not None and _ensure_utc(assignment.expires_at) <= now:
                continue
            role = assignment.platform_role
            if role is None:
                continue
            role_slugs.add(role.slug)
            for prp in role.role_permissions:
                if (
                    prp.platform_permission is not None
                    and prp.platform_permission.key in ALL_PLATFORM_PERMISSION_KEYS
                ):
                    perms.add(prp.platform_permission.key)
        return sorted(role_slugs), frozenset(perms)

    @staticmethod
    def has_permission(permissions: Collection[str], permission: str) -> bool:
        return permission in permissions

    @staticmethod
    def has_any_permission(permissions: Collection[str], required: Iterable[str]) -> bool:
        perm_set = frozenset(permissions)
        return any(req in perm_set for req in required)

    @staticmethod
    def has_all_permissions(permissions: Collection[str], required: Iterable[str]) -> bool:
        perm_set = frozenset(permissions)
        return all(req in perm_set for req in required)

    @staticmethod
    def can_delegate_permissions(
        actor_permissions: Collection[str],
        requested_permissions: Iterable[str],
    ) -> bool:
        """Return True iff every requested permission is a valid org perm held by the actor."""
        requested = frozenset(requested_permissions)
        if not requested.issubset(ALL_ORG_PERMISSION_KEYS):
            return False
        return requested.issubset(frozenset(actor_permissions))

    @classmethod
    def role_permission_keys(cls, role: Role) -> frozenset[str]:
        return frozenset(
            rp.permission.key
            for rp in role.role_permissions
            if rp.permission is not None and rp.permission.key in ALL_ORG_PERMISSION_KEYS
        )

    @classmethod
    def can_assign_role(cls, actor_permissions: Collection[str], role: Role) -> bool:
        """Prevent privilege escalation by requiring actor to hold all role permissions."""
        role_perms = cls.role_permission_keys(role)
        return role_perms.issubset(frozenset(actor_permissions))

    @staticmethod
    def _policy_matches_subject(
        policy: ResourceAccessPolicy,
        *,
        actor_user_id: UUID,
        membership_id: UUID,
        actor_role_ids: set[UUID],
    ) -> bool:
        if policy.subject_type == "user":
            return policy.subject_id == actor_user_id
        if policy.subject_type == "membership":
            return policy.subject_id == membership_id
        if policy.subject_type == "role":
            return policy.subject_id in actor_role_ids
        return False

    @staticmethod
    def _policy_matches_scope(
        policy: ResourceAccessPolicy,
        *,
        actor_user_id: UUID,
        resource: ResourceContext,
    ) -> bool:
        if (
            policy.conditions
            and "resource_id" in policy.conditions
            and (
                resource.resource_id is None
                or str(policy.conditions["resource_id"]) != str(resource.resource_id)
            )
        ):
            return False

        if policy.scope == "organization":
            return True
        if policy.scope == "assigned":
            return actor_user_id in resource.assigned_user_ids
        if policy.scope == "owned":
            return resource.owner_user_id == actor_user_id
        if policy.scope == "specific_resource":
            if resource.resource_id is None or not policy.conditions:
                return False
            return str(policy.conditions.get("resource_id")) == str(resource.resource_id)
        return False

    async def evaluate_resource_access(
        self,
        *,
        actor_user_id: UUID,
        actor_membership: OrganizationMembership | None,
        tenant: TenantContext | None,
        resource: ResourceContext,
    ) -> AccessDecision:
        """Evaluate tenant membership, explicit resource policies, and scoped permissions."""
        if (
            tenant is None
            or actor_membership is None
            or tenant.organization_id != resource.organization_id
            or actor_membership.organization_id != resource.organization_id
        ):
            return AccessDecision(
                allowed=False,
                reason="Cross-tenant or missing organization membership denied.",
            )

        if actor_membership.status != "active" or (
            actor_membership.organization is not None
            and actor_membership.organization.status != "active"
        ):
            return AccessDecision(
                allowed=False,
                reason="Organization membership or workspace is inactive.",
            )

        actor_roles = self.resolve_organization_roles(actor_membership)
        actor_role_ids = {r.id for r in actor_roles}
        perms = self.resolve_organization_permissions(actor_membership)
        required_perm = f"{resource.resource_type}.{resource.action}"

        matching_allows: list[ResourceAccessPolicy] = []
        if self._session is not None:
            policies = await RbacRepository(self._session).list_active_policies(
                resource.organization_id,
                resource_type=resource.resource_type,
                action=resource.action,
            )
            for policy in policies:
                if not self._policy_matches_subject(
                    policy,
                    actor_user_id=actor_user_id,
                    membership_id=actor_membership.id,
                    actor_role_ids=actor_role_ids,
                ):
                    continue
                if not self._policy_matches_scope(
                    policy,
                    actor_user_id=actor_user_id,
                    resource=resource,
                ):
                    continue
                if policy.effect == "deny":
                    return AccessDecision(
                        allowed=False,
                        reason="Denied by explicit resource access policy.",
                        matched_policy_id=policy.id,
                        required_permission=required_perm,
                    )
                if policy.effect == "allow":
                    matching_allows.append(policy)

        if resource.resource_type in {"conversations", "tickets"}:
            return self._evaluate_scoped_support_access(
                resource_prefix=resource.resource_type,
                actor_user_id=actor_user_id,
                perms=perms,
                resource=resource,
                matching_allows=matching_allows,
                required_perm=required_perm,
            )

        if required_perm in perms:
            return AccessDecision(
                allowed=True,
                reason=f"Authorized via permission {required_perm}.",
                required_permission=required_perm,
            )

        if matching_allows:
            return AccessDecision(
                allowed=True,
                reason="Authorized via explicit resource access policy.",
                matched_policy_id=matching_allows[0].id,
                required_permission=required_perm,
            )

        return AccessDecision(
            allowed=False,
            reason=f"Missing required permission {required_perm}.",
            required_permission=required_perm,
        )

    @staticmethod
    def _evaluate_scoped_support_access(
        *,
        resource_prefix: str,
        actor_user_id: UUID,
        perms: frozenset[str],
        resource: ResourceContext,
        matching_allows: list[ResourceAccessPolicy],
        required_perm: str,
    ) -> AccessDecision:
        is_assigned_or_owned = (
            actor_user_id in resource.assigned_user_ids or resource.owner_user_id == actor_user_id
        )
        read_all_perm = f"{resource_prefix}.read_all"
        read_assigned_perm = f"{resource_prefix}.read_assigned"
        read_base_perm = f"{resource_prefix}.read"

        if resource.action in {"read", "read_all", "read_assigned"}:
            if read_all_perm in perms:
                return AccessDecision(
                    allowed=True,
                    reason=f"Authorized via {read_all_perm}.",
                    required_permission=read_all_perm,
                )
            if resource.action == "read_all":
                return AccessDecision(
                    allowed=False,
                    reason=f"Missing required permission {read_all_perm}.",
                    required_permission=read_all_perm,
                )
            if read_base_perm in perms or read_assigned_perm in perms:
                if is_assigned_or_owned:
                    return AccessDecision(
                        allowed=True,
                        reason=f"Authorized for assigned or owned {resource_prefix} record.",
                        required_permission=read_assigned_perm,
                    )
                if matching_allows:
                    return AccessDecision(
                        allowed=True,
                        reason="Authorized via explicit resource access policy.",
                        matched_policy_id=matching_allows[0].id,
                        required_permission=required_perm,
                    )
                return AccessDecision(
                    allowed=False,
                    reason=f"{resource_prefix.capitalize()} record is not assigned to the actor.",
                    required_permission=read_all_perm,
                )

        if required_perm in perms:
            if resource.resource_id is None:
                return AccessDecision(
                    allowed=True,
                    reason=f"Authorized via permission {required_perm}.",
                    required_permission=required_perm,
                )
            if read_all_perm in perms or is_assigned_or_owned:
                return AccessDecision(
                    allowed=True,
                    reason=f"Authorized via permission {required_perm}.",
                    required_permission=required_perm,
                )
            if matching_allows:
                return AccessDecision(
                    allowed=True,
                    reason="Authorized via explicit resource access policy.",
                    matched_policy_id=matching_allows[0].id,
                    required_permission=required_perm,
                )
            return AccessDecision(
                allowed=False,
                reason=f"Action requires assignment or {read_all_perm}.",
                required_permission=read_all_perm,
            )

        if matching_allows:
            return AccessDecision(
                allowed=True,
                reason="Authorized via explicit resource access policy.",
                matched_policy_id=matching_allows[0].id,
                required_permission=required_perm,
            )

        return AccessDecision(
            allowed=False,
            reason=f"Missing required permission {required_perm}.",
            required_permission=required_perm,
        )
