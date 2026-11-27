"""Organization-scoped Enterprise Analytics, Reporting & CSV Export endpoints."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth
from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError
from app.core.security import TenantContext
from app.db.session import get_db
from app.schemas.analytics import (
    AnalyticsAgentsResponse,
    AnalyticsAiResponse,
    AnalyticsConversationsResponse,
    AnalyticsDatePreset,
    AnalyticsFiltersMetadataResponse,
    AnalyticsKnowledgeResponse,
    AnalyticsOverviewResponse,
    AnalyticsPerformanceResponse,
    AnalyticsReportKey,
    AnalyticsSlaResponse,
    AnalyticsTicketsResponse,
)
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics")


def _require_tenant_ctx(auth_ctx: AuthenticatedContext) -> TenantContext:
    if auth_ctx.tenant is None:
        raise AuthorizationError("An active organization membership is required.")
    return auth_ctx.tenant


@router.get(
    "/filters",
    response_model=AnalyticsFiltersMetadataResponse,
    summary="Fetch permission-scoped filter options, timezone, and analytics capabilities",
)
async def get_analytics_filters(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsFiltersMetadataResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await AnalyticsService(db, settings).get_filters_metadata(tenant=tenant)


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Fetch executive analytics overview filtered by organization permissions",
)
async def get_analytics_overview(
    preset: AnalyticsDatePreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    channel: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    refresh: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsOverviewResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await AnalyticsService(db, settings).get_overview(
        tenant=tenant,
        preset=preset,
        start_date=start_date,
        end_date=end_date,
        channel=channel,
        priority=priority,
        refresh=refresh,
    )


@router.get(
    "/conversations",
    response_model=AnalyticsConversationsResponse,
    summary="Fetch conversation volume, channels, priorities, statuses, and tag analytics",
)
async def get_analytics_conversations(
    preset: AnalyticsDatePreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    channel: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    status: str | None = Query(default=None),
    agent_user_id: UUID | None = Query(default=None),
    tag_id: UUID | None = Query(default=None),
    refresh: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsConversationsResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await AnalyticsService(db, settings).get_conversations_analytics(
        tenant=tenant,
        preset=preset,
        start_date=start_date,
        end_date=end_date,
        channel=channel,
        priority=priority,
        status=status,
        agent_user_id=agent_user_id,
        tag_id=tag_id,
        refresh=refresh,
    )


@router.get(
    "/performance",
    response_model=AnalyticsPerformanceResponse,
    summary="Fetch response speed, resolution time, backlog age, and reopen analytics",
)
async def get_analytics_performance(
    preset: AnalyticsDatePreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    channel: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    agent_user_id: UUID | None = Query(default=None),
    tag_id: UUID | None = Query(default=None),
    refresh: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsPerformanceResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await AnalyticsService(db, settings).get_performance_analytics(
        tenant=tenant,
        preset=preset,
        start_date=start_date,
        end_date=end_date,
        channel=channel,
        priority=priority,
        agent_user_id=agent_user_id,
        tag_id=tag_id,
        refresh=refresh,
    )


@router.get(
    "/sla",
    response_model=AnalyticsSlaResponse,
    summary="Fetch SLA compliance, breach trends, at-risk queues, and escalation analytics",
)
async def get_analytics_sla(
    preset: AnalyticsDatePreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    priority: str | None = Query(default=None),
    category: str | None = Query(default=None),
    agent_user_id: UUID | None = Query(default=None),
    sla_policy_id: UUID | None = Query(default=None),
    refresh: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsSlaResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await AnalyticsService(db, settings).get_sla_analytics(
        tenant=tenant,
        preset=preset,
        start_date=start_date,
        end_date=end_date,
        priority=priority,
        category=category,
        agent_user_id=agent_user_id,
        sla_policy_id=sla_policy_id,
        refresh=refresh,
    )


@router.get(
    "/agents",
    response_model=AnalyticsAgentsResponse,
    summary="Fetch per-agent workload, response time, ticket resolution, and SLA attribution",
)
async def get_analytics_agents(
    preset: AnalyticsDatePreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    channel: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    refresh: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsAgentsResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await AnalyticsService(db, settings).get_agents_analytics(
        tenant=tenant,
        preset=preset,
        start_date=start_date,
        end_date=end_date,
        channel=channel,
        priority=priority,
        refresh=refresh,
    )


@router.get(
    "/tickets",
    response_model=AnalyticsTicketsResponse,
    summary="Fetch ticket volume, backlog, priority, category, and resolution analytics",
)
async def get_analytics_tickets(
    preset: AnalyticsDatePreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    priority: str | None = Query(default=None),
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    agent_user_id: UUID | None = Query(default=None),
    refresh: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsTicketsResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await AnalyticsService(db, settings).get_tickets_analytics(
        tenant=tenant,
        preset=preset,
        start_date=start_date,
        end_date=end_date,
        priority=priority,
        status=status,
        category=category,
        agent_user_id=agent_user_id,
        refresh=refresh,
    )


@router.get(
    "/ai",
    response_model=AnalyticsAiResponse,
    summary="Fetch customer support AI adoption, draft edits/acceptance, refusals, and failures",
)
async def get_analytics_ai(
    preset: AnalyticsDatePreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    ai_context: str | None = Query(default=None),
    refresh: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsAiResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await AnalyticsService(db, settings).get_ai_analytics(
        tenant=tenant,
        preset=preset,
        start_date=start_date,
        end_date=end_date,
        ai_context=ai_context,
        refresh=refresh,
    )


@router.get(
    "/knowledge",
    response_model=AnalyticsKnowledgeResponse,
    summary="Fetch ACL-filtered knowledge base coverage, indexing, and gap analytics",
)
async def get_analytics_knowledge(
    preset: AnalyticsDatePreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    collection_id: UUID | None = Query(default=None),
    refresh: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsKnowledgeResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    return await AnalyticsService(db, settings).get_knowledge_analytics(
        tenant=tenant,
        preset=preset,
        start_date=start_date,
        end_date=end_date,
        collection_id=collection_id,
        refresh=refresh,
    )


@router.get(
    "/export/{report}",
    summary="Stream formula-safe CSV export for permitted analytics datasets",
)
async def export_analytics_report(
    report: AnalyticsReportKey,
    preset: AnalyticsDatePreset = Query(default="7d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    channel: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    status: str | None = Query(default=None),
    agent_user_id: UUID | None = Query(default=None),
    tag_id: UUID | None = Query(default=None),
    category: str | None = Query(default=None),
    sla_policy_id: UUID | None = Query(default=None),
    ai_context: str | None = Query(default=None),
    collection_id: UUID | None = Query(default=None),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    tenant = _require_tenant_ctx(auth_ctx)
    csv_body, filename = await AnalyticsService(db, settings).export_report_csv(
        tenant=tenant,
        report=report,
        preset=preset,
        start_date=start_date,
        end_date=end_date,
        channel=channel,
        priority=priority,
        status=status,
        agent_user_id=agent_user_id,
        tag_id=tag_id,
        category=category,
        sla_policy_id=sla_policy_id,
        ai_context=ai_context,
        collection_id=collection_id,
    )
    return StreamingResponse(
        iter([csv_body]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
