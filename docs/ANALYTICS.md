# Enterprise Analytics, Reporting & Operational Intelligence

This document specifies the data model, timezone-aware window engine, metric definitions, RBAC boundaries, knowledge ACL filtering, caching behavior, and formula-safe CSV exports introduced in **Prompt 11**.

---

## 1. Architecture Overview

- **Router**: [`apps/api/app/api/v1/analytics.py`](../apps/api/app/api/v1/analytics.py) mounted under `/api/v1/analytics/*`, plus isolated super-admin cross-tenant telemetry at `GET /api/v1/platform/analytics` in [`apps/api/app/api/v1/platform.py`](../apps/api/app/api/v1/platform.py).
- **Schemas**: [`apps/api/app/schemas/analytics.py`](../apps/api/app/schemas/analytics.py)
- **Repository**: [`apps/api/app/repositories/analytics_repository.py`](../apps/api/app/repositories/analytics_repository.py) — strictly tenant-scoped (`organization_id`) SQLAlchemy queries with dimension filtering and zero cross-tenant leakage.
- **Service**: [`apps/api/app/services/analytics_service.py`](../apps/api/app/services/analytics_service.py) — organization-timezone window resolution, equivalent-previous-period comparison deltas, honest unavailability handling, duration mean/median math, collection ACL scoping, Redis caching, and formula-safe CSV serialization.
- **Frontend**: [`/app/analytics`](../apps/web/src/app/app/analytics/page.tsx) and modular UI components under `apps/web/src/components/analytics/`, linked from the **Insights -> Analytics** and **Insights -> Reports** navigation items.

---

## 2. Granular Analytics RBAC

Built cleanly on top of existing `analytics.read` and `analytics.export` permissions without modifying existing `support_agent` least-privilege boundaries:

| Permission | Access Scope | Default Role Assignments |
| :--- | :--- | :--- |
| `analytics.view` | Analytics navigation & `/overview`, `/filters` | `owner`, `admin`, `support_manager`, `ai_knowledge_manager`, `analyst_viewer` |
| `analytics.view_conversations` | Conversation volume, channel, status, priority & tag metrics | `owner`, `admin`, `support_manager`, `analyst_viewer` |
| `analytics.view_performance` | First human response, AI response, resolution speed, backlog age & reopens | `owner`, `admin`, `support_manager`, `analyst_viewer` |
| `analytics.view_sla` | SLA compliance rates, breaches, warnings, policy & escalation breakdowns | `owner`, `admin`, `support_manager`, `analyst_viewer` |
| `analytics.view_agents` | Per-agent workload, resolved volume, FRT & SLA compliance | `owner`, `admin`, `support_manager`, `analyst_viewer` |
| `analytics.view_tickets` | Ticket volume, backlog, priority, category, source & resolution metrics | `owner`, `admin`, `support_manager`, `analyst_viewer` |
| `analytics.view_ai` | Widget AI vs inbox AI drafts, edit/send rates, refusals, escalations & failures | `owner`, `admin`, `support_manager`, `ai_knowledge_manager`, `analyst_viewer` |
| `analytics.view_knowledge` | ACL-filtered knowledge coverage, retrieval trends & gap queries | `owner`, `admin`, `support_manager`, `ai_knowledge_manager`, `analyst_viewer` |
| `analytics.export` | Formula-safe CSV downloads (`/api/v1/analytics/export/{report}`) | `owner`, `admin`, `support_manager` (`analyst_viewer` remains read-only without export) |
| `platform.health.read` + `platform.ai_usage.read` | Cross-tenant aggregate platform telemetry (`/api/v1/platform/analytics`) | `super_admin` only (403 for all organization users) |

Each `/analytics/{section}` endpoint strictly enforces its granular `analytics.view_{section}` permission; `/analytics/export/{report}` requires BOTH `analytics.export` and `analytics.view_{report}`.

---

## 3. Timezone-Aware Date Engine, Boundaries & Historical Integrity

`resolve_analytics_window(...)` resolves boundaries against the organization's default workspace timezone (`Workspace.timezone -> Organization.timezone -> "UTC"`), falling back cleanly to `"UTC"` if missing or invalid:

- **Start-Inclusive / End-Exclusive Intervals (`[start_at, end_at)`)**: Every SQL predicate and Python comparison evaluates `start_at <= timestamp < end_at` in UTC, eliminating midnight overlap across adjacent days or comparison windows.
- **Presets & DST Safety**: `today`, `yesterday`, `7d`, `30d`, `90d`, `this_month`, `last_month`, and `custom` (`start_date` and `end_date`, bounded to `<= 366` days). Calendar anchors compute midnight in the resolved `ZoneInfo` timezone and convert to UTC *before* duration arithmetic, handling 23-hour Spring Forward and 25-hour Fall Back DST days accurately as well as year rollovers (`last_month` across January -> December).
- **Previous Comparison Period**: Every preset computes an equivalent preceding `[previous_start_at, previous_end_at)` window in UTC aligned to organization calendar boundaries.
- **Honesty & Coverage States**:
  - Zero records in the organization (`lifetime_total == 0` / zero settled events): returns `data_status = "unavailable"` and `value = null`.
  - Records exist with zero matches in window: returns numeric `0` with `data_status = "available"`.
  - Pre-Prompt-11 reopen records lacking `reopen_count` increments: returns `data_status = "partial"` with an explicit availability note.
  - Missing previous baseline (`previous_value == 0` or `null`): `delta_percent` is explicitly omitted (`null`).

