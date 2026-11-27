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

## 3. Timezone-Aware Date Engine & Honest Baseline Comparisons

`resolve_analytics_window(...)` resolves boundaries against the organization's default workspace timezone (`Workspace.timezone -> Organization.timezone -> "UTC"`):

- **Presets**: `today`, `yesterday`, `7d`, `30d`, `90d`, `this_month`, `last_month`, and `custom` (`start_date` and `end_date`, bounded to `<= 366` days).
- **Previous Comparison Period**: Every preset computes an equivalent preceding UTC window aligned to the organization's local timezone (e.g., `today` compares elapsed local day vs same elapsed duration yesterday; `custom` compares the equal calendar span immediately prior).
- **Honesty Rules**:
  - When a module has zero persisted records yet, KPIs return `data_status = "unavailable"` and `value = null` instead of fabricated numbers.
  - Missing timestamps (such as unresolved threads or missing `first_human_response_at`) are excluded from duration averages rather than treated as `0`.
  - When the previous period's baseline value is `0` or unavailable, `delta_percent` is explicitly omitted (`null`) to prevent misleading infinity/100% percentage jumps.

---

## 4. Key Domain Calculations & Privacy Rules

1. **First Human Response Speed (`first_human_response_avg_seconds` / `median`)**: Computed strictly from `Conversation.first_human_response_at - Conversation.first_customer_message_at`. Internal notes (`visibility="internal"`) and AI turns NEVER update `first_human_response_at`. AI first-response speed is reported separately using public `ConversationMessage(sender_type="ai")` timestamps.
2. **Unassigned Queue Isolation (`unassigned_summary`)**: Agent analytics attribute conversations, tickets, and SLA clocks by `assigned_user_id` (`resolved_by_user_id` fallback on resolution). Unassigned rows (`assigned_user_id IS NULL`) are held in `unassigned_summary` and excluded from team member averages.
3. **AI Support vs Test Isolation**: `AIExecutionEvent(source_context="onboarding_test")` rows are excluded from customer support metrics by default and reported transparently via `onboarding_test_runs_excluded_count` (unless explicitly filtered with `?ai_context=onboarding_test`).
4. **Knowledge ACL Isolation**: `KnowledgeAccessController.get_accessible_collection_ids(...)` filters collections, sources, documents, chunks, ingestion jobs, and `KnowledgeRetrievalLog` gap queries per actor roles and `ResourceAccessPolicy`. Inaccessible restricted collections never leak titles, documents, or search queries (`403` if queried directly; `restricted_collections_excluded_count` reported transparently).
5. **CSV Security**: Exports stream `text/csv` metadata-only rows (never internal notes, prompts, or secrets) with formula injection prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`) escaped via leading `'`.
