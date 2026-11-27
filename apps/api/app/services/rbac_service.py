"""Organization RBAC service and isolated Platform RBAC service."""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, AuthorizationError, ConflictError
from app.core.rbac import (
    ALL_ORG_PERMISSION_KEYS,
    ORGANIZATION_PERMISSIONS,
    OWNER_ROLE_SLUG,
    PERMISSION_BY_KEY,
    PLATFORM_PERMISSIONS,
)
from app.core.security import TenantContext
from app.models.organization_membership import OrganizationMembership
from app.models.role import Role
from app.repositories.rbac_repository import RbacRepository
from app.schemas.rbac import (
    AssignedRoleBadge,
    CreateCustomRoleRequest,
    CreateResourceAccessPolicyRequest,
    OrganizationMemberResponse,
    OrganizationMembersListResponse,
    PermissionCatalogResponse,
    PermissionDefinitionResponse,
    PlatformAuditEventResponse,
    PlatformAuditLogsListResponse,
    PlatformPermissionResponse,
    PlatformRoleAssignmentRequest,
    PlatformRoleAssignmentResponse,
    PlatformRoleSummary,
    RbacAuditEventResponse,
    RbacAuditLogsListResponse,
    ResourceAccessCheckRequest,
    ResourceAccessCheckResponse,
    ResourceAccessPolicyResponse,
    RoleDetailResponse,
    RolesListResponse,
    RoleSummaryResponse,
    UpdateCustomRoleRequest,
    slugify_role_name,
)
from app.services.authorization_service import AuthorizationService, ResourceContext
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.rbac_seed import ensure_rbac_seeded


