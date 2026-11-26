"""Organization RBAC management, role assignment, policy, and audit endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthenticatedContext,
    get_current_auth,
    require_any_permission,
    require_permissions,
)
from app.core.csrf import enforce_csrf_protection
from app.db.session import get_db
from app.schemas.auth import GenericActionResponse
from app.schemas.rbac import (
    AddMemberRolesRequest,
    AssignMemberRolesRequest,
    CreateCustomRoleRequest,
    CreateResourceAccessPolicyRequest,
    OrganizationMemberResponse,
    OrganizationMembersListResponse,
    PermissionCatalogResponse,
    RbacAuditLogsListResponse,
    ResourceAccessCheckRequest,
    ResourceAccessCheckResponse,
    ResourceAccessPolicyResponse,
    RoleDetailResponse,
    RolesListResponse,
    UpdateCustomRoleRequest,
    UpdateMemberStatusRequest,
)
from app.services.rbac_service import RbacService

router = APIRouter(prefix="/rbac")


def _request_id(request: Request) -> str | None:
    req_id = getattr(request.state, "request_id", None)
    if isinstance(req_id, str) and req_id:
        return req_id
    return request.headers.get("X-Request-ID")


@router.get(
    "/permissions",
    response_model=PermissionCatalogResponse,
    summary="List canonical organization RBAC permissions with actor delegation status",
)
async def list_permissions(
    auth_ctx: AuthenticatedContext = Depends(
        require_any_permission("roles.read", "roles.create", "roles.update", "members.read")
    ),
    db: AsyncSession = Depends(get_db),
) -> PermissionCatalogResponse:
    assert auth_ctx.tenant is not None
    return await RbacService(db).list_permissions(actor_permissions=auth_ctx.tenant.permissions)


@router.get(
    "/roles",
    response_model=RolesListResponse,
    summary="List system role templates and custom organization roles",
)
async def list_roles(
    auth_ctx: AuthenticatedContext = Depends(
        require_any_permission("roles.read", "members.read", "roles.assign")
    ),
    db: AsyncSession = Depends(get_db),
) -> RolesListResponse:
    return await RbacService(db).list_roles(tenant=auth_ctx.tenant)


@router.get(
    "/roles/{role_id}",
    response_model=RoleDetailResponse,
    summary="Inspect role definition and permission matrix",
)
async def get_role(
    role_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("roles.read")),
    db: AsyncSession = Depends(get_db),
) -> RoleDetailResponse:
    return await RbacService(db).get_role(tenant=auth_ctx.tenant, role_id=role_id)


@router.post(
    "/roles",
    response_model=RoleDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create a custom organization role within delegatable permissions",
)
async def create_custom_role(
    request: Request,
    payload: CreateCustomRoleRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("roles.create")),
    db: AsyncSession = Depends(get_db),
) -> RoleDetailResponse:
    return await RbacService(db).create_custom_role(
        tenant=auth_ctx.tenant,
        payload=payload,
        request_id=_request_id(request),
    )


@router.patch(
    "/roles/{role_id}",
    response_model=RoleDetailResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Update a custom organization role",
)
async def update_custom_role(
    role_id: UUID,
    request: Request,
    payload: UpdateCustomRoleRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("roles.update")),
    db: AsyncSession = Depends(get_db),
) -> RoleDetailResponse:
    return await RbacService(db).update_custom_role(
        tenant=auth_ctx.tenant,
        role_id=role_id,
        payload=payload,
        request_id=_request_id(request),
    )


@router.delete(
    "/roles/{role_id}",
    response_model=GenericActionResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Delete an unassigned custom organization role",
)
async def delete_custom_role(
    role_id: UUID,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("roles.delete")),
    db: AsyncSession = Depends(get_db),
) -> GenericActionResponse:
    await RbacService(db).delete_custom_role(
        tenant=auth_ctx.tenant,
        role_id=role_id,
        request_id=_request_id(request),
    )
    return GenericActionResponse(message="Custom role deleted.")


@router.get(
    "/members",
    response_model=OrganizationMembersListResponse,
    summary="List organization members with assigned roles and effective permissions",
)
async def list_members(
    search: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    auth_ctx: AuthenticatedContext = Depends(require_permissions("members.read")),
    db: AsyncSession = Depends(get_db),
) -> OrganizationMembersListResponse:
    return await RbacService(db).list_members(
        tenant=auth_ctx.tenant,
        search=search,
        status_filter=status_filter,
    )


@router.put(
    "/members/{membership_id}/roles",
    response_model=OrganizationMemberResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Replace assigned roles for an organization member",
)
async def set_member_roles(
    membership_id: UUID,
    request: Request,
    payload: AssignMemberRolesRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("roles.assign")),
    db: AsyncSession = Depends(get_db),
) -> OrganizationMemberResponse:
    return await RbacService(db).set_member_roles(
        tenant=auth_ctx.tenant,
        membership_id=membership_id,
        role_ids=payload.role_ids,
        request_id=_request_id(request),
    )


@router.post(
    "/members/{membership_id}/roles",
    response_model=OrganizationMemberResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Assign one or more additional roles to an organization member",
)
async def add_member_roles(
    membership_id: UUID,
    request: Request,
    payload: AddMemberRolesRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("roles.assign")),
    db: AsyncSession = Depends(get_db),
) -> OrganizationMemberResponse:
    return await RbacService(db).add_member_roles(
        tenant=auth_ctx.tenant,
        membership_id=membership_id,
        role_ids=payload.role_ids,
        request_id=_request_id(request),
    )


@router.delete(
    "/members/{membership_id}/roles/{role_id}",
    response_model=OrganizationMemberResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Remove a specific assigned role from an organization member",
)
async def remove_member_role(
    membership_id: UUID,
    role_id: UUID,
    request: Request,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("roles.assign")),
    db: AsyncSession = Depends(get_db),
) -> OrganizationMemberResponse:
    return await RbacService(db).remove_member_role(
        tenant=auth_ctx.tenant,
        membership_id=membership_id,
        role_id=role_id,
        request_id=_request_id(request),
    )


@router.patch(
    "/members/{membership_id}/status",
    response_model=OrganizationMemberResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Activate or suspend an organization membership",
)
async def update_member_status(
    membership_id: UUID,
    request: Request,
    payload: UpdateMemberStatusRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("members.manage")),
    db: AsyncSession = Depends(get_db),
) -> OrganizationMemberResponse:
    return await RbacService(db).update_member_status(
        tenant=auth_ctx.tenant,
        membership_id=membership_id,
        status_value=payload.status,
        request_id=_request_id(request),
    )


@router.post(
    "/authorization/check",
    response_model=ResourceAccessCheckResponse,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Evaluate backend resource-level authorization for the active actor",
)
async def check_resource_access(
    payload: ResourceAccessCheckRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> ResourceAccessCheckResponse:
    return await RbacService(db).check_resource_access(
        tenant=auth_ctx.tenant,
        payload=payload,
    )


@router.post(
    "/policies",
    response_model=ResourceAccessPolicyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Create an organization-scoped resource access policy",
)
async def create_resource_policy(
    request: Request,
    payload: CreateResourceAccessPolicyRequest,
    auth_ctx: AuthenticatedContext = Depends(require_permissions("security.manage")),
    db: AsyncSession = Depends(get_db),
) -> ResourceAccessPolicyResponse:
    return await RbacService(db).create_resource_policy(
        tenant=auth_ctx.tenant,
        payload=payload,
        request_id=_request_id(request),
    )


@router.get(
    "/policies",
    response_model=list[ResourceAccessPolicyResponse],
    summary="List active organization resource access policies",
)
async def list_resource_policies(
    auth_ctx: AuthenticatedContext = Depends(
        require_any_permission("security.manage", "audit_logs.read")
    ),
    db: AsyncSession = Depends(get_db),
) -> list[ResourceAccessPolicyResponse]:
    return await RbacService(db).list_resource_policies(tenant=auth_ctx.tenant)


@router.get(
    "/audit-logs",
    response_model=RbacAuditLogsListResponse,
    summary="List immutable organization RBAC audit events",
)
async def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    auth_ctx: AuthenticatedContext = Depends(require_permissions("audit_logs.read")),
    db: AsyncSession = Depends(get_db),
) -> RbacAuditLogsListResponse:
    return await RbacService(db).list_audit_logs(tenant=auth_ctx.tenant, limit=limit)
