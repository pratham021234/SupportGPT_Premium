# SupportGPT Dashboard Metrics & Event Specification

This document defines every KPI, operational metric, AI telemetry series, and activity stream exposed by `/api/v1/dashboard/*` and displayed on `/app`.

Every metric must trace cleanly to persisted database records and verified execution outcomes. Metrics whose underlying operational modules are not yet implemented report explicit **`unavailable`** status instead of simulated values, random datasets, or misleading zeros.

---

## 1. Event Architecture Separation

SupportGPT separates immutable **security/compliance audits** from **business & AI operational instrumentation**:

| Table / Source | Purpose | Access Control | Mutable? |
| :--- | :--- | :--- | :--- |
| `rbac_audit_events` | Immutable security & authorization audit log (role creation, permission changes, member status, onboarding completion, source deletions). | Strictly gated by `audit_logs.read`. | Append-only |
| `operational_events` | Organization-scoped workspace operational milestone & support workflow events (`onboarding`, `knowledge`, `team`, `ai`, `widget`, future `support`). | Category-filtered by the actor's effective organization permissions. | Append-only |
| `ai_execution_events` | Per-invocation AI runtime & test execution trace (`provider`, `model_name`, `status`, `latency_ms`, `retrieved_chunks_count`, `escalated`, `refused_due_to_insufficient_evidence`, `error_code`). | Visible to workspace dashboard readers with `organization.read`, `analytics.read`, `ai.playground.use`, `ai.configure`, or `ai.evaluations.read`. | Append-only |

---

## 2. Canonical Customer Support KPIs (8 Dashboard Core Metrics)

All 8 canonical metrics enforce `organization_id = tenant.organization_id`, respect the validated reporting window (`[window_start, window_end]`), and require one of `("analytics.read", "organization.read", "conversations.read", "conversations.read_all", "conversations.read_assigned", "tickets.read")`.

### 2.1 Total Conversations (`total_conversations`)
- **Business Definition**: Total customer support conversations created or active within the reporting window for the organization.
- **Formula**: `COUNT(DISTINCT conversations.id) WHERE organization_id = :org_id AND created_at BETWEEN :window_start AND :window_end`
- **Window Type**: `period`
- **Required Models / Events**: `conversations` (Inbox module, future phase).
- **Empty / Unavailable Behavior**: When customer conversation records exist with zero matches in window -> `0`. Until Inbox conversation persistence is implemented -> `value = null`, `data_status = "unavailable"`.
- **Implementation Status**: **Unavailable** (Support Inbox module not yet implemented).

### 2.2 Open Conversations (`open_conversations`)
- **Business Definition**: Conversations currently awaiting customer or agent action (`status IN ('open', 'pending_human', 'assigned')`).
- **Formula**: `COUNT(conversations.id) WHERE organization_id = :org_id AND status IN ('open', 'pending_human', 'assigned')`
- **Window Type**: `current_state`
- **Required Models / Events**: `conversations` (Inbox module).
- **Empty / Unavailable Behavior**: `value = null`, `data_status = "unavailable"` until live conversations exist.
- **Implementation Status**: **Unavailable**.

### 2.3 AI-Resolved Conversations (`ai_resolved_conversations`)
- **Business Definition**: Conversations resolved strictly by automated AI assistance without requiring subsequent human intervention before closure. Sending an AI response does **not** by itself qualify as AI-resolved.
- **Formula**: `COUNT(DISTINCT conversations.id) WHERE organization_id = :org_id AND resolution_type = 'ai_verified' AND resolved_at BETWEEN :window_start AND :window_end AND NOT EXISTS (human_agent_intervention_event)`
- **Window Type**: `period`
- **Required Models / Events**: `conversations`, conversation resolution & handoff lifecycle events, verified AI execution link.
- **Empty / Unavailable Behavior**: Test-agent runs (`source_context = 'onboarding_test'`) NEVER count as AI-resolved customer conversations. Reports `value = null`, `data_status = "unavailable"` until customer conversation resolution instrumentation exists.
- **Implementation Status**: **Unavailable**.

### 2.4 Human-Escalated Conversations (`human_escalated_conversations`)
- **Business Definition**: Conversations transferred or escalated from AI or initial triage to human support specialists inside the reporting window.
- **Formula**: `COUNT(DISTINCT conversation_id) FROM escalation_events WHERE organization_id = :org_id AND created_at BETWEEN :window_start AND :window_end`
- **Window Type**: `period`
- **Required Models / Events**: `conversations` + escalation handoff events (Inbox module).
- **Empty / Unavailable Behavior**: Onboarding AI test runs (`source_context = 'onboarding_test'`) are tracked separately under AI Performance Telemetry, not customer escalations. Reports `value = null`, `data_status = "unavailable"`.
- **Implementation Status**: **Unavailable**.