class RbacService:
    """Handles organization roles, member role assignments, policies, and audits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = RbacRepository(session)
        self._authz = AuthorizationService(session)

    @staticmethod
    def _require_tenant(tenant: TenantContext | None) -> TenantContext:
        if tenant is None:
            raise AuthorizationError("An active organization workspace is required.")
        return tenant

    @staticmethod
    def _validate_org_permission_keys(requested: Iterable[str]) -> list[str]:
        keys = list(dict.fromkeys(requested))
        invalid = [key for key in keys if key not in ALL_ORG_PERMISSION_KEYS]
        if invalid:
            raise AppError(
                f"Unknown or non-organization permissions requested: {', '.join(invalid)}.",
                code="invalid_permissions",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return keys

    def _build_role_summary(
        self,
        role: Role,
        *,
        actor_permissions: frozenset[str],
        member_count: int,
    ) -> RoleSummaryResponse:
        perm_keys = sorted(self._authz.role_permission_keys(role))
        delegatable = self._authz.can_assign_role(actor_permissions, role)
        can_edit = (
            not role.is_system
            and self._authz.has_permission(actor_permissions, "roles.update")
            and delegatable
        )
        can_delete = (
            not role.is_system
            and self._authz.has_permission(actor_permissions, "roles.delete")
            and delegatable
            and member_count == 0
        )
        return RoleSummaryResponse(
            id=role.id,
            organization_id=role.organization_id,
            slug=role.slug,
            name=role.name,
            description=role.description,
            is_system=role.is_system,
            permission_count=len(perm_keys),
            member_count=member_count,
            delegatable=delegatable,
            can_edit=can_edit,
            can_delete=can_delete,
            permissions=perm_keys,
        )

    def _build_member_response(
        self,
        membership: OrganizationMembership,
    ) -> OrganizationMemberResponse:
        valid_assignments = [
            assignment
            for assignment in membership.role_assignments
            if assignment.role is not None
            and (
                assignment.role.organization_id is None
                or assignment.role.organization_id == membership.organization_id
            )
        ]
        valid_assignments.sort(key=lambda a: (not a.role.is_system, a.role.name.lower()))
        badges = [
            AssignedRoleBadge(
                id=a.role.id,
                slug=a.role.slug,
                name=a.role.name,
                is_system=a.role.is_system,
                assigned_at=a.created_at,
            )
            for a in valid_assignments
        ]
        effective_perms = sorted(self._authz.resolve_organization_permissions(membership))
        return OrganizationMemberResponse(
            membership_id=membership.id,
            user_id=membership.user.id,
            full_name=membership.user.full_name,
            email=membership.user.email,
            user_status=membership.user.status,
            membership_status=membership.status,
            is_email_verified=membership.user.is_email_verified,
            is_default=membership.is_default,
            roles=badges,
            effective_permissions=effective_perms,
            created_at=membership.created_at,
            updated_at=membership.updated_at,
        )

    async def _ensure_not_last_owner(
        self,
        *,
        membership: OrganizationMembership,
        next_role_slugs: set[str] | None = None,
        next_status: str | None = None,
    ) -> None:
        currently_active_owner = membership.status == "active" and any(
            ra.role.slug == OWNER_ROLE_SLUG
            for ra in membership.role_assignments
            if ra.role is not None
        )
        if not currently_active_owner:
            return

        final_status = next_status if next_status is not None else membership.status
        holds_owner_after = (
            OWNER_ROLE_SLUG in next_role_slugs if next_role_slugs is not None else True
        )
        if final_status == "active" and holds_owner_after:
            return

        remaining_owners = await self._repo.count_active_memberships_with_role_slug(
            membership.organization_id,
            OWNER_ROLE_SLUG,
            exclude_membership_id=membership.id,
        )
        if remaining_owners < 1:
            raise ConflictError(
                "Organizations must retain at least one active Organization Owner.",
                code="last_owner_protected",
            )

    async def list_permissions(
        self,
        *,
        actor_permissions: frozenset[str],
    ) -> PermissionCatalogResponse:
        await ensure_rbac_seeded(self._session)
        db_perms = await self._repo.get_all_permissions()
        id_by_key = {perm.key: perm.id for perm in db_perms}

        categories: list[str] = []
        items: list[PermissionDefinitionResponse] = []
        for pdef in ORGANIZATION_PERMISSIONS:
            if pdef.resource not in categories:
                categories.append(pdef.resource)
            items.append(
                PermissionDefinitionResponse(
                    id=id_by_key.get(pdef.key),
                    key=pdef.key,
                    resource=pdef.resource,
                    action=pdef.action,
                    access_level=pdef.access_level,
                    description=pdef.description,
                    delegatable=pdef.key in actor_permissions,
                )
            )
        return PermissionCatalogResponse(permissions=items, categories=categories)

    async def list_roles(
        self,
        *,
        tenant: TenantContext | None,
    ) -> RolesListResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_any_permission(
            ctx.permissions, ("roles.read", "members.read", "roles.assign")
        ):
            raise AuthorizationError("Missing permission to inspect workspace roles.")

        await ensure_rbac_seeded(self._session)
        roles = await self._repo.list_roles_for_organization(ctx.organization_id)
        counts = await self._repo.get_role_member_counts(ctx.organization_id)
        summaries = [
            self._build_role_summary(
                role,
                actor_permissions=ctx.permissions,
                member_count=counts.get(role.id, 0),
            )
            for role in roles
        ]
        return RolesListResponse(
            roles=summaries,
            actor_permissions=sorted(ctx.permissions),
        )

    async def get_role(
        self,
        *,
        tenant: TenantContext | None,
        role_id: UUID,
    ) -> RoleDetailResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "roles.read"):
            raise AuthorizationError("Missing required permission roles.read.")

        await ensure_rbac_seeded(self._session)
        role = await self._repo.get_role_for_organization(role_id, ctx.organization_id)
        if role is None:
            raise AppError("Role not found.", code="not_found", status_code=404)

        counts = await self._repo.get_role_member_counts(ctx.organization_id)
        summary = self._build_role_summary(
            role,
            actor_permissions=ctx.permissions,
            member_count=counts.get(role.id, 0),
        )

        perm_details: list[PermissionDefinitionResponse] = []
        id_by_key = {
            rp.permission.key: rp.permission.id
            for rp in role.role_permissions
            if rp.permission is not None
        }
        for key in summary.permissions:
            pdef = PERMISSION_BY_KEY.get(key)
            if pdef is not None:
                perm_details.append(
                    PermissionDefinitionResponse(
                        id=id_by_key.get(key),
                        key=pdef.key,
                        resource=pdef.resource,
                        action=pdef.action,
                        access_level=pdef.access_level,
                        description=pdef.description,
                        delegatable=key in ctx.permissions,
                    )
                )

        return RoleDetailResponse(
            **summary.model_dump(),
            permission_details=perm_details,
            created_at=role.created_at,
            updated_at=role.updated_at,
        )

    async def create_custom_role(
        self,
        *,
        tenant: TenantContext | None,
        payload: CreateCustomRoleRequest,
        request_id: str | None = None,
    ) -> RoleDetailResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "roles.create"):
            raise AuthorizationError("Missing required permission roles.create.")

        await ensure_rbac_seeded(self._session)
        valid_keys = self._validate_org_permission_keys(payload.permissions)
        if not self._authz.can_delegate_permissions(ctx.permissions, valid_keys):
            raise AuthorizationError(
                "Cannot create a custom role containing permissions you do not hold."
            )

        slug = payload.slug or slugify_role_name(payload.name)
        existing = await self._repo.get_role_by_slug_in_organization(slug, ctx.organization_id)
        if existing is not None:
            raise ConflictError(
                f"A role with slug '{slug}' already exists in this workspace.",
                code="role_slug_conflict",
            )

        perm_rows = await self._repo.get_permissions_by_keys(valid_keys)
        perm_ids = [perm.id for perm in perm_rows]

        role = await self._repo.create_custom_role(
            organization_id=ctx.organization_id,
            slug=slug,
            name=payload.name,
            description=payload.description,
            permission_ids=perm_ids,
            created_by_user_id=ctx.actor_id,
        )
        await self._repo.create_audit_event(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.actor_id,
            action="rbac.role.created",
            target_type="role",
            target_id=role.id,
            request_id=request_id,
            event_metadata={
                "slug": role.slug,
                "name": role.name,
                "permissions": sorted(valid_keys),
            },
        )
        await self._session.commit()
        return await self.get_role(tenant=ctx, role_id=role.id)

    async def update_custom_role(
        self,
        *,
        tenant: TenantContext | None,
        role_id: UUID,
        payload: UpdateCustomRoleRequest,
        request_id: str | None = None,
    ) -> RoleDetailResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "roles.update"):
            raise AuthorizationError("Missing required permission roles.update.")

        await ensure_rbac_seeded(self._session)
        role = await self._repo.get_role_for_organization(role_id, ctx.organization_id)
        if role is None:
            raise AppError("Role not found.", code="not_found", status_code=404)
        if role.is_system:
            raise AppError(
                "Global system role templates cannot be modified.",
                code="system_role_immutable",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        if not self._authz.can_assign_role(ctx.permissions, role):
            raise AuthorizationError(
                "Cannot modify a custom role that grants permissions you do not hold."
            )

        permission_ids: list[UUID] | None = None
        new_perm_keys: list[str] | None = None
        if payload.permissions is not None:
            new_perm_keys = self._validate_org_permission_keys(payload.permissions)
            if not self._authz.can_delegate_permissions(ctx.permissions, new_perm_keys):
                raise AuthorizationError(
                    "Cannot grant permissions you do not hold to a custom role."
                )
            perm_rows = await self._repo.get_permissions_by_keys(new_perm_keys)
            permission_ids = [perm.id for perm in perm_rows]

        previous_perms = sorted(self._authz.role_permission_keys(role))
        updated = await self._repo.update_custom_role(
            role,
            organization_id=ctx.organization_id,
            name=payload.name,
            description=payload.description,
            permission_ids=permission_ids,
            updated_by_user_id=ctx.actor_id,
        )
        await self._repo.create_audit_event(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.actor_id,
            action="rbac.role.updated",
            target_type="role",
            target_id=updated.id,
            request_id=request_id,
            event_metadata={
                "slug": updated.slug,
                "name": updated.name,
                "previous_permissions": previous_perms,
                "new_permissions": sorted(self._authz.role_permission_keys(updated)),
            },
        )
        await self._session.commit()
        return await self.get_role(tenant=ctx, role_id=updated.id)

    async def delete_custom_role(
        self,
        *,
        tenant: TenantContext | None,
        role_id: UUID,
        request_id: str | None = None,
    ) -> None:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "roles.delete"):
            raise AuthorizationError("Missing required permission roles.delete.")

        await ensure_rbac_seeded(self._session)
        role = await self._repo.get_role_for_organization(role_id, ctx.organization_id)
        if role is None:
            raise AppError("Role not found.", code="not_found", status_code=404)
        if role.is_system:
            raise AppError(
                "Global system role templates cannot be deleted.",
                code="system_role_immutable",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if not self._authz.can_assign_role(ctx.permissions, role):
            raise AuthorizationError(
                "Cannot delete a custom role that grants permissions you do not hold."
            )

        assignment_count = await self._repo.count_assignments_for_role(role.id, ctx.organization_id)
        if assignment_count > 0:
            raise ConflictError(
                "Cannot delete a custom role currently assigned to organization members.",
                code="role_in_use",
            )

        role_snapshot = {"slug": role.slug, "name": role.name}
        deleted_id = role.id
        await self._repo.delete_custom_role(role)
        await self._repo.create_audit_event(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.actor_id,
            action="rbac.role.deleted",
            target_type="role",
            target_id=deleted_id,
            request_id=request_id,
            event_metadata=role_snapshot,
        )
        await self._session.commit()

    async def list_members(
        self,
        *,
        tenant: TenantContext | None,
        search: str | None = None,
        status_filter: str | None = None,
    ) -> OrganizationMembersListResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "members.read"):
            raise AuthorizationError("Missing required permission members.read.")

        await ensure_rbac_seeded(self._session)
        members = await self._repo.list_organization_members(
            ctx.organization_id,
            search=search,
            status_filter=status_filter,
        )
        org_roles = await self._repo.list_roles_for_organization(ctx.organization_id)
        delegatable_ids = [
            role.id for role in org_roles if self._authz.can_assign_role(ctx.permissions, role)
        ]
        org_name = members[0].organization.name if members and members[0].organization else ""

        items = [self._build_member_response(member) for member in members]
        return OrganizationMembersListResponse(
            organization_id=ctx.organization_id,
            organization_name=org_name,
            members=items,
            total=len(items),
            delegatable_role_ids=delegatable_ids,
        )

    async def set_member_roles(
        self,
        *,
        tenant: TenantContext | None,
        membership_id: UUID,
        role_ids: list[UUID],
        request_id: str | None = None,
    ) -> OrganizationMemberResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "roles.assign"):
            raise AuthorizationError("Missing required permission roles.assign.")

        await ensure_rbac_seeded(self._session)
        membership = await self._repo.get_membership_for_organization(
            membership_id, ctx.organization_id
        )
        if membership is None:
            raise AppError("Organization member not found.", code="not_found", status_code=404)

        for existing_role in self._authz.resolve_organization_roles(membership):
            if not self._authz.can_assign_role(ctx.permissions, existing_role):
                raise AuthorizationError(
                    "Cannot modify role assignments for a member holding higher privileges."
                )

        target_roles = await self._repo.get_roles_for_organization_by_ids(
            role_ids, ctx.organization_id
        )
        found_by_id = {role.id: role for role in target_roles}
        if len(found_by_id) != len(set(role_ids)):
            raise AppError(
                "One or more selected roles do not exist in this organization.",
                code="not_found",
                status_code=404,
            )

        ordered_roles = [found_by_id[rid] for rid in role_ids]
        for role in ordered_roles:
            if not self._authz.can_assign_role(ctx.permissions, role):
                raise AuthorizationError(
                    f"Cannot assign role '{role.name}' containing permissions you do not hold."
                )

        next_slugs = {role.slug for role in ordered_roles}
        await self._ensure_not_last_owner(membership=membership, next_role_slugs=next_slugs)

        previous_slugs = [ra.role.slug for ra in membership.role_assignments if ra.role is not None]
        updated = await self._repo.replace_membership_roles(
            membership,
            role_ids=role_ids,
            primary_role_slug=ordered_roles[0].slug,
            assigned_by_user_id=ctx.actor_id,
        )
        await self._repo.create_audit_event(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.actor_id,
            action="rbac.member_roles.updated",
            target_type="organization_membership",
            target_id=membership.id,
            request_id=request_id,
            event_metadata={
                "target_user_id": str(membership.user_id),
                "previous_roles": previous_slugs,
                "new_roles": [role.slug for role in ordered_roles],
            },
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(ctx.organization_id, get_settings())
        return self._build_member_response(updated)

    async def add_member_roles(
        self,
        *,
        tenant: TenantContext | None,
        membership_id: UUID,
        role_ids: list[UUID],
        request_id: str | None = None,
    ) -> OrganizationMemberResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "roles.assign"):
            raise AuthorizationError("Missing required permission roles.assign.")

        await ensure_rbac_seeded(self._session)
        membership = await self._repo.get_membership_for_organization(
            membership_id, ctx.organization_id
        )
        if membership is None:
            raise AppError("Organization member not found.", code="not_found", status_code=404)

        existing_ids = {ra.role_id for ra in membership.role_assignments}
        if any(rid in existing_ids for rid in role_ids):
            raise ConflictError(
                "One or more selected roles are already assigned to this member.",
                code="duplicate_role_assignment",
            )

        target_roles = await self._repo.get_roles_for_organization_by_ids(
            role_ids, ctx.organization_id
        )
        found_by_id = {role.id: role for role in target_roles}
        if len(found_by_id) != len(set(role_ids)):
            raise AppError(
                "One or more selected roles do not exist in this organization.",
                code="not_found",
                status_code=404,
            )

        ordered_roles = [found_by_id[rid] for rid in role_ids]
        for role in ordered_roles:
            if not self._authz.can_assign_role(ctx.permissions, role):
                raise AuthorizationError(
                    f"Cannot assign role '{role.name}' containing permissions you do not hold."
                )

        updated = await self._repo.add_membership_roles(
            membership,
            role_ids=role_ids,
            primary_role_slug=ordered_roles[0].slug if not membership.role_assignments else None,
            assigned_by_user_id=ctx.actor_id,
        )
        await self._repo.create_audit_event(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.actor_id,
            action="rbac.member_roles.assigned",
            target_type="organization_membership",
            target_id=membership.id,
            request_id=request_id,
            event_metadata={
                "target_user_id": str(membership.user_id),
                "added_roles": [role.slug for role in ordered_roles],
            },
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(ctx.organization_id, get_settings())
        return self._build_member_response(updated)

    async def remove_member_role(
        self,
        *,
        tenant: TenantContext | None,
        membership_id: UUID,
        role_id: UUID,
        request_id: str | None = None,
    ) -> OrganizationMemberResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "roles.assign"):
            raise AuthorizationError("Missing required permission roles.assign.")

        await ensure_rbac_seeded(self._session)
        membership = await self._repo.get_membership_for_organization(
            membership_id, ctx.organization_id
        )
        if membership is None:
            raise AppError("Organization member not found.", code="not_found", status_code=404)

        target_assignment = next(
            (ra for ra in membership.role_assignments if ra.role_id == role_id),
            None,
        )
        if target_assignment is None or target_assignment.role is None:
            raise AppError(
                "Role assignment not found for this member.",
                code="not_found",
                status_code=404,
            )

        if not self._authz.can_assign_role(ctx.permissions, target_assignment.role):
            raise AuthorizationError("Cannot remove a role containing permissions you do not hold.")

        remaining_assignments = [
            ra
            for ra in membership.role_assignments
            if ra.role_id != role_id and ra.role is not None
        ]
        if not remaining_assignments:
            raise ConflictError(
                "Organization members must hold at least one role.",
                code="minimum_role_required",
            )

        next_slugs = {ra.role.slug for ra in remaining_assignments}
        await self._ensure_not_last_owner(membership=membership, next_role_slugs=next_slugs)

        removed_slug = target_assignment.role.slug
        updated = await self._repo.remove_membership_role(
            membership,
            role_id=role_id,
            fallback_primary_slug=remaining_assignments[0].role.slug,
        )
        await self._repo.create_audit_event(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.actor_id,
            action="rbac.member_roles.removed",
            target_type="organization_membership",
            target_id=membership.id,
            request_id=request_id,
            event_metadata={
                "target_user_id": str(membership.user_id),
                "removed_role": removed_slug,
            },
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(ctx.organization_id, get_settings())
        return self._build_member_response(updated)

    async def update_member_status(
        self,
        *,
        tenant: TenantContext | None,
        membership_id: UUID,
        status_value: str,
        request_id: str | None = None,
    ) -> OrganizationMemberResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "members.manage"):
            raise AuthorizationError("Missing required permission members.manage.")

        await ensure_rbac_seeded(self._session)
        membership = await self._repo.get_membership_for_organization(
            membership_id, ctx.organization_id
        )
        if membership is None:
            raise AppError("Organization member not found.", code="not_found", status_code=404)

        for existing_role in self._authz.resolve_organization_roles(membership):
            if not self._authz.can_assign_role(ctx.permissions, existing_role):
                raise AuthorizationError(
                    "Cannot change membership status for a member holding higher privileges."
                )

        await self._ensure_not_last_owner(membership=membership, next_status=status_value)

        previous_status = membership.status
        updated = await self._repo.update_membership_status(membership, status_value)
        await self._repo.create_audit_event(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.actor_id,
            action="rbac.member_status.updated",
            target_type="organization_membership",
            target_id=membership.id,
            request_id=request_id,
            event_metadata={
                "target_user_id": str(membership.user_id),
                "previous_status": previous_status,
                "new_status": status_value,
            },
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(ctx.organization_id, get_settings())
        return self._build_member_response(updated)

    async def check_resource_access(
        self,
        *,
        tenant: TenantContext | None,
        payload: ResourceAccessCheckRequest,
    ) -> ResourceAccessCheckResponse:
        ctx = self._require_tenant(tenant)
        target_org_id = payload.organization_id or ctx.organization_id
        actor_membership = await self._repo.get_membership_for_user_in_organization(
            ctx.actor_id,
            ctx.organization_id,
        )
        decision = await self._authz.evaluate_resource_access(
            actor_user_id=ctx.actor_id,
            actor_membership=actor_membership,
            tenant=ctx,
            resource=ResourceContext(
                organization_id=target_org_id,
                resource_type=payload.resource_type,
                action=payload.action,
                resource_id=payload.resource_id,
                owner_user_id=payload.owner_user_id,
                assigned_user_ids=frozenset(payload.assigned_user_ids),
                team_ids=frozenset(payload.team_ids),
            ),
        )
        return ResourceAccessCheckResponse(
            allowed=decision.allowed,
            reason=decision.reason,
            matched_policy_id=decision.matched_policy_id,
            required_permission=decision.required_permission,
        )

    async def create_resource_policy(
        self,
        *,
        tenant: TenantContext | None,
        payload: CreateResourceAccessPolicyRequest,
        request_id: str | None = None,
    ) -> ResourceAccessPolicyResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "security.manage"):
            raise AuthorizationError("Missing required permission security.manage.")

        policy = await self._repo.create_resource_access_policy(
            organization_id=ctx.organization_id,
            resource_type=payload.resource_type,
            action=payload.action,
            effect=payload.effect,
            scope=payload.scope,
            subject_type=payload.subject_type,
            subject_id=payload.subject_id,
            conditions=payload.conditions,
            created_by_user_id=ctx.actor_id,
        )
        await self._repo.create_audit_event(
            organization_id=ctx.organization_id,
            actor_user_id=ctx.actor_id,
            action="rbac.resource_policy.created",
            target_type="resource_access_policy",
            target_id=policy.id,
            request_id=request_id,
            event_metadata={
                "resource_type": policy.resource_type,
                "action": policy.action,
                "effect": policy.effect,
                "scope": policy.scope,
                "subject_type": policy.subject_type,
                "subject_id": str(policy.subject_id),
            },
        )
        await self._session.commit()
        return ResourceAccessPolicyResponse(
            id=policy.id,
            organization_id=policy.organization_id,
            resource_type=policy.resource_type,
            action=policy.action,
            effect=policy.effect,
            scope=policy.scope,
            subject_type=policy.subject_type,
            subject_id=policy.subject_id,
            conditions=policy.conditions,
            is_active=policy.is_active,
            created_at=policy.created_at,
        )

    async def list_resource_policies(
        self,
        *,
        tenant: TenantContext | None,
    ) -> list[ResourceAccessPolicyResponse]:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_any_permission(
            ctx.permissions, ("security.manage", "audit_logs.read")
        ):
            raise AuthorizationError("Missing permission to inspect resource access policies.")
        policies = await self._repo.list_active_policies(ctx.organization_id)
        return [
            ResourceAccessPolicyResponse(
                id=p.id,
                organization_id=p.organization_id,
                resource_type=p.resource_type,
                action=p.action,
                effect=p.effect,
                scope=p.scope,
                subject_type=p.subject_type,
                subject_id=p.subject_id,
                conditions=p.conditions,
                is_active=p.is_active,
                created_at=p.created_at,
            )
            for p in policies
        ]

    async def list_audit_logs(
        self,
        *,
        tenant: TenantContext | None,
        limit: int = 100,
    ) -> RbacAuditLogsListResponse:
        ctx = self._require_tenant(tenant)
        if not self._authz.has_permission(ctx.permissions, "audit_logs.read"):
            raise AuthorizationError("Missing required permission audit_logs.read.")
        events = await self._repo.list_audit_events(ctx.organization_id, limit=limit)
        items = [
            RbacAuditEventResponse(
                id=ev.id,
                organization_id=ev.organization_id,
                actor_user_id=ev.actor_user_id,
                action=ev.action,
                target_type=ev.target_type,
                target_id=ev.target_id,
                request_id=ev.request_id,
                event_metadata=ev.event_metadata,
                created_at=ev.created_at,
            )
            for ev in events
        ]
        return RbacAuditLogsListResponse(events=items, total=len(items))


class PlatformRbacService:
    """Isolated service managing platform-level Super Admin authorization and audits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = RbacRepository(session)

    async def list_platform_permissions(self) -> list[PlatformPermissionResponse]:
        await ensure_rbac_seeded(self._session)
        return [
            PlatformPermissionResponse(
                key=p.key,
                resource=p.resource,
                action=p.action,
                description=p.description,
            )
            for p in PLATFORM_PERMISSIONS
        ]

    async def list_platform_roles(self) -> list[PlatformRoleSummary]:
        await ensure_rbac_seeded(self._session)
        roles = await self._repo.list_platform_roles()
        return [
            PlatformRoleSummary(
                id=role.id,
                slug=role.slug,
                name=role.name,
                description=role.description,
                permissions=sorted(
                    prp.platform_permission.key
                    for prp in role.role_permissions
                    if prp.platform_permission is not None
                ),
            )
            for role in roles
        ]

    async def assign_platform_role(
        self,
        *,
        actor_user_id: UUID,
        payload: PlatformRoleAssignmentRequest,
        request_id: str | None = None,
    ) -> PlatformRoleAssignmentResponse:
        await ensure_rbac_seeded(self._session)
        target_user = await self._repo.get_user_by_id(payload.user_id)
        if target_user is None:
            raise AppError("Target user not found.", code="not_found", status_code=404)

        platform_role = await self._repo.get_platform_role_by_slug(payload.platform_role_slug)
        if platform_role is None:
            raise AppError("Platform role not found.", code="not_found", status_code=404)

        assignment = await self._repo.upsert_platform_role_assignment(
            user_id=target_user.id,
            platform_role_id=platform_role.id,
            granted_by_user_id=actor_user_id,
            justification=payload.justification.strip(),
            expires_at=payload.expires_at,
        )
        await self._repo.create_platform_audit_event(
            actor_user_id=actor_user_id,
            action="platform.role.assigned",
            target_type="user",
            target_id=target_user.id,
            justification=payload.justification.strip(),
            request_id=request_id,
            event_metadata={
                "platform_role_slug": platform_role.slug,
                "expires_at": payload.expires_at.isoformat() if payload.expires_at else None,
            },
        )
        await self._session.commit()
        return PlatformRoleAssignmentResponse(
            id=assignment.id,
            user_id=assignment.user_id,
            platform_role_slug=platform_role.slug,
            granted_by_user_id=assignment.granted_by_user_id,
            justification=assignment.justification,
            expires_at=assignment.expires_at,
            revoked_at=assignment.revoked_at,
            created_at=assignment.created_at,
        )

    async def list_platform_audit_logs(self, *, limit: int = 100) -> PlatformAuditLogsListResponse:
        await ensure_rbac_seeded(self._session)
        events = await self._repo.list_platform_audit_events(limit=limit)
        items = [
            PlatformAuditEventResponse(
                id=ev.id,
                actor_user_id=ev.actor_user_id,
                action=ev.action,
                target_type=ev.target_type,
                target_id=ev.target_id,
                organization_id=ev.organization_id,
                justification=ev.justification,
                request_id=ev.request_id,
                event_metadata=ev.event_metadata,
                created_at=ev.created_at,
            )
            for ev in events
        ]
        return PlatformAuditLogsListResponse(events=items, total=len(items))
