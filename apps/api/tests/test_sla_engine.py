"""Unit tests for the deterministic timezone-aware SLA calculation engine."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from app.core.exceptions import AppError
from app.services.sla_engine import (
    DEFAULT_WEEKDAY_SCHEDULE,
    HolidayOverride,
    TimeInterval,
    add_active_seconds,
    calculate_clock_deadlines,
    elapsed_active_seconds,
    resume_clock_deadlines,
    select_matching_sla_policy,
    validate_business_calendar,
)


@dataclass
class DummyPolicy:
    id: object
    is_active: bool
    priority: str | None
    category: str | None
    policy_version: int
    resolution_minutes: int
    effective_from: datetime | None = None
    effective_until: datetime | None = None


def test_normal_weekday_and_closing_crossover() -> None:
    cal = validate_business_calendar(
        timezone_name="UTC",
        weekly_schedule=DEFAULT_WEEKDAY_SCHEDULE,
    )
    # Tuesday 2026-11-24 10:00 UTC + 120 mins -> 12:00 UTC same day
    res_same_day = calculate_clock_deadlines(
        started_at=datetime(2026, 11, 24, 10, 0, tzinfo=UTC),
        target_minutes=120,
        warning_threshold_percent=80,
        timing_mode="business_hours",
        calendar=cal,
    )
    assert res_same_day.due_at == datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
    assert res_same_day.warning_at == datetime(2026, 11, 24, 11, 36, tzinfo=UTC)

    # Tuesday 16:00 UTC + 120 mins -> 1h left Tue (16-17), 1h Wed morning -> Wed 10:00 UTC
    res_cross = calculate_clock_deadlines(
        started_at=datetime(2026, 11, 24, 16, 0, tzinfo=UTC),
        target_minutes=120,
        warning_threshold_percent=75,
        timing_mode="business_hours",
        calendar=cal,
    )
    assert res_cross.warning_at == datetime(2026, 11, 25, 9, 30, tzinfo=UTC)
    assert res_cross.due_at == datetime(2026, 11, 25, 10, 0, tzinfo=UTC)


def test_weekend_and_holiday_rollover_with_custom_override() -> None:
    holidays = [
        HolidayOverride(holiday_date=date(2026, 11, 23), name="Civic Holiday", is_closed=True),
        HolidayOverride(
            holiday_date=date(2026, 11, 24),
            name="Half-day Maintenance",
            is_closed=False,
            override_intervals=(TimeInterval(9, 0, 12, 0),),
        ),
    ]
    cal = validate_business_calendar(
        timezone_name="UTC",
        weekly_schedule=DEFAULT_WEEKDAY_SCHEDULE,
        holidays=holidays,
    )
    # Friday 2026-11-20 16:30 UTC + 4 hours (240 min):
    # - Fri: 30m (16:30-17:00) -> 210m left
    # - Sat/Sun: closed
    # - Mon Nov 23: full holiday closure
    # - Tue Nov 24: half-day 09:00-12:00 (180m) -> 30m left
    # - Wed Nov 25: 09:00-09:30 -> Wed 09:30 UTC!
    res = calculate_clock_deadlines(
        started_at=datetime(2026, 11, 20, 16, 30, tzinfo=UTC),
        target_minutes=240,
        warning_threshold_percent=80,
        timing_mode="business_hours",
        calendar=cal,
    )
    assert res.due_at == datetime(2026, 11, 25, 9, 30, tzinfo=UTC)


def test_multiple_working_intervals_skip_lunch_break() -> None:
    split_schedule = {
        "0": [{"start": "08:00", "end": "12:00"}, {"start": "13:00", "end": "17:00"}],
        "1": [{"start": "08:00", "end": "12:00"}, {"start": "13:00", "end": "17:00"}],
        "2": [{"start": "08:00", "end": "12:00"}, {"start": "13:00", "end": "17:00"}],
        "3": [{"start": "08:00", "end": "12:00"}, {"start": "13:00", "end": "17:00"}],
        "4": [{"start": "08:00", "end": "12:00"}, {"start": "13:00", "end": "17:00"}],
        "5": [],
        "6": [],
    }
    cal = validate_business_calendar(timezone_name="UTC", weekly_schedule=split_schedule)
    # Monday 11:30 + 60m -> 30m morning + skip 12:00-13:00 + 30m afternoon = 13:30 UTC
    due = add_active_seconds(
        start_at=datetime(2026, 11, 23, 11, 30, tzinfo=UTC),
        seconds=3600,
        timing_mode="business_hours",
        calendar=cal,
    )
    assert due == datetime(2026, 11, 23, 13, 30, tzinfo=UTC)


def test_different_timezones_and_dst_transitions() -> None:
    # Continuous 24h weekday+Sunday schedule in America/New_York to verify DST exact seconds:
    # Spring forward: Sunday 2026-03-08 (clocks jump 02:00->03:00, so local day has 23 real hours!)
    schedule_24_7 = {str(d): [{"start": "00:00", "end": "24:00"}] for d in range(7)}
    ny_cal = validate_business_calendar(
        timezone_name="America/New_York",
        weekly_schedule=schedule_24_7,
    )
    # 2026-03-08 00:00 EST (05:00 UTC) + 24h -> 2026-03-09 01:00 EDT (05:00 UTC)
    spring_due = add_active_seconds(
        start_at=datetime(2026, 3, 8, 5, 0, tzinfo=UTC),
        seconds=24 * 3600,
        timing_mode="business_hours",
        calendar=ny_cal,
    )
    assert spring_due == datetime(2026, 3, 9, 5, 0, tzinfo=UTC)

    # Elapsed active seconds across 2026-03-08 00:00 EST -> 2026-03-09 00:00 EDT must be 23h
    elapsed_spring = elapsed_active_seconds(
        start_at=datetime(2026, 3, 8, 5, 0, tzinfo=UTC),
        end_at=datetime(2026, 3, 9, 4, 0, tzinfo=UTC),
        timing_mode="business_hours",
        calendar=ny_cal,
    )
    assert elapsed_spring == 23 * 3600

    # Fall back: Sunday 2026-11-01 in America/New_York (01:00 repeated -> 25h local day!)
    elapsed_fall = elapsed_active_seconds(
        start_at=datetime(2026, 11, 1, 4, 0, tzinfo=UTC),  # 00:00 EDT
        end_at=datetime(2026, 11, 2, 5, 0, tzinfo=UTC),  # 00:00 EST
        timing_mode="business_hours",
        calendar=ny_cal,
    )
    assert elapsed_fall == 25 * 3600

    # Calendar hours in Tokyo timezone (UTC+9): 10:00 UTC + 120m = 12:00 UTC cleanly
    tokyo_cal = validate_business_calendar(
        timezone_name="Asia/Tokyo",
        weekly_schedule=DEFAULT_WEEKDAY_SCHEDULE,
    )
    # 09:00-17:00 JST (00:00-08:00 UTC); Mon 16:00 JST + 120m -> Tue 10:00 JST (01:00 UTC)
    tokyo_due = add_active_seconds(
        start_at=datetime(2026, 11, 23, 7, 0, tzinfo=UTC),
        seconds=7200,
        timing_mode="business_hours",
        calendar=tokyo_cal,
    )
    assert tokyo_due == datetime(2026, 11, 24, 1, 0, tzinfo=UTC)


def test_pause_resume_and_calendar_hours_mode() -> None:
    cal = validate_business_calendar(timezone_name="UTC", weekly_schedule=DEFAULT_WEEKDAY_SCHEDULE)
    # Started Tue 10:00 UTC, 4h target -> due Tue 14:00 UTC
    initial = calculate_clock_deadlines(
        started_at=datetime(2026, 11, 24, 10, 0, tzinfo=UTC),
        target_minutes=240,
        warning_threshold_percent=75,
        timing_mode="business_hours",
        calendar=cal,
    )
    assert initial.due_at == datetime(2026, 11, 24, 14, 0, tzinfo=UTC)

    # Paused at Tue 11:00 UTC (60m elapsed, 180m remaining); resumed at Tue 15:30 UTC
    # 15:30->17:00 = 90m Tue + 90m Wed (09:00->10:30) -> Wed 10:30 UTC
    elapsed = elapsed_active_seconds(
        start_at=initial.started_at,
        end_at=datetime(2026, 11, 24, 11, 0, tzinfo=UTC),
        timing_mode="business_hours",
        calendar=cal,
    )
    assert elapsed == 3600
    remaining = initial.target_seconds - elapsed
    new_warn, new_due = resume_clock_deadlines(
        resumed_at=datetime(2026, 11, 24, 15, 30, tzinfo=UTC),
        remaining_seconds=remaining,
        warning_threshold_percent=75,
        target_minutes=240,
        timing_mode="business_hours",
        calendar=cal,
    )
    assert new_warn == datetime(2026, 11, 25, 9, 30, tzinfo=UTC)
    assert new_due == datetime(2026, 11, 25, 10, 30, tzinfo=UTC)

    # Calendar hours ignore business closures cleanly
    cal_hr = calculate_clock_deadlines(
        started_at=datetime(2026, 11, 21, 22, 0, tzinfo=UTC),
        target_minutes=180,
        warning_threshold_percent=50,
        timing_mode="calendar_hours",
    )
    assert cal_hr.warning_at == datetime(2026, 11, 21, 23, 30, tzinfo=UTC)
    assert cal_hr.due_at == datetime(2026, 11, 22, 1, 0, tzinfo=UTC)


def test_invalid_calendar_configurations_and_policy_matching() -> None:
    with pytest.raises(AppError):
        validate_business_calendar(
            timezone_name="Mars/Olympus", weekly_schedule=DEFAULT_WEEKDAY_SCHEDULE
        )
    with pytest.raises(AppError):
        validate_business_calendar(
            timezone_name="UTC",
            weekly_schedule={"0": [{"start": "17:00", "end": "09:00"}]},
        )
    with pytest.raises(AppError):
        validate_business_calendar(
            timezone_name="UTC",
            weekly_schedule={
                "0": [{"start": "09:00", "end": "13:00"}, {"start": "12:00", "end": "17:00"}]
            },
        )
    with pytest.raises(AppError):
        validate_business_calendar(
            timezone_name="UTC",
            weekly_schedule={str(d): [] for d in range(7)},
        )

    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    p_default = DummyPolicy(uuid4(), True, None, None, 1, 480)
    p_high = DummyPolicy(uuid4(), True, "high", None, 1, 240)
    p_high_bill = DummyPolicy(uuid4(), True, "high", "billing", 1, 60)
    p_inactive = DummyPolicy(uuid4(), False, "urgent", "security", 1, 15)

    assert (
        select_matching_sla_policy(
            [p_default, p_high, p_high_bill, p_inactive],
            priority="high",
            category="billing",
            at_time=now,
        )
        == p_high_bill
    )
    assert (
        select_matching_sla_policy(
            [p_default, p_high, p_high_bill, p_inactive],
            priority="high",
            category="technical",
            at_time=now,
        )
        == p_high
    )
    assert (
        select_matching_sla_policy(
            [p_default, p_high, p_high_bill, p_inactive],
            priority="low",
            category=None,
            at_time=now,
        )
        == p_default
    )
    assert (
        select_matching_sla_policy(
            [p_inactive], priority="urgent", category="security", at_time=now
        )
        is None
    )
