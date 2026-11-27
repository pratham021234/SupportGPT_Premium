# SupportGPT Timezone-Aware SLA Calculation Engine

## Purpose & Design
All SLA target timing, warning thresholds, pauses, resumptions, business-hour boundaries, weekends, holidays, and Daylight Saving Time (DST) transitions are calculated in the pure deterministic module [`apps/api/app/services/sla_engine.py`](../apps/api/app/services/sla_engine.py) and orchestrated in [`apps/api/app/services/sla_service.py`](../apps/api/app/services/sla_service.py).

All timestamps persisted to the database (`started_at`, `active_since_at`, `warning_at`, `calculated_due_at`, `paused_at`, `breached_at`, `completed_at`) are timezone-aware **UTC**, while business-hour interval arithmetic converts cleanly into each calendar's IANA timezone (`zoneinfo.ZoneInfo`).

---

## Business Hours Calendars & Validation
- Each `BusinessHoursCalendar` defines:
  - `timezone`: validated IANA timezone string (e.g., `America/New_York`, `Europe/London`, `Asia/Tokyo`, `UTC`). Invalid timezones raise `invalid_calendar_timezone` (`422`).
  - `weekly_schedule`: mapping `"0"` (Monday) through `"6"` (Sunday) to non-overlapping `"HH:MM"` working intervals (`00:00`..`24:00`). Empty days represent closed weekends/days. At least one day must have working hours. Overlapping intervals or `start >= end` raise `422`.
- Each `CalendarHoliday` represents either:
  - Full closure (`is_closed = true`), or
  - Custom working hours override for that local calendar date (`is_closed = false`, `override_intervals`).

---

## Calculation Semantics & DST Handling
- **`calendar_hours` mode:** Adds elapsed wall-clock seconds directly in UTC (strictly continuous 24x7 regardless of DST shifts).
- **`business_hours` mode:** Iterates local dates in `ZoneInfo(timezone)`, constructs timezone-aware interval endpoints (`datetime(..., tzinfo=tz)`), and converts interval start/end timestamps to UTC timestamps for duration accumulation. Because elapsed active seconds are measured in UTC between local civil boundaries, 23-hour spring-forward days and 25-hour fall-back days (e.g., `America/New_York` 2026-03-08 and 2026-11-01) compute exact active minutes without losing or double-counting an hour.
- **Policy Specificity Selection (`select_matching_sla_policy`):**
  1. Active + effective window (`effective_from <= now <= effective_until`)
  2. Specificity score: `(2 if priority matched) + (1 if category matched)` (`priority + category` > `priority` > `category` > catch-all)
  3. Tie-breakers: tighter `resolution_minutes`, higher `policy_version`, `policy.id`.

---

## Clock Snapshotting, Pause/Resume & Reopen Cycles
- Updating an SLA policy increments `policy_version`; existing `SlaExecutionRecord` rows retain their snapped `policy_version`, `target_minutes`, `calendar_timezone`, `timing_mode`, and deadlines so historical tickets never rewrite retroactively.
- Transitioning a ticket to `pending` (when `pause_on_pending=true`) or `on_hold` (when `pause_on_on_hold=true`) records `paused_at`, computes exact remaining active seconds via `elapsed_active_seconds`, and freezes deadlines.
- Resuming back to `open` accumulates `total_paused_seconds` and calls `resume_clock_deadlines(...)` to recalculate `warning_at` and `calculated_due_at`.
- Reopening a resolved/closed ticket creates a new `SlaExecutionRecord` with `cycle_number += 1` without mutating prior completed/breached cycle records, honoring `reopen_sla_mode`:
  - `restart_resolution`: starts a fresh resolution target cycle using the current matching active policy.
  - `continue_paused`: resumes remaining time from the prior cycle.
