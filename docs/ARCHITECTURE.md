# SupportGPT Architecture

This document describes the technical architecture established during Prompt 0 and how future product domains integrate cleanly without rewriting the foundation.

## 1. High-Level Separation of Responsibilities

```text
                ┌──────────────────────────────┐
                │   Nginx (Optional Prod Edge) │
                └──────────────┬───────────────┘
                 ┌─────────────┴─────────────┐
                 ▼                           ▼
   ┌──────────────────────────┐  ┌──────────────────────────┐
   │  apps/web (Next.js App)  │  │  apps/api (FastAPI API)  │
   │  - App Router / React    │  │  - /health, /api/v1/*    │
   │  - Tailwind CSS v4       │  │  - Pydantic v2 Settings  │
   │  - TanStack Query        │  │  - Services & Schemas    │
   │  - Theme & Motion layer  │  │  - Security & Logging    │
   └──────────────────────────┘  └───────┬──────┬──────┬────┘
                                         │      │      │
                     ┌───────────────────┘      │      └──────────────────┐
                     ▼                          ▼                         ▼
             ┌──────────────┐          ┌─────────────────┐       ┌────────────────┐
             │  PostgreSQL  │          │  Redis + Celery │       │     Qdrant     │
             │  (SQLAlchemy │          │  (Cache, Broker,│       │ (Vector Search │
             │   + Alembic) │          │  Async Workers) │       │   Boundary)    │
             └──────────────┘          └─────────────────┘       └────────────────┘
```

### Frontend (`apps/web`)

- **Framework**: Next.js App Router with React and strict TypeScript (`strict: true`, `noUncheckedIndexedAccess: true`).
- **Design System & Public Website**: Tailwind CSS v4 (`@tailwindcss/postcss`) layered over SupportGPT's enterprise design tokens (`src/styles/tokens.css`: warm-alabaster light canvas, deep obsidian contrast surfaces, cobalt brand accents, verified-emerald signals, and dark theme support) and typography pairing (`Plus Jakarta Sans`, `Newsreader`, `JetBrains Mono`).
- **Public & Authenticated Routes**: Public marketing routes (`/`, `/about`, `/features`, `/solutions`, `/how-it-works`, `/pricing`, `/contact`, `/faq`), authentication lifecycle routes (`/sign-up`, `/sign-in`, `/verify-email`, `/verification-pending`, `/verification-success`, `/verification-error`, `/forgot-password`, `/reset-password`), team invitation acceptance (`/accept-invite`), protected `/account/sessions`, protected workspace access-control settings (`/app/settings/team`, `/app/settings/roles`, `/app/settings/roles/[roleId]`), and the 12-step organization onboarding wizard (`/app/onboarding/*`), plus `sitemap.xml` and `robots.txt`.
- **State & Validation Boundaries**:
  - `src/lib/env.ts`: Zod-validated public environment configuration (including optional contact/social URLs).
  - `src/lib/api-client.ts`: Typed HTTP fetch wrapper configured with `credentials: "include"`, `submitContactEnquiry()`, and normalized `ApiErrorEnvelope` parsing.
  - `src/providers/`: Centralized `ThemeProvider`, `QueryProvider` (TanStack Query), and `MotionConfig` (`reducedMotion="user"`).
- **Resilience**: Root `error.tsx`, `global-error.tsx`, and `not-found.tsx` boundaries.

### Backend (`apps/api`)

Organized by technical responsibility and ready for domain modules:

