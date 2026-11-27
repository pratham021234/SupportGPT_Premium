# SupportGPT Escalations & Background Worker Architecture

## Architecture Overview
Escalation evaluation monitors active `SlaExecutionRecord` clocks for approaching warnings (`warning_at`) and missed deadlines (`calculated_due_at`), executing tenant-scoped automation actions idempotently via `EscalationService` ([`apps/api/app/services/escalation_service.py`](../apps/api/app/services/escalation_service.py)).

---

## Idempotent Execution & Bounded Retries
- Each escalation rule (`EscalationRule`) specifies:
  - `trigger_type`: `sla_warning`, `sla_breach`, or `time_after_breach` (with `delay_minutes`).
  - `clock_type`: `any`, `first_response`, or `resolution`.
  - Optional filters: `priority_filter`, `category_filter`.
  - `action_type`: `reassign`, `raise_priority`, `record_notification`, or `reassign_and_notify`.
- Execution claiming uses `EscalationExecution` with unique constraint **`uq_escalation_exec_org_rule_sla` (`organization_id`, `escalation_rule_id`, `sla_execution_id`)** and nested savepoints (`begin_nested()`) so concurrent Celery worker ticks never execute the same escalation rule twice for the same SLA clock cycle.
- **Retry Safety:** Failed dispatches store `status = "failed"`, `last_error`, increment `attempt_count`, and schedule `next_retry_at` with bounded exponential backoff (`min(3600, 60 * 2^(attempt - 1))` seconds) up to `max_attempts = 3`. Failed attempts are never marked `completed`.

---

## Notification Provider Honesty
Outbound escalation notifications route through `EscalationNotificationDispatcher`:
- The default implementation (`UnconfiguredNotificationDispatcher`) reports `status = "unavailable_no_provider"` and records honestly in `EscalationExecution.outcome_metadata` and `action_summary` that no email/Slack/webhook provider is configured.
- No fake "sent" or "notified" success messages are produced when external notification integrations are absent.

---

## Celery Periodic Scheduling & Truthful Runtime Status
- Periodic task [`sla.evaluate_tickets_and_escalations`](../apps/api/app/workers/tasks/sla.py) is registered on `celery_app` with a 60-second Beat schedule in [`apps/api/app/workers/celery_app.py`](../apps/api/app/workers/celery_app.py).
- Each evaluation run processes bounded batches (`batch_size` clamped `1..200`) across warning clocks, breached clocks, and retryable escalation executions, then publishes SSE real-time updates and invalidates affected organizations' dashboard Redis caches.
- `GET /api/v1/sla/runtime-status` pings Redis and Celery `control.ping(timeout=1.0)` dynamically, reporting `healthy`, `unavailable`, or `not_verified` truthfully based on live dependency reachability.