### 2.5 Average First Response Time (`avg_first_response_seconds`)
- **Business Definition**: Mean elapsed seconds between a conversation's inbound customer initiation timestamp (`first_customer_message_at`) and the first qualifying non-system customer-facing response (`first_qualifying_reply_at`). Reopened threads preserve their initial qualifying first response unless a distinct reopen SLA cycle is explicitly tracked.
- **Formula**: `AVG(EXTRACT(EPOCH FROM (first_qualifying_reply_at - first_customer_message_at))) WHERE organization_id = :org_id AND first_qualifying_reply_at IS NOT NULL AND created_at BETWEEN :window_start AND :window_end`
- **Window Type**: `period`
- **Required Models / Events**: `conversations`, `conversation_messages` (`sender_type IN ('ai', 'agent')`, `visibility = 'public'`).
- **Empty / Unavailable Behavior**: Excludes conversations with zero public replies or test-mode probes. Reports `value = null`, `data_status = "unavailable"`.
- **Implementation Status**: **Unavailable**.

### 2.6 Customer Satisfaction Score — CSAT (`csat_score`)
- **Business Definition**: Share (or mean normalized score) of positive customer satisfaction ratings submitted explicitly after support interactions (`rating >= 4` on a 1–5 scale).
- **Formula**: `(COUNT(*) FILTER (WHERE rating >= 4) / NULLIF(COUNT(*), 0)) * 100` across `csat_ratings WHERE organization_id = :org_id AND submitted_at BETWEEN :window_start AND :window_end`
- **Window Type**: `period`
- **Required Models / Events**: `csat_ratings` feedback submission model.
- **Empty / Unavailable Behavior**: When zero ratings exist, returns `value = null`, `data_status = "unavailable"` (never fabricates `100%` or `0%`).
- **Implementation Status**: **Unavailable**.

### 2.7 Resolution Rate (`resolution_rate`)
- **Business Definition**: Percentage of eligible closed/concluded customer conversations within the window that reached a verified resolved outcome (AI-verified or human-resolved), excluding spam, abandoned drafts, and internal test sessions.
- **Formula**: `(COUNT(*) FILTER (WHERE resolution_outcome = 'resolved') / NULLIF(COUNT(*) FILTER (WHERE resolution_eligible = true AND closed_at BETWEEN :window_start AND :window_end), 0)) * 100`
- **Window Type**: `period`
- **Required Models / Events**: `conversations` + closure outcome records.
- **Empty / Unavailable Behavior**: When eligible denominator is `0` or conversations do not yet exist -> `value = null`, `data_status = "unavailable"`.
- **Implementation Status**: **Unavailable**.

### 2.8 SLA Breach Count (`sla_breach_count`)
- **Business Definition**: Number of customer support threads or tickets that exceeded an active workspace first-response or resolution SLA policy target within the reporting period.
- **Formula**: `COUNT(sla_breach_events.id) WHERE organization_id = :org_id AND breached_at BETWEEN :window_start AND :window_end`
- **Window Type**: `period`
- **Required Models / Events**: `sla_policies`, `sla_breach_events`, `conversations` / `tickets`.
- **Empty / Unavailable Behavior**: Explicitly reports `value = null`, `data_status = "unavailable"` rather than `0` until real SLA policy rules and breach timers exist.
- **Implementation Status**: **Unavailable**.

---

## 3. Persisted Operational & AI Telemetry Metrics (Live Data Today)

These metrics query genuine persisted PostgreSQL/SQLAlchemy models scoped strictly by `tenant.organization_id`.

| Metric | Formula & Source | Window Type | Permission Scope | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Active Team Members** | `COUNT(organization_memberships.id)` where `organization_id = :org_id` and `status = 'active'`. | `current_state` | `members.read` OR `conversations.read_all` (agents see self-scope only). | **Live** |
| **Pending Team Invitations** | `COUNT(team_invitations.id)` where `organization_id = :org_id`, `status = 'pending'`, and `expires_at > now()`. | `current_state` | `members.read` OR `members.manage`. | **Live** |
| **Knowledge Sources (By Status)** | `COUNT(knowledge_sources.id)` grouped by `status` (`indexed`, `processing`, `pending`, `failed`, `disabled`) plus `SUM(chunk_count)`. | `current_state` | `knowledge.read`. | **Live** |
| **Onboarding Completion** | `LEN(completed_steps) / 12` & `status` from `organization_onboardings`. | `current_state` | All workspace readers see high-level readiness status; config link gated by onboarding permissions. | **Live** |
| **AI Execution Runs** | `COUNT(ai_execution_events.id)` where `organization_id = :org_id` and `created_at BETWEEN :window_start AND :window_end`. | `period` | Dashboard workspace read permissions. | **Live** |
| **AI Provider-Ready & Verification Breakdown** | Grouped counts on `ai_execution_events.status`: `succeeded`, `refused_due_to_insufficient_evidence`, `escalated`, `provider_unavailable`, `failed`. | `period` | Dashboard workspace read permissions. | **Live** |
| **Average AI Execution Latency (ms)** | `AVG(ai_execution_events.latency_ms)` where `latency_ms IS NOT NULL` (only real provider calls, excluding unconfigured short-circuits). | `period` | Dashboard workspace read permissions. | **Live** |
| **Runtime Dependencies Status** | Live `check_redis_health`, `QdrantHealthClient.check_health`, `inspect_provider_capabilities`. | `current_state` | Authenticated workspace context. | **Live** |