- `app/core/`: Startup environment validation (`config.py`), structured logging with recursive secret redaction (`logging.py`), centralized error handling (`exceptions.py`), and security baseline contracts (`security.py`).
- `app/db/`: Async SQLAlchemy 2.x `DeclarativeBase`, naming conventions, `TimestampMixin`, `TenantScopedMixin`, async engine/session lifecycle (`session.py`), and async Redis connection lifecycle (`redis.py`).
- `app/models/`: SQLAlchemy model registry imported by Alembic (`alembic/env.py`), covering contact enquiries, authentication/sessions, multi-org RBAC (`Permission`, `Role`, `RolePermission`, `UserRoleAssignment`, `ResourceAccessPolicy`, `RbacAuditEvent`), onboarding/workspace/invitation/knowledge/setup configs (`OrganizationOnboarding`, `Workspace`, `TeamInvitation`, `KnowledgeSource`, `KnowledgeDocument`, `AIAgentConfig`, `HumanSupportConfig`, `WidgetConfig`), and isolated platform RBAC (`PlatformPermission`, `PlatformRole`, `PlatformRolePermission`, `PlatformRoleAssignment`, `PlatformAuditEvent`).
- `app/repositories/`: Data access layer (`contact_repository.py`, `auth_repository.py`, `rbac_repository.py`, `onboarding_repository.py`).
- `app/schemas/`: Pydantic v2 request/response schemas (`health.py`, `contact.py`, `auth.py`, `rbac.py`, `onboarding.py`).
- `app/services/`: Application service layer (`health_service.py`, `contact_service.py`, `auth_service.py`, `email_service.py`, `authorization_service.py`, `rbac_service.py`, `rbac_seed.py`, `onboarding_service.py`, `invitation_service.py`, `knowledge_onboarding_service.py`, `knowledge_ingestion.py`, `url_security.py`, `ai_onboarding_service.py`, `dashboard_service.py`, `dashboard_cache.py`).
- `app/api/`: Versioned routing under `/api/v1` (`v1/router.py`, `v1/health.py`, `v1/contact.py`, `v1/auth.py`, `v1/rbac.py`, `v1/onboarding.py`, `v1/invitations.py`, `v1/dashboard.py`, `v1/platform.py`), FastAPI auth/permission dependencies (`deps.py`), and root liveness (`GET /health`).
- `app/integrations/`: Vendor-neutral AI provider protocols (`ai/base.py`, `ai/registry.py`) and tenant-isolated vector retrieval contracts (`vector/base.py`, `vector/qdrant.py`).
- `app/workers/`: Celery app configuration (`celery_app.py`) with dedicated queues (`default`, `rag`, `evals`) and diagnostic `system.ping` task (`tasks/system.py`).

## 2. AI & Retrieval Integration Boundaries

No live LLM or embedding calls are made during Prompt 0. Instead, `app/integrations/ai/base.py` defines runtime-checkable protocols so future orchestration (e.g., LangGraph workflows and Gemini via `google-genai`) remains decoupled from HTTP routes and database logic:

- `LLMProvider` (`generate`)
- `EmbeddingProvider` (`embed_texts`)
- `RerankerProvider` (`rerank`)
- `ResponseVerifier` (`verify`)
- `QualityEvaluator` (`evaluate`)
- `FallbackPolicy` & `AIProviderRegistry`: Inspects configured keys without hardcoding model assumptions or executing outbound calls.

Vector retrieval (`app/integrations/vector/base.py`) requires an explicit `organization_id: UUID` on every `upsert`, `search`, and `delete_by_organization` method to enforce strict tenant partitioning at the retrieval boundary.

## 3. Multi-Tenant Architecture Strategy (Prepared, Not Yet Implemented)

1. **Backend Authorization Source of Truth**: `app/core/security.py` defines `TenantContext` (`organization_id`, `actor_id`, `roles`, `permissions`). Future authentication middleware will populate this exclusively from verified sessions/tokens—never from client-supplied tenant IDs.
2. **Database Tenant Boundary**: `TenantScopedMixin` (`app/db/base.py`) standardizes an indexed `organization_id` UUID column on tenant-owned tables.
3. **Vector Store Partitioning**: All vector contracts require `organization_id` filtering so RAG queries cannot leak cross-tenant context.

## 4. Planned Codebase Evolution

Future prompts will introduce modules incrementally onto this foundation:

