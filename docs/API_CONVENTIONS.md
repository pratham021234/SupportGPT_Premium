# API Conventions

## 1. Versioning & Routing

- **Root Liveness**: `GET /health`
  - Unversioned process liveness check for load balancers and container orchestrators.
  - Returns HTTP `200` with service metadata (`status`, `service`, `version`, `environment`).
- **Versioned API Prefix**: `/api/v1` (configurable via `API_V1_PREFIX`)
  - All product and diagnostic APIs live under `/api/v1`.
  - Implemented v1 endpoints:
    - `GET /api/v1/health`: Readiness probe checking PostgreSQL, Redis, and Qdrant (supports `?strict=true` to return HTTP `503` when degraded).
    - `POST /api/v1/contact`: Public contact enquiry submission endpoint (`201 Created`). Enforces Pydantic validation, honeypot spam filtering (`400`), rate limiting (`429` with `Retry-After`), SHA-256 duplicate protection (`409`), and database persistence (`503` if unavailable).
    - `/api/v1/auth/*`: CSRF cookie, owner registration, email verification, resend verification, password login, refresh token rotation, current profile (`GET /api/v1/auth/me` with organization RBAC roles/effective permissions and platform role indicators), password forgot/reset, session listing/revocation, and logout.
    - `/api/v1/rbac/*`: Permission catalog, system/custom roles CRUD, member directory, multi-role assignments (`PUT`/`POST`/`DELETE`), member status management, resource-level authorization checks (`/authorization/check`), resource access policies (`/policies`), and organization RBAC audit logs (`/audit-logs`). All state-changing routes enforce `enforce_csrf_protection` and granular RBAC permissions.
    - `/api/v1/onboarding/*`: Resumable 12-step organization onboarding status/progress, organization profile, default workspace setup, team invitations CRUD (`create`, `resend`, `revoke`), team structure overview, knowledge source setup (`upload`, `website`, `faq`, `retry`/`disable`/`delete`), AI agent config, human support config, widget customization, live `test-agent` execution, install preparation, readiness evaluation, and onboarding completion.
    - `/api/v1/invitations/*`: Rate-limited invitation token inspection (`GET /inspect`), authenticated existing-user acceptance (`POST /accept`), and new-user account registration acceptance (`POST /accept-new-user`).
    - `/api/v1/dashboard/*`: Authenticated, tenant-isolated operational dashboard telemetry endpoints:
      - `GET /api/v1/dashboard/overview`: Composite workspace overview combining reporting window metadata, capabilities, KPI summaries, trend series, knowledge health, AI agent configuration, workload distribution, and recent activity.
      - `GET /api/v1/dashboard/metrics`: Canonical support performance KPIs (with honest `unavailable` status and formulas) and live foundation metrics.
      - `GET /api/v1/dashboard/trends`: Time-bucketed operational and AI execution events partitioned by hour or day.
      - `GET /api/v1/dashboard/activity`: Bounded, paginated stream of recent business operational milestones and security audit events.
      - `GET /api/v1/dashboard/knowledge-health`: Grounding readiness, indexed chunk tallies, and vector store dependency indicators.
      - `GET /api/v1/dashboard/ai-health`: Model configuration, execution volume, latency averages, and fallback escalation rates.
      - `GET /api/v1/dashboard/team-workload`: Role allocation distributions and pending invite metrics (scoped to organization or self).
    - `/api/v1/platform/*`: Isolated Platform Super Admin permission catalog, role catalog, role assignments with recorded justification, and platform audit logs—strictly gated by `platform.*` permissions.

## 2. Standard Error Envelope

