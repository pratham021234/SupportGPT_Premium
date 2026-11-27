"""Organization-scoped enterprise Overview Dashboard endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth
from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError
from app.core.security import TenantContext
from app.db.session import get_db
from app.schemas.dashboard import (
    DashboardActivityResponse,
    DashboardAiHealthResponse,
    DashboardKnowledgeHealthResponse,
    DashboardMetricsResponse,
    DashboardOverviewResponse,
    DashboardTeamWorkloadResponse,
    DashboardTrendsResponse,
    ReportingPreset,
)
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard")


def _require_tenant_ctx(auth_ctx: AuthenticatedContext) -> TenantContext:
    if auth_ctx.tenant is None:
        raise AuthorizationError("An active organization membership is required.")
    return auth_ctx.tenant


@router.get(
    "/overview",
    response_model=DashboardOverviewResponse,
    summary="Fetch consolidated permission-filtered Overview Dashboard snapshot",
)
async def get_dashboard_overview(
    period: ReportingPreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    refresh: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> DashboardOverviewResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await DashboardService(db, settings).get_overview(
        tenant=tenant,
        period=period,
        start_date=start_date,
        end_date=end_date,
        refresh=refresh,
    )


@router.get(
    "/metrics",
    response_model=DashboardMetricsResponse,
    summary="Fetch organization KPI metrics and readiness figures",
)
async def get_dashboard_metrics(
    period: ReportingPreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    refresh: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> DashboardMetricsResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await DashboardService(db, settings).get_metrics(
        tenant=tenant,
        period=period,
        start_date=start_date,
        end_date=end_date,
        refresh=refresh,
    )


@router.get(
    "/trends",
    response_model=DashboardTrendsResponse,
    summary="Fetch daily or hourly workspace operational & AI execution trend series",
)
async def get_dashboard_trends(
    period: ReportingPreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> DashboardTrendsResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await DashboardService(db, settings).get_trends(
        tenant=tenant,
        period=period,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/activity",
    response_model=DashboardActivityResponse,
    summary="Fetch paginated, permission-scoped recent activity feed",
)
async def get_dashboard_activity(
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=5000),
    category: str | None = Query(default=None, max_length=32),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> DashboardActivityResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await DashboardService(db, settings).get_activity(
        tenant=tenant,
        limit=limit,
        offset=offset,
        category=category,
    )


@router.get(
    "/knowledge-health",
    response_model=DashboardKnowledgeHealthResponse,
    summary="Fetch organization knowledge source counts and indexing dependencies",
)
async def get_dashboard_knowledge_health(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> DashboardKnowledgeHealthResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await DashboardService(db, settings).get_knowledge_health(tenant=tenant)


@router.get(
    "/ai-health",
    response_model=DashboardAiHealthResponse,
    summary="Fetch AI provider readiness and persisted AI execution telemetry",
)
async def get_dashboard_ai_health(
    period: ReportingPreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> DashboardAiHealthResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await DashboardService(db, settings).get_ai_health(
        tenant=tenant,
        period=period,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/team-workload",
    response_model=DashboardTeamWorkloadResponse,
    summary="Fetch RBAC-scoped active team capacity and operational queue status",
)
async def get_dashboard_team_workload(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> DashboardTeamWorkloadResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await DashboardService(db, settings).get_team_workload(tenant=tenant)