---

## 4. Metric Source, Attribution & Coverage Matrix

| Metric Group | Underlying Model & Field(s) | Pre-Prompt-11 Field? | Attribution & Reopen Semantics |
| :--- | :--- | :--- | :--- |
| **Conversations Created / Status / Channel / Priority** | `Conversation.created_at`, `status`, `channel`, `priority`, `ConversationTagLink` | Yes | Strictly `organization_id`-scoped. `open`/`pending` reflects current state; created series uses `[start_at, end_at)`. |
| **First Human Response Speed** | `Conversation.first_human_response_at - first_customer_message_at`, `ConversationMessage` (`sender_type="agent"`, `visibility="public"`) | Yes | Excludes `visibility="internal"` notes, customer turns, and AI messages. Attributed in Agent Analytics to earliest public human sender (`sender_user_id`), falling back to assignee at `first_human_response_at` via `ConversationAssignmentHistory`. |
| **First AI Response Speed** | `MIN(ConversationMessage.created_at)` (`sender_type="ai"`, `visibility="public"`) `- first_customer_message_at` | Yes | Reported separately from human first-response times; never blended. |
| **Conversation Resolution** | `Conversation.resolved_at`, `resolved_by_user_id`, `resolution_type` | Yes | Measures **latest** persisted `resolved_at` (`reopen_conversation` clears `resolved_at` until re-resolved). Attributed to `resolved_by_user_id`, falling back to assignee at `resolved_at`. |
| **Conversation Reopens** | `Conversation.reopened_at`, `reopen_count` (`0011` column) | Partial (`reopened_at` Yes; `reopen_count` New) | Pre-Prompt-11 reopened rows lack multi-cycle `reopen_count` (`> 1`); flagged `data_status="partial"` when detected. |
| **Agent Handled / Workload** | `ConversationAssignmentHistory`, `ConversationMessage` public replies, `Conversation.assigned_user_id` | Yes | `conversations_active_in_period` credits agents via public replies or assignments/reassignments during window (supporting multi-agent collaboration); unassigned queue stays isolated in `unassigned_summary`. **Limitation**: `agent_user_id` dimension filter on `/conversations` & `/tickets` filters current `assigned_user_id`. |
| **Ticket Lifecycle** | `Ticket.created_at`, `resolved_at`, `closed_at`, `reopened_at`, `reopen_count`, `status`, `priority`, `category`, `source` | Yes | Ticket `resolved_at` reflects latest resolution (retained across reopens until re-resolved). Resolving/assigning agent attribution uses `resolved_by_user_id` & `TicketAssignmentHistory`. |
| **SLA Compliance & Breaches** | `SlaExecutionRecord.state`, `cycle_number`, `started_at`, `completed_at`, `breached_at`, `warning_triggered_at`, `EscalationExecution` | Yes | Tracks every `cycle_number` independently. Historical `by_agent` met/breached attribution resolves ticket assignee at `completed_at` / `breached_at` from `TicketAssignmentHistory`. |
| **AI Support Execution & Drafts** | `AIExecutionEvent`, `ConversationAIDraft` (`status`, `edited_before_send`, `sent_at`, `feedback`, `latency_ms`) | Yes | Excludes `source_context="onboarding_test"` unless explicitly queried via `?ai_context=onboarding_test`. |
| **Knowledge & Retrieval Gaps** | `KnowledgeCollection`, `KnowledgeSource`, `KnowledgeDocument`, `KnowledgeChunk`, `KnowledgeIngestionJob`, `KnowledgeRetrievalLog` | Yes | Filtered strictly via `KnowledgeAccessController.get_accessible_collection_ids`. Restricted collections and associated gap logs are hidden from unauthorized users (`403` on direct filter). |

---

## 5. Caching & Export Security Behavior

- **Tenant & Permission Cache Keys**: Cached responses include `organization_id`, `org_cache_version` (invalidated automatically on RBAC role/member mutations via `invalidate_org_dashboard_cache`), endpoint name, date preset, `window.timezone`, dimension filters, `_permission_fingerprint(tenant.permissions)`, and actor ID on user-scoped endpoints (`/overview`, `/knowledge`).
- **Incremental CSV Streaming & Formula Neutralization**: `/api/v1/analytics/export/{report}` requires both `analytics.export` and `analytics.view_{report}`, applies identical filters (including `category` on `sla` exports), omits internal notes, secrets, and restricted knowledge docs, keeps numeric negative values numeric, escapes untrusted text cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with `'`, and streams RFC 4180 CSV rows in bounded chunks (200-row batches up to 5,000 rows).