---

## 4. Reporting Period Rules & Caching

- Supported presets: `24h`, `7d` (default), `30d`, `90d`, `custom`.
- For `custom`, both `start_date` and `end_date` (`YYYY-MM-DD`) are required, `start_date <= end_date`, and span cannot exceed 366 days (`400 invalid_reporting_period` otherwise).
- When Redis is configured and reachable, `/api/v1/dashboard/overview` and `/metrics` optionally cache serialized payloads under `dashboard:v1:{organization_id}:{endpoint}:{period_key}:{permission_fingerprint}` for 45 seconds. Permission fingerprints ensure an agent's cached payload is never confused with an owner's or another tenant's cache, and `refresh=true` bypasses cache reads cleanly. When Redis is unavailable, dashboard queries execute cleanly against PostgreSQL and report `redis_cache_status = "unavailable"` or `"not_configured"`.

---

## 5. Prompt 6 Live Support Telemetry Transition

Once persisted Inbox records exist (`COUNT(conversations.id) > 0` for the caller's scope):
- **Activated Support KPIs (`data_status = "available"`)**: `total_conversations`, `open_conversations`, `ai_resolved_conversations` (`status = 'resolved' AND resolution_type = 'ai_verified' AND human_participated = false`), `human_resolved_conversations`, `human_escalated_conversations`, `avg_first_response_seconds` (`AVG(first_human_response_at - first_customer_message_at)` excluding internal notes/AI replies), and `resolution_rate`.
- **Cache Epoch Invalidation**: Conversation writes increment `dashboard:v1:orgver:{organization_id}` so cached KPI/overview payloads stay fresh without scanning keys.
- **Unchanged Honest Boundaries**: Empty organizations still report `unavailable`, and `csat_score` + `sla_breach_count` remain `unavailable` until CSAT/SLA modules are implemented.
- **Trends & Workload**: `trends.channel_distribution` and `trends.series[].conversations_created` / `conversations_resolved` activate automatically, alongside `team_workload.assigned_conversations_count` & `unassigned_conversations_count`.

---

## 6. Prompt 7 Live Ticket & SLA Telemetry Transition

Once persisted Ticket or SLA records exist (`COUNT(tickets) > 0` or `COUNT(sla_policies) > 0` or `COUNT(sla_execution_records) > 0` within the actor's permission scope):
- **Activated KPIs (`data_status = "available"`)**: `sla_breach_count`, `tickets_created`, `open_tickets`, `resolved_tickets`, and `sla_at_risk_tickets` transition dynamically from `"unavailable"` to live PostgreSQL counts scoped by `organization_id` (and `assigned_user_id` for agents lacking `tickets.read_all` / `analytics.read`).
- **Cache Epoch Invalidation**: Ticket, SLA clock/policy, and Escalation mutations bump `dashboard:v1:orgver:{organization_id}` so cached KPI/overview payloads invalidate immediately without cross-tenant interference.
- **Empty Organization Integrity**: Organizations without tickets or SLA policies still preserve `"unavailable"` on those metrics rather than fabricating zeroes, and `csat_score` remains `"unavailable"` until CSAT is implemented.

---

## 7. Prompt 8 Knowledge Health & Indexing Readiness Integration

- **Additive Knowledge Health Telemetry**: `GET /api/v1/dashboard/knowledge-health` extends `DashboardKnowledgeHealthResponse` with current document counts (`total_documents`, `indexed_documents`, `processing_documents`, `blocked_documents`, `failed_documents`), active indexed chunk count (`indexed_chunks`), and honest embedding provider readiness (`embedding_configured`, `embedding_status`, `embedding_message`).
- **Honest Infrastructure States**: When `GEMINI_API_KEY` is unconfigured or Qdrant is unreachable, `embedding_configured = false` and `blocked_documents` accurately reflect documents awaiting indexing—never simulated as healthy.
- **Cache Epoch Invalidation**: Knowledge collection, source, document deletion, and pipeline completion mutations call `invalidate_org_dashboard_cache(...)` cleanly.


