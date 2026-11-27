"""Deterministic timezone-aware SLA calculation engine supporting business hours & DST."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, Protocol, TypeVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.exceptions import AppError

TimingMode = Literal["business_hours", "calendar_hours"]

DEFAULT_WEEKDAY_SCHEDULE: dict[str, list[dict[str, str]]] = {
    "0": [{"start": "09:00", "end": "17:00"}],
    "1": [{"start": "09:00", "end": "17:00"}],
    "2": [{"start": "09:00", "end": "17:00"}],
    "3": [{"start": "09:00", "end": "17:00"}],
    "4": [{"start": "09:00", "end": "17:00"}],
    "5": [],
    "6": [],
}


def ensure_utc(dt: datetime) -> datetime:
    """Normalize any datetime into timezone-aware UTC, rejecting naive timestamps if needed."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_hhmm(raw: str) -> tuple[int, int]:
    parts = raw.strip().split(":")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise AppError(
            f"Time value '{raw}' must follow HH:MM format.",
            code="invalid_calendar_schedule",
            status_code=422,
        )
    hh, mm = int(parts[0]), int(parts[1])
    if hh == 24 and mm == 0:
        return (24, 0)
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        raise AppError(
            f"Time value '{raw}' is outside valid 00:00..24:00 bounds.",
            code="invalid_calendar_schedule",
            status_code=422,
        )
    return (hh, mm)


