"""SLA policy management, calendar/holiday configuration, preview & ticket clock lifecycle."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.core.security import TenantContext
from app.models.tickets import (
    BusinessHoursCalendar,
    CalendarHoliday,
    SlaExecutionRecord,
    SlaPolicy,
    Ticket,
)
from app.repositories.onboarding_repository import OnboardingRepository
from app.repositories.ticket_repository import TicketRepository
from app.schemas.tickets import (
    BusinessCalendarCreateRequest,
    BusinessCalendarResponse,
    BusinessCalendarsListResponse,
    BusinessCalendarUpdateRequest,
    CalendarHolidayCreateRequest,
    CalendarHolidayItem,
    SlaDeadlinePreviewRequest,
    SlaDeadlinePreviewResponse,
    SlaExecutionsListResponse,
    SlaExecutionSummary,
    SlaPoliciesListResponse,
    SlaPolicyCreateRequest,
    SlaPolicyResponse,
    SlaPolicyUpdateRequest,
)
from app.services.authorization_service import AuthorizationService
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.sla_engine import (
    DEFAULT_WEEKDAY_SCHEDULE,
    BusinessCalendarSpec,
    HolidayOverride,
    TimeInterval,
    TimingMode,
    calculate_clock_deadlines,
    elapsed_active_seconds,
    ensure_utc,
    resume_clock_deadlines,
    select_matching_sla_policy,
    validate_business_calendar,
)


def _schedule_to_json(schedule: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    cleaned: dict[str, list[dict[str, str]]] = {str(d): [] for d in range(7)}
    for day_key, items in schedule.items():
        cleaned[str(day_key)] = [
            {
                "start": item["start"] if isinstance(item, dict) else item.start,
                "end": item["end"] if isinstance(item, dict) else item.end,
            }
            for item in items
        ]
    return cleaned


def _to_calendar_spec(calendar: BusinessHoursCalendar) -> BusinessCalendarSpec:
    holiday_overrides = [
        HolidayOverride(
            holiday_date=h.holiday_date,
            name=h.name,
            is_closed=h.is_closed,
            override_intervals=tuple(
                TimeInterval.from_dict(iv) for iv in (h.override_intervals or [])
            ),
        )
        for h in calendar.holidays
    ]
    return validate_business_calendar(
        timezone_name=calendar.timezone,
        weekly_schedule=calendar.weekly_schedule,
        holidays=holiday_overrides,
    )


class SlaService:
    """Tenant-isolated service managing SLA policies, business calendars & ticket clocks."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repo = TicketRepository(session)
        self._onb_repo = OnboardingRepository(session)
        self._authz = AuthorizationService(session)

    def _require_sla_perm(self, tenant: TenantContext, action: str) -> None:
        allowed = (
            self._authz.has_any_permission(tenant.permissions, ("sla.read", "sla.manage"))
            if action == "read"
            else self._authz.has_permission(tenant.permissions, "sla.manage")
        )
        if not allowed:
            raise AuthorizationError(f"Missing required permission sla.{action}.")

    # ------------------------------------------------------------------
    # Business Hours Calendars & Holidays
    # ------------------------------------------------------------------

    async def list_calendars(self, *, tenant: TenantContext) -> BusinessCalendarsListResponse:
        self._require_sla_perm(tenant, "read")
        rows = await self._repo.list_calendars(tenant.organization_id)
        return BusinessCalendarsListResponse(
            items=[BusinessCalendarResponse.model_validate(c) for c in rows]
        )

    async def create_calendar(
        self,
        *,
        tenant: TenantContext,
        payload: BusinessCalendarCreateRequest,
        request_id: str | None = None,
    ) -> BusinessCalendarResponse:
        self._require_sla_perm(tenant, "manage")
        raw_schedule = _schedule_to_json(payload.weekly_schedule)
        validate_business_calendar(timezone_name=payload.timezone, weekly_schedule=raw_schedule)

        if payload.is_default:
            await self._repo.clear_default_calendars(tenant.organization_id)

        cal = BusinessHoursCalendar(
            organization_id=tenant.organization_id,
            name=payload.name,
            description=payload.description,
            timezone=payload.timezone,
            is_active=payload.is_active,
            is_default=payload.is_default,
            weekly_schedule=raw_schedule,
            created_by_user_id=tenant.actor_id,
            version=1,
        )
        self._session.add(cal)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                f"Business calendar '{payload.name}' already exists in this organization.",
                code="calendar_name_conflict",
            ) from exc

        self._onb_repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="sla.calendar.created",
            target_type="business_hours_calendar",
            target_id=cal.id,
            request_id=request_id,
            event_metadata={"name": cal.name, "timezone": cal.timezone},
        )
        await self._session.commit()
        reloaded = await self._repo.get_calendar_for_org(tenant.organization_id, cal.id)
        return BusinessCalendarResponse.model_validate(reloaded or cal)

    async def update_calendar(
        self,
        *,
        tenant: TenantContext,
        calendar_id: UUID,
        payload: BusinessCalendarUpdateRequest,
        request_id: str | None = None,
    ) -> BusinessCalendarResponse:
        self._require_sla_perm(tenant, "manage")
        cal = await self._repo.get_calendar_for_org(tenant.organization_id, calendar_id)
        if cal is None:
            raise NotFoundError("Business calendar not found.", code="calendar_not_found")
        if payload.expected_version is not None and cal.version != payload.expected_version:
            raise ConflictError(
                "Business calendar was modified concurrently.", code="calendar_version_conflict"
            )

        next_tz = payload.timezone if payload.timezone is not None else cal.timezone
        next_sched = (
            _schedule_to_json(payload.weekly_schedule)
            if payload.weekly_schedule is not None
            else cal.weekly_schedule
        )
        validate_business_calendar(timezone_name=next_tz, weekly_schedule=next_sched)

        if payload.name is not None:
            cal.name = payload.name
        if payload.description is not None:
            cal.description = payload.description
        if payload.timezone is not None:
            cal.timezone = payload.timezone
        if payload.weekly_schedule is not None:
            cal.weekly_schedule = next_sched
        if payload.is_active is not None:
            cal.is_active = payload.is_active
        if payload.is_default is True:
            await self._repo.clear_default_calendars(tenant.organization_id, exclude_id=cal.id)
            cal.is_default = True
        elif payload.is_default is False:
            cal.is_default = False
        cal.version += 1

        self._onb_repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="sla.calendar.updated",
            target_type="business_hours_calendar",
            target_id=cal.id,
            request_id=request_id,
            event_metadata={"name": cal.name, "timezone": cal.timezone, "version": cal.version},
        )
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                "Business calendar name conflicts with an existing calendar.",
                code="calendar_name_conflict",
            ) from exc
        reloaded = await self._repo.get_calendar_for_org(tenant.organization_id, cal.id)
        return BusinessCalendarResponse.model_validate(reloaded or cal)

    async def add_holiday(
        self,
        *,
        tenant: TenantContext,
        calendar_id: UUID,
        payload: CalendarHolidayCreateRequest,
        request_id: str | None = None,
    ) -> CalendarHolidayItem:
        self._require_sla_perm(tenant, "manage")
        cal = await self._repo.get_calendar_for_org(tenant.organization_id, calendar_id)
        if cal is None:
            raise NotFoundError("Business calendar not found.", code="calendar_not_found")

        raw_overrides = [{"start": iv.start, "end": iv.end} for iv in payload.override_intervals]
        hol_spec = HolidayOverride(
            holiday_date=payload.holiday_date,
            name=payload.name,
            is_closed=payload.is_closed,
            override_intervals=tuple(TimeInterval.from_dict(iv) for iv in raw_overrides),
        )
        validate_business_calendar(
            timezone_name=cal.timezone,
            weekly_schedule=cal.weekly_schedule,
            holidays=[hol_spec],
        )

        hol = CalendarHoliday(
            organization_id=tenant.organization_id,
            calendar_id=cal.id,
            holiday_date=payload.holiday_date,
            name=payload.name.strip(),
            is_closed=payload.is_closed,
            override_intervals=raw_overrides,
        )
        self._session.add(hol)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                f"A holiday override for {payload.holiday_date.isoformat()} already exists.",
                code="holiday_date_conflict",
            ) from exc

        self._onb_repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="sla.holiday.added",
            target_type="business_hours_calendar",
            target_id=cal.id,
            request_id=request_id,
            event_metadata={
                "holiday_date": payload.holiday_date.isoformat(),
                "name": hol.name,
                "is_closed": hol.is_closed,
            },
        )
        await self._session.commit()
        return CalendarHolidayItem.model_validate(hol)

    async def delete_holiday(
        self,
        *,
        tenant: TenantContext,
        calendar_id: UUID,
        holiday_id: UUID,
        request_id: str | None = None,
    ) -> None:
        self._require_sla_perm(tenant, "manage")
        hol = await self._repo.get_holiday_for_org(tenant.organization_id, calendar_id, holiday_id)
        if hol is None:
            raise NotFoundError("Calendar holiday not found.", code="holiday_not_found")

        self._onb_repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="sla.holiday.deleted",
            target_type="business_hours_calendar",
            target_id=calendar_id,
            request_id=request_id,
            event_metadata={"holiday_date": hol.holiday_date.isoformat(), "name": hol.name},
        )
        await self._session.delete(hol)
        await self._session.commit()

    # ------------------------------------------------------------------
    # SLA Policies CRUD & Preview
    # ------------------------------------------------------------------

    def _to_policy_response(self, policy: SlaPolicy) -> SlaPolicyResponse:
        return SlaPolicyResponse(
            id=policy.id,
            organization_id=policy.organization_id,
            name=policy.name,
            description=policy.description,
            is_active=policy.is_active,
            priority=policy.priority,  # type: ignore[arg-type]
            category=policy.category,
            first_response_minutes=policy.first_response_minutes,
            resolution_minutes=policy.resolution_minutes,
            warning_threshold_percent=policy.warning_threshold_percent,
            timing_mode=policy.timing_mode,  # type: ignore[arg-type]
            pause_on_pending=policy.pause_on_pending,
            pause_on_on_hold=policy.pause_on_on_hold,
            reopen_sla_mode=policy.reopen_sla_mode,  # type: ignore[arg-type]
            calendar_id=policy.calendar_id,
            calendar_name=policy.calendar.name if policy.calendar else None,
            effective_from=policy.effective_from,
            effective_until=policy.effective_until,
            policy_version=policy.policy_version,
            created_at=policy.created_at,
            updated_at=policy.updated_at,
        )

    async def _resolve_calendar_for_policy(
        self,
        *,
        organization_id: UUID,
        timing_mode: str,
        requested_calendar_id: UUID | None,
    ) -> BusinessHoursCalendar | None:
        if requested_calendar_id is not None:
            cal = await self._repo.get_calendar_for_org(organization_id, requested_calendar_id)
            if cal is None:
                raise NotFoundError(
                    "Selected business calendar not found.", code="calendar_not_found"
                )
            return cal
        if timing_mode == "business_hours":
            default_cal = await self._repo.get_default_calendar(organization_id)
            if default_cal is not None:
                return default_cal
            # Fallback-safe: require explicit calendar when business_hours selected without default
            return None
        return None

    async def list_policies(self, *, tenant: TenantContext) -> SlaPoliciesListResponse:
        self._require_sla_perm(tenant, "read")
        rows = await self._repo.list_sla_policies(tenant.organization_id)
        return SlaPoliciesListResponse(items=[self._to_policy_response(p) for p in rows])

    async def create_policy(
        self,
        *,
        tenant: TenantContext,
        payload: SlaPolicyCreateRequest,
        request_id: str | None = None,
    ) -> SlaPolicyResponse:
        self._require_sla_perm(tenant, "manage")
        cal = await self._resolve_calendar_for_policy(
            organization_id=tenant.organization_id,
            timing_mode=payload.timing_mode,
            requested_calendar_id=payload.calendar_id,
        )
        if payload.timing_mode == "business_hours" and cal is None:
            # Create or require a business calendar transparently before activating business_hours
            from app.core.exceptions import AppError

            raise AppError(
                (
                    "Create and select an active Business Hours Calendar before saving "
                    "a business-hours SLA policy."
                ),
                code="missing_sla_calendar",
                status_code=422,
            )

        policy = SlaPolicy(
            organization_id=tenant.organization_id,
            name=payload.name,
            description=payload.description,
            is_active=payload.is_active,
            priority=payload.priority,
            category=payload.category,
            first_response_minutes=payload.first_response_minutes,
            resolution_minutes=payload.resolution_minutes,
            warning_threshold_percent=payload.warning_threshold_percent,
            timing_mode=payload.timing_mode,
            pause_on_pending=payload.pause_on_pending,
            pause_on_on_hold=payload.pause_on_on_hold,
            reopen_sla_mode=payload.reopen_sla_mode,
            calendar_id=cal.id if cal else None,
            effective_from=payload.effective_from,
            effective_until=payload.effective_until,
            policy_version=1,
            created_by_user_id=tenant.actor_id,
            updated_by_user_id=tenant.actor_id,
        )
        self._session.add(policy)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                f"SLA policy '{payload.name}' already exists in this organization.",
                code="sla_policy_conflict",
            ) from exc

        self._onb_repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="sla.policy.created",
            target_type="sla_policy",
            target_id=policy.id,
            request_id=request_id,
            event_metadata={
                "name": policy.name,
                "priority": policy.priority,
                "timing_mode": policy.timing_mode,
                "resolution_minutes": policy.resolution_minutes,
            },
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="sla.policy.created",
            category="support",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="sla_policy",
            subject_id=policy.id,
            summary=f"Created SLA policy '{policy.name}' (v1).",
            event_metadata={"timing_mode": policy.timing_mode},
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        reloaded = await self._repo.get_sla_policy_for_org(tenant.organization_id, policy.id)
        return self._to_policy_response(reloaded or policy)

    async def update_policy(
        self,
        *,
        tenant: TenantContext,
        policy_id: UUID,
        payload: SlaPolicyUpdateRequest,
        request_id: str | None = None,
    ) -> SlaPolicyResponse:
        self._require_sla_perm(tenant, "manage")
        policy = await self._repo.get_sla_policy_for_org(tenant.organization_id, policy_id)
        if policy is None:
            raise NotFoundError("SLA policy not found.", code="sla_policy_not_found")

        fields_set = payload.model_fields_set
        next_mode = (
            payload.timing_mode
            if "timing_mode" in fields_set and payload.timing_mode
            else policy.timing_mode
        )
        next_cal_id = payload.calendar_id if "calendar_id" in fields_set else policy.calendar_id
        cal = await self._resolve_calendar_for_policy(
            organization_id=tenant.organization_id,
            timing_mode=next_mode,
            requested_calendar_id=next_cal_id,
        )
        if next_mode == "business_hours" and cal is None:
            from app.core.exceptions import AppError

            raise AppError(
                "Business-hours SLA policy requires an active Business Hours Calendar.",
                code="missing_sla_calendar",
                status_code=422,
            )

        if payload.name is not None:
            policy.name = payload.name
        if payload.description is not None:
            policy.description = payload.description
        if payload.is_active is not None:
            policy.is_active = payload.is_active
        if "priority" in fields_set:
            policy.priority = payload.priority
        if "category" in fields_set:
            policy.category = payload.category.strip() if payload.category else None
        if "first_response_minutes" in fields_set:
            policy.first_response_minutes = payload.first_response_minutes
        if payload.resolution_minutes is not None:
            policy.resolution_minutes = payload.resolution_minutes
        if payload.warning_threshold_percent is not None:
            policy.warning_threshold_percent = payload.warning_threshold_percent
        if payload.timing_mode is not None:
            policy.timing_mode = payload.timing_mode
        if payload.pause_on_pending is not None:
            policy.pause_on_pending = payload.pause_on_pending
        if payload.pause_on_on_hold is not None:
            policy.pause_on_on_hold = payload.pause_on_on_hold
        if payload.reopen_sla_mode is not None:
            policy.reopen_sla_mode = payload.reopen_sla_mode
        if "calendar_id" in fields_set or next_mode == "business_hours":
            policy.calendar_id = cal.id if cal else None
        if "effective_from" in fields_set:
            policy.effective_from = payload.effective_from
        if "effective_until" in fields_set:
            policy.effective_until = payload.effective_until

        # Bump version cleanly; historical SlaExecutionRecord rows preserve their captured snapshot
        policy.policy_version += 1
        policy.updated_by_user_id = tenant.actor_id

        self._onb_repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="sla.policy.updated",
            target_type="sla_policy",
            target_id=policy.id,
            request_id=request_id,
            event_metadata={
                "name": policy.name,
                "policy_version": policy.policy_version,
                "is_active": policy.is_active,
            },
        )
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                "SLA policy name conflicts with an existing policy.",
                code="sla_policy_conflict",
            ) from exc

        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        reloaded = await self._repo.get_sla_policy_for_org(tenant.organization_id, policy.id)
        return self._to_policy_response(reloaded or policy)

    async def preview_deadlines(
        self,
        *,
        tenant: TenantContext,
        payload: SlaDeadlinePreviewRequest,
    ) -> SlaDeadlinePreviewResponse:
        """Compute exact deadlines for a policy without mutating live tickets."""
        self._require_sla_perm(tenant, "read")
        start_utc = ensure_utc(payload.started_at or datetime.now(UTC))

        matched_policy: SlaPolicy | None = None
        if payload.policy_id is not None:
            matched_policy = await self._repo.get_sla_policy_for_org(
                tenant.organization_id, payload.policy_id
            )
            if matched_policy is None:
                raise NotFoundError("SLA policy not found.", code="sla_policy_not_found")
        else:
            policies = await self._repo.list_sla_policies(tenant.organization_id, active_only=True)
            matched_policy = select_matching_sla_policy(
                policies,
                priority=payload.priority,
                category=payload.category,
                at_time=start_utc,
            )

        timing_mode: TimingMode = (
            payload.timing_mode
            if payload.timing_mode is not None
            else (matched_policy.timing_mode if matched_policy else "calendar_hours")  # type: ignore[assignment]
        )
        res_minutes = (
            payload.resolution_minutes
            if payload.resolution_minutes is not None
            else (matched_policy.resolution_minutes if matched_policy else 480)
        )
        frt_minutes = (
            payload.first_response_minutes
            if payload.first_response_minutes is not None
            else (matched_policy.first_response_minutes if matched_policy else None)
        )
        warn_pct = (
            matched_policy.warning_threshold_percent
            if matched_policy and payload.resolution_minutes is None
            else payload.warning_threshold_percent
        )

        cal_id = payload.calendar_id or (matched_policy.calendar_id if matched_policy else None)
        cal_model = (
            await self._repo.get_calendar_for_org(tenant.organization_id, cal_id)
            if cal_id is not None
            else await self._repo.get_default_calendar(tenant.organization_id)
        )
        cal_spec: BusinessCalendarSpec | None = None
        tz_label = "UTC"
        if timing_mode == "business_hours":
            if cal_model is not None:
                cal_spec = _to_calendar_spec(cal_model)
                tz_label = cal_spec.timezone
            else:
                cal_spec = validate_business_calendar(
                    timezone_name="UTC", weekly_schedule=DEFAULT_WEEKDAY_SCHEDULE
                )

        frt_deadlines = (
            calculate_clock_deadlines(
                started_at=start_utc,
                target_minutes=frt_minutes,
                warning_threshold_percent=warn_pct,
                timing_mode=timing_mode,
                calendar=cal_spec,
            )
            if frt_minutes is not None
            else None
        )
        res_deadlines = calculate_clock_deadlines(
            started_at=start_utc,
            target_minutes=res_minutes,
            warning_threshold_percent=warn_pct,
            timing_mode=timing_mode,
            calendar=cal_spec,
        )
        return SlaDeadlinePreviewResponse(
            matched_policy_id=matched_policy.id if matched_policy else None,
            matched_policy_name=matched_policy.name if matched_policy else None,
            calendar_id=cal_model.id if cal_model else None,
            calendar_timezone=tz_label,
            timing_mode=timing_mode,
            started_at=start_utc,
            first_response_warning_at=frt_deadlines.warning_at if frt_deadlines else None,
            first_response_due_at=frt_deadlines.due_at if frt_deadlines else None,
            resolution_warning_at=res_deadlines.warning_at,
            resolution_due_at=res_deadlines.due_at,
        )

    async def list_sla_executions(
        self,
        *,
        tenant: TenantContext,
        ticket_id: UUID | None = None,
        state: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> SlaExecutionsListResponse:
        self._require_sla_perm(tenant, "read")
        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        rows, total = await self._repo.list_sla_executions(
            tenant.organization_id,
            ticket_id=ticket_id,
            state=state,
            limit=safe_limit,
            offset=safe_offset,
        )
        return SlaExecutionsListResponse(
            items=[SlaExecutionSummary.model_validate(r) for r in rows],
            total=total,
            limit=safe_limit,
            offset=safe_offset,
            has_more=(safe_offset + len(rows)) < total,
        )

    # ------------------------------------------------------------------
    # Internal Lifecycle Helpers Used by TicketService
    # ------------------------------------------------------------------

    async def _calendar_spec_for_record(
        self, organization_id: UUID, timing_mode: str, calendar_id: UUID | None
    ) -> BusinessCalendarSpec | None:
        if timing_mode != "business_hours":
            return None
        if calendar_id is not None:
            cal = await self._repo.get_calendar_for_org(organization_id, calendar_id)
            if cal is not None:
                return _to_calendar_spec(cal)
        default_cal = await self._repo.get_default_calendar(organization_id)
        if default_cal is not None:
            return _to_calendar_spec(default_cal)
        return validate_business_calendar(
            timezone_name="UTC", weekly_schedule=DEFAULT_WEEKDAY_SCHEDULE
        )

    async def initialize_ticket_clocks(
        self, ticket: Ticket, now: datetime
    ) -> list[SlaExecutionRecord]:
        """Match active SLA policy and initialize independent ticket clocks atomically."""
        policies = await self._repo.list_sla_policies(ticket.organization_id, active_only=True)
        policy = select_matching_sla_policy(
            policies,
            priority=ticket.priority,
            category=ticket.category,
            at_time=now,
        )
        if policy is None:
            return []

        cal_spec: BusinessCalendarSpec | None = None
        tz_name = "UTC"
        cal_id = policy.calendar_id
        if policy.timing_mode == "business_hours":
            if policy.calendar is not None:
                cal_spec = _to_calendar_spec(policy.calendar)
                tz_name = cal_spec.timezone
            else:
                cal_spec = await self._calendar_spec_for_record(
                    ticket.organization_id, policy.timing_mode, cal_id
                )
                if cal_spec is not None:
                    tz_name = cal_spec.timezone

        created_clocks: list[SlaExecutionRecord] = []
        clock_specs: list[tuple[str, int]] = []
        if policy.first_response_minutes is not None:
            clock_specs.append(("first_response", policy.first_response_minutes))
        clock_specs.append(("resolution", policy.resolution_minutes))

        for clock_type, target_mins in clock_specs:
            deadlines = calculate_clock_deadlines(
                started_at=now,
                target_minutes=target_mins,
                warning_threshold_percent=policy.warning_threshold_percent,
                timing_mode=policy.timing_mode,  # type: ignore[arg-type]
                calendar=cal_spec,
            )
            rec = SlaExecutionRecord(
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                clock_type=clock_type,
                cycle_number=1,
                policy_id=policy.id,
                policy_name=policy.name,
                policy_version=policy.policy_version,
                calendar_id=cal_id,
                calendar_timezone=tz_name,
                timing_mode=policy.timing_mode,
                target_minutes=target_mins,
                warning_threshold_percent=policy.warning_threshold_percent,
                pause_on_pending=policy.pause_on_pending,
                pause_on_on_hold=policy.pause_on_on_hold,
                reopen_sla_mode=policy.reopen_sla_mode,
                started_at=deadlines.started_at,
                active_since_at=deadlines.started_at,
                warning_at=deadlines.warning_at,
                calculated_due_at=deadlines.due_at,
                state="active",
                recalculation_history=[
                    {
                        "event": "initialized",
                        "at": deadlines.started_at.isoformat(),
                        "policy_version": policy.policy_version,
                        "due_at": deadlines.due_at.isoformat(),
                    }
                ],
                version=1,
            )
            self._session.add(rec)
            created_clocks.append(rec)

        return created_clocks

    async def sync_clocks_for_status_change(
        self, *, ticket: Ticket, new_status: str, now: datetime
    ) -> None:
        """Pause or resume active SLA clocks cleanly on pending/on_hold transitions."""
        clocks = await self._repo.get_ticket_sla_clocks(ticket.organization_id, [ticket.id])
        ticket_clocks = clocks.get(ticket.id, [])
        for rec in ticket_clocks:
            if rec.state in {"met", "cancelled", "breached"}:
                continue
            should_pause = (new_status == "pending" and rec.pause_on_pending) or (
                new_status == "on_hold" and rec.pause_on_on_hold
            )
            cal_spec = await self._calendar_spec_for_record(
                ticket.organization_id, rec.timing_mode, rec.calendar_id
            )
            if should_pause and rec.state in {"active", "warning"}:
                base_remaining = (
                    rec.remaining_seconds_at_pause
                    if rec.remaining_seconds_at_pause is not None
                    else rec.target_minutes * 60
                )
                elapsed = elapsed_active_seconds(
                    start_at=rec.active_since_at,
                    end_at=now,
                    timing_mode=rec.timing_mode,  # type: ignore[arg-type]
                    calendar=cal_spec,
                )
                rem = max(0, base_remaining - elapsed)
                rec.paused_at = now
                rec.remaining_seconds_at_pause = rem
                rec.state = "paused"
                hist = list(rec.recalculation_history or [])
                hist.append(
                    {
                        "event": "paused",
                        "at": now.isoformat(),
                        "status": new_status,
                        "remaining_seconds": rem,
                    }
                )
                rec.recalculation_history = hist
                rec.version += 1
            elif not should_pause and rec.state == "paused":
                paused_start = ensure_utc(rec.paused_at or now)
                paused_secs = max(0, int((now - paused_start).total_seconds()))
                rem_secs = (
                    rec.remaining_seconds_at_pause
                    if rec.remaining_seconds_at_pause is not None
                    else rec.target_minutes * 60
                )
                new_warn, new_due = resume_clock_deadlines(
                    resumed_at=now,
                    remaining_seconds=rem_secs,
                    warning_threshold_percent=rec.warning_threshold_percent,
                    target_minutes=rec.target_minutes,
                    timing_mode=rec.timing_mode,  # type: ignore[arg-type]
                    calendar=cal_spec,
                )
                rec.total_paused_seconds += paused_secs
                rec.paused_at = None
                rec.active_since_at = now
                rec.warning_at = new_warn
                rec.calculated_due_at = new_due
                rec.state = "warning" if new_warn <= now else "active"
                hist = list(rec.recalculation_history or [])
                hist.append(
                    {
                        "event": "resumed",
                        "at": now.isoformat(),
                        "status": new_status,
                        "paused_seconds_added": paused_secs,
                        "new_due_at": new_due.isoformat(),
                    }
                )
                rec.recalculation_history = hist
                rec.version += 1

    async def complete_clock(
        self,
        *,
        ticket: Ticket,
        clock_type: str,
        completed_at: datetime,
    ) -> None:
        """Mark latest open SLA clock completed (`met` or `breached` based on deadline)."""
        clocks = await self._repo.get_ticket_sla_clocks(ticket.organization_id, [ticket.id])
        for rec in clocks.get(ticket.id, []):
            if rec.clock_type != clock_type or rec.state in {"met", "cancelled"}:
                continue
            due_utc = ensure_utc(rec.calculated_due_at)
            rec.completed_at = completed_at
            if rec.state == "paused" and rec.paused_at is not None:
                rec.total_paused_seconds += max(
                    0, int((completed_at - ensure_utc(rec.paused_at)).total_seconds())
                )
                rec.paused_at = None
            if rec.state == "breached" or completed_at > due_utc:
                if rec.breached_at is None:
                    rec.breached_at = due_utc if completed_at > due_utc else completed_at
                rec.state = "breached"
            else:
                rec.state = "met"
            rec.version += 1
            break

    async def handle_ticket_reopen(self, *, ticket: Ticket, reopened_at: datetime) -> None:
        """Apply policy-configured SLA reopen behavior without altering historical clock rows."""
        clocks = await self._repo.get_ticket_sla_clocks(ticket.organization_id, [ticket.id])
        res_clocks = [c for c in clocks.get(ticket.id, []) if c.clock_type == "resolution"]
        if not res_clocks:
            return
        latest = max(res_clocks, key=lambda c: c.cycle_number)
        if latest.reopen_sla_mode == "continue_paused":
            cal_spec = await self._calendar_spec_for_record(
                ticket.organization_id, latest.timing_mode, latest.calendar_id
            )
            rem = (
                latest.remaining_seconds_at_pause
                if latest.remaining_seconds_at_pause is not None
                else max(
                    60,
                    int(
                        (
                            ensure_utc(latest.calculated_due_at)
                            - ensure_utc(latest.completed_at or reopened_at)
                        ).total_seconds()
                    ),
                )
            )
            new_warn, new_due = resume_clock_deadlines(
                resumed_at=reopened_at,
                remaining_seconds=max(0, rem),
                warning_threshold_percent=latest.warning_threshold_percent,
                target_minutes=latest.target_minutes,
                timing_mode=latest.timing_mode,  # type: ignore[arg-type]
                calendar=cal_spec,
            )
            reopened_cycle = SlaExecutionRecord(
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                clock_type="resolution",
                cycle_number=latest.cycle_number + 1,
                policy_id=latest.policy_id,
                policy_name=latest.policy_name,
                policy_version=latest.policy_version,
                calendar_id=latest.calendar_id,
                calendar_timezone=latest.calendar_timezone,
                timing_mode=latest.timing_mode,
                target_minutes=latest.target_minutes,
                warning_threshold_percent=latest.warning_threshold_percent,
                pause_on_pending=latest.pause_on_pending,
                pause_on_on_hold=latest.pause_on_on_hold,
                reopen_sla_mode=latest.reopen_sla_mode,
                started_at=reopened_at,
                active_since_at=reopened_at,
                warning_at=new_warn,
                calculated_due_at=new_due,
                remaining_seconds_at_pause=max(0, rem),
                state="active" if rem > 0 else "breached",
                breached_at=reopened_at if rem <= 0 else None,
                recalculation_history=[
                    {
                        "event": "reopened_continue",
                        "at": reopened_at.isoformat(),
                        "remaining_seconds": max(0, rem),
                        "new_due_at": new_due.isoformat(),
                    }
                ],
                version=1,
            )
            self._session.add(reopened_cycle)
            return

        # Default: restart_resolution cycle using ticket's current policy or snapped target
        policies = await self._repo.list_sla_policies(ticket.organization_id, active_only=True)
        matched = select_matching_sla_policy(
            policies, priority=ticket.priority, category=ticket.category, at_time=reopened_at
        )
        target_mins = matched.resolution_minutes if matched else latest.target_minutes
        warn_pct = (
            matched.warning_threshold_percent if matched else latest.warning_threshold_percent
        )
        t_mode = matched.timing_mode if matched else latest.timing_mode
        cal_id = matched.calendar_id if matched else latest.calendar_id
        cal_spec = await self._calendar_spec_for_record(ticket.organization_id, t_mode, cal_id)
        deadlines = calculate_clock_deadlines(
            started_at=reopened_at,
            target_minutes=target_mins,
            warning_threshold_percent=warn_pct,
            timing_mode=t_mode,  # type: ignore[arg-type]
            calendar=cal_spec,
        )
        self._session.add(
            SlaExecutionRecord(
                organization_id=ticket.organization_id,
                ticket_id=ticket.id,
                clock_type="resolution",
                cycle_number=latest.cycle_number + 1,
                policy_id=matched.id if matched else latest.policy_id,
                policy_name=matched.name if matched else latest.policy_name,
                policy_version=matched.policy_version if matched else latest.policy_version,
                calendar_id=cal_id,
                calendar_timezone=cal_spec.timezone if cal_spec else "UTC",
                timing_mode=t_mode,
                target_minutes=target_mins,
                warning_threshold_percent=warn_pct,
                pause_on_pending=matched.pause_on_pending if matched else latest.pause_on_pending,
                pause_on_on_hold=matched.pause_on_on_hold if matched else latest.pause_on_on_hold,
                reopen_sla_mode=matched.reopen_sla_mode if matched else latest.reopen_sla_mode,
                started_at=deadlines.started_at,
                active_since_at=deadlines.started_at,
                warning_at=deadlines.warning_at,
                calculated_due_at=deadlines.due_at,
                state="active",
                recalculation_history=[
                    {
                        "event": "reopened_restart",
                        "at": reopened_at.isoformat(),
                        "cycle": latest.cycle_number + 1,
                        "due_at": deadlines.due_at.isoformat(),
                    }
                ],
                version=1,
            )
        )
