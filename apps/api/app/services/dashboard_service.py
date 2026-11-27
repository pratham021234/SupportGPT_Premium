"""Dashboard aggregation service enforcing RBAC, honest metric definitions, and cache safety."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, AuthorizationError
from app.core.security import TenantContext
from app.integrations.ai.embeddings import inspect_embedding_readiness
from app.repositories.dashboard_repository import DashboardRepository
from app.schemas.dashboard import (
    DashboardActivityItem,
    DashboardActivityResponse,
    DashboardAiHealthResponse,
    DashboardCapabilityFlags,
    DashboardContextInfo,
    DashboardKnowledgeHealthResponse,
    DashboardKpiMetric,
    DashboardMetricsResponse,
    DashboardOverviewResponse,
    DashboardProviderCapability,
    DashboardTeamWorkloadResponse,
    DashboardTrendsResponse,
    KnowledgeSourceSummaryItem,
    ReportingPreset,
    ReportingWindowSchema,
    TeamRoleWorkloadCount,
    TrendBucketPoint,
)
from app.schemas.onboarding import STEP_DEFINITIONS
from app.services.ai_onboarding_service import inspect_provider_capabilities
from app.services.authorization_service import AuthorizationService
from app.services.dashboard_cache import (
    build_dashboard_cache_key,
    get_org_cache_version,
    read_cached_json,
    write_cached_json,
)
from app.services.knowledge_ingestion import inspect_ingestion_dependencies

_DASHBOARD_ACCESS_PERMISSIONS = (
    "organization.read",
    "analytics.read",
    "conversations.read",
    "conversations.read_all",
    "conversations.read_assigned",
    "tickets.read",
    "knowledge.read",
    "ai.evaluations.read",
    "members.read",
    "roles.read",
    "audit_logs.read",
)

_METRICS_VIEW_PERMISSIONS = (
    "organization.read",
    "analytics.read",
    "conversations.read",
    "conversations.read_all",
    "conversations.read_assigned",
    "tickets.read",
)

_TRENDS_VIEW_PERMISSIONS = (
    "analytics.read",
    "organization.read",
    "conversations.read",
    "conversations.read_all",
    "ai.evaluations.read",
)

_AI_HEALTH_PERMISSIONS = (
    "organization.read",
    "analytics.read",
    "ai.configure",
    "ai.playground.use",
    "ai.evaluations.read",
    "ai.investigations.read",
)

_TEAM_ORG_PERMISSIONS = (
    "members.read",
    "members.manage",
    "conversations.read_all",
    "conversations.assign",
)
_TEAM_SELF_PERMISSIONS = ("conversations.read_assigned",)

_ONBOARDING_CONFIG_PERMISSIONS = (
    "organization.settings.manage",
    "organization.update",
    "members.manage",
    "knowledge.create",
    "ai.configure",
    "integrations.manage",
)


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _resolve_reporting_window(
    *,
    preset: ReportingPreset,
    start_date: date | None,
    end_date: date | None,
    now: datetime,
) -> ReportingWindowSchema:
    if preset == "custom":
        if start_date is None or end_date is None:
            raise AppError(
                "Custom reporting periods require both start_date and end_date.",
                code="invalid_reporting_period",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if start_date > end_date:
            raise AppError(
                "start_date must be earlier than or equal to end_date.",
                code="invalid_reporting_period",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        span_days = (end_date - start_date).days + 1
        if span_days > 366:
            raise AppError(
                "Custom reporting periods cannot exceed 366 days.",
                code="invalid_reporting_period",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        start_at = datetime.combine(start_date, time.min, tzinfo=UTC)
        end_at = min(now, datetime.combine(end_date, time.max, tzinfo=UTC))
        granularity: str = "hour" if span_days <= 2 else "day"
        return ReportingWindowSchema(
            preset="custom",
            start_at=start_at,
            end_at=end_at,
            label=f"{start_date.isoformat()} to {end_date.isoformat()}",
            bucket_granularity=granularity,  # type: ignore[arg-type]
        )

    if start_date is not None or end_date is not None:
        raise AppError(
            "start_date and end_date are only accepted when period='custom'.",
            code="invalid_reporting_period",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if preset == "24h":
        return ReportingWindowSchema(
            preset="24h",
            start_at=now - timedelta(hours=24),
            end_at=now,
            label="Last 24 hours",
            bucket_granularity="hour",
        )
    days_map = {"7d": 7, "30d": 30, "90d": 90}
    days = days_map[preset]
    return ReportingWindowSchema(
        preset=preset,
        start_at=(now - timedelta(days=days - 1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        ),
        end_at=now,
        label=f"Last {days} days",
        bucket_granularity="day",
    )


def _format_audit_description(action: str, metadata: dict[str, Any] | None) -> str:
    meta = metadata or {}
    if action == "rbac.role.created":
        return f"Created custom role '{meta.get('name', 'Custom Role')}'."
    if action == "rbac.role.updated":
        return f"Updated permissions on role '{meta.get('name', 'Custom Role')}'."
    if action == "rbac.role.deleted":
        return f"Deleted custom role '{meta.get('name', 'Custom Role')}'."
    if action == "rbac.member_roles.updated":
        return f"Updated member role assignments ({', '.join(meta.get('roles', [])) or 'updated'})."
    if action == "rbac.member_status.updated":
        return f"Changed member status to {meta.get('new_status', 'updated')}."
    if action == "invitation.sent":
        return f"Sent team invitation to {meta.get('email', 'member')}."
    if action == "invitation.accepted":
        return f"Team invitation accepted by {meta.get('email', 'member')}."
    if action == "invitation.revoked":
        return f"Revoked pending invitation for {meta.get('email', 'member')}."
    if action == "onboarding.completed":
        return "Completed organization onboarding workflow setup."
    if action == "knowledge.source.created":
        return f"Added knowledge source '{meta.get('name', meta.get('url', 'source'))}'."
    if action == "knowledge.source.retried":
        return "Retried knowledge source ingestion."
    if action == "knowledge.source.deleted":
        return f"Removed knowledge source '{meta.get('name', 'source')}'."
    return action.replace(".", " ").capitalize() + "."


def _format_duration_seconds(seconds: float) -> str:
    sec = round(seconds)
    if sec < 60:
        return f"{sec}s"
    mins, rem = divmod(sec, 60)
    if mins < 60:
        return f"{mins}m {rem}s"
    hrs, rem_m = divmod(mins, 60)
    return f"{hrs}h {rem_m}m"


def _build_support_kpis_spec(
    can_view_metrics: bool,
    stats: dict[str, int | float | None] | None = None,
    ticket_stats: dict[str, int] | None = None,
) -> list[DashboardKpiMetric]:
    if not can_view_metrics:
        return []

    tot = int(stats["total_conversations"] or 0) if stats is not None else None
    opn = int(stats["open_conversations"] or 0) if stats is not None else None
    ai_res = int(stats["ai_resolved_conversations"] or 0) if stats is not None else None
    hum_res = int(stats["human_resolved_conversations"] or 0) if stats is not None else None
    esc = int(stats["human_escalated_conversations"] or 0) if stats is not None else None
    avg_frt = stats["avg_first_response_seconds"] if stats is not None else None
    res_rate = stats["resolution_rate"] if stats is not None else None
    has_convs = stats is not None
    has_tickets = ticket_stats is not None
    t_created = ticket_stats["tickets_created"] if ticket_stats is not None else None
    t_open = ticket_stats["open_tickets"] if ticket_stats is not None else None
    t_resolved = ticket_stats["resolved_tickets"] if ticket_stats is not None else None
    t_risk = ticket_stats["sla_at_risk_tickets"] if ticket_stats is not None else None
    sla_breaches = ticket_stats["sla_breaches"] if ticket_stats is not None else None

    specs: list[tuple[dict[str, Any], float | int | None, str | None, str | None]] = [
        (
            {
                "key": "total_conversations",
                "label": "Total Conversations",
                "unit": "conversations",
                "window_type": "period",
                "formula": "COUNT(DISTINCT conversations.id) created within [start_at, end_at]",
                "data_source": "conversations",
                "empty_behavior": (
                    "Unavailable before first conversation; 0 for empty windows once active."
                ),
                "detail_href": "/app/inbox",
            },
            tot,
            str(tot) if tot is not None else None,
            None if has_convs else "No customer conversations recorded in this workspace yet.",
        ),
        (
            {
                "key": "open_conversations",
                "label": "Open Conversations",
                "unit": "conversations",
                "window_type": "current_state",
                "formula": "COUNT(conversations.id) WHERE status IN ('open', 'pending')",
                "data_source": "conversations",
                "empty_behavior": (
                    "Unavailable before first conversation; 0 when no open threads exist."
                ),
                "detail_href": "/app/inbox?queue=open",
            },
            opn,
            str(opn) if opn is not None else None,
            None if has_convs else "No customer conversations recorded in this workspace yet.",
        ),
        (
            {
                "key": "ai_resolved_conversations",
                "label": "AI-Resolved Conversations",
                "unit": "conversations",
                "window_type": "period",
                "formula": (
                    "COUNT(DISTINCT conversations.id) WHERE status = 'resolved' "
                    "AND resolution_type = 'ai_verified' AND human_participated = false "
                    "AND resolved_at IN window"
                ),
                "data_source": "conversations",
                "empty_behavior": (
                    "Excludes onboarding test runs; never infers resolution from AI message alone."
                ),
                "detail_href": "/app/inbox?queue=ai_handled",
            },
            ai_res,
            str(ai_res) if ai_res is not None else None,
            (
                None
                if has_convs
                else "Verified customer AI resolution outcomes await persisted conversations."
            ),
        ),
        (
            {
                "key": "human_resolved_conversations",
                "label": "Human-Resolved Conversations",
                "unit": "conversations",
                "window_type": "period",
                "formula": (
                    "COUNT(DISTINCT conversations.id) WHERE status = 'resolved' "
                    "AND resolution_type = 'human_resolved' AND resolved_at IN window"
                ),
                "data_source": "conversations",
                "empty_behavior": "0 when zero human-resolved threads closed inside window.",
                "detail_href": "/app/inbox?queue=resolved",
            },
            hum_res,
            str(hum_res) if hum_res is not None else None,
            None if has_convs else "No customer conversations recorded in this workspace yet.",
        ),
        (
            {
                "key": "human_escalated_conversations",
                "label": "Human-Escalated Conversations",
                "unit": "conversations",
                "window_type": "period",
                "formula": (
                    "COUNT(DISTINCT conversations.id) WHERE is_escalated = true "
                    "AND escalated_at IN [start_at, end_at]"
                ),
                "data_source": "conversations",
                "empty_behavior": (
                    "Tracks customer thread escalations once Inbox conversations exist."
                ),
                "detail_href": "/app/inbox?queue=escalated",
            },
            esc,
            str(esc) if esc is not None else None,
            (
                None
                if has_convs
                else "Customer handoff escalation records await persisted conversations."
            ),
        ),
        (
            {
                "key": "avg_first_response_seconds",
                "label": "Avg First Human Response",
                "unit": "seconds",
                "window_type": "period",
                "formula": (
                    "AVG(EXTRACT(EPOCH FROM (first_human_response_at - first_customer_message_at)))"
                ),
                "data_source": "conversations + conversation_messages",
                "empty_behavior": (
                    "Measures first qualifying human reply; excludes internal notes and AI runs."
                ),
                "detail_href": None,
            },
            avg_frt,
            _format_duration_seconds(float(avg_frt)) if avg_frt is not None else None,
            (
                None
                if avg_frt is not None
                else "No customer conversations in window received a qualifying human agent reply."
            ),
        ),
        (
            {
                "key": "csat_score",
                "label": "Customer Satisfaction (CSAT)",
                "unit": "percent",
                "window_type": "period",
                "formula": "(COUNT(rating >= 4) / NULLIF(COUNT(*), 0)) * 100",
                "data_source": "csat_ratings (pending Feedback module)",
                "empty_behavior": "Never fabricates 100% or 0% when zero ratings are submitted.",
                "detail_href": None,
            },
            None,
            None,
            "No CSAT ratings exist until post-conversation feedback collection is active.",
        ),
        (
            {
                "key": "resolution_rate",
                "label": "Resolution Rate",
                "unit": "percent",
                "window_type": "period",
                "formula": (
                    "(COUNT(status = 'resolved' AND resolved_at IN window) / "
                    "NULLIF(COUNT(created_at IN window OR resolved_at IN window), 0)) * 100"
                ),
                "data_source": "conversations",
                "empty_behavior": "Reports unavailable cleanly when eligible denominator is zero.",
                "detail_href": None,
            },
            res_rate,
            f"{res_rate}%" if res_rate is not None else None,
            (
                None
                if res_rate is not None
                else "Zero eligible conversations created or resolved inside this window."
            ),
        ),
        (
            {
                "key": "sla_breach_count",
                "label": "SLA Breaches",
                "unit": "breaches",
                "window_type": "period",
                "formula": (
                    "COUNT(sla_execution_records.id) WHERE breached_at IN [start_at, end_at]"
                ),
                "data_source": (
                    "sla_policies + sla_execution_records"
                    if has_tickets
                    else "sla_policies + sla_execution_records (no policies/tickets yet)"
                ),
                "empty_behavior": (
                    "Explicitly reports unavailable rather than zero before "
                    "tickets or SLA policies exist."
                ),
                "detail_href": "/app/tickets?queue=sla_breached" if has_tickets else None,
            },
            sla_breaches,
            str(sla_breaches) if sla_breaches is not None else None,
            None if has_tickets else "SLA policy rules and breach timers are not yet instrumented.",
        ),
        (
            {
                "key": "tickets_created",
                "label": "Tickets Created",
                "unit": "tickets",
                "window_type": "period",
                "formula": "COUNT(tickets.id) created within [start_at, end_at]",
                "data_source": "tickets",
                "empty_behavior": "Unavailable before first ticket or SLA policy.",
                "detail_href": "/app/tickets" if has_tickets else None,
            },
            t_created,
            str(t_created) if t_created is not None else None,
            None if has_tickets else "No tickets or SLA policies recorded in this workspace yet.",
        ),
        (
            {
                "key": "open_tickets",
                "label": "Open Tickets",
                "unit": "tickets",
                "window_type": "current_state",
                "formula": (
                    "COUNT(tickets.id) WHERE status IN ('new', 'open', 'pending', 'on_hold')"
                ),
                "data_source": "tickets",
                "empty_behavior": "Unavailable before first ticket or SLA policy.",
                "detail_href": "/app/tickets?queue=open" if has_tickets else None,
            },
            t_open,
            str(t_open) if t_open is not None else None,
            None if has_tickets else "No tickets or SLA policies recorded in this workspace yet.",
        ),
        (
            {
                "key": "resolved_tickets",
                "label": "Resolved Tickets",
                "unit": "tickets",
                "window_type": "period",
                "formula": "COUNT(tickets.id) WHERE resolved_at IN [start_at, end_at]",
                "data_source": "tickets",
                "empty_behavior": "Unavailable before first ticket or SLA policy.",
                "detail_href": "/app/tickets" if has_tickets else None,
            },
            t_resolved,
            str(t_resolved) if t_resolved is not None else None,
            None if has_tickets else "No tickets or SLA policies recorded in this workspace yet.",
        ),
        (
            {
                "key": "sla_at_risk_tickets",
                "label": "SLA At-Risk",
                "unit": "tickets",
                "window_type": "current_state",
                "formula": "COUNT(DISTINCT ticket_id) WITH open SLA execution state = 'warning'",
                "data_source": "sla_execution_records",
                "empty_behavior": "Unavailable before first ticket or SLA policy.",
                "detail_href": "/app/tickets?queue=sla_at_risk" if has_tickets else None,
            },
            t_risk,
            str(t_risk) if t_risk is not None else None,
            None if has_tickets else "No tickets or SLA policies recorded in this workspace yet.",
        ),
    ]

    return [
        DashboardKpiMetric(
            key=meta["key"],
            label=meta["label"],
            category="support_operations",
            value=val,
            formatted_value=fmt,
            unit=meta["unit"],
            data_status="available" if val is not None else "unavailable",
            availability_reason=reason,
            window_type=meta["window_type"],
            formula=meta["formula"],
            data_source=meta["data_source"],
            empty_behavior=meta["empty_behavior"],
            detail_href=meta["detail_href"],
        )
        for meta, val, fmt, reason in specs
    ]


class DashboardService:
    """Tenant-isolated, permission-aware aggregation service for `/api/v1/dashboard`."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repo = DashboardRepository(session)
        self._authz = AuthorizationService(session)

    def _require_dashboard_access(self, tenant: TenantContext) -> None:
        if not self._authz.has_any_permission(tenant.permissions, _DASHBOARD_ACCESS_PERMISSIONS):
            raise AuthorizationError(
                "Your role does not permit viewing workspace dashboard telemetry."
            )

    def _capabilities(self, tenant: TenantContext) -> DashboardCapabilityFlags:
        perms = tenant.permissions
        return DashboardCapabilityFlags(
            can_view_metrics=self._authz.has_any_permission(perms, _METRICS_VIEW_PERMISSIONS),
            can_view_trends=self._authz.has_any_permission(perms, _TRENDS_VIEW_PERMISSIONS),
            can_view_knowledge=self._authz.has_permission(perms, "knowledge.read"),
            can_view_ai_health=self._authz.has_any_permission(perms, _AI_HEALTH_PERMISSIONS),
            can_view_team_workload=self._authz.has_any_permission(
                perms, _TEAM_ORG_PERMISSIONS + _TEAM_SELF_PERMISSIONS
            ),
            can_view_org_members=self._authz.has_any_permission(perms, _TEAM_ORG_PERMISSIONS),
            can_manage_team=self._authz.has_any_permission(
                perms, ("members.manage", "roles.assign")
            ),
            can_view_audit_logs=self._authz.has_permission(perms, "audit_logs.read"),
            can_configure_onboarding=self._authz.has_any_permission(
                perms, _ONBOARDING_CONFIG_PERMISSIONS
            ),
            can_configure_ai=self._authz.has_permission(perms, "ai.configure"),
            can_create_knowledge=self._authz.has_permission(perms, "knowledge.create"),
        )

    def _scoped_user_for_conversations(self, tenant: TenantContext) -> UUID | None:
        if self._authz.has_any_permission(
            tenant.permissions, ("conversations.read_all", "analytics.read")
        ):
            return None
        return tenant.actor_id

    def _scoped_user_for_tickets(self, tenant: TenantContext) -> UUID | None:
        if self._authz.has_any_permission(
            tenant.permissions, ("tickets.read_all", "analytics.read")
        ):
            return None
        return tenant.actor_id

    async def _build_support_kpis_for_tenant(
        self,
        *,
        tenant: TenantContext,
        window: ReportingWindowSchema,
        can_view: bool,
    ) -> list[DashboardKpiMetric]:
        if not can_view:
            return []
        scoped_uid = self._scoped_user_for_conversations(tenant)
        total_org_convs = await self._repo.count_total_org_conversations(
            tenant.organization_id, scoped_to_user_id=scoped_uid
        )
        conv_stats = (
            await self._repo.get_conversation_kpi_aggregates(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                scoped_to_user_id=scoped_uid,
            )
            if total_org_convs > 0
            else None
        )

        scoped_ticket_uid = self._scoped_user_for_tickets(tenant)
        tot_t, tot_p, tot_c = await self._repo.count_total_org_tickets_and_slas(
            tenant.organization_id, scoped_to_user_id=scoped_ticket_uid
        )
        ticket_stats = (
            await self._repo.get_ticket_and_sla_kpi_aggregates(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                scoped_to_user_id=scoped_ticket_uid,
            )
            if (tot_t > 0 or tot_p > 0 or tot_c > 0)
            else None
        )
        return _build_support_kpis_spec(True, conv_stats, ticket_stats)

    async def get_metrics(
        self,
        *,
        tenant: TenantContext,
        period: ReportingPreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        refresh: bool = False,
    ) -> DashboardMetricsResponse:
        if not self._authz.has_any_permission(tenant.permissions, _METRICS_VIEW_PERMISSIONS):
            raise AuthorizationError("Missing permission to view organization dashboard KPIs.")

        now = datetime.now(UTC)
        window = _resolve_reporting_window(
            preset=period, start_date=start_date, end_date=end_date, now=now
        )
        period_key = f"{period}:{start_date or ''}:{end_date or ''}"
        org_ver = await get_org_cache_version(tenant.organization_id, self._settings)
        cache_key = build_dashboard_cache_key(
            organization_id=tenant.organization_id,
            org_version=org_ver,
            endpoint="metrics",
            period_key=period_key,
            permissions=tenant.permissions,
        )

        cache_status = "not_configured"
        if not refresh:
            cached, cache_status = await read_cached_json(cache_key, self._settings)
            if cached is not None:
                cached["cache_hit"] = True
                cached["redis_cache_status"] = cache_status
                return DashboardMetricsResponse.model_validate(cached)

        caps = self._capabilities(tenant)
        foundation_kpis = await self._build_foundation_kpis(
            tenant=tenant, window=window, now=now, caps=caps
        )
        support_kpis = await self._build_support_kpis_for_tenant(
            tenant=tenant, window=window, can_view=True
        )
        resp = DashboardMetricsResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=now,
            cache_hit=False,
            redis_cache_status=cache_status,
            support_kpis=support_kpis,
            foundation_kpis=foundation_kpis,
        )
        cache_status = await write_cached_json(
            cache_key, resp.model_dump(mode="json"), self._settings
        )
        resp.redis_cache_status = cache_status
        return resp

    async def _build_foundation_kpis(
        self,
        *,
        tenant: TenantContext,
        window: ReportingWindowSchema,
        now: datetime,
        caps: DashboardCapabilityFlags,
    ) -> list[DashboardKpiMetric]:
        items: list[DashboardKpiMetric] = []
        org_id = tenant.organization_id

        onboarding = await self._repo.get_onboarding(org_id)
        total_steps = len(STEP_DEFINITIONS)
        completed_steps = len(onboarding.completed_steps) if onboarding else 0
        items.append(
            DashboardKpiMetric(
                key="onboarding_completion",
                label="Setup Progress",
                category="workspace_foundation",
                value=completed_steps,
                formatted_value=f"{completed_steps}/{total_steps}",
                unit="steps",
                data_status="available",
                window_type="current_state",
                formula="COUNT(completed_steps) / 12 steps in organization_onboardings",
                data_source="organization_onboardings",
                empty_behavior="0/12 until setup begins.",
                detail_href="/app/onboarding" if caps.can_configure_onboarding else None,
            )
        )

        if caps.can_view_org_members:
            active_members, _ = await self._repo.get_member_status_counts(org_id)
            items.append(
                DashboardKpiMetric(
                    key="active_team_members",
                    label="Active Team Members",
                    category="workspace_foundation",
                    value=active_members,
                    formatted_value=str(active_members),
                    unit="members",
                    data_status="available",
                    window_type="current_state",
                    formula="COUNT(organization_memberships.id) WHERE status = 'active'",
                    data_source="organization_memberships",
                    empty_behavior="Includes at least the Organization Owner.",
                    detail_href="/app/settings/team" if caps.can_view_org_members else None,
                )
            )
            pending_invites = await self._repo.count_active_pending_invitations(org_id, now)
            items.append(
                DashboardKpiMetric(
                    key="pending_invitations",
                    label="Pending Invitations",
                    category="workspace_foundation",
                    value=pending_invites,
                    formatted_value=str(pending_invites),
                    unit="invites",
                    data_status="available",
                    window_type="current_state",
                    formula=(
                        "COUNT(team_invitations.id) WHERE status = 'pending' AND expires_at > now"
                    ),
                    data_source="team_invitations",
                    empty_behavior="0 when all invites are accepted, expired, or revoked.",
                    detail_href="/app/settings/team" if caps.can_manage_team else None,
                )
            )

        if caps.can_view_knowledge:
            status_counts, total_chunks, _ = await self._repo.get_knowledge_health_aggregates(
                org_id
            )
            total_sources = sum(status_counts.values())
            indexed_sources = status_counts.get("indexed", 0)
            items.append(
                DashboardKpiMetric(
                    key="knowledge_sources_total",
                    label="Knowledge Sources",
                    category="workspace_foundation",
                    value=total_sources,
                    formatted_value=f"{indexed_sources} indexed / {total_sources}",
                    unit="sources",
                    data_status="available",
                    window_type="current_state",
                    formula=f"COUNT(knowledge_sources.id); {total_chunks} extracted chunk(s)",
                    data_source="knowledge_sources + knowledge_documents",
                    empty_behavior="0 until files, websites, or FAQs are added.",
                    detail_href="/app/onboarding/knowledge" if caps.can_create_knowledge else None,
                )
            )

        ai_summary, avg_latency = await self._repo.get_ai_execution_summary(
            org_id, start_at=window.start_at, end_at=window.end_at
        )
        items.append(
            DashboardKpiMetric(
                key="ai_execution_runs",
                label="AI Test & Runtime Runs",
                category="workspace_foundation",
                value=ai_summary["total"],
                formatted_value=(
                    f"{ai_summary['total']} ({int(avg_latency)} ms avg)"
                    if avg_latency is not None
                    else str(ai_summary["total"])
                ),
                unit="executions",
                data_status="available",
                window_type="period",
                formula="COUNT(ai_execution_events.id) WHERE created_at IN [start_at, end_at]",
                data_source="ai_execution_events",
                empty_behavior="0 runs until Test AI Agent or live AI executions occur.",
                detail_href="/app/onboarding/test-agent" if caps.can_view_ai_health else None,
            )
        )
        return items

    async def get_trends(
        self,
        *,
        tenant: TenantContext,
        period: ReportingPreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> DashboardTrendsResponse:
        if not self._authz.has_any_permission(tenant.permissions, _TRENDS_VIEW_PERMISSIONS):
            raise AuthorizationError("Missing permission to view operational trends.")

        now = datetime.now(UTC)
        window = _resolve_reporting_window(
            preset=period, start_date=start_date, end_date=end_date, now=now
        )
        ai_rows, ks_dates, op_dates = await self._repo.list_window_timestamps_for_trends(
            tenant.organization_id, start_at=window.start_at, end_at=window.end_at
        )

        can_knowledge = self._authz.has_permission(tenant.permissions, "knowledge.read")
        scoped_uid = self._scoped_user_for_conversations(tenant)
        total_org_convs = await self._repo.count_total_org_conversations(
            tenant.organization_id, scoped_to_user_id=scoped_uid
        )
        conv_created_dates: list[datetime] = []
        conv_resolved_dates: list[datetime] = []
        channel_dist: dict[str, int] = {}
        if total_org_convs > 0:
            (
                conv_created_dates,
                conv_resolved_dates,
                channel_dist,
            ) = await self._repo.list_conversation_trends_and_channels(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                scoped_to_user_id=scoped_uid,
            )

        buckets_order, buckets = _init_time_buckets(window)

        for created_at, ev_status, escalated, refused in ai_rows:
            key = _bucket_key(_ensure_utc(created_at), window.bucket_granularity)
            if key not in buckets:
                continue
            pt = buckets[key]
            pt["ai_runs"] += 1
            if ev_status == "succeeded":
                pt["ai_succeeded"] += 1
            if escalated:
                pt["ai_escalated"] += 1
            if refused:
                pt["ai_refused"] += 1
            if ev_status in {"failed", "provider_unavailable"}:
                pt["ai_failed"] += 1

        if can_knowledge:
            for dt in ks_dates:
                key = _bucket_key(_ensure_utc(dt), window.bucket_granularity)
                if key in buckets:
                    buckets[key]["knowledge_sources_added"] += 1

        for dt in op_dates:
            key = _bucket_key(_ensure_utc(dt), window.bucket_granularity)
            if key in buckets:
                buckets[key]["operational_events"] += 1

        for dt in conv_created_dates:
            key = _bucket_key(_ensure_utc(dt), window.bucket_granularity)
            if key in buckets:
                buckets[key]["conversations_created"] += 1

        for dt in conv_resolved_dates:
            key = _bucket_key(_ensure_utc(dt), window.bucket_granularity)
            if key in buckets:
                buckets[key]["conversations_resolved"] += 1

        series = [
            TrendBucketPoint(
                bucket=key,
                label=buckets[key]["label"],
                conversations_created=buckets[key]["conversations_created"],
                conversations_resolved=buckets[key]["conversations_resolved"],
                ai_runs=buckets[key]["ai_runs"],
                ai_succeeded=buckets[key]["ai_succeeded"],
                ai_escalated=buckets[key]["ai_escalated"],
                ai_refused=buckets[key]["ai_refused"],
                ai_failed=buckets[key]["ai_failed"],
                knowledge_sources_added=buckets[key]["knowledge_sources_added"],
                operational_events=buckets[key]["operational_events"],
            )
            for key in buckets_order
        ]

        totals = {
            "conversations_created": sum(s.conversations_created for s in series),
            "conversations_resolved": sum(s.conversations_resolved for s in series),
            "ai_runs": sum(s.ai_runs for s in series),
            "ai_succeeded": sum(s.ai_succeeded for s in series),
            "ai_escalated": sum(s.ai_escalated for s in series),
            "ai_refused": sum(s.ai_refused for s in series),
            "ai_failed": sum(s.ai_failed for s in series),
            "knowledge_sources_added": sum(s.knowledge_sources_added for s in series),
            "operational_events": sum(s.operational_events for s in series),
        }

        convs_ready = total_org_convs > 0
        return DashboardTrendsResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=now,
            support_conversations_available=convs_ready,
            support_conversations_message=(
                "Live conversation volume and resolution trends reflect Support Inbox records."
                if convs_ready
                else (
                    "Conversation volume, channel mix, and resolution trends appear as "
                    "threads arrive."
                )
            ),
            series=series,
            totals_in_window=totals,
            channel_distribution=channel_dist,
        )

    async def get_knowledge_health(
        self,
        *,
        tenant: TenantContext,
    ) -> DashboardKnowledgeHealthResponse:
        if not self._authz.has_permission(tenant.permissions, "knowledge.read"):
            raise AuthorizationError("Missing required permission knowledge.read.")

        now = datetime.now(UTC)
        counts, total_chunks, recent = await self._repo.get_knowledge_health_aggregates(
            tenant.organization_id
        )
        doc_counts, indexed_chunks = await self._repo.get_knowledge_document_health_aggregates(
            tenant.organization_id
        )
        deps = await inspect_ingestion_dependencies(self._settings)
        embed = inspect_embedding_readiness(self._settings)
        return DashboardKnowledgeHealthResponse(
            organization_id=tenant.organization_id,
            generated_at=now,
            total_sources=sum(counts.values()),
            indexed_sources=counts.get("indexed", 0),
            processing_sources=counts.get("processing", 0),
            pending_sources=counts.get("pending", 0),
            failed_sources=counts.get("failed", 0),
            disabled_sources=counts.get("disabled", 0),
            total_chunks=total_chunks,
            total_documents=sum(doc_counts.values()),
            indexed_documents=doc_counts.get("indexed", 0),
            processing_documents=(
                doc_counts.get("processing", 0) + doc_counts.get("pending", 0)
            ),
            blocked_documents=doc_counts.get("blocked_unconfigured", 0),
            failed_documents=doc_counts.get("failed", 0) + doc_counts.get("stale", 0),
            indexed_chunks=indexed_chunks,
            redis_status=deps.redis_status,
            qdrant_status=deps.qdrant_status,
            async_worker_available=deps.async_worker_available,
            vector_index_available=deps.vector_index_available,
            embedding_configured=embed.configured,
            embedding_status=embed.status,
            embedding_message=embed.message,
            dependency_message=deps.message,
            recent_sources=[
                KnowledgeSourceSummaryItem(
                    id=src.id,
                    name=src.name,
                    source_type=src.source_type,
                    status=src.status,
                    chunk_count=src.chunk_count,
                    error_message=src.error_message,
                    updated_at=src.updated_at,
                    last_synced_at=src.last_synced_at,
                )
                for src in recent
            ],
        )

    async def get_ai_health(
        self,
        *,
        tenant: TenantContext,
        period: ReportingPreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> DashboardAiHealthResponse:
        if not self._authz.has_any_permission(tenant.permissions, _AI_HEALTH_PERMISSIONS):
            raise AuthorizationError("Missing permission to inspect AI performance telemetry.")

        now = datetime.now(UTC)
        window = _resolve_reporting_window(
            preset=period, start_date=start_date, end_date=end_date, now=now
        )
        ai_cfg = await self._repo.get_ai_config(tenant.organization_id)
        summary, avg_latency = await self._repo.get_ai_execution_summary(
            tenant.organization_id, start_at=window.start_at, end_at=window.end_at
        )
        caps = inspect_provider_capabilities(self._settings)
        selected_cap = (
            next((c for c in caps if c.name == ai_cfg.provider), None) if ai_cfg else None
        )
        provider_ready = bool(
            selected_cap and selected_cap.configured and selected_cap.adapter_available
        )

        if ai_cfg is None:
            note = "AI agent configuration has not been saved yet; complete AI Setup to configure."
        elif not provider_ready:
            note = (
                selected_cap.detail
                if selected_cap
                else "Selected AI provider adapter or credentials are unavailable."
            )
        elif summary["total"] == 0:
            note = "AI provider credentials are configured; zero execution runs recorded in window."
        else:
            note = (
                "Metrics reflect real persisted AI execution traces. Failed or unconfigured "
                "calls never count as resolutions."
            )

        return DashboardAiHealthResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=now,
            configured=ai_cfg is not None,
            agent_name=ai_cfg.agent_name if ai_cfg else None,
            provider=ai_cfg.provider if ai_cfg else None,
            model_name=ai_cfg.model_name if ai_cfg else None,
            response_behavior=ai_cfg.response_behavior if ai_cfg else None,
            provider_ready=provider_ready,
            total_executions_in_window=summary["total"],
            succeeded_executions=summary["succeeded"],
            refused_insufficient_evidence=summary["refused"],
            escalated_executions=summary["escalated"],
            failed_or_unavailable_executions=summary["failed_or_unavailable"],
            avg_latency_ms=avg_latency,
            provider_capabilities=[
                DashboardProviderCapability(
                    name=c.name,
                    configured=c.configured,
                    adapter_available=c.adapter_available,
                    detail=c.detail,
                )
                for c in caps
            ],
            conversation_metrics_available=False,
            instrumentation_note=note,
        )

    async def get_team_workload(
        self,
        *,
        tenant: TenantContext,
    ) -> DashboardTeamWorkloadResponse:
        can_org = self._authz.has_any_permission(tenant.permissions, _TEAM_ORG_PERMISSIONS)
        can_self = self._authz.has_any_permission(tenant.permissions, _TEAM_SELF_PERMISSIONS)
        if not can_org and not can_self:
            raise AuthorizationError("Missing permission to view team operational workload.")

        now = datetime.now(UTC)
        total_org_convs = await self._repo.count_total_org_conversations(
            tenant.organization_id,
            scoped_to_user_id=None if can_org else tenant.actor_id,
        )
        inbox_live = total_org_convs > 0

        if not can_org:
            assigned_mine, _ = (
                await self._repo.get_open_assignment_counts(
                    tenant.organization_id,
                    actor_user_id=tenant.actor_id,
                    self_only=True,
                )
                if inbox_live
                else (None, None)
            )
            return DashboardTeamWorkloadResponse(
                organization_id=tenant.organization_id,
                generated_at=now,
                scope="self",
                active_members_count=None,
                disabled_members_count=None,
                support_agents_count=None,
                support_managers_count=None,
                pending_invitations_count=None,
                assigned_conversations_count=assigned_mine,
                unassigned_conversations_count=None,
                role_distribution=[],
                inbox_operational=inbox_live,
                workload_note=(
                    (
                        "Showing your active queue count; org directory visibility requires "
                        "members.read."
                    )
                    if inbox_live
                    else "Personal queue metrics activate automatically once threads are assigned."
                ),
            )

        active_members, disabled_members = await self._repo.get_member_status_counts(
            tenant.organization_id
        )
        dist_rows = await self._repo.get_active_role_distribution(tenant.organization_id)
        by_slug = {slug: cnt for slug, _, cnt in dist_rows}

        can_view_invites = self._authz.has_any_permission(
            tenant.permissions, ("members.read", "members.manage")
        )
        pending_invites = (
            await self._repo.count_active_pending_invitations(tenant.organization_id, now)
            if can_view_invites
            else None
        )
        assigned_count, unassigned_count = (
            await self._repo.get_open_assignment_counts(tenant.organization_id)
            if inbox_live
            else (None, None)
        )

        return DashboardTeamWorkloadResponse(
            organization_id=tenant.organization_id,
            generated_at=now,
            scope="organization",
            active_members_count=active_members,
            disabled_members_count=disabled_members,
            support_agents_count=by_slug.get("support_agent", 0),
            support_managers_count=by_slug.get("support_manager", 0),
            pending_invitations_count=pending_invites,
            assigned_conversations_count=assigned_count,
            unassigned_conversations_count=unassigned_count,
            role_distribution=[
                TeamRoleWorkloadCount(role_slug=slug, role_name=name, member_count=cnt)
                for slug, name, cnt in dist_rows
            ],
            inbox_operational=inbox_live,
            workload_note=(
                "Active conversation queue assignments paired with RBAC team staffing."
                if inbox_live
                else (
                    "Assignment counts activate automatically once conversations exist in "
                    "workspace."
                )
            ),
        )

    async def get_activity(
        self,
        *,
        tenant: TenantContext,
        limit: int = 12,
        offset: int = 0,
        category: str | None = None,
    ) -> DashboardActivityResponse:
        self._require_dashboard_access(tenant)
        safe_limit = max(1, min(limit, 50))
        safe_offset = max(0, offset)
        now = datetime.now(UTC)

        allowed_op_categories = self._permitted_operational_categories(tenant)
        include_audits = self._authz.has_permission(tenant.permissions, "audit_logs.read")

        if category and category != "all":
            if category == "audit":
                allowed_op_categories = ()
            else:
                include_audits = False
                allowed_op_categories = tuple(c for c in allowed_op_categories if c == category)

        fetch_window = safe_offset + safe_limit
        op_events = await self._repo.list_permitted_operational_events(
            tenant.organization_id,
            allowed_categories=allowed_op_categories,
            limit=fetch_window,
        )
        op_total = await self._repo.count_permitted_operational_events(
            tenant.organization_id,
            allowed_categories=allowed_op_categories,
        )

        audit_events = (
            await self._repo.list_recent_audit_events(tenant.organization_id, limit=fetch_window)
            if include_audits
            else []
        )
        audit_total = (
            await self._repo.count_audit_events(tenant.organization_id) if include_audits else 0
        )

        actor_ids: set[UUID] = set()
        for ev in op_events:
            if ev.actor_user_id:
                actor_ids.add(ev.actor_user_id)
        for aev in audit_events:
            if aev.actor_user_id:
                actor_ids.add(aev.actor_user_id)
        actor_names = await self._repo.resolve_user_names(actor_ids)

        combined: list[DashboardActivityItem] = []
        for ev in op_events:
            combined.append(
                DashboardActivityItem(
                    id=ev.id,
                    source="operational",
                    category=ev.category,
                    action=ev.event_type,
                    outcome=ev.outcome,
                    description=ev.summary,
                    actor_user_id=ev.actor_user_id,
                    actor_name=actor_names.get(ev.actor_user_id) if ev.actor_user_id else None,
                    subject_type=ev.subject_type,
                    subject_id=ev.subject_id,
                    metadata=dict(ev.event_metadata or {}),
                    created_at=_ensure_utc(ev.created_at),
                )
            )
        for aev in audit_events:
            combined.append(
                DashboardActivityItem(
                    id=aev.id,
                    source="audit",
                    category="audit",
                    action=aev.action,
                    outcome="info",
                    description=_format_audit_description(aev.action, aev.event_metadata),
                    actor_user_id=aev.actor_user_id,
                    actor_name=actor_names.get(aev.actor_user_id) if aev.actor_user_id else None,
                    subject_type=aev.target_type,
                    subject_id=aev.target_id,
                    metadata=dict(aev.event_metadata or {}),
                    created_at=_ensure_utc(aev.created_at),
                )
            )

        combined.sort(key=lambda item: item.created_at, reverse=True)
        sliced = combined[safe_offset : safe_offset + safe_limit]
        total = op_total + audit_total

        return DashboardActivityResponse(
            organization_id=tenant.organization_id,
            generated_at=now,
            total=total,
            limit=safe_limit,
            offset=safe_offset,
            has_more=(safe_offset + len(sliced)) < total,
            audit_logs_included=include_audits,
            items=sliced,
        )

    def _permitted_operational_categories(self, tenant: TenantContext) -> tuple[str, ...]:
        perms = tenant.permissions
        cats: list[str] = []
        if self._authz.has_any_permission(perms, ("organization.read", "organization.update")):
            cats.extend(["onboarding", "widget"])
        if self._authz.has_permission(perms, "knowledge.read"):
            cats.append("knowledge")
        if self._authz.has_any_permission(perms, ("members.read", "members.manage")):
            cats.append("team")
        if self._authz.has_any_permission(
            perms, ("ai.configure", "ai.playground.use", "ai.evaluations.read", "analytics.read")
        ):
            cats.append("ai")
        if self._authz.has_any_permission(
            perms, ("conversations.read", "conversations.read_all", "conversations.read_assigned")
        ):
            cats.append("support")
        return tuple(dict.fromkeys(cats))

    async def get_overview(
        self,
        *,
        tenant: TenantContext,
        period: ReportingPreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        refresh: bool = False,
    ) -> DashboardOverviewResponse:
        self._require_dashboard_access(tenant)
        now = datetime.now(UTC)
        window = _resolve_reporting_window(
            preset=period, start_date=start_date, end_date=end_date, now=now
        )

        period_key = f"{period}:{start_date or ''}:{end_date or ''}"
        org_ver = await get_org_cache_version(tenant.organization_id, self._settings)
        cache_key = build_dashboard_cache_key(
            organization_id=tenant.organization_id,
            org_version=org_ver,
            endpoint="overview",
            period_key=period_key,
            permissions=tenant.permissions,
        )
        cache_status = "not_configured"
        if not refresh:
            cached, cache_status = await read_cached_json(cache_key, self._settings)
            if cached is not None:
                cached["cache_hit"] = True
                cached["redis_cache_status"] = cache_status
                return DashboardOverviewResponse.model_validate(cached)

        org = await self._repo.get_organization(tenant.organization_id)
        if org is None:
            raise AppError("Organization not found.", code="not_found", status_code=404)
        workspace = await self._repo.get_default_workspace(tenant.organization_id)
        onboarding = await self._repo.get_onboarding(tenant.organization_id)
        caps = self._capabilities(tenant)

        onb_status = onboarding.status if onboarding else "not_started"
        onb_completed = len(onboarding.completed_steps) if onboarding else 0
        onb_current = onboarding.current_step if onboarding else "welcome"
        context_info = DashboardContextInfo(
            organization_id=org.id,
            organization_name=org.name,
            organization_slug=org.slug,
            workspace_id=workspace.id if workspace else None,
            workspace_name=workspace.name if workspace else f"{org.name} Default Workspace",
            workspace_timezone=(workspace.timezone if workspace else org.timezone) or "UTC",
            workspace_language=(
                (workspace.default_language if workspace else org.default_language) or "en"
            ),
            onboarding_status=onb_status,
            onboarding_completed_steps=onb_completed,
            onboarding_total_steps=len(STEP_DEFINITIONS),
            onboarding_current_step=onb_current,
            onboarding_redirect_recommended=(
                onb_status == "not_started" and caps.can_configure_onboarding
            ),
        )

        foundation_kpis = await self._build_foundation_kpis(
            tenant=tenant, window=window, now=now, caps=caps
        )
        trends = (
            await self.get_trends(
                tenant=tenant, period=period, start_date=start_date, end_date=end_date
            )
            if caps.can_view_trends
            else None
        )
        ai_health = (
            await self.get_ai_health(
                tenant=tenant, period=period, start_date=start_date, end_date=end_date
            )
            if caps.can_view_ai_health
            else None
        )
        knowledge_health = (
            await self.get_knowledge_health(tenant=tenant) if caps.can_view_knowledge else None
        )
        team_workload = (
            await self.get_team_workload(tenant=tenant) if caps.can_view_team_workload else None
        )
        recent_activity = await self.get_activity(tenant=tenant, limit=10, offset=0)
        support_kpis = await self._build_support_kpis_for_tenant(
            tenant=tenant, window=window, can_view=caps.can_view_metrics
        )

        overview = DashboardOverviewResponse(
            context=context_info,
            capabilities=caps,
            window=window,
            generated_at=now,
            cache_hit=False,
            redis_cache_status=cache_status,
            support_kpis=support_kpis,
            foundation_kpis=foundation_kpis,
            trends=trends,
            ai_health=ai_health,
            knowledge_health=knowledge_health,
            team_workload=team_workload,
            recent_activity=recent_activity,
        )
        cache_status = await write_cached_json(
            cache_key, overview.model_dump(mode="json"), self._settings
        )
        overview.redis_cache_status = cache_status
        return overview