@dataclass(frozen=True, slots=True)
class TimeInterval:
    """Validated half-open local working interval [start, end) within a single date."""

    start_hour: int
    start_minute: int
    end_hour: int
    end_minute: int

    @classmethod
    def from_dict(cls, raw: dict[str, str]) -> TimeInterval:
        if "start" not in raw or "end" not in raw:
            raise AppError(
                "Working interval must contain 'start' and 'end' keys.",
                code="invalid_calendar_schedule",
                status_code=422,
            )
        sh, sm = _parse_hhmm(raw["start"])
        eh, em = _parse_hhmm(raw["end"])
        if sh == 24:
            raise AppError(
                "Interval start time cannot be 24:00.",
                code="invalid_calendar_schedule",
                status_code=422,
            )
        if (eh, em) <= (sh, sm):
            raise AppError(
                f"Interval end '{raw['end']}' must be strictly after start '{raw['start']}'.",
                code="invalid_calendar_schedule",
                status_code=422,
            )
        return cls(sh, sm, eh, em)

    @property
    def start_total_minutes(self) -> int:
        return self.start_hour * 60 + self.start_minute

    @property
    def end_total_minutes(self) -> int:
        return self.end_hour * 60 + self.end_minute

    def to_utc_bounds(self, day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
        """Convert local date working interval to exact UTC instants, honoring DST shifts."""
        start_local = datetime(
            day.year, day.month, day.day, self.start_hour, self.start_minute, tzinfo=tz, fold=0
        )
        if self.end_hour == 24 and self.end_minute == 0:
            next_day = day + timedelta(days=1)
            end_local = datetime(
                next_day.year, next_day.month, next_day.day, 0, 0, tzinfo=tz, fold=0
            )
        else:
            end_local = datetime(
                day.year, day.month, day.day, self.end_hour, self.end_minute, tzinfo=tz, fold=0
            )
        start_utc = start_local.astimezone(UTC)
        end_utc = end_local.astimezone(UTC)
        if end_utc <= start_utc:
            # Handle spring-forward edge case if interval falls strictly inside skipped DST hour
            return (start_utc, start_utc)
        return (start_utc, end_utc)


@dataclass(frozen=True, slots=True)
class HolidayOverride:
    """Validated holiday or exceptional working-hours override for a local calendar date."""

    holiday_date: date
    name: str
    is_closed: bool = True
    override_intervals: tuple[TimeInterval, ...] = ()


@dataclass(frozen=True, slots=True)
class BusinessCalendarSpec:
    """Validated, timezone-aware business calendar ready for deterministic math."""

    timezone: str
    zone: ZoneInfo
    weekday_intervals: dict[int, tuple[TimeInterval, ...]]
    holidays: dict[date, HolidayOverride] = field(default_factory=dict)


def _validate_interval_list(raw_list: Any, label: str) -> tuple[TimeInterval, ...]:
    if not isinstance(raw_list, list):
        raise AppError(
            f"Schedule entry for '{label}' must be a list of intervals.",
            code="invalid_calendar_schedule",
            status_code=422,
        )
    parsed = [TimeInterval.from_dict(item) for item in raw_list]
    parsed.sort(key=lambda iv: iv.start_total_minutes)
    for prev, curr in zip(parsed, parsed[1:], strict=False):
        if curr.start_total_minutes < prev.end_total_minutes:
            raise AppError(
                f"Overlapping working intervals detected on '{label}'.",
                code="invalid_calendar_schedule",
                status_code=422,
            )
    return tuple(parsed)


def validate_business_calendar(
    *,
    timezone_name: str,
    weekly_schedule: dict[str, Any],
    holidays: list[HolidayOverride] | tuple[HolidayOverride, ...] = (),
) -> BusinessCalendarSpec:
    """Validate IANA timezone, weekly intervals, non-overlapping bounds & holiday overrides."""
    tz_clean = timezone_name.strip()
    if not tz_clean:
        raise AppError(
            "Business calendar timezone is required.",
            code="invalid_calendar_timezone",
            status_code=422,
        )
    try:
        zone = ZoneInfo(tz_clean)
    except (ZoneInfoNotFoundError, ValueError, KeyError) as exc:
        raise AppError(
            f"Unknown IANA timezone identifier '{tz_clean}'.",
            code="invalid_calendar_timezone",
            status_code=422,
        ) from exc

    if not isinstance(weekly_schedule, dict):
        raise AppError(
            "weekly_schedule must be an object mapping weekday indices '0'..'6'.",
            code="invalid_calendar_schedule",
            status_code=422,
        )

    weekday_map: dict[int, tuple[TimeInterval, ...]] = {d: () for d in range(7)}
    total_intervals = 0
    for key, raw_intervals in weekly_schedule.items():
        if key not in {"0", "1", "2", "3", "4", "5", "6"}:
            raise AppError(
                f"Invalid weekday key '{key}'; expected strings '0' (Monday) through '6' (Sunday).",
                code="invalid_calendar_schedule",
                status_code=422,
            )
        ivs = _validate_interval_list(raw_intervals, f"weekday_{key}")
        weekday_map[int(key)] = ivs
        total_intervals += len(ivs)

    if total_intervals == 0:
        raise AppError(
            "Business calendar must define at least one working interval during the week.",
            code="invalid_calendar_schedule",
            status_code=422,
        )

    holiday_map: dict[date, HolidayOverride] = {}
    for hol in holidays:
        if not hol.is_closed and not hol.override_intervals:
            raise AppError(
                f"Open holiday override '{hol.name}' must specify override_intervals.",
                code="invalid_calendar_schedule",
                status_code=422,
            )
        holiday_map[hol.holiday_date] = hol

    return BusinessCalendarSpec(
        timezone=tz_clean,
        zone=zone,
        weekday_intervals=weekday_map,
        holidays=holiday_map,
    )


def _intervals_for_local_date(
    day: date, calendar: BusinessCalendarSpec
) -> tuple[TimeInterval, ...]:
    hol = calendar.holidays.get(day)
    if hol is not None:
        return () if hol.is_closed else hol.override_intervals
    return calendar.weekday_intervals.get(day.weekday(), ())


def add_active_seconds(
    *,
    start_at: datetime,
    seconds: int,
    timing_mode: TimingMode,
    calendar: BusinessCalendarSpec | None = None,
) -> datetime:
    """Advance `start_at` by `seconds` under calendar-hours or timezone business-hours."""
    if seconds < 0:
        raise ValueError("SLA duration seconds cannot be negative.")
    cursor = ensure_utc(start_at)
    if seconds == 0:
        return cursor

    if timing_mode == "calendar_hours":
        return cursor + timedelta(seconds=seconds)

    if calendar is None:
        raise AppError(
            "Business-hours SLA mode requires a valid business hours calendar.",
            code="missing_sla_calendar",
            status_code=422,
        )

    remaining = seconds
    local_day = cursor.astimezone(calendar.zone).date()
    max_days = 3650  # 10-year guard against calendars blocked entirely by holidays

    for _ in range(max_days):
        day_ivs = _intervals_for_local_date(local_day, calendar)
        for iv in day_ivs:
            iv_start, iv_end = iv.to_utc_bounds(local_day, calendar.zone)
            if iv_end <= cursor or iv_end <= iv_start:
                continue
            eff_start = iv_start if iv_start > cursor else cursor
            avail_secs = int((iv_end - eff_start).total_seconds())
            if remaining <= avail_secs:
                return eff_start + timedelta(seconds=remaining)
            remaining -= avail_secs
            cursor = iv_end
        local_day = local_day + timedelta(days=1)

    raise AppError(
        "Unable to compute SLA deadline within 10 years due to calendar closures.",
        code="sla_calendar_exhausted",
        status_code=422,
    )


def elapsed_active_seconds(
    *,
    start_at: datetime,
    end_at: datetime,
    timing_mode: TimingMode,
    calendar: BusinessCalendarSpec | None = None,
) -> int:
    """Calculate exact elapsed active SLA seconds between two UTC instants."""
    start_utc = ensure_utc(start_at)
    end_utc = ensure_utc(end_at)
    if end_utc <= start_utc:
        return 0

    if timing_mode == "calendar_hours":
        return int((end_utc - start_utc).total_seconds())

    if calendar is None:
        raise AppError(
            "Business-hours SLA calculation requires a business calendar.",
            code="missing_sla_calendar",
            status_code=422,
        )

    total = 0
    local_day = start_utc.astimezone(calendar.zone).date()
    end_day = end_utc.astimezone(calendar.zone).date()

    while local_day <= end_day:
        for iv in _intervals_for_local_date(local_day, calendar):
            iv_start, iv_end = iv.to_utc_bounds(local_day, calendar.zone)
            eff_start = max(iv_start, start_utc)
            eff_end = min(iv_end, end_utc)
            if eff_end > eff_start:
                total += int((eff_end - eff_start).total_seconds())
        local_day = local_day + timedelta(days=1)

    return total


@dataclass(frozen=True, slots=True)
class SlaDeadlines:
    """Calculated warning and breach timestamps for a ticket SLA clock."""

    started_at: datetime
    warning_at: datetime
    due_at: datetime
    target_seconds: int
    warning_seconds: int


def calculate_clock_deadlines(
    *,
    started_at: datetime,
    target_minutes: int,
    warning_threshold_percent: int,
    timing_mode: TimingMode,
    calendar: BusinessCalendarSpec | None = None,
) -> SlaDeadlines:
    """Compute warning and breach deadlines deterministically in UTC."""
    if target_minutes <= 0:
        raise AppError(
            "SLA target_minutes must be > 0.", code="invalid_sla_target", status_code=422
        )
    if not (1 <= warning_threshold_percent <= 99):
        raise AppError(
            "warning_threshold_percent must be between 1 and 99.",
            code="invalid_sla_threshold",
            status_code=422,
        )

    start_utc = ensure_utc(started_at)
    target_secs = target_minutes * 60
    warn_secs = max(1, round(target_secs * warning_threshold_percent / 100))

    warn_at = add_active_seconds(
        start_at=start_utc,
        seconds=warn_secs,
        timing_mode=timing_mode,
        calendar=calendar,
    )
    due_at = add_active_seconds(
        start_at=start_utc,
        seconds=target_secs,
        timing_mode=timing_mode,
        calendar=calendar,
    )
    return SlaDeadlines(
        started_at=start_utc,
        warning_at=warn_at,
        due_at=due_at,
        target_seconds=target_secs,
        warning_seconds=warn_secs,
    )


def resume_clock_deadlines(
    *,
    resumed_at: datetime,
    remaining_seconds: int,
    warning_threshold_percent: int,
    target_minutes: int,
    timing_mode: TimingMode,
    calendar: BusinessCalendarSpec | None = None,
) -> tuple[datetime, datetime]:
    """Recalculate `(warning_at, due_at)` from `resumed_at` over remaining active seconds."""
    resume_utc = ensure_utc(resumed_at)
    safe_remaining = max(0, remaining_seconds)
    new_due = add_active_seconds(
        start_at=resume_utc,
        seconds=safe_remaining,
        timing_mode=timing_mode,
        calendar=calendar,
    )
    target_secs = max(1, target_minutes * 60)
    post_warn_secs = max(0, target_secs - round(target_secs * warning_threshold_percent / 100))
    if safe_remaining <= post_warn_secs:
        # Already past warning threshold upon resume
        new_warn = resume_utc
    else:
        secs_until_warn = safe_remaining - post_warn_secs
        new_warn = add_active_seconds(
            start_at=resume_utc,
            seconds=secs_until_warn,
            timing_mode=timing_mode,
            calendar=calendar,
        )
    return new_warn, new_due


class SlaPolicyCandidate(Protocol):
    """Minimal protocol satisfied by `SlaPolicy` ORM rows for deterministic selection."""

    id: Any
    is_active: bool
    priority: str | None
    category: str | None
    policy_version: int
    resolution_minutes: int
    effective_from: datetime | None
    effective_until: datetime | None


PolicyT = TypeVar("PolicyT", bound=SlaPolicyCandidate)


def select_matching_sla_policy(
    policies: list[PolicyT] | tuple[PolicyT, ...],
    *,
    priority: str,
    category: str | None,
    at_time: datetime,
) -> PolicyT | None:
    """Select the single highest-specificity active SLA policy matching ticket attributes."""
    now_utc = ensure_utc(at_time)
    clean_priority = priority.strip().lower()
    clean_category = category.strip().lower() if category and category.strip() else None

    candidates: list[tuple[int, int, int, str, PolicyT]] = []
    for policy in policies:
        if not policy.is_active:
            continue
        if policy.effective_from is not None and ensure_utc(policy.effective_from) > now_utc:
            continue
        if policy.effective_until is not None and ensure_utc(policy.effective_until) < now_utc:
            continue
        p_prio = policy.priority.strip().lower() if policy.priority else None
        p_cat = policy.category.strip().lower() if policy.category else None
        if p_prio is not None and p_prio != clean_priority:
            continue
        if p_cat is not None and p_cat != clean_category:
            continue

        specificity = (2 if p_prio is not None else 0) + (1 if p_cat is not None else 0)
        candidates.append(
            (
                specificity,
                -policy.resolution_minutes,
                policy.policy_version,
                str(policy.id),
                policy,
            )
        )

    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]), reverse=True)
    return candidates[0][4]
