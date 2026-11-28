"""Enterprise Analytics & Operational Intelligence aggregation, timezone, RBAC & CSV service."""

from __future__ import annotations

import csv
import hashlib
import io
import statistics
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, AuthorizationError
from app.core.security import TenantContext
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.analytics import (
    AgentPerformanceRow,
    AnalyticsAgentsResponse,
    AnalyticsAiResponse,
    AnalyticsBucketGranularity,
    AnalyticsCapabilities,
    AnalyticsConversationsResponse,
    AnalyticsDatePreset,
    AnalyticsFiltersMetadataResponse,
    AnalyticsKnowledgeResponse,
    AnalyticsMetricComparison,
    AnalyticsOverviewResponse,
    AnalyticsPerformanceResponse,
    AnalyticsReportKey,
    AnalyticsSlaResponse,
    AnalyticsTicketsResponse,
    AnalyticsWindowSchema,
    BreakdownItem,
    FilterOptionItem,
    KnowledgeCollectionCoverageRow,
    KnowledgeGapItem,
    PlatformAnalyticsResponse,
    SlaAgentBreakdownRow,
    SlaPolicyComplianceRow,
    TicketAgentBreakdownRow,
    TimeSeriesPoint,
)
from app.services.authorization_service import AuthorizationService
from app.services.dashboard_cache import (
    build_dashboard_cache_key,
    get_org_cache_version,
    read_cached_json,
    write_cached_json,
)
from app.services.retrieval_service import KnowledgeAccessController

_MAX_CUSTOM_DAYS = 366


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _safe_zoneinfo(tz_name: str | None) -> tuple[str, ZoneInfo]:
    candidate = (tz_name or "UTC").strip() or "UTC"
    try:
        return candidate, ZoneInfo(candidate)
    except ZoneInfoNotFoundError:
        return "UTC", ZoneInfo("UTC")


def _format_duration_seconds(seconds: float | None) -> str | None:
    if seconds is None:
        return None
    sec = round(seconds)
    if sec < 60:
        return f"{sec}s"
    mins, rem = divmod(sec, 60)
    if mins < 60:
        return f"{mins}m {rem}s"
    hrs, rem_m = divmod(mins, 60)
    if hrs < 24:
        return f"{hrs}h {rem_m}m"
    days, rem_h = divmod(hrs, 24)
    return f"{days}d {rem_h}h"


def _format_percent(val: float | None) -> str | None:
    if val is None:
        return None
    return f"{val:.1f}%"


def _format_int(val: float | int | None) -> str | None:
    if val is None:
        return None
    return f"{int(round(val)):,}"


def _format_ms(val: float | int | None) -> str | None:
    if val is None:
        return None
    return f"{int(round(val))} ms"


def _csv_safe(val: Any) -> str:
    """Neutralize formula-injection triggers on untrusted text without altering negative numbers."""
    if val is None:
        return ""
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, (int, float)):
        return str(val)
    s = str(val)
    stripped = s.lstrip()
    if s and (
        s[0] in ("=", "+", "-", "@", "\t", "\r")
        or (stripped and stripped[0] in ("=", "+", "-", "@"))
    ):
        return f"'{s}"
    return s


def _assignee_at_time(
    history: list[tuple[datetime, UUID | None, UUID | None]],
    event_at: datetime,
    fallback_assigned_uid: UUID | None,
) -> UUID | None:
    """Resolve assigned user ID at exact UTC timestamp from ordered assignment history."""
    if not history:
        return fallback_assigned_uid
    ev_utc = _ensure_utc(event_at)
    owner: UUID | None = history[0][1]
    for changed_at, _prev_uid, new_uid in history:
        if _ensure_utc(changed_at) <= ev_utc:
            owner = new_uid
        else:
            break
    return owner