- **Website & Design System**: Brand typography, visual identity, and marketing pages under `apps/web/src/app/(marketing)/` and `apps/web/src/styles/`.
- **Identity, Multi-Tenancy & RBAC**: `organizations`, `users`, `memberships`, `roles`, `permissions`, session/JWT auth, and `TenantContext` FastAPI dependencies.
- **Support Core & Knowledge**: Tickets, conversations, customers, ingestion pipelines (Celery `rag` queue), Qdrant indexing, and LangGraph agent workflows.
- **Guardrails, Approvals, Evals & Governance**: Human handoff, tool approval workflows, response verification, audit logs, billing, and Super Admin console.

## 5. Prompt 6 Operational Modules (Implemented)

- **Support Inbox & Conversation Engine** (`apps/api/app/services/conversation_service.py`, `apps/web/src/app/app/inbox`): Multi-tenant conversations with atomic per-tenant `CONV-XXXX` codes, operational channel adapters (`workspace_inbox`, `api_inbound`), public vs internal note isolation, assignment history, tags, escalation, and optimistic concurrency.
- **Customer CRM Foundation** (`apps/api/app/services/customer_service.py`, `apps/web/src/app/app/customers`): Safe identity resolution, anonymous visitor tracking, custom scalar metadata validation, activity timelines, and formula-safe CSV exports.
- **Real-Time SSE & Polling Fallback** (`apps/api/app/services/realtime_broker.py`, `apps/api/app/api/v1/realtime.py`): Permission-scoped Server-Sent Events backed by Redis Pub/Sub with in-memory fallback and 15-second client polling.

## 6. Prompt 7 Operational Modules (Implemented)

- **Enterprise Ticket Engine** (`apps/api/app/services/ticket_service.py`, `apps/web/src/app/app/tickets`): Dedicated ticket lifecycle (`new`, `open`, `pending`, `on_hold`, `resolved`, `closed`) with atomic `TKT-000001` counters, idempotency, optimistic concurrency, internal note privacy, honest outbound delivery status (`unavailable_no_channel` when no operational channel is attached), multi-conversation linking without duplicating customers, and formula-safe CSV export.
- **Timezone-Aware SLA & Escalation Engine** (`apps/api/app/services/sla_engine.py`, `sla_service.py`, `escalation_service.py`, `apps/web/src/app/app/settings/sla*`): IANA business calendars with holidays and DST support, pause/resume & reopen cycle history preservation, live deadline simulator, bounded idempotent escalation worker (`sla.evaluate_tickets_and_escalations` on Celery Beat every 60s), and truthful worker/provider health reporting.

## 7. Prompt 8 Enterprise Knowledge & RAG Modules (Implemented)

- **Enterprise Knowledge & Ingestion Pipeline** (`apps/api/app/services/knowledge_pipeline.py`, `knowledge_extractors.py`, `knowledge_chunker.py`, `apps/api/app/workers/tasks/knowledge.py`): Staged, version-preserving ingestion supporting PDF (page provenance, encrypted/empty rejection), DOCX (headings + tables), Markdown, HTML (tag/script stripping), CSV, TXT, and SSRF-hardened HTTPS URL fetching (hop-by-hop redirect validation, content-type allowlist, size bounds).
- **Real Embeddings & Tenant-Isolated Qdrant Indexing** (`apps/api/app/integrations/ai/embeddings.py`, `apps/api/app/integrations/vector/qdrant_store.py`): Google `google-genai` batch embeddings (`gemini-embedding-001`) paired with Qdrant vector storage using payload indexes and strict `organization_id` + `is_active` filters. Unconfigured embedding credentials honestly halt at `blocked_unconfigured` without fake vectors.
- **Grounded Retrieval, Citation Verification & Knowledge Console** (`apps/api/app/services/retrieval_service.py`, `citation_verifier.py`, `apps/web/src/app/app/knowledge*`): Collection-permission-aware semantic retrieval, deterministic PostgreSQL citation provenance verification rejecting deleted/superseded versions, retrieval gap logging (`KnowledgeRetrievalLog`), and full Next.js operator workspace.

