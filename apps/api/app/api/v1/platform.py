"""Isolated platform-level Super Admin authorization endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, require_platform_permissions
from app.core.config import Settings, get_settings
from app.core.csrf import enforce_csrf_protection
from app.db.session import get_db
from app.schemas.analytics import AnalyticsDatePreset, PlatformAnalyticsResponse
from app.schemas.rbac import (
    PlatformAuditLogsListResponse,
    PlatformPermissionResponse,
    PlatformRoleAssignmentRequest,
    PlatformRoleAssignmentResponse,
    PlatformRoleSummary,
)
from app.services.analytics_service import AnalyticsService
from app.services.rbac_service import PlatformRbacService

router = APIRouter(prefix="/platform")


def _request_id(request: Request) -> str | None:
    req_id = getattr(request.state, "request_id", None)
    if isinstance(req_id, str) and req_id:
        return req_id
    return request.headers.get("X-Request-ID")


@router.get(
    "/permissions",
    response_model=list[PlatformPermissionResponse],
    summary="List isolated platform-domain permissions",
)
async def list_platform_permissions(
    _: AuthenticatedContext = Depends(require_platform_permissions("platform.users.read")),
    db: AsyncSession = Depends(get_db),
) -> list[PlatformPermissionResponse]:
    return await PlatformRbacService(db).list_platform_permissions()


@router.get(
    "/roles",
    response_model=list[PlatformRoleSummary],
    summary="List isolated platform roles",
)
async def list_platform_roles(
    _: AuthenticatedContext = Depends(require_platform_permissions("platform.users.read")),
    db: AsyncSession = Depends(get_db),
) -> list[PlatformRoleSummary]:
    return await PlatformRbacService(db).list_platform_roles()


@router.post(
    "/role-assignments",
    response_model=PlatformRoleAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Grant a platform-domain role with recorded justification",
)
async def assign_platform_role(
    request: Request,
    payload: PlatformRoleAssignmentRequest,
    auth_ctx: AuthenticatedContext = Depends(require_platform_permissions("platform.users.manage")),
    db: AsyncSession = Depends(get_db),
) -> PlatformRoleAssignmentResponse:
    return await PlatformRbacService(db).assign_platform_role(
        actor_user_id=auth_ctx.user.id,
        payload=payload,
        request_id=_request_id(request),
    )


@router.get(
    "/audit-logs",
    response_model=PlatformAuditLogsListResponse,
    summary="List isolated platform authorization and support access audit events",
)
async def list_platform_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    _: AuthenticatedContext = Depends(require_platform_permissions("platform.audit_logs.read")),
    db: AsyncSession = Depends(get_db),
) -> PlatformAuditLogsListResponse:
    return await PlatformRbacService(db).list_platform_audit_logs(limit=limit)


@router.get(
    "/analytics",
    response_model=PlatformAnalyticsResponse,
    summary="Fetch isolated platform-wide operational aggregate telemetry",
)
async def get_platform_analytics(
    preset: AnalyticsDatePreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    _: AuthenticatedContext = Depends(
        require_platform_permissions("platform.health.read", "platform.ai_usage.read")
    ),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> PlatformAnalyticsResponse:
    return await AnalyticsService(db, settings).get_platform_analytics(
        preset=preset,
        start_date=start_date,
        end_date=end_date,
    )