def _stream_csv_chunks(
    header: list[str],
    rows: list[list[Any]],
    *,
    chunk_size: int = 200,
) -> Iterator[str]:
    """Yield RFC 4180 CSV slices incrementally so large exports do not buffer one giant string."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    for idx, row in enumerate(rows, start=1):
        writer.writerow(row)
        if idx % chunk_size == 0:
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)
    tail = buf.getvalue()
    if tail:
        yield tail


def resolve_analytics_window(
    *,
    preset: AnalyticsDatePreset,
    timezone_name: str | None,
    start_date: date | None = None,
    end_date: date | None = None,
    now_utc: datetime | None = None,
) -> tuple[AnalyticsWindowSchema, ZoneInfo]:
    """Compute org-timezone start-inclusive, end-exclusive [start, end) windows in UTC."""
    resolved_tz_name, tz = _safe_zoneinfo(timezone_name)
    now = _ensure_utc(now_utc or datetime.now(UTC))
    now_local = now.astimezone(tz)
    today_local = now_local.date()

    granularity: AnalyticsBucketGranularity = "day"

    if preset == "today":
        yest = today_local - timedelta(days=1)
        start_utc = datetime.combine(today_local, time.min, tzinfo=tz).astimezone(UTC)
        end_utc = now + timedelta(microseconds=1)
        elapsed_utc = max(timedelta(seconds=1), end_utc - start_utc)
        prev_start_utc = datetime.combine(yest, time.min, tzinfo=tz).astimezone(UTC)
        prev_end_utc = min(start_utc, prev_start_utc + elapsed_utc)
        local_start_date = today_local
        local_end_date = today_local
        granularity = "hour"
        label = f"Today ({today_local.isoformat()})"
        prev_label = f"Yesterday same elapsed window ({yest.isoformat()})"
    elif preset == "yesterday":
        yest = today_local - timedelta(days=1)
        prev_day = yest - timedelta(days=1)
        start_utc = datetime.combine(yest, time.min, tzinfo=tz).astimezone(UTC)
        end_utc = datetime.combine(today_local, time.min, tzinfo=tz).astimezone(UTC)
        prev_start_utc = datetime.combine(prev_day, time.min, tzinfo=tz).astimezone(UTC)
        prev_end_utc = start_utc
        local_start_date = yest
        local_end_date = yest
        granularity = "hour"
        label = f"Yesterday ({yest.isoformat()})"
        prev_label = f"Prior day ({prev_day.isoformat()})"
    elif preset in {"7d", "30d", "90d"}:
        days = int(preset[:-1])
        local_start_date = today_local - timedelta(days=days - 1)
        local_end_date = today_local
        start_utc = datetime.combine(local_start_date, time.min, tzinfo=tz).astimezone(UTC)
        end_utc = now + timedelta(microseconds=1)
        span_utc = max(timedelta(seconds=1), end_utc - start_utc)
        prev_end_utc = start_utc
        prev_start_utc = start_utc - span_utc
        prev_disp_start = prev_start_utc.astimezone(tz).date()
        prev_disp_end = (prev_end_utc - timedelta(microseconds=1)).astimezone(tz).date()
        label = f"Last {days} days ({local_start_date.isoformat()} to {local_end_date.isoformat()})"
        prev_label = (
            f"Previous {days} days ({prev_disp_start.isoformat()} to {prev_disp_end.isoformat()})"
        )
    elif preset == "this_month":
        first_this = today_local.replace(day=1)
        first_prev = (first_this - timedelta(days=1)).replace(day=1)
        start_utc = datetime.combine(first_this, time.min, tzinfo=tz).astimezone(UTC)
        end_utc = now + timedelta(microseconds=1)
        elapsed_utc = max(timedelta(seconds=1), end_utc - start_utc)
        prev_start_utc = datetime.combine(first_prev, time.min, tzinfo=tz).astimezone(UTC)
        prev_end_utc = min(start_utc, prev_start_utc + elapsed_utc)
        local_start_date = first_this
        local_end_date = today_local
        label = f"This month ({first_this.strftime('%b %Y')})"
        prev_label = f"Previous month elapsed ({first_prev.strftime('%b %Y')})"
    elif preset == "last_month":
        first_this = today_local.replace(day=1)
        last_prev_date = first_this - timedelta(days=1)
        first_prev = last_prev_date.replace(day=1)
        first_prev_prev = (first_prev - timedelta(days=1)).replace(day=1)
        start_utc = datetime.combine(first_prev, time.min, tzinfo=tz).astimezone(UTC)
        end_utc = datetime.combine(first_this, time.min, tzinfo=tz).astimezone(UTC)
        prev_start_utc = datetime.combine(first_prev_prev, time.min, tzinfo=tz).astimezone(UTC)
        prev_end_utc = start_utc
        local_start_date = first_prev
        local_end_date = last_prev_date
        label = f"Previous month ({first_prev.strftime('%b %Y')})"
        prev_label = f"Month prior ({first_prev_prev.strftime('%b %Y')})"
    elif preset == "custom":
        if start_date is None or end_date is None:
            raise AppError(
                "Custom date range requires both start_date and end_date.",
                code="invalid_date_range",
                status_code=400,
            )
        if start_date > end_date:
            raise AppError(
                "start_date must be on or before end_date.",
                code="invalid_date_range",
                status_code=400,
            )
        if (end_date - start_date).days > _MAX_CUSTOM_DAYS:
            raise AppError(
                f"Custom reporting windows are bounded to {_MAX_CUSTOM_DAYS} days.",
                code="invalid_date_range",
                status_code=400,
            )
        local_start_date = start_date
        local_end_date = end_date
        end_exclusive_date = end_date + timedelta(days=1)
        start_utc = datetime.combine(start_date, time.min, tzinfo=tz).astimezone(UTC)
        end_utc = datetime.combine(end_exclusive_date, time.min, tzinfo=tz).astimezone(UTC)
        span_days = (end_date - start_date).days + 1
        prev_start_date = start_date - timedelta(days=span_days)
        prev_end_date = start_date - timedelta(days=1)
        prev_start_utc = datetime.combine(prev_start_date, time.min, tzinfo=tz).astimezone(UTC)
        prev_end_utc = start_utc
        if start_date == end_date:
            granularity = "hour"
        label = f"Custom ({start_date.isoformat()} to {end_date.isoformat()})"
        prev_label = (
            f"Prior {span_days}d ({prev_start_date.isoformat()} to {prev_end_date.isoformat()})"
        )
    else:  # pragma: no cover
        raise AppError("Unsupported date preset.", code="invalid_date_range", status_code=400)

    return (
        AnalyticsWindowSchema(
            preset=preset,
            timezone=resolved_tz_name,
            start_at=start_utc,
            end_at=end_utc,
            previous_start_at=prev_start_utc,
            previous_end_at=prev_end_utc,
            start_date=local_start_date,
            end_date=local_end_date,
            bucket_granularity=granularity,
            label=label,
            previous_label=prev_label,
        ),
        tz,
    )


def _init_buckets(
    window: AnalyticsWindowSchema,
    tz: ZoneInfo,
    metric_keys: tuple[str, ...],
) -> tuple[list[str], dict[str, dict[str, Any]]]:
    order: list[str] = []
    buckets: dict[str, dict[str, Any]] = {}

    if window.bucket_granularity == "hour":
        start_utc = _ensure_utc(window.start_at).replace(minute=0, second=0, microsecond=0)
        inclusive_last_utc = (_ensure_utc(window.end_at) - timedelta(microseconds=1)).replace(
            minute=0, second=0, microsecond=0
        )
        cursor_utc = start_utc
        while cursor_utc <= inclusive_last_utc:
            local_cursor = cursor_utc.astimezone(tz)
            key = local_cursor.isoformat(timespec="hours")
            order.append(key)
            buckets[key] = {
                "label": local_cursor.strftime("%H:00"),
                "values": {k: 0 for k in metric_keys},
            }
            cursor_utc += timedelta(hours=1)
    else:
        cursor_date = window.start_date
        while cursor_date <= window.end_date:
            key = cursor_date.isoformat()
            order.append(key)
            buckets[key] = {
                "label": cursor_date.strftime("%b %d"),
                "values": {k: 0 for k in metric_keys},
            }
            cursor_date += timedelta(days=1)

    return order, buckets


def _bucket_key_for_dt(
    dt: datetime,
    tz: ZoneInfo,
    granularity: AnalyticsBucketGranularity,
) -> str:
    local_dt = _ensure_utc(dt).astimezone(tz)
    if granularity == "hour":
        return local_dt.replace(minute=0, second=0, microsecond=0).isoformat(timespec="hours")
    return local_dt.date().isoformat()


def _build_series(
    order: list[str],
    buckets: dict[str, dict[str, Any]],
) -> list[TimeSeriesPoint]:
    return [
        TimeSeriesPoint(
            bucket=key,
            label=buckets[key]["label"],
            values=buckets[key]["values"],
        )
        for key in order
    ]


def _make_metric(
    *,
    key: str,
    label: str,
    value: float | int | None,
    previous_value: float | int | None,
    formatter: Any,
    definition: str,
    source: str,
    unit: str | None = None,
    higher_is_better: bool = True,
    available: bool = True,
    availability_note: str | None = None,
) -> AnalyticsMetricComparison:
    if not available or value is None:
        return AnalyticsMetricComparison(
            key=key,
            label=label,
            value=None,
            formatted_value=None,
            previous_value=previous_value,
            formatted_previous_value=formatter(previous_value),
            delta=None,
            delta_percent=None,
            delta_direction="unavailable",
            higher_is_better=higher_is_better,
            unit=unit,
            data_status="unavailable",
            availability_note=availability_note,
            definition=definition,
            source=source,
        )

    delta: float | int | None = None
    delta_percent: float | None = None
    direction: Any = "unavailable"
    note = availability_note

    if previous_value is not None:
        raw_delta = value - previous_value
        delta = (
            round(raw_delta, 2)
            if isinstance(value, float) or isinstance(previous_value, float)
            else int(raw_delta)
        )
        if previous_value == 0:
            delta_percent = None
            direction = "flat" if delta == 0 else "unavailable"
            if delta != 0 and note is None:
                note = "Previous period baseline was 0; percentage delta omitted."
        else:
            delta_percent = round((raw_delta / previous_value) * 100.0, 1)
            if delta > 0:
                direction = "up"
            elif delta < 0:
                direction = "down"
            else:
                direction = "flat"

    return AnalyticsMetricComparison(
        key=key,
        label=label,
        value=value,
        formatted_value=formatter(value),
        previous_value=previous_value,
        formatted_previous_value=formatter(previous_value),
        delta=delta,
        delta_percent=delta_percent,
        delta_direction=direction,
        higher_is_better=higher_is_better,
        unit=unit,
        data_status="available",
        availability_note=note,
        definition=definition,
        source=source,
    )


def _to_breakdowns(counts: dict[str, int] | list[tuple[str, int]]) -> list[BreakdownItem]:
    items = list(counts.items()) if isinstance(counts, dict) else list(counts)
    total = sum(c for _, c in items)
    items.sort(key=lambda pair: (-pair[1], pair[0]))
    return [
        BreakdownItem(
            key=k,
            label=k.replace("_", " ").title(),
            count=c,
            share_percent=round((c / total) * 100.0, 1) if total > 0 else None,
        )
        for k, c in items
    ]


def _compute_duration_stats(
    pairs: list[tuple[datetime | None, datetime | None]],
) -> tuple[float | None, float | None]:
    secs: list[float] = []
    for start_dt, end_dt in pairs:
        if start_dt is None or end_dt is None:
            continue
        diff = (_ensure_utc(end_dt) - _ensure_utc(start_dt)).total_seconds()
        if diff >= 0:
            secs.append(diff)
    if not secs:
        return None, None
    return round(statistics.mean(secs), 1), round(statistics.median(secs), 1)


def _filter_fingerprint(parts: dict[str, Any]) -> str:
    raw = "|".join(f"{k}={v}" for k, v in sorted(parts.items()))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class AnalyticsService:
    """Permission-enforced, timezone-aware analytics computation & safe CSV exporter."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repo = AnalyticsRepository(session)
        self._authz = AuthorizationService(session)

    def _capabilities(self, tenant: TenantContext) -> AnalyticsCapabilities:
        p = tenant.permissions
        return AnalyticsCapabilities(
            can_view_overview=self._authz.has_any_permission(
                p, ("analytics.view", "analytics.read")
            ),
            can_view_conversations=self._authz.has_permission(p, "analytics.view_conversations"),
            can_view_performance=self._authz.has_permission(p, "analytics.view_performance"),
            can_view_sla=self._authz.has_permission(p, "analytics.view_sla"),
            can_view_agents=self._authz.has_permission(p, "analytics.view_agents"),
            can_view_tickets=self._authz.has_permission(p, "analytics.view_tickets"),
            can_view_ai=self._authz.has_permission(p, "analytics.view_ai"),
            can_view_knowledge=self._authz.has_permission(p, "analytics.view_knowledge"),
            can_export=self._authz.has_permission(p, "analytics.export"),
        )

    def _require_overview(self, tenant: TenantContext) -> AnalyticsCapabilities:
        caps = self._capabilities(tenant)
        if not caps.can_view_overview:
            raise AuthorizationError("Missing permission to access Enterprise Analytics.")
        return caps

    def _require_section(self, tenant: TenantContext, permission: str) -> None:
        if not self._authz.has_permission(tenant.permissions, permission):
            raise AuthorizationError(f"Missing required permission {permission}.")

    async def _resolve_org_window(
        self,
        organization_id: UUID,
        *,
        preset: AnalyticsDatePreset,
        start_date: date | None,
        end_date: date | None,
    ) -> tuple[AnalyticsWindowSchema, ZoneInfo]:
        org = await self._repo.get_organization(organization_id)
        if org is None:
            raise AppError("Organization not found.", code="not_found", status_code=404)
        ws = await self._repo.get_default_workspace(organization_id)
        tz_name = (ws.timezone if ws else None) or org.timezone or "UTC"
        return resolve_analytics_window(
            preset=preset,
            timezone_name=tz_name,
            start_date=start_date,
            end_date=end_date,
        )

    async def _resolve_knowledge_scope(self, tenant: TenantContext) -> tuple[list[Any], set[UUID]]:
        krepo = KnowledgeRepository(self._session)
        all_cols = await krepo.list_collections(tenant.organization_id, include_archived=True)
        accessible = await KnowledgeAccessController(self._session).get_accessible_collection_ids(
            tenant=tenant, collections=all_cols
        )
        return all_cols, accessible

    # ------------------------------------------------------------------
    # Filters Metadata
    # ------------------------------------------------------------------

    async def get_filters_metadata(
        self, *, tenant: TenantContext
    ) -> AnalyticsFiltersMetadataResponse:
        caps = self._require_overview(tenant)
        org = await self._repo.get_organization(tenant.organization_id)
        ws = await self._repo.get_default_workspace(tenant.organization_id)
        tz_name, _ = _safe_zoneinfo(
            (ws.timezone if ws else None) or (org.timezone if org else None)
        )

        accessible_cols: set[UUID] | None = None
        if caps.can_view_knowledge or caps.can_view_ai:
            _, accessible_cols = await self._resolve_knowledge_scope(tenant)

        raw = await self._repo.list_filter_options(
            tenant.organization_id,
            accessible_collection_ids=accessible_cols,
            include_knowledge=caps.can_view_knowledge or caps.can_view_ai,
            include_sla=caps.can_view_sla or caps.can_view_tickets,
        )
        agents_out: list[FilterOptionItem] = []
        if (
            caps.can_view_agents
            or caps.can_view_conversations
            or caps.can_view_tickets
            or caps.can_view_sla
        ):
            members = await self._repo.list_org_members(tenant.organization_id)
            agents_out = [
                FilterOptionItem(
                    id=str(uid),
                    label=str(info["full_name"]),
                    secondary=", ".join(info["role_names"])
                    if info["role_names"]
                    else info["email"],
                )
                for uid, info in members.items()
            ]

        presets = [
            FilterOptionItem(id="today", label="Today"),
            FilterOptionItem(id="yesterday", label="Yesterday"),
            FilterOptionItem(id="7d", label="Last 7 days"),
            FilterOptionItem(id="30d", label="Last 30 days"),
            FilterOptionItem(id="90d", label="Last 90 days"),
            FilterOptionItem(id="this_month", label="This month"),
            FilterOptionItem(id="last_month", label="Previous month"),
            FilterOptionItem(id="custom", label="Custom range"),
        ]
        ai_contexts = [
            FilterOptionItem(id="widget_chat", label="Customer Widget AI"),
            FilterOptionItem(id="inbox_ai_suggest", label="Inbox AI Reply Drafts"),
            FilterOptionItem(id="onboarding_test", label="Onboarding Sandbox Tests"),
        ]

        return AnalyticsFiltersMetadataResponse(
            organization_id=tenant.organization_id,
            timezone=tz_name,
            capabilities=caps,
            presets=presets,
            channels=raw["channels"]
            if caps.can_view_conversations or caps.can_view_overview
            else [],
            priorities=["low", "medium", "high", "urgent"],
            conversation_statuses=["open", "pending", "resolved", "closed"],
            ticket_statuses=[
                "new",
                "open",
                "pending",
                "on_hold",
                "escalated",
                "resolved",
                "closed",
            ],
            ticket_categories=raw["ticket_categories"]
            if caps.can_view_tickets or caps.can_view_sla
            else [],
            tags=[
                FilterOptionItem(id=str(tid), label=tname, secondary=tcolor)
                for tid, tname, tcolor in raw["tags"]
            ]
            if caps.can_view_conversations
            else [],
            agents=agents_out,
            sla_policies=[
                FilterOptionItem(
                    id=str(pid),
                    label=pname,
                    secondary="Active" if active else "Paused",
                )
                for pid, pname, active in raw["sla_policies"]
            ],
            ai_contexts=ai_contexts if caps.can_view_ai else [],
            knowledge_collections=[
                FilterOptionItem(id=str(cid), label=cname, secondary=vis)
                for cid, cname, vis in raw["collections"]
            ],
        )

    # ------------------------------------------------------------------
    # Overview
    # ------------------------------------------------------------------

    async def get_overview(
        self,
        *,
        tenant: TenantContext,
        preset: AnalyticsDatePreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        channel: str | None = None,
        priority: str | None = None,
        refresh: bool = False,
    ) -> AnalyticsOverviewResponse:
        caps = self._require_overview(tenant)
        window, tz = await self._resolve_org_window(
            tenant.organization_id, preset=preset, start_date=start_date, end_date=end_date
        )
        fp = _filter_fingerprint(
            {
                "tz": window.timezone,
                "p": preset,
                "s": start_date,
                "e": end_date,
                "ch": channel,
                "pr": priority,
                "actor": tenant.actor_id,
            }
        )
        org_ver = await get_org_cache_version(tenant.organization_id, self._settings)
        cache_key = build_dashboard_cache_key(
            organization_id=tenant.organization_id,
            org_version=org_ver,
            endpoint="analytics_overview",
            period_key=preset,
            permissions=tenant.permissions,
            extra=fp,
        )
        cache_status = "not_configured"
        if not refresh:
            cached, cache_status = await read_cached_json(cache_key, self._settings)
            if cached is not None:
                cached["cache_hit"] = True
                cached["redis_cache_status"] = cache_status
                return AnalyticsOverviewResponse.model_validate(cached)

        kpis: list[AnalyticsMetricComparison] = []
        notes: list[str] = []
        permitted_sections: list[str] = []
        order, buckets = _init_buckets(
            window, tz, ("conversations", "tickets", "sla_breaches", "ai_support_runs")
        )

        if caps.can_view_conversations:
            permitted_sections.append("conversations")
            curr_c = await self._repo.get_conversation_period_summary(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                channel=channel,
                priority=priority,
            )
            prev_c = await self._repo.get_conversation_period_summary(
                tenant.organization_id,
                start_at=window.previous_start_at,
                end_at=window.previous_end_at,
                channel=channel,
                priority=priority,
            )
            has_c = curr_c["lifetime_total"] > 0
            kpis.append(
                _make_metric(
                    key="conversations_created",
                    label="Conversations Created",
                    value=curr_c["created_in_period"] if has_c else None,
                    previous_value=prev_c["created_in_period"] if has_c else None,
                    formatter=_format_int,
                    definition="Count of customer conversations created within the active window.",
                    source="conversations",
                    available=has_c,
                    availability_note=None if has_c else "No conversations recorded yet.",
                )
            )
            ts_c = await self._repo.list_conversation_timestamps_for_series(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                channel=channel,
                priority=priority,
            )
            for dt in ts_c["created"]:
                bk = _bucket_key_for_dt(dt, tz, window.bucket_granularity)
                if bk in buckets:
                    buckets[bk]["values"]["conversations"] += 1

        if caps.can_view_performance:
            permitted_sections.append("performance")
            lat_curr = await self._repo.get_conversation_latency_samples(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                channel=channel,
                priority=priority,
            )
            lat_prev = await self._repo.get_conversation_latency_samples(
                tenant.organization_id,
                start_at=window.previous_start_at,
                end_at=window.previous_end_at,
                channel=channel,
                priority=priority,
            )
            frt_avg, _ = _compute_duration_stats(lat_curr["human_response_pairs"])
            prev_frt_avg, _ = _compute_duration_stats(lat_prev["human_response_pairs"])
            kpis.append(
                _make_metric(
                    key="first_human_response_avg_seconds",
                    label="Avg First Human Response",
                    value=frt_avg,
                    previous_value=prev_frt_avg,
                    formatter=_format_duration_seconds,
                    unit="seconds",
                    higher_is_better=False,
                    definition=(
                        "Mean elapsed seconds from first customer message to first public human "
                        "agent reply (internal notes and AI turns excluded)."
                    ),
                    source="conversations",
                    available=frt_avg is not None,
                    availability_note=(
                        None
                        if frt_avg is not None
                        else "No human first responses recorded in window."
                    ),
                )
            )

        if caps.can_view_tickets:
            permitted_sections.append("tickets")
            t_curr = await self._repo.get_ticket_period_data(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                priority=priority,
            )
            has_t = t_curr["lifetime_total"] > 0
            created_t = [
                r
                for r in t_curr["ticket_rows"]
                if window.start_at <= _ensure_utc(r[6]) < window.end_at
            ]
            prev_t = [
                r
                for r in t_curr["ticket_rows"]
                if window.previous_start_at <= _ensure_utc(r[6]) < window.previous_end_at
            ]
            kpis.append(
                _make_metric(
                    key="tickets_created",
                    label="Tickets Created",
                    value=len(created_t) if has_t else None,
                    previous_value=len(prev_t) if has_t else None,
                    formatter=_format_int,
                    definition="Non-archived support tickets created within the selected period.",
                    source="tickets",
                    available=has_t,
                    availability_note=None if has_t else "No support tickets created yet.",
                )
            )
            for row in created_t:
                bk = _bucket_key_for_dt(row[6], tz, window.bucket_granularity)
                if bk in buckets:
                    buckets[bk]["values"]["tickets"] += 1

        if caps.can_view_sla:
            permitted_sections.append("sla")
            sla_summary = await self._build_sla_summary_pair(
                organization_id=tenant.organization_id,
                window=window,
                priority=priority,
            )
            kpis.append(sla_summary["compliance_metric"])
            for dt in sla_summary["breach_timestamps"]:
                bk = _bucket_key_for_dt(dt, tz, window.bucket_granularity)
                if bk in buckets:
                    buckets[bk]["values"]["sla_breaches"] += 1

        if caps.can_view_ai:
            permitted_sections.append("ai")
            ai_curr = await self._repo.get_ai_period_data(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
            )
            ai_prev = await self._repo.get_ai_period_data(
                tenant.organization_id,
                start_at=window.previous_start_at,
                end_at=window.previous_end_at,
            )
            support_curr = [r for r in ai_curr["event_rows"] if r[0] != "onboarding_test"]
            support_prev = [r for r in ai_prev["event_rows"] if r[0] != "onboarding_test"]
            has_ai = ai_curr["lifetime_events"] > 0 or len(ai_curr["draft_rows"]) > 0
            kpis.append(
                _make_metric(
                    key="ai_support_runs",
                    label="Customer Support AI Executions",
                    value=len(support_curr) if has_ai else None,
                    previous_value=len(support_prev) if has_ai else None,
                    formatter=_format_int,
                    definition=(
                        "AI executions from widget answers and inbox drafts "
                        "(onboarding test runs excluded)."
                    ),
                    source="ai_execution_events",
                    available=has_ai,
                    availability_note=None if has_ai else "No AI executions persisted yet.",
                )
            )
            for r in support_curr:
                bk = _bucket_key_for_dt(r[7], tz, window.bucket_granularity)
                if bk in buckets:
                    buckets[bk]["values"]["ai_support_runs"] += 1

        if caps.can_view_agents:
            permitted_sections.append("agents")
        if caps.can_view_knowledge:
            permitted_sections.append("knowledge")
            all_cols, accessible_cols = await self._resolve_knowledge_scope(tenant)
            kdata = await self._repo.get_knowledge_analytics_data(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                accessible_collection_ids=accessible_cols,
                all_collection_rows=all_cols,
            )
            doc_total = len(kdata["doc_rows"])
            doc_indexed = sum(1 for d in kdata["doc_rows"] if d[3] == "indexed")
            cov_pct = round((doc_indexed / doc_total) * 100.0, 1) if doc_total > 0 else None
            kpis.append(
                _make_metric(
                    key="knowledge_indexed_coverage",
                    label="Knowledge Index Coverage",
                    value=cov_pct,
                    previous_value=None,
                    formatter=_format_percent,
                    unit="%",
                    definition="Share of permitted active documents currently vector-indexed.",
                    source="knowledge_documents",
                    available=cov_pct is not None,
                    availability_note=None
                    if cov_pct is not None
                    else "No knowledge documents ingested yet.",
                )
            )
            if kdata["restricted_excluded_count"] > 0:
                notes.append(
                    f"{kdata['restricted_excluded_count']} restricted knowledge collection(s) "
                    "excluded from totals per your role permissions."
                )

        if not permitted_sections:
            notes.append(
                "Your role grants analytics navigation access without section-level permissions."
            )

        resp = AnalyticsOverviewResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=datetime.now(UTC),
            cache_hit=False,
            redis_cache_status=cache_status,
            capabilities=caps,
            permitted_sections=permitted_sections,
            kpis=kpis,
            volume_series=_build_series(order, buckets),
            data_availability_notes=notes,
        )
        cache_status = await write_cached_json(
            cache_key, resp.model_dump(mode="json"), self._settings
        )
        resp.redis_cache_status = cache_status
        return resp

    # ------------------------------------------------------------------
    # Section 1: Conversations Analytics
    # ------------------------------------------------------------------

    async def get_conversations_analytics(
        self,
        *,
        tenant: TenantContext,
        preset: AnalyticsDatePreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        channel: str | None = None,
        priority: str | None = None,
        status: str | None = None,
        agent_user_id: UUID | None = None,
        tag_id: UUID | None = None,
        refresh: bool = False,
    ) -> AnalyticsConversationsResponse:
        self._require_section(tenant, "analytics.view_conversations")
        window, tz = await self._resolve_org_window(
            tenant.organization_id, preset=preset, start_date=start_date, end_date=end_date
        )
        fp = _filter_fingerprint(
            {
                "tz": window.timezone,
                "p": preset,
                "s": start_date,
                "e": end_date,
                "ch": channel,
                "pr": priority,
                "st": status,
                "ag": agent_user_id,
                "tg": tag_id,
            }
        )
        org_ver = await get_org_cache_version(tenant.organization_id, self._settings)
        cache_key = build_dashboard_cache_key(
            organization_id=tenant.organization_id,
            org_version=org_ver,
            endpoint="analytics_conversations",
            period_key=preset,
            permissions=tenant.permissions,
            extra=fp,
        )
        if not refresh:
            cached, _ = await read_cached_json(cache_key, self._settings)
            if cached is not None:
                cached["cache_hit"] = True
                return AnalyticsConversationsResponse.model_validate(cached)

        curr = await self._repo.get_conversation_period_summary(
            tenant.organization_id,
            start_at=window.start_at,
            end_at=window.end_at,
            channel=channel,
            priority=priority,
            status=status,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )
        prev = await self._repo.get_conversation_period_summary(
            tenant.organization_id,
            start_at=window.previous_start_at,
            end_at=window.previous_end_at,
            channel=channel,
            priority=priority,
            status=status,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )
        ts = await self._repo.list_conversation_timestamps_for_series(
            tenant.organization_id,
            start_at=window.start_at,
            end_at=window.end_at,
            channel=channel,
            priority=priority,
            status=status,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )

        has_data = curr["lifetime_total"] > 0
        ai_share = (
            round((curr["ai_participated_created"] / curr["created_in_period"]) * 100.0, 1)
            if curr["created_in_period"] > 0
            else None
        )
        prev_ai_share = (
            round((prev["ai_participated_created"] / prev["created_in_period"]) * 100.0, 1)
            if prev["created_in_period"] > 0
            else None
        )
        human_share = (
            round((curr["human_participated_created"] / curr["created_in_period"]) * 100.0, 1)
            if curr["created_in_period"] > 0
            else None
        )
        prev_human_share = (
            round((prev["human_participated_created"] / prev["created_in_period"]) * 100.0, 1)
            if prev["created_in_period"] > 0
            else None
        )

        metrics = [
            _make_metric(
                key="created_in_period",
                label="Conversations Created",
                value=curr["created_in_period"] if has_data else None,
                previous_value=prev["created_in_period"] if has_data else None,
                formatter=_format_int,
                definition="Total conversations created inside the selected window.",
                source="conversations",
                available=has_data,
                availability_note=None if has_data else "No customer conversations exist yet.",
            ),
            _make_metric(
                key="resolved_in_period",
                label="Resolved Conversations",
                value=curr["resolved_in_period"] if has_data else None,
                previous_value=prev["resolved_in_period"] if has_data else None,
                formatter=_format_int,
                definition="Conversations with resolved_at timestamp inside the selected window.",
                source="conversations",
                available=has_data,
            ),
            _make_metric(
                key="ai_verified_resolved",
                label="AI-Resolved (No Human)",
                value=curr["ai_resolved"] if has_data else None,
                previous_value=prev["ai_resolved"] if has_data else None,
                formatter=_format_int,
                definition=(
                    "Conversations resolved with resolution_type = 'ai_verified' and "
                    "human_participated = false."
                ),
                source="conversations",
                available=has_data,
            ),
            _make_metric(
                key="human_resolved",
                label="Human-Resolved",
                value=curr["human_resolved"] if has_data else None,
                previous_value=prev["human_resolved"] if has_data else None,
                formatter=_format_int,
                definition=(
                    "Conversations resolved with human participation or manual agent resolution."
                ),
                source="conversations",
                available=has_data,
            ),
            _make_metric(
                key="open_backlog_now",
                label="Current Open / Pending",
                value=(curr["open_current"] + curr["pending_current"]) if has_data else None,
                previous_value=None,
                formatter=_format_int,
                higher_is_better=False,
                definition=(
                    "Live count of active open + pending conversations matching active filters."
                ),
                source="conversations",
                available=has_data,
            ),
            _make_metric(
                key="unassigned_active_now",
                label="Unassigned Active Queue",
                value=curr["unassigned_active"] if has_data else None,
                previous_value=None,
                formatter=_format_int,
                higher_is_better=False,
                definition="Currently open/pending conversations with assigned_user_id IS NULL.",
                source="conversations",
                available=has_data,
            ),
            _make_metric(
                key="ai_participation_share",
                label="AI Participation Share",
                value=ai_share,
                previous_value=prev_ai_share,
                formatter=_format_percent,
                unit="%",
                definition="Share of created conversations where AI responded or participated.",
                source="conversations",
                available=ai_share is not None,
                availability_note=None
                if ai_share is not None
                else "No conversations created in window.",
            ),
            _make_metric(
                key="human_participation_share",
                label="Human Participation Share",
                value=human_share,
                previous_value=prev_human_share,
                formatter=_format_percent,
                unit="%",
                definition="Share of created conversations with a public human agent reply.",
                source="conversations",
                available=human_share is not None,
            ),
        ]

        order, buckets = _init_buckets(window, tz, ("created", "resolved", "reopened", "escalated"))
        for series_key in ("created", "resolved", "reopened", "escalated"):
            for dt in ts[series_key]:
                bk = _bucket_key_for_dt(dt, tz, window.bucket_granularity)
                if bk in buckets:
                    buckets[bk]["values"][series_key] += 1

        notes: list[str] = []
        if not has_data:
            notes.append("No conversations recorded yet for this organization.")

        resp = AnalyticsConversationsResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=datetime.now(UTC),
            cache_hit=False,
            metrics=metrics,
            volume_series=_build_series(order, buckets),
            by_channel=_to_breakdowns(curr["by_channel"]),
            by_status=_to_breakdowns(curr["by_status"]),
            by_priority=_to_breakdowns(curr["by_priority"]),
            by_tag=_to_breakdowns(curr["by_tag"]),
            data_notes=notes,
        )
        await write_cached_json(cache_key, resp.model_dump(mode="json"), self._settings)
        return resp

    # ------------------------------------------------------------------
    # Section 2: Support Performance
    # ------------------------------------------------------------------

    async def get_performance_analytics(
        self,
        *,
        tenant: TenantContext,
        preset: AnalyticsDatePreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        channel: str | None = None,
        priority: str | None = None,
        agent_user_id: UUID | None = None,
        tag_id: UUID | None = None,
        refresh: bool = False,
    ) -> AnalyticsPerformanceResponse:
        self._require_section(tenant, "analytics.view_performance")
        window, tz = await self._resolve_org_window(
            tenant.organization_id, preset=preset, start_date=start_date, end_date=end_date
        )
        fp = _filter_fingerprint(
            {
                "tz": window.timezone,
                "p": preset,
                "s": start_date,
                "e": end_date,
                "ch": channel,
                "pr": priority,
                "ag": agent_user_id,
                "tg": tag_id,
            }
        )
        org_ver = await get_org_cache_version(tenant.organization_id, self._settings)
        cache_key = build_dashboard_cache_key(
            organization_id=tenant.organization_id,
            org_version=org_ver,
            endpoint="analytics_performance",
            period_key=preset,
            permissions=tenant.permissions,
            extra=fp,
        )
        if not refresh:
            cached, _ = await read_cached_json(cache_key, self._settings)
            if cached is not None:
                cached["cache_hit"] = True
                return AnalyticsPerformanceResponse.model_validate(cached)

        curr_c = await self._repo.get_conversation_period_summary(
            tenant.organization_id,
            start_at=window.start_at,
            end_at=window.end_at,
            channel=channel,
            priority=priority,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )
        prev_c = await self._repo.get_conversation_period_summary(
            tenant.organization_id,
            start_at=window.previous_start_at,
            end_at=window.previous_end_at,
            channel=channel,
            priority=priority,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )
        lat_curr = await self._repo.get_conversation_latency_samples(
            tenant.organization_id,
            start_at=window.start_at,
            end_at=window.end_at,
            channel=channel,
            priority=priority,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )
        lat_prev = await self._repo.get_conversation_latency_samples(
            tenant.organization_id,
            start_at=window.previous_start_at,
            end_at=window.previous_end_at,
            channel=channel,
            priority=priority,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )

        hum_avg, hum_med = _compute_duration_stats(lat_curr["human_response_pairs"])
        prev_hum_avg, prev_hum_med = _compute_duration_stats(lat_prev["human_response_pairs"])
        ai_avg, _ = _compute_duration_stats(lat_curr["ai_response_pairs"])
        prev_ai_avg, _ = _compute_duration_stats(lat_prev["ai_response_pairs"])
        res_avg, res_med = _compute_duration_stats(lat_curr["resolution_pairs"])
        prev_res_avg, prev_res_med = _compute_duration_stats(lat_prev["resolution_pairs"])

        denom_res = curr_c["resolved_in_period"] + curr_c["reopened_in_period"]
        prev_denom_res = prev_c["resolved_in_period"] + prev_c["reopened_in_period"]
        reopen_rate = (
            round((curr_c["reopened_in_period"] / denom_res) * 100.0, 1) if denom_res > 0 else None
        )
        prev_reopen_rate = (
            round((prev_c["reopened_in_period"] / prev_denom_res) * 100.0, 1)
            if prev_denom_res > 0
            else None
        )

        has_convs = curr_c["lifetime_total"] > 0
        partial_reopen = curr_c.get("reopened_without_counter", 0) > 0
        reopened_metric = _make_metric(
            key="reopened_conversations_count",
            label="Reopened Conversations",
            value=curr_c["reopened_in_period"] if has_convs else None,
            previous_value=prev_c["reopened_in_period"] if has_convs else None,
            formatter=_format_int,
            higher_is_better=False,
            definition=(
                "Distinct conversations with reopened_at inside the selected reporting window."
            ),
            source="conversations",
            available=has_convs,
        )
        if partial_reopen:
            reopened_metric.data_status = "partial"
            reopened_metric.availability_note = (
                "Pre-analytics reopen records retain only latest "
                "reopened_at without multi-cycle count."
            )

        metrics = [
            _make_metric(
                key="first_human_response_avg_seconds",
                label="First Human Response (Avg)",
                value=hum_avg,
                previous_value=prev_hum_avg,
                formatter=_format_duration_seconds,
                unit="seconds",
                higher_is_better=False,
                definition=(
                    "Mean time from first customer message to first public human agent reply "
                    "(excludes internal notes and AI responses)."
                ),
                source="conversations",
                available=hum_avg is not None,
                availability_note=(
                    None
                    if hum_avg is not None
                    else "No qualifying human first-response timestamps in window."
                ),
            ),
            _make_metric(
                key="first_human_response_median_seconds",
                label="First Human Response (Median)",
                value=hum_med,
                previous_value=prev_hum_med,
                formatter=_format_duration_seconds,
                unit="seconds",
                higher_is_better=False,
                definition="Median latency to first public human agent reply.",
                source="conversations",
                available=hum_med is not None,
            ),
            _make_metric(
                key="first_ai_response_avg_seconds",
                label="First AI Response (Avg)",
                value=ai_avg,
                previous_value=prev_ai_avg,
                formatter=_format_duration_seconds,
                unit="seconds",
                higher_is_better=False,
                definition=(
                    "Mean elapsed time from first customer message to earliest public AI reply."
                ),
                source="conversation_messages",
                available=ai_avg is not None,
                availability_note=(
                    None
                    if ai_avg is not None
                    else "No public AI conversation replies recorded in window."
                ),
            ),
            _make_metric(
                key="resolution_time_avg_seconds",
                label="Resolution Time (Avg)",
                value=res_avg,
                previous_value=prev_res_avg,
                formatter=_format_duration_seconds,
                unit="seconds",
                higher_is_better=False,
                definition=(
                    "Mean elapsed time from conversation creation to latest resolved_at "
                    "(reopen clears resolved_at until re-resolved)."
                ),
                source="conversations",
                available=res_avg is not None,
                availability_note=None
                if res_avg is not None
                else "No resolved conversations in window.",
            ),
            _make_metric(
                key="resolution_time_median_seconds",
                label="Resolution Time (Median)",
                value=res_med,
                previous_value=prev_res_med,
                formatter=_format_duration_seconds,
                unit="seconds",
                higher_is_better=False,
                definition=(
                    "Median elapsed time from conversation creation to latest resolved_at."
                ),
                source="conversations",
                available=res_med is not None,
            ),
            reopened_metric,
            _make_metric(
                key="reopen_rate_percent",
                label="Reopen Rate",
                value=reopen_rate,
                previous_value=prev_reopen_rate,
                formatter=_format_percent,
                unit="%",
                higher_is_better=False,
                definition="reopened / (resolved + reopened) within the selected period.",
                source="conversations",
                available=reopen_rate is not None,
            ),
            _make_metric(
                key="active_backlog_count",
                label="Active Backlog (Open + Pending)",
                value=(curr_c["open_current"] + curr_c["pending_current"]) if has_convs else None,
                previous_value=None,
                formatter=_format_int,
                higher_is_better=False,
                definition="Current open/pending conversations matching active dimension filters.",
                source="conversations",
                available=has_convs,
            ),
        ]

        order, buckets = _init_buckets(
            window,
            tz,
            ("avg_first_human_response_seconds", "avg_resolution_seconds", "reopened_count"),
        )
        frt_by_bucket: dict[str, list[float]] = {k: [] for k in order}
        res_by_bucket: dict[str, list[float]] = {k: [] for k in order}

        for cust_at, hum_at in lat_curr["human_response_pairs"]:
            if cust_at is None or hum_at is None:
                continue
            diff = (_ensure_utc(hum_at) - _ensure_utc(cust_at)).total_seconds()
            if diff >= 0:
                bk = _bucket_key_for_dt(hum_at, tz, window.bucket_granularity)
                if bk in frt_by_bucket:
                    frt_by_bucket[bk].append(diff)

        for cr_at, res_at in lat_curr["resolution_pairs"]:
            if cr_at is None or res_at is None:
                continue
            diff = (_ensure_utc(res_at) - _ensure_utc(cr_at)).total_seconds()
            if diff >= 0:
                bk = _bucket_key_for_dt(res_at, tz, window.bucket_granularity)
                if bk in res_by_bucket:
                    res_by_bucket[bk].append(diff)

        ts_reop = await self._repo.list_conversation_timestamps_for_series(
            tenant.organization_id,
            start_at=window.start_at,
            end_at=window.end_at,
            channel=channel,
            priority=priority,
            agent_user_id=agent_user_id,
            tag_id=tag_id,
        )
        for dt in ts_reop["reopened"]:
            bk = _bucket_key_for_dt(dt, tz, window.bucket_granularity)
            if bk in buckets:
                buckets[bk]["values"]["reopened_count"] += 1

        for bk in order:
            if frt_by_bucket[bk]:
                buckets[bk]["values"]["avg_first_human_response_seconds"] = round(
                    statistics.mean(frt_by_bucket[bk]), 1
                )
            if res_by_bucket[bk]:
                buckets[bk]["values"]["avg_resolution_seconds"] = round(
                    statistics.mean(res_by_bucket[bk]), 1
                )

        now = datetime.now(UTC)
        age_counts = {
            "< 1 hour": 0,
            "1-24 hours": 0,
            "1-3 days": 0,
            "3-7 days": 0,
            "> 7 days": 0,
        }
        for cr_at in lat_curr["backlog_created_ats"]:
            hrs = max(0.0, (now - _ensure_utc(cr_at)).total_seconds() / 3600.0)
            if hrs < 1:
                age_counts["< 1 hour"] += 1
            elif hrs < 24:
                age_counts["1-24 hours"] += 1
            elif hrs < 72:
                age_counts["1-3 days"] += 1
            elif hrs < 168:
                age_counts["3-7 days"] += 1
            else:
                age_counts["> 7 days"] += 1
        total_backlog = sum(age_counts.values())
        backlog_age_buckets = [
            BreakdownItem(
                key=lbl,
                label=lbl,
                count=cnt,
                share_percent=round((cnt / total_backlog) * 100.0, 1)
                if total_backlog > 0
                else None,
            )
            for lbl, cnt in age_counts.items()
        ]

        notes = [
            "First human response measures customer message -> first public human reply "
            "(internal notes and AI turns excluded)."
        ]
        if hum_avg is None:
            notes.append("No qualifying human first-response events in this window.")

        resp = AnalyticsPerformanceResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=now,
            cache_hit=False,
            metrics=metrics,
            trend_series=_build_series(order, buckets),
            backlog_age_buckets=backlog_age_buckets,
            data_notes=notes,
        )
        await write_cached_json(cache_key, resp.model_dump(mode="json"), self._settings)
        return resp

    # ------------------------------------------------------------------
    # Section 3: SLA & Escalations
    # ------------------------------------------------------------------

    async def _build_sla_summary_pair(
        self,
        *,
        organization_id: UUID,
        window: AnalyticsWindowSchema,
        priority: str | None = None,
        category: str | None = None,
        agent_user_id: UUID | None = None,
        sla_policy_id: UUID | None = None,
    ) -> dict[str, Any]:
        raw = await self._repo.get_sla_period_data(
            organization_id,
            start_at=window.start_at,
            end_at=window.end_at,
            priority=priority,
            category=category,
            agent_user_id=agent_user_id,
            sla_policy_id=sla_policy_id,
        )
        esc_prev = await self._repo.get_sla_period_data(
            organization_id,
            start_at=window.previous_start_at,
            end_at=window.previous_end_at,
            priority=priority,
            category=category,
            agent_user_id=agent_user_id,
            sla_policy_id=sla_policy_id,
        )
        rows = raw["clock_rows"]
        ticket_hist_map: dict[UUID, list[tuple[datetime, UUID | None, UUID | None]]] = {}
        for tid, h_at, prev_uid, new_uid in raw.get("ticket_history_rows", []):
            ticket_hist_map.setdefault(tid, []).append((h_at, prev_uid, new_uid))

        def _evaluate_window(start: datetime, end: datetime) -> dict[str, Any]:
            met = 0
            breached = 0
            fr_met = 0
            fr_breached = 0
            res_met = 0
            res_breached = 0
            breach_dts: list[datetime] = []
            warning_dts: list[datetime] = []
            completed_dts: list[datetime] = []
            by_policy: dict[tuple[UUID | None, str], dict[str, int]] = {}
            by_priority: dict[str, int] = {}
            by_agent: dict[UUID | None, dict[str, int]] = {}

            for (
                _rec_id,
                clock_type,
                pol_id,
                pol_name,
                state,
                started_at,
                completed_at,
                breached_at,
                warn_at,
                t_prio,
                t_agent,
                t_id,
            ) in rows:
                t_hist = ticket_hist_map.get(t_id, [])
                event_ref_at = breached_at or completed_at or started_at
                hist_owner = _assignee_at_time(t_hist, event_ref_at, t_agent)

                if agent_user_id is not None:
                    active_match = (
                        state in {"active", "warning", "paused"} and t_agent == agent_user_id
                    )
                    if hist_owner != agent_user_id and not active_match:
                        continue

                pol_key = (pol_id, pol_name)
                p_stats = by_policy.setdefault(
                    pol_key, {"total": 0, "met": 0, "breached": 0, "warning": 0, "active": 0}
                )
                start_owner = _assignee_at_time(t_hist, started_at, t_agent)
                s_utc = _ensure_utc(started_at)
                if start <= s_utc < end:
                    p_stats["total"] += 1
                    st_stats = by_agent.setdefault(
                        start_owner, {"total": 0, "met": 0, "breached": 0}
                    )
                    st_stats["total"] += 1
                if state in {"active", "warning", "paused"}:
                    p_stats["active"] += 1
                if warn_at is not None and start <= _ensure_utc(warn_at) < end:
                    p_stats["warning"] += 1
                    warning_dts.append(warn_at)

                if breached_at is not None and start <= _ensure_utc(breached_at) < end:
                    br_owner = _assignee_at_time(t_hist, breached_at, t_agent)
                    a_stats = by_agent.setdefault(br_owner, {"total": 0, "met": 0, "breached": 0})
                    breached += 1
                    breach_dts.append(breached_at)
                    p_stats["breached"] += 1
                    a_stats["breached"] += 1
                    by_priority[t_prio] = by_priority.get(t_prio, 0) + 1
                    if clock_type == "first_response":
                        fr_breached += 1
                    else:
                        res_breached += 1
                elif (
                    state == "completed"
                    and breached_at is None
                    and completed_at is not None
                    and start <= _ensure_utc(completed_at) < end
                ):
                    comp_owner = _assignee_at_time(t_hist, completed_at, t_agent)
                    a_stats = by_agent.setdefault(comp_owner, {"total": 0, "met": 0, "breached": 0})
                    met += 1
                    completed_dts.append(completed_at)
                    p_stats["met"] += 1
                    a_stats["met"] += 1
                    if clock_type == "first_response":
                        fr_met += 1
                    else:
                        res_met += 1

            denom = met + breached
            comp = round((met / denom) * 100.0, 1) if denom > 0 else None
            fr_den = fr_met + fr_breached
            res_den = res_met + res_breached
            return {
                "met": met,
                "breached": breached,
                "evaluated": denom,
                "compliance": comp,
                "fr_compliance": round((fr_met / fr_den) * 100.0, 1) if fr_den > 0 else None,
                "res_compliance": round((res_met / res_den) * 100.0, 1) if res_den > 0 else None,
                "breach_dts": breach_dts,
                "warning_dts": warning_dts,
                "completed_dts": completed_dts,
                "by_policy": by_policy,
                "by_priority": by_priority,
                "by_agent": by_agent,
            }

        curr_eval = _evaluate_window(window.start_at, window.end_at)
        prev_eval = _evaluate_window(window.previous_start_at, window.previous_end_at)
        has_clocks = raw["lifetime_clocks"] > 0
        comp_metric = _make_metric(
            key="sla_compliance_percent",
            label="SLA Compliance Rate",
            value=curr_eval["compliance"],
            previous_value=prev_eval["compliance"],
            formatter=_format_percent,
            unit="%",
            definition=(
                "Completed-within-target clocks / (met + breached clocks) settled in period."
            ),
            source="sla_execution_records",
            available=curr_eval["compliance"] is not None,
            availability_note=(
                None
                if curr_eval["compliance"] is not None
                else (
                    "No SLA clocks settled or breached in period."
                    if has_clocks
                    else "No SLA policies executed yet."
                )
            ),
        )
        return {
            "raw": raw,
            "curr": curr_eval,
            "prev": prev_eval,
            "esc_curr_rows": raw["escalation_rows"],
            "esc_prev_rows": esc_prev["escalation_rows"],
            "has_clocks": has_clocks,
            "compliance_metric": comp_metric,
            "breach_timestamps": curr_eval["breach_dts"],
        }

    async def get_sla_analytics(
        self,
        *,
        tenant: TenantContext,
        preset: AnalyticsDatePreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        priority: str | None = None,
        category: str | None = None,
        agent_user_id: UUID | None = None,
        sla_policy_id: UUID | None = None,
        refresh: bool = False,
    ) -> AnalyticsSlaResponse:
        self._require_section(tenant, "analytics.view_sla")
        window, tz = await self._resolve_org_window(
            tenant.organization_id, preset=preset, start_date=start_date, end_date=end_date
        )
        fp = _filter_fingerprint(
            {
                "tz": window.timezone,
                "p": preset,
                "s": start_date,
                "e": end_date,
                "pr": priority,
                "cat": category,
                "ag": agent_user_id,
                "pol": sla_policy_id,
            }
        )
        org_ver = await get_org_cache_version(tenant.organization_id, self._settings)
        cache_key = build_dashboard_cache_key(
            organization_id=tenant.organization_id,
            org_version=org_ver,
            endpoint="analytics_sla",
            period_key=preset,
            permissions=tenant.permissions,
            extra=fp,
        )
        if not refresh:
            cached, _ = await read_cached_json(cache_key, self._settings)
            if cached is not None:
                cached["cache_hit"] = True
                return AnalyticsSlaResponse.model_validate(cached)

        data = await self._build_sla_summary_pair(
            organization_id=tenant.organization_id,
            window=window,
            priority=priority,
            category=category,
            agent_user_id=agent_user_id,
            sla_policy_id=sla_policy_id,
        )
        curr = data["curr"]
        prev = data["prev"]
        has_clocks = data["has_clocks"]
        active_warnings = sum(1 for r in data["raw"]["clock_rows"] if r[4] == "warning")
        active_breached_now = sum(1 for r in data["raw"]["clock_rows"] if r[4] == "breached")
        esc_curr_cnt = len(data["esc_curr_rows"])
        esc_prev_cnt = len(data["esc_prev_rows"])

        metrics = [
            data["compliance_metric"],
            _make_metric(
                key="sla_breaches_count",
                label="SLA Breaches in Period",
                value=curr["breached"] if has_clocks else None,
                previous_value=prev["breached"] if has_clocks else None,
                formatter=_format_int,
                higher_is_better=False,
                definition="SLA execution clocks with breached_at inside reporting window.",
                source="sla_execution_records",
                available=has_clocks,
            ),
            _make_metric(
                key="sla_first_response_compliance",
                label="First Response SLA %",
                value=curr["fr_compliance"],
                previous_value=prev["fr_compliance"],
                formatter=_format_percent,
                unit="%",
                definition="Compliance rate across first_response SLA clocks.",
                source="sla_execution_records",
                available=curr["fr_compliance"] is not None,
            ),
            _make_metric(
                key="sla_resolution_compliance",
                label="Resolution SLA %",
                value=curr["res_compliance"],
                previous_value=prev["res_compliance"],
                formatter=_format_percent,
                unit="%",
                definition="Compliance rate across resolution SLA clocks.",
                source="sla_execution_records",
                available=curr["res_compliance"] is not None,
            ),
            _make_metric(
                key="active_sla_at_risk",
                label="Active At-Risk (Warning) Clocks",
                value=active_warnings if has_clocks else None,
                previous_value=None,
                formatter=_format_int,
                higher_is_better=False,
                definition=(
                    f"Live clocks currently in warning state ({active_breached_now} "
                    "currently breached)."
                ),
                source="sla_execution_records",
                available=has_clocks,
            ),
            _make_metric(
                key="escalations_triggered",
                label="Escalations Triggered",
                value=esc_curr_cnt if has_clocks else None,
                previous_value=esc_prev_cnt if has_clocks else None,
                formatter=_format_int,
                higher_is_better=False,
                definition="Escalation rule executions recorded within reporting window.",
                source="escalation_executions",
                available=has_clocks,
            ),
        ]

        order, buckets = _init_buckets(window, tz, ("met", "breached", "warnings", "escalations"))
        for dt in curr["completed_dts"]:
            bk = _bucket_key_for_dt(dt, tz, window.bucket_granularity)
            if bk in buckets:
                buckets[bk]["values"]["met"] += 1
        for dt in curr["breach_dts"]:
            bk = _bucket_key_for_dt(dt, tz, window.bucket_granularity)
            if bk in buckets:
                buckets[bk]["values"]["breached"] += 1
        for dt in curr["warning_dts"]:
            bk = _bucket_key_for_dt(dt, tz, window.bucket_granularity)
            if bk in buckets:
                buckets[bk]["values"]["warnings"] += 1
        for _eid, _est, ex_at, cr_at in data["esc_curr_rows"]:
            dt = ex_at or cr_at
            bk = _bucket_key_for_dt(dt, tz, window.bucket_granularity)
            if bk in buckets:
                buckets[bk]["values"]["escalations"] += 1

        by_policy = [
            SlaPolicyComplianceRow(
                policy_id=pid,
                policy_name=pname,
                total_clocks=st["total"],
                met_count=st["met"],
                breached_count=st["breached"],
                warning_count=st["warning"],
                active_count=st["active"],
                compliance_rate_percent=(
                    round((st["met"] / (st["met"] + st["breached"])) * 100.0, 1)
                    if (st["met"] + st["breached"]) > 0
                    else None
                ),
            )
            for (pid, pname), st in sorted(curr["by_policy"].items(), key=lambda x: x[0][1].lower())
        ]

        members = await self._repo.list_org_members(tenant.organization_id)
        by_agent = [
            SlaAgentBreakdownRow(
                agent_user_id=aid,
                agent_name=(
                    members[aid]["full_name"] if aid in members else "Former / External Agent"
                )
                if aid is not None
                else "Unassigned",
                total_clocks=st["total"],
                met_count=st["met"],
                breached_count=st["breached"],
                compliance_rate_percent=(
                    round((st["met"] / (st["met"] + st["breached"])) * 100.0, 1)
                    if (st["met"] + st["breached"]) > 0
                    else None
                ),
            )
            for aid, st in curr["by_agent"].items()
            if st["total"] > 0 or st["met"] > 0 or st["breached"] > 0
        ]
        by_agent.sort(key=lambda r: (-r.breached_count, r.agent_name.lower()))

        notes: list[str] = []
        if not has_clocks:
            notes.append("No SLA execution records exist yet for this workspace.")

        resp = AnalyticsSlaResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=datetime.now(UTC),
            cache_hit=False,
            metrics=metrics,
            trend_series=_build_series(order, buckets),
            by_policy=by_policy,
            by_priority=_to_breakdowns(curr["by_priority"]),
            by_agent=by_agent,
            data_notes=notes,
        )
        await write_cached_json(cache_key, resp.model_dump(mode="json"), self._settings)
        return resp

    # ------------------------------------------------------------------
    # Section 4: Team / Agent Performance
    # ------------------------------------------------------------------

    async def get_agents_analytics(
        self,
        *,
        tenant: TenantContext,
        preset: AnalyticsDatePreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        channel: str | None = None,
        priority: str | None = None,
        refresh: bool = False,
    ) -> AnalyticsAgentsResponse:
        self._require_section(tenant, "analytics.view_agents")
        window, _ = await self._resolve_org_window(
            tenant.organization_id, preset=preset, start_date=start_date, end_date=end_date
        )
        fp = _filter_fingerprint(
            {
                "tz": window.timezone,
                "p": preset,
                "s": start_date,
                "e": end_date,
                "ch": channel,
                "pr": priority,
            }
        )
        org_ver = await get_org_cache_version(tenant.organization_id, self._settings)
        cache_key = build_dashboard_cache_key(
            organization_id=tenant.organization_id,
            org_version=org_ver,
            endpoint="analytics_agents",
            period_key=preset,
            permissions=tenant.permissions,
            extra=fp,
        )
        if not refresh:
            cached, _ = await read_cached_json(cache_key, self._settings)
            if cached is not None:
                cached["cache_hit"] = True
                return AnalyticsAgentsResponse.model_validate(cached)

        members = await self._repo.list_org_members(tenant.organization_id)
        raw = await self._repo.get_agent_performance_raw(
            tenant.organization_id,
            start_at=window.start_at,
            end_at=window.end_at,
            channel=channel,
            priority=priority,
        )

        def _empty_acc() -> dict[str, Any]:
            return {
                "conv_open": 0,
                "conv_active": 0,
                "conv_resolved": 0,
                "frt_pairs": [],
                "res_pairs": [],
                "ticket_open": 0,
                "ticket_resolved": 0,
                "sla_met": 0,
                "sla_breached": 0,
            }

        acc: dict[UUID, dict[str, Any]] = {uid: _empty_acc() for uid in members}
        unassigned = _empty_acc()

        def _bucket_for(uid: UUID | None) -> dict[str, Any]:
            if uid is None:
                return unassigned
            if uid not in acc:
                acc[uid] = _empty_acc()
            return acc[uid]

        conv_hist_map: dict[UUID, list[tuple[datetime, UUID | None, UUID | None]]] = {}
        for cid, h_at, prev_uid, new_uid in raw.get("conv_history_rows", []):
            conv_hist_map.setdefault(cid, []).append((h_at, prev_uid, new_uid))

        ticket_hist_map: dict[UUID, list[tuple[datetime, UUID | None, UUID | None]]] = {}
        for tid, h_at, prev_uid, new_uid in raw.get("ticket_history_rows", []):
            ticket_hist_map.setdefault(tid, []).append((h_at, prev_uid, new_uid))

        first_public_responder: dict[UUID, UUID] = {}
        period_public_responders: dict[UUID, set[UUID]] = {}
        for cid, sender_uid, msg_at in raw.get("agent_public_msgs", []):
            if sender_uid is None:
                continue
            first_public_responder.setdefault(cid, sender_uid)
            msg_utc = _ensure_utc(msg_at)
            if window.start_at <= msg_utc < window.end_at:
                period_public_responders.setdefault(cid, set()).add(sender_uid)

        for (
            conv_id,
            assigned_uid,
            resolved_uid,
            st,
            cr_at,
            res_at,
            fc_msg_at,
            fhr_at,
            last_msg_at,
        ) in raw["conv_rows"]:
            c_hist = conv_hist_map.get(conv_id, [])
            if st in {"open", "pending"}:
                _bucket_for(assigned_uid)["conv_open"] += 1

            handled_actors: set[UUID] = set()
            in_win = (window.start_at <= _ensure_utc(cr_at) < window.end_at) or (
                last_msg_at is not None
                and window.start_at <= _ensure_utc(last_msg_at) < window.end_at
            )
            if in_win and assigned_uid is not None:
                handled_actors.add(assigned_uid)
            for h_at, _prev_uid, new_uid in c_hist:
                if window.start_at <= _ensure_utc(h_at) < window.end_at and new_uid is not None:
                    handled_actors.add(new_uid)
            handled_actors.update(period_public_responders.get(conv_id, set()))
            if handled_actors:
                for actor_uid in handled_actors:
                    _bucket_for(actor_uid)["conv_active"] += 1
            elif in_win and assigned_uid is None:
                unassigned["conv_active"] += 1

            if res_at is not None and window.start_at <= _ensure_utc(res_at) < window.end_at:
                res_owner = resolved_uid or _assignee_at_time(c_hist, res_at, assigned_uid)
                rb = _bucket_for(res_owner)
                rb["conv_resolved"] += 1
                rb["res_pairs"].append((cr_at, res_at))

            if (
                fc_msg_at is not None
                and fhr_at is not None
                and window.start_at <= _ensure_utc(fhr_at) < window.end_at
            ):
                frt_owner = first_public_responder.get(conv_id) or _assignee_at_time(
                    c_hist, fhr_at, assigned_uid
                )
                _bucket_for(frt_owner)["frt_pairs"].append((fc_msg_at, fhr_at))

        for ticket_id, assigned_uid, resolved_uid, st, _cr_at, res_at in raw["ticket_rows"]:
            t_hist = ticket_hist_map.get(ticket_id, [])
            tb = _bucket_for(assigned_uid)
            if st in {"new", "open", "pending", "on_hold", "escalated"}:
                tb["ticket_open"] += 1
            if res_at is not None and window.start_at <= _ensure_utc(res_at) < window.end_at:
                r_owner = resolved_uid or _assignee_at_time(t_hist, res_at, assigned_uid)
                _bucket_for(r_owner)["ticket_resolved"] += 1

        for ticket_id, assigned_uid, state, comp_at, br_at in raw["sla_rows"]:
            t_hist = ticket_hist_map.get(ticket_id, [])
            if br_at is not None and window.start_at <= _ensure_utc(br_at) < window.end_at:
                br_owner = _assignee_at_time(t_hist, br_at, assigned_uid)
                _bucket_for(br_owner)["sla_breached"] += 1
            elif (
                state == "completed"
                and br_at is None
                and comp_at is not None
                and window.start_at <= _ensure_utc(comp_at) < window.end_at
            ):
                comp_owner = _assignee_at_time(t_hist, comp_at, assigned_uid)
                _bucket_for(comp_owner)["sla_met"] += 1

        def _build_row(uid: UUID | None, data_map: dict[str, Any]) -> AgentPerformanceRow:
            info = members.get(uid) if uid is not None else None
            frt_avg, _ = _compute_duration_stats(data_map["frt_pairs"])
            res_avg, _ = _compute_duration_stats(data_map["res_pairs"])
            sla_den = data_map["sla_met"] + data_map["sla_breached"]
            return AgentPerformanceRow(
                agent_user_id=uid,
                agent_name="Unassigned Queue"
                if uid is None
                else (str(info["full_name"]) if info else "Deactivated Member"),
                agent_email=str(info["email"]) if info else None,
                role_names=list(info["role_names"]) if info else [],
                assigned_conversations_open=data_map["conv_open"],
                conversations_active_in_period=data_map["conv_active"],
                conversations_resolved_in_period=data_map["conv_resolved"],
                first_human_response_avg_seconds=frt_avg,
                resolution_time_avg_seconds=res_avg,
                open_tickets_assigned=data_map["ticket_open"],
                tickets_resolved_in_period=data_map["ticket_resolved"],
                sla_met_count=data_map["sla_met"],
                sla_breached_count=data_map["sla_breached"],
                sla_compliance_percent=(
                    round((data_map["sla_met"] / sla_den) * 100.0, 1) if sla_den > 0 else None
                ),
            )

        agent_rows = [_build_row(uid, acc[uid]) for uid in acc]
        agent_rows.sort(
            key=lambda r: (
                -(r.conversations_resolved_in_period + r.tickets_resolved_in_period),
                -(r.assigned_conversations_open + r.open_tickets_assigned),
                r.agent_name.lower(),
            )
        )
        unassigned_row = _build_row(None, unassigned)

        total_conv_resolved = sum(r.conversations_resolved_in_period for r in agent_rows)
        total_ticket_resolved = sum(r.tickets_resolved_in_period for r in agent_rows)
        all_agent_frts = [p for d in acc.values() for p in d["frt_pairs"]]
        agent_frt_avg, _ = _compute_duration_stats(all_agent_frts)

        metrics = [
            _make_metric(
                key="active_team_members",
                label="Organization Team Members",
                value=len(members),
                previous_value=None,
                formatter=_format_int,
                definition="Active members scoped to this organization.",
                source="organization_memberships",
            ),
            _make_metric(
                key="agent_conversations_resolved",
                label="Agent-Assigned Conversations Resolved",
                value=total_conv_resolved,
                previous_value=None,
                formatter=_format_int,
                definition=(
                    "Resolved conversations attributed to assigned/resolving team "
                    "members (excludes unassigned)."
                ),
                source="conversations",
            ),
            _make_metric(
                key="agent_tickets_resolved",
                label="Agent-Assigned Tickets Resolved",
                value=total_ticket_resolved,
                previous_value=None,
                formatter=_format_int,
                definition="Resolved tickets attributed to assigned/resolving team members.",
                source="tickets",
            ),
            _make_metric(
                key="agent_avg_first_response",
                label="Assigned Agent Avg First Response",
                value=agent_frt_avg,
                previous_value=None,
                formatter=_format_duration_seconds,
                unit="seconds",
                higher_is_better=False,
                definition=(
                    "Mean first public human response time on agent-assigned "
                    "conversations (excludes unassigned queue)."
                ),
                source="conversations",
                available=agent_frt_avg is not None,
            ),
            _make_metric(
                key="unassigned_open_conversations",
                label="Unassigned Open Conversations",
                value=unassigned_row.assigned_conversations_open,
                previous_value=None,
                formatter=_format_int,
                higher_is_better=False,
                definition=(
                    "Currently unassigned active conversations held separate from agent workload."
                ),
                source="conversations",
            ),
        ]

        notes = [
            "Unassigned conversations, tickets, and SLA clocks are isolated into "
            "unassigned_summary and excluded from agent averages."
        ]

        resp = AnalyticsAgentsResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=datetime.now(UTC),
            cache_hit=False,
            metrics=metrics,
            agents=agent_rows,
            unassigned_summary=unassigned_row,
            data_notes=notes,
        )
        await write_cached_json(cache_key, resp.model_dump(mode="json"), self._settings)
        return resp

    # ------------------------------------------------------------------
    # Section 5: Ticket Management Analytics
    # ------------------------------------------------------------------

    async def get_tickets_analytics(
        self,
        *,
        tenant: TenantContext,
        preset: AnalyticsDatePreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        priority: str | None = None,
        status: str | None = None,
        category: str | None = None,
        agent_user_id: UUID | None = None,
        refresh: bool = False,
    ) -> AnalyticsTicketsResponse:
        self._require_section(tenant, "analytics.view_tickets")
        window, tz = await self._resolve_org_window(
            tenant.organization_id, preset=preset, start_date=start_date, end_date=end_date
        )
        fp = _filter_fingerprint(
            {
                "tz": window.timezone,
                "p": preset,
                "s": start_date,
                "e": end_date,
                "pr": priority,
                "st": status,
                "cat": category,
                "ag": agent_user_id,
            }
        )
        org_ver = await get_org_cache_version(tenant.organization_id, self._settings)
        cache_key = build_dashboard_cache_key(
            organization_id=tenant.organization_id,
            org_version=org_ver,
            endpoint="analytics_tickets",
            period_key=preset,
            permissions=tenant.permissions,
            extra=fp,
        )
        if not refresh:
            cached, _ = await read_cached_json(cache_key, self._settings)
            if cached is not None:
                cached["cache_hit"] = True
                return AnalyticsTicketsResponse.model_validate(cached)

        data = await self._repo.get_ticket_period_data(
            tenant.organization_id,
            start_at=window.start_at,
            end_at=window.end_at,
            priority=priority,
            status=status,
            category=category,
            agent_user_id=agent_user_id,
        )
        has_t = data["lifetime_total"] > 0
        rows = data["ticket_rows"]
        breached_ids = data["breached_ticket_ids"]

        created_curr = [r for r in rows if window.start_at <= _ensure_utc(r[6]) < window.end_at]
        created_prev = [
            r
            for r in rows
            if window.previous_start_at <= _ensure_utc(r[6]) < window.previous_end_at
        ]
        resolved_curr = [
            r
            for r in rows
            if r[7] is not None and window.start_at <= _ensure_utc(r[7]) < window.end_at
        ]
        resolved_prev = [
            r
            for r in rows
            if r[7] is not None
            and window.previous_start_at <= _ensure_utc(r[7]) < window.previous_end_at
        ]
        reopened_curr = [
            r
            for r in rows
            if r[9] is not None and window.start_at <= _ensure_utc(r[9]) < window.end_at
        ]
        reopened_prev = [
            r
            for r in rows
            if r[9] is not None
            and window.previous_start_at <= _ensure_utc(r[9]) < window.previous_end_at
        ]

        open_backlog = [
            r for r in rows if r[1] in {"new", "open", "pending", "on_hold", "escalated"}
        ]
        escalated_open = [r for r in open_backlog if r[1] == "escalated" or r[2] == "urgent"]

        res_avg, res_med = _compute_duration_stats([(r[6], r[7]) for r in resolved_curr])
        prev_res_avg, _ = _compute_duration_stats([(r[6], r[7]) for r in resolved_prev])

        metrics = [
            _make_metric(
                key="tickets_created",
                label="Tickets Created",
                value=len(created_curr) if has_t else None,
                previous_value=len(created_prev) if has_t else None,
                formatter=_format_int,
                definition="Non-archived tickets created inside the reporting window.",
                source="tickets",
                available=has_t,
                availability_note=None if has_t else "No tickets created yet.",
            ),
            _make_metric(
                key="open_ticket_backlog",
                label="Open Backlog",
                value=len(open_backlog) if has_t else None,
                previous_value=None,
                formatter=_format_int,
                higher_is_better=False,
                definition=(
                    "Live non-archived tickets in new, open, pending, on_hold, or escalated status."
                ),
                source="tickets",
                available=has_t,
            ),
            _make_metric(
                key="tickets_resolved",
                label="Tickets Resolved",
                value=len(resolved_curr) if has_t else None,
                previous_value=len(resolved_prev) if has_t else None,
                formatter=_format_int,
                definition="Tickets resolved inside the selected window.",
                source="tickets",
                available=has_t,
            ),
            _make_metric(
                key="tickets_reopened",
                label="Reopened Tickets",
                value=len(reopened_curr) if has_t else None,
                previous_value=len(reopened_prev) if has_t else None,
                formatter=_format_int,
                higher_is_better=False,
                definition="Tickets with reopened_at inside the selected window.",
                source="tickets",
                available=has_t,
            ),
            _make_metric(
                key="urgent_or_escalated_open",
                label="Urgent / Escalated Open",
                value=len(escalated_open) if has_t else None,
                previous_value=None,
                formatter=_format_int,
                higher_is_better=False,
                definition="Active backlog tickets marked urgent priority or escalated status.",
                source="tickets",
                available=has_t,
            ),
            _make_metric(
                key="ticket_resolution_avg_seconds",
                label="Avg Ticket Resolution",
                value=res_avg,
                previous_value=prev_res_avg,
                formatter=_format_duration_seconds,
                unit="seconds",
                higher_is_better=False,
                definition=(
                    "Mean elapsed time from ticket creation to resolved_at "
                    "(median shown separately)."
                ),
                source="tickets",
                available=res_avg is not None,
            ),
            _make_metric(
                key="ticket_resolution_median_seconds",
                label="Median Ticket Resolution",
                value=res_med,
                previous_value=None,
                formatter=_format_duration_seconds,
                unit="seconds",
                higher_is_better=False,
                definition="Median ticket resolution elapsed time.",
                source="tickets",
                available=res_med is not None,
            ),
        ]

        order, buckets = _init_buckets(window, tz, ("created", "resolved", "reopened"))
        for r in created_curr:
            bk = _bucket_key_for_dt(r[6], tz, window.bucket_granularity)
            if bk in buckets:
                buckets[bk]["values"]["created"] += 1
        for r in resolved_curr:
            bk = _bucket_key_for_dt(r[7], tz, window.bucket_granularity)
            if bk in buckets:
                buckets[bk]["values"]["resolved"] += 1
        for r in reopened_curr:
            bk = _bucket_key_for_dt(r[9], tz, window.bucket_granularity)
            if bk in buckets:
                buckets[bk]["values"]["reopened"] += 1

        st_counts: dict[str, int] = {}
        pr_counts: dict[str, int] = {}
        cat_counts: dict[str, int] = {}
        src_counts: dict[str, int] = {}
        agent_agg: dict[UUID | None, dict[str, int]] = {}

        for tid, st, pr, cat, src, aid, _cr, res_at, _cl, _reo in rows:
            st_counts[st] = st_counts.get(st, 0) + 1
            pr_counts[pr] = pr_counts.get(pr, 0) + 1
            cat_counts[cat] = cat_counts.get(cat, 0) + 1
            src_counts[src] = src_counts.get(src, 0) + 1
            ab = agent_agg.setdefault(aid, {"open": 0, "resolved": 0, "breached": 0})
            if st in {"new", "open", "pending", "on_hold", "escalated"}:
                ab["open"] += 1
            if res_at is not None and window.start_at <= _ensure_utc(res_at) < window.end_at:
                ab["resolved"] += 1
            if tid in breached_ids:
                ab["breached"] += 1

        members = await self._repo.list_org_members(tenant.organization_id)
        by_agent = [
            TicketAgentBreakdownRow(
                agent_user_id=aid,
                agent_name="Unassigned"
                if aid is None
                else (members[aid]["full_name"] if aid in members else "Former Agent"),
                open_tickets=ab["open"],
                resolved_tickets=ab["resolved"],
                breached_tickets=ab["breached"],
            )
            for aid, ab in agent_agg.items()
        ]
        by_agent.sort(key=lambda r: (-(r.open_tickets + r.resolved_tickets), r.agent_name.lower()))

        resp = AnalyticsTicketsResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=datetime.now(UTC),
            cache_hit=False,
            metrics=metrics,
            volume_series=_build_series(order, buckets),
            by_status=_to_breakdowns(st_counts),
            by_priority=_to_breakdowns(pr_counts),
            by_category=_to_breakdowns(cat_counts),
            by_source=_to_breakdowns(src_counts),
            by_agent=by_agent,
            data_notes=[] if has_t else ["No tickets created in this organization yet."],
        )
        await write_cached_json(cache_key, resp.model_dump(mode="json"), self._settings)
        return resp

    # ------------------------------------------------------------------
    # Section 6: AI Performance & Adoption
    # ------------------------------------------------------------------

    async def get_ai_analytics(
        self,
        *,
        tenant: TenantContext,
        preset: AnalyticsDatePreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        ai_context: str | None = None,
        refresh: bool = False,
    ) -> AnalyticsAiResponse:
        self._require_section(tenant, "analytics.view_ai")
        window, tz = await self._resolve_org_window(
            tenant.organization_id, preset=preset, start_date=start_date, end_date=end_date
        )
        fp = _filter_fingerprint(
            {"tz": window.timezone, "p": preset, "s": start_date, "e": end_date, "ctx": ai_context}
        )
        org_ver = await get_org_cache_version(tenant.organization_id, self._settings)
        cache_key = build_dashboard_cache_key(
            organization_id=tenant.organization_id,
            org_version=org_ver,
            endpoint="analytics_ai",
            period_key=preset,
            permissions=tenant.permissions,
            extra=fp,
        )
        if not refresh:
            cached, _ = await read_cached_json(cache_key, self._settings)
            if cached is not None:
                cached["cache_hit"] = True
                return AnalyticsAiResponse.model_validate(cached)

        curr = await self._repo.get_ai_period_data(
            tenant.organization_id,
            start_at=window.start_at,
            end_at=window.end_at,
            ai_context=ai_context,
        )
        prev = await self._repo.get_ai_period_data(
            tenant.organization_id,
            start_at=window.previous_start_at,
            end_at=window.previous_end_at,
            ai_context=ai_context,
        )

        # Keep onboarding_test isolated unless explicitly queried via filter
        def _split_events(ev_rows: list[Any]) -> tuple[list[Any], int]:
            if ai_context == "onboarding_test":
                return ev_rows, 0
            support = [r for r in ev_rows if r[0] != "onboarding_test"]
            excluded = len(ev_rows) - len(support)
            return support, excluded

        ev_curr, onboarding_excluded = _split_events(curr["event_rows"])
        ev_prev, _ = _split_events(prev["event_rows"])
        drafts_curr = curr["draft_rows"]
        drafts_prev = prev["draft_rows"]

        widget_curr = sum(1 for r in ev_curr if r[0] == "widget_chat")
        widget_prev = sum(1 for r in ev_prev if r[0] == "widget_chat")
        draft_gen_curr = len(drafts_curr)
        draft_gen_prev = len(drafts_prev)

        def _draft_rates(drows: list[Any]) -> tuple[float | None, float | None]:
            eligible = [r for r in drows if r[0] in {"generated", "inserted", "sent", "discarded"}]
            if not eligible:
                return None, None
            sent_rows = [r for r in eligible if r[0] == "sent" or r[6] is not None]
            edited_sent = [r for r in sent_rows if r[1] is True]
            acc = round((len(sent_rows) / len(eligible)) * 100.0, 1)
            edt = round((len(edited_sent) / len(sent_rows)) * 100.0, 1) if sent_rows else None
            return acc, edt

        acc_rate, edit_rate = _draft_rates(drafts_curr)
        prev_acc_rate, prev_edit_rate = _draft_rates(drafts_prev)

        refusals_curr = sum(1 for r in ev_curr if r[5] is True)
        refusals_prev = sum(1 for r in ev_prev if r[5] is True)
        escalated_curr = sum(1 for r in ev_curr if r[4] is True)
        escalated_prev = sum(1 for r in ev_prev if r[4] is True)
        failed_curr = sum(1 for r in ev_curr if r[1] == "failed")
        failed_prev = sum(1 for r in ev_prev if r[1] == "failed")

        latencies = [float(r[3]) for r in ev_curr if r[3] is not None]
        prev_latencies = [float(r[3]) for r in ev_prev if r[3] is not None]
        avg_lat = round(statistics.mean(latencies), 1) if latencies else None
        prev_avg_lat = round(statistics.mean(prev_latencies), 1) if prev_latencies else None

        has_ai = curr["lifetime_events"] > 0 or draft_gen_curr > 0
        metrics = [
            _make_metric(
                key="widget_ai_answers",
                label="Widget Customer AI Answers",
                value=widget_curr if has_ai else None,
                previous_value=widget_prev if has_ai else None,
                formatter=_format_int,
                definition="AI execution events originating from the live customer widget.",
                source="ai_execution_events",
                available=has_ai,
                availability_note=None if has_ai else "No AI runs recorded yet.",
            ),
            _make_metric(
                key="inbox_ai_drafts",
                label="Inbox AI Drafts",
                value=draft_gen_curr if has_ai else None,
                previous_value=draft_gen_prev if has_ai else None,
                formatter=_format_int,
                definition="Agent-requested AI reply drafts persisted in inbox.",
                source="conversation_ai_drafts",
                available=has_ai,
            ),
            _make_metric(
                key="draft_acceptance_rate",
                label="Draft Send / Acceptance Rate",
                value=acc_rate,
                previous_value=prev_acc_rate,
                formatter=_format_percent,
                unit="%",
                definition="Share of completed drafts sent by human agents.",
                source="conversation_ai_drafts",
                available=acc_rate is not None,
                availability_note=None
                if acc_rate is not None
                else "No inbox AI drafts completed yet.",
            ),
            _make_metric(
                key="draft_edit_rate",
                label="Draft Edited Before Send",
                value=edit_rate,
                previous_value=prev_edit_rate,
                formatter=_format_percent,
                unit="%",
                definition="Share of sent AI drafts modified by an agent prior to sending.",
                source="conversation_ai_drafts",
                available=edit_rate is not None,
            ),
            _make_metric(
                key="ai_insufficient_evidence",
                label="Refused (Insufficient Evidence)",
                value=refusals_curr if has_ai else None,
                previous_value=refusals_prev if has_ai else None,
                formatter=_format_int,
                higher_is_better=False,
                definition="AI runs safely refusing to answer due to missing grounded citations.",
                source="ai_execution_events",
                available=has_ai,
            ),
            _make_metric(
                key="ai_escalations_triggered",
                label="AI Handoffs / Escalations",
                value=escalated_curr if has_ai else None,
                previous_value=escalated_prev if has_ai else None,
                formatter=_format_int,
                higher_is_better=False,
                definition="AI support executions that triggered human escalation or handoff.",
                source="ai_execution_events",
                available=has_ai,
            ),
            _make_metric(
                key="ai_failed_runs",
                label="Failed AI Runs",
                value=failed_curr if has_ai else None,
                previous_value=failed_prev if has_ai else None,
                formatter=_format_int,
                higher_is_better=False,
                definition="AI executions returning provider or runtime error status.",
                source="ai_execution_events",
                available=has_ai,
            ),
            _make_metric(
                key="ai_avg_latency_ms",
                label="Avg AI Execution Latency",
                value=avg_lat,
                previous_value=prev_avg_lat,
                formatter=_format_ms,
                unit="ms",
                higher_is_better=False,
                definition="Mean end-to-end execution latency across support AI runs.",
                source="ai_execution_events",
                available=avg_lat is not None,
            ),
        ]

        order, buckets = _init_buckets(
            window, tz, ("widget_runs", "inbox_draft_runs", "refused", "escalated", "failed")
        )
        ctx_counts: dict[str, int] = {}
        err_counts: dict[str, int] = {}
        for ctx, st, _rstat, _lat, esc, ref, err, cr_at in ev_curr:
            ctx_counts[ctx] = ctx_counts.get(ctx, 0) + 1
            if err:
                err_counts[err] = err_counts.get(err, 0) + 1
            bk = _bucket_key_for_dt(cr_at, tz, window.bucket_granularity)
            if bk in buckets:
                if ctx == "widget_chat":
                    buckets[bk]["values"]["widget_runs"] += 1
                elif ctx == "inbox_ai_suggest":
                    buckets[bk]["values"]["inbox_draft_runs"] += 1
                if ref:
                    buckets[bk]["values"]["refused"] += 1
                if esc:
                    buckets[bk]["values"]["escalated"] += 1
                if st == "failed":
                    buckets[bk]["values"]["failed"] += 1

        dl_counts: dict[str, int] = {}
        fb_counts: dict[str, int] = {}
        for st, _ed, fb, _lat, _err, _ins, _sent, _cr in drafts_curr:
            dl_counts[st] = dl_counts.get(st, 0) + 1
            fb_key = fb or "unrated"
            fb_counts[fb_key] = fb_counts.get(fb_key, 0) + 1

        notes: list[str] = []
        if onboarding_excluded > 0:
            notes.append(
                f"{onboarding_excluded} onboarding sandbox test execution(s) excluded "
                "from support AI metrics."
            )
        if not has_ai:
            notes.append("No AI support executions persisted yet.")

        resp = AnalyticsAiResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=datetime.now(UTC),
            cache_hit=False,
            metrics=metrics,
            usage_series=_build_series(order, buckets),
            by_context=_to_breakdowns(ctx_counts),
            draft_lifecycle=_to_breakdowns(dl_counts),
            feedback_breakdown=_to_breakdowns(fb_counts),
            error_breakdown=_to_breakdowns(err_counts),
            onboarding_test_runs_excluded_count=onboarding_excluded,
            data_notes=notes,
        )
        await write_cached_json(cache_key, resp.model_dump(mode="json"), self._settings)
        return resp

    # ------------------------------------------------------------------
    # Section 7: Knowledge Base & Retrieval Health (ACL Scoped)
    # ------------------------------------------------------------------

    async def get_knowledge_analytics(
        self,
        *,
        tenant: TenantContext,
        preset: AnalyticsDatePreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        collection_id: UUID | None = None,
        refresh: bool = False,
    ) -> AnalyticsKnowledgeResponse:
        self._require_section(tenant, "analytics.view_knowledge")
        all_cols, accessible_cols = await self._resolve_knowledge_scope(tenant)
        if collection_id is not None and collection_id not in accessible_cols:
            raise AuthorizationError(
                "You do not have permission to view analytics for that restricted "
                "knowledge collection."
            )

        window, tz = await self._resolve_org_window(
            tenant.organization_id, preset=preset, start_date=start_date, end_date=end_date
        )
        fp = _filter_fingerprint(
            {
                "tz": window.timezone,
                "p": preset,
                "s": start_date,
                "e": end_date,
                "col": collection_id,
                "actor": tenant.actor_id,
            }
        )
        org_ver = await get_org_cache_version(tenant.organization_id, self._settings)
        cache_key = build_dashboard_cache_key(
            organization_id=tenant.organization_id,
            org_version=org_ver,
            endpoint="analytics_knowledge",
            period_key=preset,
            permissions=tenant.permissions,
            extra=fp,
        )
        if not refresh:
            cached, _ = await read_cached_json(cache_key, self._settings)
            if cached is not None:
                cached["cache_hit"] = True
                return AnalyticsKnowledgeResponse.model_validate(cached)

        data = await self._repo.get_knowledge_analytics_data(
            tenant.organization_id,
            start_at=window.start_at,
            end_at=window.end_at,
            accessible_collection_ids=accessible_cols,
            all_collection_rows=all_cols,
            filter_collection_id=collection_id,
        )
        sources = data["source_rows"]
        docs = data["doc_rows"]
        retrievals = data["retrieval_rows"]

        total_docs = len(docs)
        indexed_docs = sum(1 for d in docs if d[3] == "indexed")
        failed_docs = sum(1 for d in docs if d[2] == "failed" or d[3] == "failed")
        coverage_pct = round((indexed_docs / total_docs) * 100.0, 1) if total_docs > 0 else None

        total_searches = len(retrievals)
        insufficient_cnt = sum(1 for r in retrievals if r[2] is True)
        insuff_rate = (
            round((insufficient_cnt / total_searches) * 100.0, 1) if total_searches > 0 else None
        )

        metrics = [
            _make_metric(
                key="permitted_sources",
                label="Permitted Knowledge Sources",
                value=len(sources),
                previous_value=None,
                formatter=_format_int,
                definition="Active knowledge sources inside collections visible to your role.",
                source="knowledge_sources",
            ),
            _make_metric(
                key="permitted_documents",
                label="Permitted Active Documents",
                value=total_docs,
                previous_value=None,
                formatter=_format_int,
                definition="Current non-deleted documents accessible to your role.",
                source="knowledge_documents",
            ),
            _make_metric(
                key="knowledge_indexed_coverage",
                label="Vector Indexed Coverage",
                value=coverage_pct,
                previous_value=None,
                formatter=_format_percent,
                unit="%",
                definition="Indexed active documents / total active permitted documents.",
                source="knowledge_documents",
                available=coverage_pct is not None,
                availability_note=None
                if coverage_pct is not None
                else "No permitted documents yet.",
            ),
            _make_metric(
                key="indexed_chunks_count",
                label="Indexed Knowledge Chunks",
                value=data["indexed_chunks_count"],
                previous_value=None,
                formatter=_format_int,
                definition="Active vector-indexed chunks ready for citation retrieval.",
                source="knowledge_chunks",
            ),
            _make_metric(
                key="failed_documents",
                label="Failed / Blocked Documents",
                value=failed_docs,
                previous_value=None,
                formatter=_format_int,
                higher_is_better=False,
                definition=(
                    "Permitted documents with processing_state or indexing_state = 'failed'."
                ),
                source="knowledge_documents",
            ),
            _make_metric(
                key="retrieval_searches_period",
                label="Retrieval Queries in Window",
                value=total_searches,
                previous_value=None,
                formatter=_format_int,
                definition="Permitted retrieval searches logged inside the reporting window.",
                source="knowledge_retrieval_logs",
            ),
            _make_metric(
                key="insufficient_evidence_rate",
                label="Insufficient Evidence Rate",
                value=insuff_rate,
                previous_value=None,
                formatter=_format_percent,
                unit="%",
                higher_is_better=False,
                definition="Share of permitted retrieval logs returning zero verified citations.",
                source="knowledge_retrieval_logs",
                available=insuff_rate is not None,
                availability_note=None
                if insuff_rate is not None
                else "No retrieval logs recorded in window.",
            ),
            _make_metric(
                key="ingestion_jobs_failed",
                label="Failed Ingestion Jobs in Window",
                value=data["job_failed_count"],
                previous_value=None,
                formatter=_format_int,
                higher_is_better=False,
                definition="Document ingestion pipeline failures in the reporting window.",
                source="knowledge_ingestion_jobs",
            ),
        ]

        order, buckets = _init_buckets(window, tz, ("total_searches", "matched", "no_evidence"))
        for _q, _cid, insuff, _rstat, _res_cnt, _lat, cr_at in retrievals:
            bk = _bucket_key_for_dt(cr_at, tz, window.bucket_granularity)
            if bk in buckets:
                buckets[bk]["values"]["total_searches"] += 1
                if insuff:
                    buckets[bk]["values"]["no_evidence"] += 1
                else:
                    buckets[bk]["values"]["matched"] += 1

        doc_states: dict[str, int] = {}
        for _did, _cid, p_state, idx_state, _cnt in docs:
            combined = "failed" if ("failed" in (p_state, idx_state)) else idx_state
            doc_states[combined] = doc_states.get(combined, 0) + 1

        src_types: dict[str, int] = {}
        for _sid, _cid, s_type, _st in sources:
            src_types[s_type] = src_types.get(s_type, 0) + 1

        col_names: dict[UUID, str] = {c.id: c.name for c in all_cols}
        coverage_map: dict[UUID | None, dict[str, Any]] = {}
        for col in data["permitted_collections"]:
            coverage_map[col.id] = {
                "name": col.name,
                "visibility": col.visibility,
                "sources": 0,
                "docs": 0,
                "indexed": 0,
                "chunks": 0,
            }
        for _sid, cid, _stype, _st in sources:
            entry = coverage_map.setdefault(
                cid,
                {
                    "name": "Uncategorized Workspace"
                    if cid is None
                    else col_names.get(cid, "Collection"),
                    "visibility": "workspace",
                    "sources": 0,
                    "docs": 0,
                    "indexed": 0,
                    "chunks": 0,
                },
            )
            entry["sources"] += 1
        for _did, cid, _ps, idx_st, chunk_cnt in docs:
            entry = coverage_map.setdefault(
                cid,
                {
                    "name": "Uncategorized Workspace"
                    if cid is None
                    else col_names.get(cid, "Collection"),
                    "visibility": "workspace",
                    "sources": 0,
                    "docs": 0,
                    "indexed": 0,
                    "chunks": 0,
                },
            )
            entry["docs"] += 1
            if idx_st == "indexed":
                entry["indexed"] += 1
            entry["chunks"] += int(chunk_cnt or 0)

        collections_coverage = [
            KnowledgeCollectionCoverageRow(
                collection_id=cid,
                collection_name=val["name"],
                visibility=val["visibility"],
                source_count=val["sources"],
                document_count=val["docs"],
                indexed_document_count=val["indexed"],
                chunk_count=val["chunks"],
            )
            for cid, val in sorted(
                coverage_map.items(),
                key=lambda pair: (-pair[1]["docs"], pair[1]["name"].lower()),
            )
        ]

        gap_agg: dict[tuple[str, UUID | None], dict[str, Any]] = {}
        for q_text, cid, insuff, rstat, _cnt, _lat, cr_at in retrievals:
            if not insuff:
                continue
            normalized = " ".join(q_text.strip().split())
            if not normalized:
                continue
            gkey = (normalized.lower(), cid)
            gap_entry = gap_agg.get(gkey)
            utc_at = _ensure_utc(cr_at)
            if gap_entry is None:
                gap_agg[gkey] = {
                    "query": normalized[:240],
                    "count": 1,
                    "last_seen_at": utc_at,
                    "cid": cid,
                    "status": rstat,
                }
            else:
                gap_entry["count"] += 1
                if utc_at > gap_entry["last_seen_at"]:
                    gap_entry["last_seen_at"] = utc_at
                    gap_entry["status"] = rstat

        top_gaps = [
            KnowledgeGapItem(
                query_text=val["query"],
                occurrence_count=val["count"],
                last_seen_at=val["last_seen_at"],
                collection_id=val["cid"],
                collection_name=col_names.get(val["cid"]) if val["cid"] is not None else None,
                latest_status=val["status"],
            )
            for val in sorted(
                gap_agg.values(),
                key=lambda item: (-item["count"], -item["last_seen_at"].timestamp()),
            )[:15]
        ]

        notes: list[str] = []
        excluded = int(data["restricted_excluded_count"])
        if excluded > 0:
            notes.append(
                f"{excluded} restricted knowledge collection(s) excluded from analytics "
                "per ACL policy."
            )

        resp = AnalyticsKnowledgeResponse(
            organization_id=tenant.organization_id,
            window=window,
            generated_at=datetime.now(UTC),
            cache_hit=False,
            metrics=metrics,
            retrieval_series=_build_series(order, buckets),
            document_states=_to_breakdowns(doc_states),
            source_types=_to_breakdowns(src_types),
            collections_coverage=collections_coverage,
            top_gaps=top_gaps,
            restricted_collections_excluded_count=excluded,
            data_notes=notes,
        )
        await write_cached_json(cache_key, resp.model_dump(mode="json"), self._settings)
        return resp

    # ------------------------------------------------------------------
    # CSV Exports (Formula-Safe, Granular RBAC, No Private Bodies/Secrets)
    # ------------------------------------------------------------------

    async def export_report_csv(
        self,
        *,
        tenant: TenantContext,
        report: AnalyticsReportKey,
        preset: AnalyticsDatePreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
        channel: str | None = None,
        priority: str | None = None,
        status: str | None = None,
        agent_user_id: UUID | None = None,
        tag_id: UUID | None = None,
        category: str | None = None,
        sla_policy_id: UUID | None = None,
        ai_context: str | None = None,
        collection_id: UUID | None = None,
    ) -> tuple[Iterator[str], str]:
        if not self._authz.has_permission(tenant.permissions, "analytics.export"):
            raise AuthorizationError("Missing required permission analytics.export.")

        section_perm_map: dict[AnalyticsReportKey, str] = {
            "conversations": "analytics.view_conversations",
            "tickets": "analytics.view_tickets",
            "agents": "analytics.view_agents",
            "sla": "analytics.view_sla",
            "ai": "analytics.view_ai",
            "knowledge": "analytics.view_knowledge",
        }
        self._require_section(tenant, section_perm_map[report])
        window, _ = await self._resolve_org_window(
            tenant.organization_id, preset=preset, start_date=start_date, end_date=end_date
        )

        filename = (
            f"supportgpt-analytics-{report}-{window.start_date.isoformat()}"
            f"-{window.end_date.isoformat()}.csv"
        )
        header: list[str] = []
        csv_rows: list[list[Any]] = []

        if report == "conversations":
            members = await self._repo.list_org_members(tenant.organization_id)
            rows = await self._repo.list_export_conversations(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                channel=channel,
                priority=priority,
                status=status,
                agent_user_id=agent_user_id,
                tag_id=tag_id,
            )
            header = [
                "reference_code",
                "channel",
                "status",
                "priority",
                "assigned_agent",
                "customer_name",
                "ai_participated",
                "human_participated",
                "is_escalated",
                "resolution_type",
                "reopen_count",
                "first_customer_message_at",
                "first_human_response_at",
                "resolved_at",
                "created_at",
            ]
            for (
                ref,
                ch,
                st,
                pr,
                aid,
                cname,
                ai_p,
                hum_p,
                is_esc,
                res_t,
                reo_cnt,
                fcm,
                fhr,
                res_at,
                cr_at,
            ) in rows:
                agent_lbl = (
                    "Unassigned"
                    if aid is None
                    else (members[aid]["full_name"] if aid in members else str(aid))
                )
                csv_rows.append(
                    [
                        _csv_safe(ref),
                        _csv_safe(ch),
                        _csv_safe(st),
                        _csv_safe(pr),
                        _csv_safe(agent_lbl),
                        _csv_safe(cname),
                        ai_p,
                        hum_p,
                        is_esc,
                        _csv_safe(res_t),
                        reo_cnt,
                        _ensure_utc(fcm).isoformat() if fcm else "",
                        _ensure_utc(fhr).isoformat() if fhr else "",
                        _ensure_utc(res_at).isoformat() if res_at else "",
                        _ensure_utc(cr_at).isoformat(),
                    ]
                )

        elif report == "tickets":
            members = await self._repo.list_org_members(tenant.organization_id)
            rows = await self._repo.list_export_tickets(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                priority=priority,
                status=status,
                category=category,
                agent_user_id=agent_user_id,
            )
            header = [
                "reference_code",
                "subject",
                "status",
                "priority",
                "category",
                "source",
                "assigned_agent",
                "reopen_count",
                "first_response_at",
                "resolved_at",
                "closed_at",
                "created_at",
            ]
            for ref, subj, st, pr, cat, src, aid, reo, fr_at, res_at, cl_at, cr_at in rows:
                agent_lbl = (
                    "Unassigned"
                    if aid is None
                    else (members[aid]["full_name"] if aid in members else str(aid))
                )
                csv_rows.append(
                    [
                        _csv_safe(ref),
                        _csv_safe(subj),
                        _csv_safe(st),
                        _csv_safe(pr),
                        _csv_safe(cat),
                        _csv_safe(src),
                        _csv_safe(agent_lbl),
                        reo,
                        _ensure_utc(fr_at).isoformat() if fr_at else "",
                        _ensure_utc(res_at).isoformat() if res_at else "",
                        _ensure_utc(cl_at).isoformat() if cl_at else "",
                        _ensure_utc(cr_at).isoformat(),
                    ]
                )

        elif report == "sla":
            members = await self._repo.list_org_members(tenant.organization_id)
            rows = await self._repo.list_export_sla(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                priority=priority,
                category=category,
                agent_user_id=agent_user_id,
                sla_policy_id=sla_policy_id,
            )
            header = [
                "ticket_reference",
                "ticket_priority",
                "assigned_agent",
                "policy_name",
                "clock_type",
                "cycle_number",
                "state",
                "target_minutes",
                "started_at",
                "due_at",
                "completed_at",
                "breached_at",
            ]
            for ref, pr, aid, pname, ctype, cyc, st, tmin, st_at, due_at, comp_at, br_at in rows:
                agent_lbl = (
                    "Unassigned"
                    if aid is None
                    else (members[aid]["full_name"] if aid in members else str(aid))
                )
                csv_rows.append(
                    [
                        _csv_safe(ref),
                        _csv_safe(pr),
                        _csv_safe(agent_lbl),
                        _csv_safe(pname),
                        _csv_safe(ctype),
                        cyc,
                        _csv_safe(st),
                        tmin,
                        _ensure_utc(st_at).isoformat(),
                        _ensure_utc(due_at).isoformat(),
                        _ensure_utc(comp_at).isoformat() if comp_at else "",
                        _ensure_utc(br_at).isoformat() if br_at else "",
                    ]
                )

        elif report == "agents":
            agents_resp = await self.get_agents_analytics(
                tenant=tenant,
                preset=preset,
                start_date=start_date,
                end_date=end_date,
                channel=channel,
                priority=priority,
                refresh=True,
            )
            header = [
                "agent_name",
                "roles",
                "open_conversations",
                "active_conversations_in_period",
                "resolved_conversations",
                "avg_first_human_response_seconds",
                "avg_conversation_resolution_seconds",
                "open_tickets",
                "tickets_resolved",
                "sla_met",
                "sla_breached",
                "sla_compliance_percent",
            ]
            for row in [*agents_resp.agents, agents_resp.unassigned_summary]:
                csv_rows.append(
                    [
                        _csv_safe(row.agent_name),
                        _csv_safe(", ".join(row.role_names)),
                        row.assigned_conversations_open,
                        row.conversations_active_in_period,
                        row.conversations_resolved_in_period,
                        row.first_human_response_avg_seconds
                        if row.first_human_response_avg_seconds is not None
                        else "",
                        row.resolution_time_avg_seconds
                        if row.resolution_time_avg_seconds is not None
                        else "",
                        row.open_tickets_assigned,
                        row.tickets_resolved_in_period,
                        row.sla_met_count,
                        row.sla_breached_count,
                        row.sla_compliance_percent
                        if row.sla_compliance_percent is not None
                        else "",
                    ]
                )

        elif report == "ai":
            ai_data = await self._repo.get_ai_period_data(
                tenant.organization_id,
                start_at=window.start_at,
                end_at=window.end_at,
                ai_context=ai_context,
            )
            header = [
                "source_context",
                "status",
                "retrieval_status",
                "latency_ms",
                "escalated",
                "refused_insufficient_evidence",
                "error_code",
                "created_at",
            ]
            for ctx, st, rstat, lat, esc, ref, err, cr_at in ai_data["event_rows"]:
                if ai_context != "onboarding_test" and ctx == "onboarding_test":
                    continue
                csv_rows.append(
                    [
                        _csv_safe(ctx),
                        _csv_safe(st),
                        _csv_safe(rstat),
                        lat if lat is not None else "",
                        esc,
                        ref,
                        _csv_safe(err),
                        _ensure_utc(cr_at).isoformat(),
                    ]
                )

        elif report == "knowledge":
            k_resp = await self.get_knowledge_analytics(
                tenant=tenant,
                preset=preset,
                start_date=start_date,
                end_date=end_date,
                collection_id=collection_id,
                refresh=True,
            )
            header = [
                "row_type",
                "name_or_query",
                "visibility_or_collection",
                "sources_or_occurrences",
                "documents_or_status",
                "indexed_or_chunks",
            ]
            for col in k_resp.collections_coverage:
                csv_rows.append(
                    [
                        "collection_coverage",
                        _csv_safe(col.collection_name),
                        _csv_safe(col.visibility),
                        col.source_count,
                        f"{col.indexed_document_count}/{col.document_count} indexed",
                        col.chunk_count,
                    ]
                )
            for gap in k_resp.top_gaps:
                csv_rows.append(
                    [
                        "knowledge_gap",
                        _csv_safe(gap.query_text),
                        _csv_safe(gap.collection_name or "Workspace"),
                        gap.occurrence_count,
                        _csv_safe(gap.latest_status),
                        _ensure_utc(gap.last_seen_at).isoformat(),
                    ]
                )

        return _stream_csv_chunks(header, csv_rows), filename

    # ------------------------------------------------------------------
    # Platform Analytics (Super Admin Only — Isolated Domain)
    # ------------------------------------------------------------------

    async def get_platform_analytics(
        self,
        *,
        preset: AnalyticsDatePreset = "7d",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> PlatformAnalyticsResponse:
        window, _ = resolve_analytics_window(
            preset=preset,
            timezone_name="UTC",
            start_date=start_date,
            end_date=end_date,
        )
        agg = await self._repo.get_platform_aggregates(
            start_at=window.start_at,
            end_at=window.end_at,
        )
        tot_ai = agg["total_ai_executions_in_period"]
        fail_rate = round((agg["ai_failed_in_period"] / tot_ai) * 100.0, 1) if tot_ai > 0 else None
        return PlatformAnalyticsResponse(
            generated_at=datetime.now(UTC),
            window=window,
            total_organizations=agg["total_organizations"],
            active_organizations=agg["active_organizations"],
            total_conversations_in_period=agg["total_conversations_in_period"],
            total_tickets_in_period=agg["total_tickets_in_period"],
            total_sla_breaches_in_period=agg["total_sla_breaches_in_period"],
            total_ai_executions_in_period=tot_ai,
            ai_failure_rate_percent=fail_rate,
            knowledge_documents_total=agg["knowledge_documents_total"],
            knowledge_ingestion_failed_in_period=agg["knowledge_ingestion_failed_in_period"],
        )