## 8. Prompt 9 AI-Assisted Support Inbox Modules (Implemented)

- **LLM Reply Provider & RAG Reply Assistant** (`apps/api/app/integrations/ai/llm.py`, `apps/api/app/services/conversation_ai_service.py`): Implements `GeminiLLMProvider` (`LLMProvider` protocol using `google-genai` async SDK) paired with `RetrievalService`, `CitationVerifier`, `SlidingWindowRateLimiter`, and `AIExecutionEvent` logging to draft grounded `concise` / `detailed` replies exclusively from public conversation turns and authorized knowledge collections (never auto-sending outbound messages or exposing internal notes).
- **Inbox Read Tracking, Lifecycle & Ticket Sync** (`apps/api/app/models/inbox.py`, `conversation_service.py`, `ticket_service.py`, `apps/web/src/components/inbox/*`): Adds per-actor read cursors (`ConversationReadState`), explicit `/close` & `/read` workflows, server-side `date_from`/`date_to` & `high_priority` filters, existing-ticket linking from Inbox (`POST /conversations/{id}/tickets/link`) with bidirectional SSE/timeline sync, and interactive `<AiAssistantPanel />` controls.

## 9. Prompt 10 Embeddable Customer Support Widget Modules (Implemented)

- **Customer-Facing Widget Runtime & Embed Script** (`apps/web/public/widget.js`, `apps/web/src/app/widget/page.tsx`, `apps/web/src/components/widget/embed-widget-app.tsx`): Shadow-DOM floating launcher + sandboxed `<iframe>` `/widget` runtime with `postMessage` open/close/resize sync, isolated `X-Frame-Options` exception in `apps/web/next.config.ts`, `EventSource` SSE updates with 5s polling fallback, and full desktop/mobile responsive views.
- **Widget Backend Engine, Customer AI Responder & Operational Channel** (`apps/api/app/services/widget_service.py`, `widget_ai_service.py`, `app/core/widget_tokens.py`, `SupportWidgetChannelAdapter`): Expiring HS256-signed visitor sessions (`WidgetVisitorSession`), anti-spoofing domain allowlist checks, non-restricted RAG grounding with customer-safe citations, human handoff + ticket creation (`Ticket(source="conversation")`), and Inbox delivery via `"support_widget"`.
- **Widget Management Console** (`apps/web/src/app/app/settings/widget/page.tsx`, `apps/web/src/components/settings/widget-settings-view.tsx`): Live branding/appearance customization, public collection filter, business-hours linkage, domain allowlist editor, interactive preview, and copyable script snippet.

## 10. Prompt 11 Enterprise Analytics & Reporting Modules (Implemented)

- **Timezone-Aware Analytics Engine & Granular RBAC** (`apps/api/app/services/analytics_service.py`, `analytics_repository.py`, `apps/api/app/api/v1/analytics.py`): Implements `/api/v1/analytics/*` endpoints (`filters`, `overview`, `conversations`, `performance`, `sla`, `agents`, `tickets`, `ai`, `knowledge`, `export/{report}`) plus isolated platform telemetry (`GET /api/v1/platform/analytics`), organization-timezone windowing (`Today`, `Yesterday`, `7d`, `30d`, `90d`, `This month`, `Last month`, `Custom <= 366d`), honest unavailable/baseline-0 delta semantics, unassigned isolation, AI support vs `onboarding_test` separation, restricted knowledge ACL filtering, permission/filter-keyed Redis caching, and formula-safe CSV streaming exports.
- **Enterprise Analytics Console** (`apps/web/src/app/app/analytics/page.tsx`, `apps/web/src/components/analytics/*`): Permission-aware tabbed executive workspace replacing planned placeholders for `Insights -> Analytics` and `Insights -> Reports`.