def _bucket_key(dt: datetime, granularity: str) -> str:
    if granularity == "hour":
        return dt.strftime("%Y-%m-%dT%H")
    return dt.strftime("%Y-%m-%d")


def _init_time_buckets(
    window: ReportingWindowSchema,
) -> tuple[list[str], dict[str, dict[str, Any]]]:
    order: list[str] = []
    data: dict[str, dict[str, Any]] = {}
    cursor = window.start_at
    end = window.end_at
    if window.bucket_granularity == "hour":
        cursor = cursor.replace(minute=0, second=0, microsecond=0)
        while cursor <= end and len(order) < 72:
            key = cursor.strftime("%Y-%m-%dT%H")
            if key not in data:
                order.append(key)
                data[key] = {
                    "label": cursor.strftime("%H:%M"),
                    "conversations_created": 0,
                    "conversations_resolved": 0,
                    "ai_runs": 0,
                    "ai_succeeded": 0,
                    "ai_escalated": 0,
                    "ai_refused": 0,
                    "ai_failed": 0,
                    "knowledge_sources_added": 0,
                    "operational_events": 0,
                }
            cursor += timedelta(hours=1)
    else:
        cursor = cursor.replace(hour=0, minute=0, second=0, microsecond=0)
        end_day = end.replace(hour=0, minute=0, second=0, microsecond=0)
        while cursor <= end_day and len(order) < 370:
            key = cursor.strftime("%Y-%m-%d")
            if key not in data:
                order.append(key)
                data[key] = {
                    "label": cursor.strftime("%b %d"),
                    "conversations_created": 0,
                    "conversations_resolved": 0,
                    "ai_runs": 0,
                    "ai_succeeded": 0,
                    "ai_escalated": 0,
                    "ai_refused": 0,
                    "ai_failed": 0,
                    "knowledge_sources_added": 0,
                    "operational_events": 0,
                }
            cursor += timedelta(days=1)
    return (order, data)