All error responses—including custom `AppError` exceptions, Pydantic/FastAPI `RequestValidationError` (`422`), HTTP exceptions, and unhandled `500` errors—return a consistent JSON envelope (`apps/api/app/core/exceptions.py`):

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "request_id": "2c2b3c2d-9f4e-4b3a-a1c8-6d7f5e1e4b8a",
    "details": []
  }
}
```

- In `production`, unhandled `500` responses never include exception messages or stack traces (`details` is omitted).
- Every HTTP response includes an `X-Request-ID` header (accepting safe caller-supplied IDs matching `^[A-Za-z0-9_.\-]{1,128}$` or generating a UUIDv4) correlated with structured server logs.

## 3. CORS & Documentation Policy

- CORS origins are explicitly configured through `CORS_ORIGINS` (JSON array or comma-separated string). Wildcard `"*"` is rejected in `staging` and `production`.
- OpenAPI schema (`/api/v1/openapi.json`), Swagger UI (`/docs`), and ReDoc (`/redoc`) are enabled in `development`/`test`/`staging` and automatically disabled when `ENVIRONMENT=production`.

## 4. Conventions for Future Endpoints

When business modules are added in subsequent phases:

- Route handlers stay thin: validate input schemas, resolve backend-verified `TenantContext` & RBAC permissions, and delegate to `app/services/`.
- Use Pydantic v2 schemas with explicit response models (`response_model=...`).
- Use cursor or structured offset pagination envelopes (`items`, `total`, `next_cursor`) consistently across list endpoints.
- Never accept `organization_id` as an unverified authorization override from request headers or payloads.

## 5. Prompt 6 Endpoints, Idempotency & Concurrency

- **Idempotency**: `POST /api/v1/conversations/{id}/messages`, `/notes`, `/conversations`, and `/channels/{channel}/inbound` accept `Idempotency-Key` headers (or `idempotency_key` body fields) to prevent duplicate message creation on retries.
- **Optimistic Concurrency**: Conversation mutations (`PATCH /conversations/{id}`, `/assign`, `/unassign`, `/resolve`, `/reopen`, `/escalate`) and `PATCH /customers/{id}` accept `expected_version` and return `409 Conflict` on stale updates.
- **Channel Ingestion Boundary**: `/api/v1/channels/{channel}/inbound` accepts only genuinely operational channels (`workspace_inbox`, `api_inbound`); planned channels (`web_widget`, `email`, `whatsapp`, `slack`) reject cleanly with `400 invalid_channel`.
- **CSV Export**: `GET /api/v1/customers/export` streams `text/csv` protected by `customers.export` and spreadsheet formula escaping.

## 6. Prompt 7 Tickets, SLA Policies & Escalations Endpoints

- **Tickets (`/api/v1/tickets*`)**: `GET/POST /tickets`, `GET /tickets/queues`, `GET /tickets/filters`, `GET /tickets/export`, `GET/PATCH /tickets/{id}`, `POST /tickets/{id}/assign`, `/transition`, `/resolve`, `/close`, `/reopen`, `GET/POST /tickets/{id}/comments`, `POST /tickets/{id}/notes`, `POST/DELETE /tickets/{id}/links/conversations*`, plus `GET/POST /conversations/{id}/tickets`.
- **SLA & Escalations (`/api/v1/sla/*`, `/api/v1/escalations/*`)**: `GET/POST/PATCH /sla/calendars*`, `POST/DELETE /sla/calendars/{id}/holidays*`, `GET/POST/PATCH /sla/policies*`, `POST /sla/preview`, `GET /sla/executions`, `GET /sla/runtime-status`, `GET/POST/PATCH /escalations/rules*`, `GET /escalations/executions`, `POST /escalations/evaluate`.

## 7. Prompt 8 Knowledge Management & RAG Retrieval Endpoints

- **Collections (`/api/v1/knowledge/collections*`)**: `GET`, `POST`, `PATCH /{id}`, `DELETE /{id}` enforcing `knowledge.manage_collections`, restricted visibility ACLs, and `ResourceAccessPolicy`.
- **Sources (`/api/v1/knowledge/sources*`)**: `GET`, multipart `POST /upload` (`knowledge.upload`), SSRF-hardened `POST /url`, `POST /manual`, `PATCH /{id}` (`knowledge.manage_sources`), `POST /{id}/reprocess` (`knowledge.reprocess`), `DELETE /{id}` (Qdrant vector purge before SQL removal).
- **Documents & Chunks (`/api/v1/knowledge/documents*`, `/chunks*`)**: `GET /documents`, `GET /documents/{id}`, `POST /documents/{id}/reprocess`, `DELETE /documents/{id}` (`knowledge.manage_index` + Qdrant vector removal), `GET /chunks`, `GET /chunks/{id}` (`knowledge.inspect_chunks`).
- **Retrieval, Citations & Operations**: `POST /knowledge/search` (`knowledge.search`, returns `status = ok | no_evidence | unavailable` + `KnowledgeRetrievalLog`), `POST /knowledge/citations/verify`, `GET /knowledge/overview`, `GET /knowledge/readiness`, `GET /knowledge/jobs`, `GET /knowledge/gaps`.

## 8. Prompt 9 Conversation Lifecycle, Unread, AI Suggestions & Ticket Sync Endpoints

- **Inbox Filtering, Read State & Lifecycle (`/api/v1/conversations*`)**: `GET /conversations` adds `date_from`, `date_to`, `queue=high_priority|closed`, and per-actor `unread_count` hydration; `GET /conversations/{id}` accepts `?mark_read=true|false`; `POST /conversations/{id}/read` advances read cursor explicitly; `POST /conversations/{id}/close` closes threads cleanly with optimistic `expected_version`.
- **AI Reply Assistant (`/api/v1/conversations/{id}/ai-suggestions*`)**: `GET /ai-suggestions` (`conversations.ai_citations`), rate-limited `POST /ai-suggestions` (`conversations.ai_suggest`), `PATCH /ai-suggestions/{draft_id}` (edit / mark inserted), `POST /ai-suggestions/{draft_id}/feedback` (`helpful` | `not_helpful`), and optional `source_ai_draft_id` attribution on `POST /conversations/{id}/messages`.
- **Inbox Ticket Sync (`/api/v1/conversations/{id}/tickets*`)**: Adds `POST /conversations/{id}/tickets/link` alongside `GET/POST /tickets`, emitting conversation timeline events and `conversation.ticket_linked` / `conversation.ticket_updated` SSE broadcasts.

## 9. Prompt 10 Customer Support Widget Endpoints

- **Authenticated Admin Configuration (`/api/v1/settings/widget`)**: `GET /settings/widget` (`widget.read`) and CSRF-protected `PUT /settings/widget` (`widget.manage`) manage branding, domain allowlists, non-restricted collection selection, business-hours linkage, and optimistic `expected_version` checks (`409` on stale updates).
- **Public Customer Widget Runtime (`/api/v1/widget/*`)**:
  - `GET /widget/bootstrap/{widget_id}` & `POST /widget/sessions` (origin/domain allowlist validated, rate-limited, returns HS256-signed visitor token without exposing admin secrets or internal IDs).
  - Visitor-session-authenticated endpoints (`X-Widget-Session`, or `session_token` query on EventSource SSE): `GET/POST /widget/conversations`, `GET /widget/conversations/{id}`, `POST /messages`, `POST /handoff`, `POST /ticket`, `POST /close`, and `GET /events`. Returns `404` on foreign/cross-tenant conversation IDs and excludes `visibility == "internal"` notes.

## 10. Prompt 11 Enterprise Analytics & Reporting Endpoints

- **Organization Analytics (`/api/v1/analytics/*`)**: `GET /analytics/filters`, `GET /analytics/overview`, `GET /analytics/conversations`, `GET /analytics/performance`, `GET /analytics/sla`, `GET /analytics/agents`, `GET /analytics/tickets`, `GET /analytics/ai`, `GET /analytics/knowledge`, and `GET /analytics/export/{report}` (`conversations | tickets | sla | agents | ai | knowledge`). Each section enforces granular `analytics.view_*` permissions and timezone-aligned preset/custom windows; exports additionally require `analytics.export` and neutralize spreadsheet formula triggers (`=`, `+`, `-`, `@`, `\t`, `\r`).
- **Platform Telemetry (`/api/v1/platform/analytics`)**: Strictly gated by `platform.health.read` + `platform.ai_usage.read` (`403` for tenant users), returning aggregate cross-tenant operational counts without exposing private customer or query content.


