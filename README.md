<div align="center">

# SupportGPT

**Enterprise-oriented, multi-tenant AI customer support and resolution platform built around grounded RAG retrieval, strict RBAC, SLA governance, and human-supervised automation.**

[![Live Demo](https://img.shields.io/badge/Demo-supportgpt--web.vercel.app-0F172A?style=flat-square&logo=vercel)](https://supportgpt-web.vercel.app/)
[![Repository](https://img.shields.io/badge/GitHub-SupportGPT__Premium-1D4ED8?style=flat-square&logo=github)](https://github.com/pratham021234/SupportGPT_Premium)
[![CI Workflow](https://github.com/pratham021234/SupportGPT_Premium/actions/workflows/ci.yml/badge.svg)](https://github.com/pratham021234/SupportGPT_Premium/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)](apps/api/pyproject.toml)
[![Next.js 16](https://img.shields.io/badge/Next.js-16.4.6-000000?style=flat-square&logo=nextdotjs)](apps/web/package.json)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.135%2B-009688?style=flat-square&logo=fastapi&logoColor=white)](apps/api/pyproject.toml)

[Live Application](https://supportgpt-web.vercel.app/) · [Architecture](docs/ARCHITECTURE.md) · [Security Baseline](docs/SECURITY.md) · [API Conventions](docs/API_CONVENTIONS.md) · [Database Design](docs/DATABASE_DESIGN.md)

</div>

---

**SupportGPT** is a multi-tenant B2B customer support platform that unifies an AI-assisted Support Inbox, Ticket & Timezone-Aware SLA Engine, Customer CRM, Knowledge Ingestion & Vector RAG Pipeline, Embeddable Customer Widget, and Executive Operational Analytics inside one tenant-isolated architecture.

Unlike prompt-wrapper chatbots that answer from unverified context or expose internal notes across tenants, SupportGPT enforces PostgreSQL provenance verification for every knowledge citation, isolates tenant vector search by `organization_id` and collection ACLs, separates internal team notes from customer-visible channels, and keeps AI reply drafts strictly human-approved inside the agent inbox.

---

## Table of Contents

- [Product Overview](#product-overview)
- [Product Screenshots](#product-screenshots)
- [Core Capabilities & Implementation Status](#core-capabilities--implementation-status)
- [System Architecture](#system-architecture)
- [Request & Data Flows](#request--data-flows)
- [Multi-Tenancy & Security Model](#multi-tenancy--security-model)
- [Technology Stack](#technology-stack)
- [Repository Structure](#repository-structure)
- [Local Development Setup](#local-development-setup)
- [Environment Variables](#environment-variables)
- [API Documentation](#api-documentation)
- [Database & Data Model](#database--data-model)
- [Testing & Quality Engineering](#testing--quality-engineering)
- [Deployment Architecture](#deployment-architecture)
- [Roadmap](#roadmap)
- [Engineering Decisions & Trade-offs](#engineering-decisions--trade-offs)
- [Contributing](#contributing)
- [License & Project Information](#license--project-information)

---

## Product Overview

### Vision

Modern B2B support teams need AI acceleration without sacrificing tenant isolation, auditability, or SLA accountability. SupportGPT pairs a deterministic relational operational core (PostgreSQL + SQLAlchemy + Alembic) with asynchronous document ingestion (Celery + Redis) and vector retrieval (Qdrant + Gemini embeddings) so every AI-generated customer answer or agent draft is traceable back to an authorized, active document chunk.

### Target Users & Organizations

| Persona                          | Primary Responsibilities in SupportGPT                                                                                                                                                            |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Organization Owners & Admins** | Workspace provisioning, 12-step onboarding, custom RBAC role design, team invitations, widget allowlists, and SLA policy governance.                                                              |
| **Support Managers**             | Queue monitoring, workload balancing, business-hours calendar configuration, escalation rule automation, and SLA/agent analytics.                                                                 |
| **Support Agents**               | Handling omnichannel inbox threads (`workspace_inbox`, `api_inbound`, `support_widget`), collaborating via private internal notes, reviewing RAG-grounded AI drafts, and managing linked tickets. |
| **AI / Knowledge Managers**      | Managing document collections and role-restricted ACLs, uploading/crawling knowledge sources, inspecting chunk boundaries, diagnosing retrieval gaps, and testing semantic search.                |
| **Platform Operators**           | Cross-tenant health oversight, isolated platform RBAC (`super_admin`), justification-logged support access, and aggregate platform analytics (`/api/v1/platform/*`).                              |

### Core Use Cases & Differentiators

1. **Human-Supervised Inbox AI**: Agents trigger RAG-grounded draft suggestions (`concise` or `detailed`) via `GeminiLLMProvider`; drafts are stored in `ConversationAIDraft`, require explicit agent review/insertion, never auto-send, and never ingest `visibility="internal"` team notes.
2. **Customer-Facing Embeddable Widget**: Websites embed `public/widget.js`, which boots a Shadow DOM launcher and sandboxed `/widget` iframe backed by signed visitor sessions (`WidgetVisitorSession`), origin allowlist validation, non-restricted RAG self-service with customer-safe citations, SSE message streaming, human handoff, and ticket creation.
3. **Truthful Dependency Degradation**: Unconfigured embeddings (`GEMINI_API_KEY`), unconfigured email delivery (`EMAIL_PROVIDER=resend` / `smtp`), or missing Redis/Qdrant/Celery services never return synthetic vectors, fake delivery confirmations, or fabricated metrics.
4. **Timezone- & DST-Aware SLA Governance**: Tickets track First Response Time (FRT) and Resolution SLA clocks against IANA timezones, multi-interval business hours, custom holiday overrides, pause/resume transitions, and idempotent 60-second Celery Beat escalation checks.

---

## Product Screenshots

> **Status:** No rendered application screenshots are currently committed to the repository (`apps/web/public/` contains `widget.js` only).

The table below reserves slots for verified screenshots captured from the running workspace once added under `docs/assets/`:

| Surface                               | Route                                | Intended Capture Scope                                                                             | Status                |
| ------------------------------------- | ------------------------------------ | -------------------------------------------------------------------------------------------------- | --------------------- |
| **Support Inbox & AI Assistant**      | `/app/inbox`                         | Conversation queue, public vs. internal note composer, and RAG draft panel with verified citations | Pending asset capture |
| **Knowledge Management & Playground** | `/app/knowledge/playground`          | Collection ACL filters, semantic retrieval scores, and chunk provenance inspection                 | Pending asset capture |
| **Tickets & SLA Policies**            | `/app/tickets` & `/app/settings/sla` | Ticket lifecycle detail, live SLA countdowns, and business calendar simulator                      | Pending asset capture |
| **Enterprise Analytics Console**      | `/app/analytics`                     | Timezone-aware KPI grids, SLA compliance trends, and CSV export controls                           | Pending asset capture |
| **Embeddable Customer Widget**        | `/widget`                            | Customer chat flow, grounded help-center citations, and human handoff controls                     | Pending asset capture |

---

## Core Capabilities & Implementation Status

Every capability below reflects verified inspection of [`apps/api/app/`](apps/api/app) and [`apps/web/src/`](apps/web/src). Planned items visible in [`app-navigation.ts`](apps/web/src/lib/app-navigation.ts) remain intentionally disabled in the UI until their backend engines are built.

### Organization, Identity & Access Control

| Capability                                    | Status      | Verified Implementation Details                                                                                                                                                                                                                                                    |
| --------------------------------------------- | ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Owner Sign-Up & Workspace Bootstrap**       | Implemented | Atomic creation of `User`, `Organization`, `OrganizationMembership`, `OrganizationOnboarding`, `EmailVerificationToken`, and audit event (`POST /api/v1/auth/register`).                                                                                                           |
| **Authentication & Session Rotation**         | Implemented | Argon2id password hashing, HttpOnly HS256 access JWT, rotating HMAC-signed refresh cookies with replay/reuse revocation, session listing/revocation (`/account/sessions`), and password reset.                                                                                     |
| **Transactional Email (SMTP & Resend HTTPS)** | Implemented | `AuthEmailService` supports `SmtpEmailProvider` (`aiosmtplib` STARTTLS / Mailpit) and `ResendEmailProvider` (`httpx` `POST https://api.resend.com/emails` over port 443), plus dev-only `.dev_outbox`.                                                                             |
| **Multi-Tenant Organization Switching**       | Implemented | Server-verified `TenantContext` derived from session + active membership; `X-Organization-Id` switcher validates membership (`403` on unauthorized IDs).                                                                                                                           |
| **Enterprise RBAC & Custom Roles**            | Implemented | 6 system role templates (`owner`, `admin`, `support_manager`, `support_agent`, `ai_knowledge_manager`, `analyst_viewer`), custom roles, delegation bounds, last-owner protection, `ResourceAccessPolicy`, and `RbacAuditEvent` logs (`/app/settings/team`, `/app/settings/roles`). |
| **Resumable 12-Step Onboarding & Invites**    | Implemented | Optimistic-concurrency wizard (`/app/onboarding/*`), single-use SHA-256 team invitations (`/accept-invite`), AI/human-support/widget setup, and readiness gating.                                                                                                                  |
| **Isolated Platform Super Admin API**         | Partial     | Isolated `PlatformRole` (`super_admin`), `PlatformPermission`, justification-logged assignments, `PlatformAuditEvent`, and `/api/v1/platform/*` endpoints exist; no dedicated frontend Super Admin UI exists yet.                                                                  |

### Knowledge Base, RAG & AI Workflows

| Capability                                         | Status      | Verified Implementation Details                                                                                                                                                                                                                         |
| -------------------------------------------------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Document Upload & URL Ingestion**                | Implemented | Multi-format extraction (PDF with page tracking & encrypted/empty rejection, DOCX headings/tables, Markdown, HTML, CSV, TXT) and SSRF-hardened HTTPS URL fetcher (`apps/api/app/services/url_security.py`).                                             |
| **Deterministic Chunking & Versioning**            | Implemented | Version-preserving documents (`KnowledgeDocument`), stable chunk IDs (`KNOWLEDGE_CHUNK_SIZE=900`, `KNOWLEDGE_CHUNK_OVERLAP=120`), and asynchronous Celery ingestion (`knowledge.ingest_source`).                                                        |
| **Embeddings & Tenant-Isolated Qdrant Search**     | Implemented | `GeminiEmbeddingProvider` (`gemini-embedding-001`, 768d) paired with `QdrantVectorStore` filtering strictly by `organization_id` and `is_active=True`; halts at `blocked_unconfigured` if `GEMINI_API_KEY` is missing.                                  |
| **Citation Verification & Search Playground**      | Implemented | `CitationVerifier` validates vector hits against PostgreSQL provenance, document versions, and collection role ACLs (`allowed_role_ids`), logging low/zero-hit queries to `KnowledgeRetrievalLog` (`/app/knowledge/*`).                                 |
| **Inbox AI Reply Drafts (Human-in-the-Loop)**      | Implemented | `GeminiLLMProvider` (`gemini-2.5-flash` via `google-genai`) drafts `concise`/`detailed` replies exclusively from public messages; drafts must be inserted and sent manually (`POST /api/v1/conversations/{id}/ai-suggestions`).                         |
| **Multi-Provider LLM & Embedding Adapters**        | Partial     | `AIProviderRegistry` inspects `GEMINI_API_KEY`, `OPENAI_API_KEY`, and `ANTHROPIC_API_KEY`, and `langgraph` is declared in `pyproject.toml`; live runtime adapters currently support **Gemini only** (`LLMUnavailableError` / `unsupported` for others). |
| **AI Overview, Guardrails, Actions & Evaluations** | Planned     | Navigation slots (`AI Overview`, `Guardrails`, `AI Actions`, `Evaluations`, `Quality Monitoring`, `Response Verification`, `Investigations`, `Feedback`) are marked `availability: "planned"` in `app-navigation.ts`.                                   |

### Support Operations, Widget & Analytics

| Capability                                            | Status      | Verified Implementation Details                                                                                                                                                                                                                                    |
| ----------------------------------------------------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Support Inbox & Real-Time SSE**                     | Implemented | Multi-tenant `CONV-XXXX` threads, queue counts, priority/date/assignee filters, per-actor `ConversationReadState`, public vs. internal notes, tags, escalations, and Redis Pub/Sub SSE (`GET /api/v1/realtime/inbox/events`) with polling fallback (`/app/inbox`). |
| **Customer CRM & CSV Export**                         | Implemented | Safe identity resolution, anonymous visitor tracking, custom scalar metadata validation, activity timelines, and formula-safe CSV exports (`/app/customers/*`).                                                                                                    |
| **Tickets, SLA Calendars & Escalations**              | Implemented | `TKT-XXXXXX` atomic sequences, bidirectional Inbox linking, strict state transitions, IANA timezone/holiday/DST SLA clocks, deadline simulator, and 60s Celery Beat escalation task (`/app/tickets/*`, `/app/settings/sla*`).                                      |
| **Embeddable Customer Support Widget**                | Implemented | `public/widget.js` Shadow DOM launcher + `/widget` iframe, HS256 `WidgetVisitorSession` with rotation/revocation, domain allowlist validation, non-restricted RAG answers + citations, SSE stream, human handoff, and ticket creation (`/app/settings/widget`).    |
| **Overview Dashboard & Enterprise Analytics**         | Implemented | Real operational telemetry, timezone-windowed analytics (`Today`..`90d`/`Custom <= 366d`), historical assignment attribution, honest `"partial"`/`"unavailable"` metric flags, Redis caching, and streaming CSV exports (`/app`, `/app/analytics`).                |
| **Contact Form Outbound Notification**                | Partial     | `POST /api/v1/contact` persists enquiries with duplicate/honeypot/rate-limit guards and sets `delivery_status` (`persisted_email_queued` / `persisted_email_unconfigured`), without dispatching SMTP/Resend emails itself.                                         |
| **External Channels, Automation, Webhooks & Billing** | Planned     | `email` mailbox sync, `whatsapp`, and `slack` adapters (`PLANNED_CHANNELS`), plus `Automation`, `Integrations`, `API & Webhooks`, `Audit Logs` console, and `Billing & Usage` UI are planned.                                                                      |

---

## System Architecture

```mermaid
flowchart TB
    subgraph Clients["Client Surfaces"]
        WebBrowser["Operator and Customer Browser - Next.js 16 App Router"]
        HostSite["Third-Party Website - public/widget.js Shadow DOM and iframe"]
    end

    subgraph Frontend["apps/web - Vercel / Node 24"]
        NextApp["Next.js App Router + React 19 - Tailwind v4, TanStack Query, Zod"]
        WidgetMiddleware["Next.js Middleware - frame-ancestors CSP on /widget"]
    end

    subgraph Edge["Optional Reverse Proxy"]
        Nginx["Nginx - /api and /health to API, / to Web"]
    end

    subgraph Backend["apps/api - FastAPI + Python 3.11"]
        API["FastAPI Application - 161 paths / 193 ops under /api/v1 and /health"]
        Security["Security & Auth Layer - JWT Cookies, CSRF, Origin Check, RBAC TenantContext"]
        Services["Domain Services - Auth, Inbox, Tickets/SLA, Knowledge RAG, Widget, Analytics"]
    end

    subgraph Async["Background Workers - Celery"]
        Worker["Celery Worker - Queues: default, rag, evals"]
        Beat["Celery Beat - 60s SLA & Escalation Evaluator"]
    end

    subgraph Data["Persistence & Caching"]
        PG[("PostgreSQL 17 - 49 SQLAlchemy Models, 11 Migrations")]
        Redis[("Redis 8 - Rate Limits, Analytics Cache, Pub/Sub SSE, Celery Broker")]
        Qdrant[("Qdrant v1.20.2 - Tenant-Filtered Chunk Vectors")]
    end

    subgraph External["External Services"]
        Gemini["Google Gemini API - google-genai: gemini-2.5-flash & gemini-embedding-001"]
        Mail["Email Delivery - Resend HTTPS API 443 or SMTP/Mailpit"]
    end

    WebBrowser --> NextApp
    HostSite --> WidgetMiddleware --> NextApp
    NextApp -->|HTTPS JSON / SSE with credentials| Nginx
    Nginx --> API
    NextApp -.->|Direct CORS in Vercel/Render| API
    API --> Security --> Services
    Services --> PG
    Services --> Redis
    Services --> Qdrant
    Services --> Gemini
    Services --> Mail
    Services -.->|Enqueue ingestion| Redis
    Redis --> Worker
    Beat --> Worker
    Worker --> PG
    Worker --> Qdrant
    Worker --> Gemini
```

### Architectural Boundaries

1. **Frontend Presentation (`apps/web`)**: Strictly a presentation and query client built with Next.js App Router, React 19, TypeScript 6, Tailwind CSS v4 tokens, TanStack Query, React Hook Form + Zod, and Zustand. Frontend permission checks (`src/lib/rbac.ts`) and route guards control UI visibility only and are never treated as security enforcement.
2. **Backend API & Domain Services (`apps/api`)**: All tenant resolution, RBAC evaluation, rate limiting, token hashing, citation provenance checking, SLA deadline math, and analytics aggregation execute inside FastAPI dependencies (`app/api/deps.py`) and services (`app/services/`).
3. **Async Orchestration (`app/workers/`)**: Celery (`celery_app.py`) routes `knowledge.*` jobs to the `rag` queue, `sla.*` tasks to `default`, and reserves an `evals` queue. Celery Beat schedules `sla.evaluate_tickets_and_escalations` every 60 seconds.
4. **Vector Partitioning (`app/integrations/vector/qdrant_store.py`)**: Every Qdrant upsert, query, and delete enforces `organization_id` and `is_active=True` payload filters, followed by deterministic PostgreSQL provenance and collection ACL checks in `CitationVerifier`.

---

## Request & Data Flows

### 1. Authentication, Workspace Bootstrap & Email Verification

```mermaid
sequenceDiagram
    actor Owner as Organization Owner
    participant Web as Next.js (/sign-up)
    participant API as FastAPI (/api/v1/auth/*)
    participant DB as PostgreSQL
    participant Mail as Resend HTTPS / SMTP

    Owner->>Web: Submit registration form
    Web->>API: POST /api/v1/auth/register (Origin checked)
    API->>DB: Commit User + Org + Owner Membership + Hashed Token
    API->>Mail: Send single-use verify link (FRONTEND_PUBLIC_URL/verify-email?token=...)
    API-->>Web: 201 RegisterResponse (delivery_status: sent | provider_unconfigured | smtp_unconfigured | delivery_failed)
    Owner->>Web: Open /verify-email?token=...
    Web->>API: POST /api/v1/auth/verify-email
    API->>DB: Validate SHA-256 token hash, mark verified, revoke prior tokens
    Owner->>Web: Sign in at /sign-in
    Web->>API: POST /api/v1/auth/login
    API-->>Web: Set HttpOnly access/refresh cookies + CSRF cookie/header
```

### 2. Knowledge Ingestion, Chunking & Grounded Retrieval

```mermaid
sequenceDiagram
    actor KM as AI / Knowledge Manager
    participant API as FastAPI (/api/v1/knowledge/*)
    participant DB as PostgreSQL
    participant Worker as Celery Worker (rag queue)
    participant Gemini as Google Gemini Embeddings
    participant Qdrant as Qdrant Vector Store

    KM->>API: Upload file / submit URL / create manual source
    API->>DB: Store KnowledgeSource + KnowledgeDocument + KnowledgeIngestionJob
    API-->>Worker: Enqueue knowledge.ingest_source
    Worker->>Worker: Extract text (PDF/DOCX/HTML/MD/CSV/TXT) & deterministic chunks
    Worker->>Gemini: Batch embed chunks (gemini-embedding-001)
    Worker->>Qdrant: Upsert vectors with organization_id + collection_id + is_active=true
    Worker->>DB: Persist KnowledgeChunk rows, update version, mark document indexed
```

### 3. Human-Supervised Inbox AI Reply vs. Customer Widget Auto-Reply

- **Agent Inbox (`POST /api/v1/conversations/{id}/ai-suggestions`)**:
  1. `ConversationAIService` reads **only** `visibility="public"` conversation turns (internal notes are stripped).
  2. `RetrievalService` embeds the customer query, searches Qdrant filtered by `organization_id`, and `CitationVerifier` filters results against PostgreSQL provenance + the actor's authorized collections.
  3. `GeminiLLMProvider` generates a draft saved as a `ConversationAIDraft` (`status="generated"`) + `AIExecutionEvent`.
  4. An agent explicitly edits/inserts (`PATCH .../ai-suggestions/{draft_id}`) and sends the customer message (`POST /api/v1/conversations/{id}/messages`). AI never sends automatically.
- **Customer Support Widget (`POST /api/v1/widget/conversations/*`)**:
  1. `WidgetService` validates domain allowlists (`Origin`/`Referer`) and signed `WidgetVisitorSession` tokens (`X-Widget-Session`).
  2. If AI auto-response is enabled on `WidgetConfig`, `WidgetAIService` queries **only non-restricted, widget-enabled** collections, verifies citations, strips internal IDs/scores, and replies or falls back honestly with a human-handoff option.

---

## Multi-Tenancy & Security Model

SupportGPT's security invariants are enforced on the backend and documented in detail in [docs/SECURITY.md](docs/SECURITY.md), [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md), and [docs/RBAC.md](docs/RBAC.md). **Note:** No independent external penetration test or compliance certification (e.g., SOC 2, ISO 27001) is claimed or present in this repository.

| Security Layer                       | Implemented Controls                                                                                                                                                                                                                                                                           |
| ------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Tenant Isolation**                 | `TenantScopedMixin` adds indexed `organization_id` across tenant tables; `get_current_auth` derives `TenantContext` solely from verified session + active `OrganizationMembership` rows. Cross-tenant lookups return `404` rather than disclosing existence.                                   |
| **RBAC & Delegation**                | Granular `<resource>.<action>` permissions across 6 seeded system templates + custom org roles. Enforces delegation bounds (`can_assign_role`), immutable system templates, last-active-owner protection (`409 last_owner_protected`), and `ResourceAccessPolicy` checks.                      |
| **Isolated Platform Domain**         | Platform admin tables (`platform_roles`, `platform_permissions`, `platform_role_assignments`, `platform_audit_events`) are strictly isolated from tenant tables and require explicit `super_admin` grants.                                                                                     |
| **Sessions & Cookies**               | Passwords use Argon2id; verification, reset, invitation, and refresh tokens are stored only as SHA-256 hashes. Access (`HttpOnly` HS256 JWT) and path-scoped refresh (`/api/v1/auth`) cookies enforce `SESSION_COOKIE_SECURE=true` in production.                                              |
| **CSRF & Origin Checks**             | State-changing cookie routes enforce signed double-submit CSRF verification (`supportgpt_csrf` cookie + `X-CSRF-Token` header) plus strict `Origin`/`Referer` validation against `CORS_ORIGINS`, `TRUSTED_ORIGINS`, and `FRONTEND_PUBLIC_URL` (wildcard `"*"` rejected in staging/production). |
| **Widget Isolation**                 | Widget endpoints use dedicated HS256 visitor tokens (`WidgetVisitorSession`), server-side revocation/rotation, origin allowlist enforcement, and `next.config.ts` + `middleware.ts` `Content-Security-Policy: frame-ancestors` checks.                                                         |
| **Rate Limiting & Fail-Closed Prod** | Sliding-window rate limiting backed by Redis (`rate_limit.py`) covers auth, contact, widget sessions/messages, and AI draft suggestions. In `production`, missing Redis fails closed (`503 DependencyUnavailableError`) rather than falling back to memory.                                    |
| **SSRF, Uploads & CSV Safety**       | `url_security.py` blocks private/loopback/link-local/reserved IPs and validates redirect hops; uploads enforce extension/MIME/size caps and UUID storage paths; CSV exports neutralize formula-injection prefixes (`=`, `+`, `-`, `@`, tab, CR).                                               |
| **Log Redaction & Prod Guards**      | `structlog` recursively redacts keys matching `password`, `secret`, `token`, `api_key`, `authorization`, `cookie`, `dsn`, `database_url`, and `redis_url`. Startup config validation blocks `DEBUG=true`, weak `SECRET_KEY`, and `DEV_AUTH_OUTBOX_ENABLED=true` in production.                 |

### Known Security & Architectural Limitations

- Cross-domain deployments (`supportgpt-web.vercel.app` -> `supportgpt-api.onrender.com`) require `SESSION_COOKIE_SECURE=true` and `SESSION_COOKIE_SAMESITE=none` on the backend so browsers accept cross-site session cookies.
- Widget visitor sessions rely on token storage in the browser (`X-Widget-Session` header) rather than third-party cookies, and embedding on third-party sites requires configuring the exact allowed host origins in widget settings.
- Rate limiting and SSE pub/sub depend on an active Redis instance for horizontal consistency; without Redis in non-production, SSE degrades to client polling.

---

## Technology Stack

All versions and dependencies below are verified from [`apps/web/package.json`](apps/web/package.json), [`apps/api/pyproject.toml`](apps/api/pyproject.toml), [`docker-compose.yml`](docker-compose.yml), and [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

| Layer                        | Technology                                                                | Version / Constraint                                                      | Responsibility                                                                              |
| ---------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| **Frontend Framework**       | Next.js / React                                                           | `16.4.6` / `19.3.1`                                                       | App Router UI, standalone production build, `/widget` CSP headers                           |
| **Language & Typing (Web)**  | TypeScript                                                                | `6.0.3`                                                                   | Strict type safety across client components, API contracts, and hooks                       |
| **UI, State & Validation**   | Tailwind CSS v4, TanStack Query, Zustand, RHF, Zod, Framer Motion, Lucide | `4.3.5`, `5.108.4`, `5.1.0`, `7.92.0`, `4.6.7`, `14.14.0`, `1.81.0`       | Tokenized styling, server cache, UI state, validated forms, accessible motion & icons       |
| **Backend API**              | Python / FastAPI / Uvicorn                                                | `>=3.11` / `>=0.135.0` / `>=0.34.0`                                       | Async REST & SSE API under `/api/v1/*`, root `/health`, Pydantic v2 schemas                 |
| **ORM & Migrations**         | SQLAlchemy (async) / Alembic / asyncpg / psycopg                          | `>=2.0.36` / `>=1.14.0` / `>=0.30.0` / `>=3.2.0`                          | Multi-tenant relational persistence, async sessions, versioned PostgreSQL migrations        |
| **Primary Database**         | PostgreSQL                                                                | `17-alpine` (Docker)                                                      | System of record for tenants, RBAC, inbox, tickets/SLAs, knowledge metadata, analytics      |
| **Cache, Broker & Pub/Sub**  | Redis / redis-py                                                          | `8-alpine` / `>=5.0.0`                                                    | Auth rate limits, analytics cache, Celery broker/backend, inbox/widget SSE Pub/Sub          |
| **Background Workers**       | Celery                                                                    | `>=5.4.0`                                                                 | Async document ingestion (`rag` queue) and 60s SLA/escalation evaluation (`default` queue)  |
| **Vector Database**          | Qdrant / `qdrant-client`                                                  | `v1.20.2` / `>=1.12.0`                                                    | Tenant-isolated dense chunk indexing and semantic similarity search                         |
| **AI & Document Extraction** | `google-genai`, `pypdf`, `python-docx`, `langgraph`                       | `>=1.0.0`, `>=7.2.0`, `>=1.2.0`, `>=1.0.0`                                | Gemini chat drafts/widget replies/embeddings; PDF & DOCX extraction; workflow SDK installed |
| **Auth & Mail**              | `argon2-cffi`, `pyjwt`, `aiosmtplib`, `httpx`                             | `>=25.1.0`, `>=2.10.0`, `>=5.0.0`, `>=0.27.0`                             | Password hashing, JWT tokens, STARTTLS SMTP client, and Resend HTTPS API client             |
| **Observability & Quality**  | `structlog`, Ruff, Mypy, Pytest, Vitest, ESLint, Prettier                 | `>=24.4.0`, `>=0.9.0`, `>=1.14.0`, `>=8.3.0`, `5.1.2`, `9.39.5`, `3.10.1` | Redacted JSON/console logs, linting, formatting, static types, unit & integration tests     |
| **Reverse Proxy & Dev Mail** | Nginx / Mailpit                                                           | `stable-alpine-perl` / `latest`                                           | Optional Docker reverse proxy (`app` profile) and local SMTP test sink (`dev-mail` profile) |

---

## Repository Structure

```text
SupportGPT_Premium/
├── apps/
│   ├── api/                                # FastAPI backend, Alembic, Celery workers & pytest suite
│   │   ├── alembic/                        # Async Alembic config + 11 schema revisions (0001..0011)
│   │   ├── app/
│   │   │   ├── api/
│   │   │   │   ├── deps.py                 # Session resolution, X-Organization-Id check, RBAC/Platform guards
│   │   │   │   ├── router.py               # Root /health + /api/v1 prefix mounting
│   │   │   │   └── v1/                     # 16 domain routers (auth, rbac, onboarding, inbox, tickets, sla, knowledge, widget, analytics, platform, etc.)
│   │   │   ├── core/                       # Settings validation, CSRF/Origin checks, Argon2id, JWT/HMAC tokens, rate limiter, RBAC catalog, log redaction
│   │   │   ├── db/                         # Base mixins (TimestampMixin, TenantScopedMixin), async Postgres engine, async Redis client
│   │   │   ├── integrations/
│   │   │   │   ├── ai/                     # Vendor-neutral protocols, AIProviderRegistry, Gemini LLM & Embedding adapters
│   │   │   │   ├── channels/               # ChannelAdapter protocol + workspace_inbox, api_inbound, support_widget (+ planned channels)
│   │   │   │   └── vector/                 # VectorStore protocol & tenant-scoped QdrantVectorStore
│   │   │   ├── models/                     # 49 SQLAlchemy ORM models registered in __init__.py
│   │   │   ├── repositories/               # Tenant-scoped SQLAlchemy repositories
│   │   │   ├── schemas/                    # Pydantic v2 request/response contracts
│   │   │   ├── services/                   # Domain services (Auth, Email, RBAC, Onboarding, Inbox, CRM, Tickets, SLA, Knowledge, Widget, Analytics)
│   │   │   ├── workers/                    # Celery app (default/rag/evals queues) + knowledge, sla, system tasks
│   │   │   └── main.py                     # FastAPI app factory, CORS, widget bootstrap CORS & security headers
│   │   ├── alembic.ini
│   │   └── pyproject.toml                  # Python dependencies, Ruff, Mypy, and Pytest config
│   └── web/                                # Next.js 16 App Router frontend (@supportgpt/web)
│       ├── public/
│       │   └── widget.js                   # Embeddable third-party website launcher script
│       └── src/
│           ├── app/                        # Public marketing, auth lifecycle, /widget, /account/sessions, and /app/* operator routes
│           ├── components/                 # Modular UI for analytics, auth, crm, dashboard, inbox, knowledge, onboarding, rbac, settings, shell, tickets, widget
│           ├── hooks/                      # Realtime SSE + polling hooks
│           ├── lib/                        # Zod env validation, typed apiFetch client, navigation registry, RBAC helpers
│           ├── providers/                  # ThemeProvider, QueryProvider, AuthProvider, MotionConfig
│           ├── styles/                     # Design tokens & Tailwind v4 globals
│           ├── types/                      # Shared TypeScript API contracts
│           └── middleware.ts               # /widget* Content-Security-Policy frame-ancestors enforcement
├── docs/                                   # 20 module-level architecture, DB, security, and API specifications
├── infrastructure/
│   ├── docker/                             # api.Dockerfile (migrates + runs Uvicorn), web.Dockerfile, nginx/nginx.conf
│   └── scripts/check-env.mjs               # Node environment & prerequisite checker (`pnpm env:check`)
├── .github/workflows/ci.yml                # GitHub Actions pipeline (web, api, docker-compose checks)
├── .env.example                            # Safe configuration template
├── docker-compose.yml                      # PostgreSQL 17, Redis 8, Qdrant (+ optional app & dev-mail profiles)
└── package.json                            # Root pnpm workspace scripts
```

---

## Local Development Setup

### Prerequisites

- **Node.js** `>= 22.0.0` (Node `24` used in CI/Docker) and **pnpm** `>= 10.0.0`
- **Python** `3.11` and **uv** (recommended for creating the virtual environment)
- **Docker & Docker Compose** (for PostgreSQL, Redis, Qdrant, and optional Mailpit)

### 1. Clone and Configure Environment

```powershell
git clone https://github.com/pratham021234/SupportGPT_Premium.git
Set-Location SupportGPT_Premium
Copy-Item .env.example .env
```

_(macOS/Linux: `cp .env.example .env`)_

Review `.env` and ensure ports do not conflict with local services (for example, if host port `5432` is already occupied, update `POSTGRES_PORT`, `DATABASE_URL`, and `DATABASE_URL_SYNC` to `5433`).

### 2. Install Workspace Dependencies

```powershell
# Frontend dependencies (uses pnpm.cmd if PowerShell execution policy blocks pnpm)
pnpm.cmd install

# Backend Python 3.11 virtual environment and dev dependencies
uv venv apps/api/.venv --python 3.11
uv pip install --python apps/api/.venv/Scripts/python.exe -e "./apps/api[dev]"

# Verify toolchain and baseline .env keys
pnpm.cmd env:check
```

_(macOS/Linux: replace `pnpm.cmd` with `pnpm` and `apps/api/.venv/Scripts/python.exe` with `apps/api/.venv/bin/python`.)_

### 3. Start Backing Infrastructure

```powershell
# Start PostgreSQL 17, Redis 8, and Qdrant v1.20.2
docker compose up -d

# Optional: include Mailpit SMTP sink (SMTP port 1025, Web UI http://localhost:8025)
docker compose --profile dev-mail up -d

# Check container health
docker compose ps
```

### 4. Run Database Migrations

```powershell
Set-Location apps/api
.\.venv\Scripts\alembic.exe upgrade head
```

_(macOS/Linux: `.venv/bin/alembic upgrade head`)_

### 5. Start Backend API, Celery Worker, and Frontend

Run each process in its own terminal from the repository root:

```powershell
# Terminal 1 — FastAPI API (http://localhost:8000, OpenAPI at http://localhost:8000/docs)
Set-Location apps/api
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 — Celery Worker + Beat (knowledge ingestion & 60s SLA evaluation)
Set-Location apps/api
.\.venv\Scripts\celery.exe -A app.workers.celery_app:celery_app worker --beat --loglevel=info

# Terminal 3 — Next.js Frontend (http://localhost:3000)
pnpm.cmd dev:web
```

> **Windows note on Celery:** Celery on Windows typically requires `--pool=solo` for local development (`.\.venv\Scripts\celery.exe -A app.workers.celery_app:celery_app worker --pool=solo --loglevel=info`) and running Beat separately if needed; Linux/Docker runs prefork + Beat natively.

Alternatively, run the entire containerized stack via Docker Compose:

```powershell
docker compose --profile app up -d --build
```

### 6. Verify Health & Run Tests

- Liveness: `GET http://localhost:8000/health`
- Dependency Readiness: `GET http://localhost:8000/api/v1/health` (add `?strict=true` to return `503` if PostgreSQL, Redis, or Qdrant is unreachable)
- Tests & Quality Checks: see [Testing & Quality Engineering](#testing--quality-engineering).

---

## Environment Variables

All runtime settings are validated in [`apps/api/app/core/config.py`](apps/api/app/core/config.py) and [`apps/web/src/lib/env.ts`](apps/web/src/lib/env.ts). Never commit `.env` or production secrets.

### Core Application, Security & Database

| Variable                  | Purpose                                                                                     | Required     | Default / Placeholder                                                               | Service          |
| ------------------------- | ------------------------------------------------------------------------------------------- | ------------ | ----------------------------------------------------------------------------------- | ---------------- |
| `ENVIRONMENT`             | Runtime mode (`development`, `test`, `staging`, `production`)                               | Yes          | `development`                                                                       | Backend          |
| `DEBUG`                   | Enables debug error details (`false` required in `production`)                              | Yes          | `true` (`.env.example`) / `false` (model)                                           | Backend          |
| `SECRET_KEY`              | JWT/HMAC/CSRF signing key (`>=32` non-placeholder chars in staging/prod)                    | Yes          | `dev-only-insecure-secret-key-change-before-staging`                                | Backend          |
| `FRONTEND_PUBLIC_URL`     | Canonical frontend origin for email links & trusted origin checks                           | Yes          | `http://localhost:3000`                                                             | Backend          |
| `CORS_ORIGINS`            | Allowed browser CORS origins (JSON array or CSV; `*` forbidden in staging/prod)             | Yes          | `["http://localhost:3000","http://127.0.0.1:3000"]`                                 | Backend          |
| `TRUSTED_ORIGINS`         | Origins accepted by `enforce_trusted_origin`                                                | Yes          | `["http://localhost:3000","http://127.0.0.1:3000"]`                                 | Backend          |
| `TRUSTED_HOSTS`           | Allowed host list configured in environment                                                 | Optional     | `["localhost","127.0.0.1"]`                                                         | Backend          |
| `SESSION_COOKIE_SECURE`   | Sets `Secure` attribute on auth/CSRF cookies (`true` required in prod)                      | Yes          | `false` (dev) / `true` (prod)                                                       | Backend          |
| `SESSION_COOKIE_SAMESITE` | Cookie `SameSite` policy (`lax`, `strict`, `none`; use `none` for cross-site Vercel/Render) | Optional     | `lax`                                                                               | Backend          |
| `DATABASE_URL`            | Async PostgreSQL connection string (`postgresql+asyncpg://...`)                             | Yes          | `postgresql+asyncpg://supportgpt:supportgpt_dev_password@localhost:5432/supportgpt` | Backend / Worker |
| `DATABASE_URL_SYNC`       | Sync PostgreSQL connection string (`postgresql+psycopg://...`)                              | Optional     | `postgresql+psycopg://supportgpt:supportgpt_dev_password@localhost:5432/supportgpt` | Backend / Docker |
| `REDIS_URL`               | Redis URL for rate limits, caching, and SSE Pub/Sub                                         | Yes (Prod)   | `redis://localhost:6379/0`                                                          | Backend          |
| `CELERY_BROKER_URL`       | Redis broker DB for Celery tasks                                                            | Yes (Worker) | `redis://localhost:6379/1`                                                          | Backend / Worker |
| `CELERY_RESULT_BACKEND`   | Redis result backend DB for Celery tasks                                                    | Yes (Worker) | `redis://localhost:6379/2`                                                          | Backend / Worker |

### Vector Store, Knowledge & AI Providers

| Variable                        | Purpose                                                                          | Required                       | Default / Placeholder   | Service          |
| ------------------------------- | -------------------------------------------------------------------------------- | ------------------------------ | ----------------------- | ---------------- |
| `QDRANT_URL`                    | Qdrant HTTP endpoint                                                             | Yes (RAG)                      | `http://localhost:6333` | Backend / Worker |
| `QDRANT_API_KEY`                | Qdrant Cloud / secured cluster API key                                           | Optional                       | `""`                    | Backend / Worker |
| `QDRANT_COLLECTION_PREFIX`      | Collection prefix (`<prefix>_knowledge_chunks`)                                  | Optional                       | `supportgpt`            | Backend / Worker |
| `AI_DEFAULT_PROVIDER`           | Primary LLM provider (`gemini` implemented)                                      | Optional                       | `gemini`                | Backend          |
| `AI_FALLBACK_PROVIDERS`         | JSON/CSV fallback list for provider registry                                     | Optional                       | `["gemini"]`            | Backend          |
| `AI_REQUEST_TIMEOUT_SECONDS`    | Timeout (`>1.0`, `<=300.0`) for LLM calls                                        | Optional                       | `30.0`                  | Backend          |
| `GEMINI_API_KEY`                | Google Gemini API key for RAG answers, inbox drafts & embeddings                 | Optional (Required for AI/RAG) | `""`                    | Backend / Worker |
| `OPENAI_API_KEY`                | Slot inspected by `AIProviderRegistry` (no runtime chat/embedding adapter yet)   | Optional                       | `""`                    | Backend          |
| `ANTHROPIC_API_KEY`             | Slot inspected by `AIProviderRegistry` (no runtime chat adapter yet)             | Optional                       | `""`                    | Backend          |
| `EMBEDDING_PROVIDER`            | Embedding backend (`gemini`)                                                     | Optional                       | `gemini`                | Backend / Worker |
| `EMBEDDING_MODEL`               | Embedding model identifier                                                       | Optional                       | `gemini-embedding-001`  | Backend / Worker |
| `EMBEDDING_DIMENSIONS`          | Embedding vector size (`64`–`4096`)                                              | Optional                       | `768`                   | Backend / Worker |
| `KNOWLEDGE_STORAGE_DIR`         | Local filesystem path for uploaded files (defaults inside `apps/api` when blank) | Optional                       | `""`                    | Backend / Worker |
| `KNOWLEDGE_MAX_FILE_SIZE_BYTES` | Max upload size in bytes (`1024`–`52428800`)                                     | Optional                       | `10485760`              | Backend          |
| `KNOWLEDGE_CHUNK_SIZE`          | Target characters per chunk (`100`–`8000`)                                       | Optional                       | `900`                   | Backend / Worker |
| `KNOWLEDGE_CHUNK_OVERLAP`       | Chunk overlap in characters (`0`–`2000`)                                         | Optional                       | `120`                   | Backend / Worker |

### Outbound Email Delivery

| Variable                     | Purpose                                                                                         | Required                            | Default / Placeholder | Service |
| ---------------------------- | ----------------------------------------------------------------------------------------------- | ----------------------------------- | --------------------- | ------- |
| `EMAIL_PROVIDER`             | Active outbound email transport (`smtp` or `resend`)                                            | Optional                            | `smtp`                | Backend |
| `EMAIL_HTTP_TIMEOUT_SECONDS` | HTTP timeout (`0.5 < x <= 60.0`) for Resend API requests                                        | Optional                            | `10.0`                | Backend |
| `RESEND_API_KEY`             | Resend API secret (`Authorization: Bearer ...`) over port 443                                   | Required if `EMAIL_PROVIDER=resend` | `""`                  | Backend |
| `RESEND_FROM_EMAIL`          | Sender address for Resend (e.g. `onboarding@resend.dev` for testing or verified domain address) | Required if `EMAIL_PROVIDER=resend` | `""`                  | Backend |
| `SMTP_HOST`                  | SMTP hostname (e.g. `localhost` for Mailpit)                                                    | Required if `EMAIL_PROVIDER=smtp`   | `""`                  | Backend |
| `SMTP_PORT`                  | SMTP port (`1`–`65535`; STARTTLS uses `587`, Mailpit uses `1025`)                               | Optional                            | `587`                 | Backend |
| `SMTP_USER`                  | SMTP authentication username                                                                    | Optional                            | `""`                  | Backend |
| `SMTP_PASSWORD`              | SMTP authentication password                                                                    | Optional                            | `""`                  | Backend |
| `SMTP_USE_TLS`               | Enables `STARTTLS` upgrade (`false` for Mailpit, `true` for port 587)                           | Optional                            | `true`                | Backend |
| `SMTP_FROM_EMAIL`            | Sender email used in SMTP `From` header                                                         | Required if `EMAIL_PROVIDER=smtp`   | `""`                  | Backend |
| `SMTP_FROM_NAME`             | Display name in `From` header (shared by SMTP and Resend)                                       | Optional                            | `SupportGPT`          | Backend |
| `DEV_AUTH_OUTBOX_ENABLED`    | Writes dev email previews to `apps/api/.dev_outbox` (`development` only; forbidden in prod)     | Optional                            | `false`               | Backend |
| `CONTACT_NOTIFICATION_EMAIL` | Target email checked by `is_contact_email_configured`                                           | Optional                            | `""`                  | Backend |

### Frontend (`apps/web`)

| Variable                    | Purpose                                                                                                             | Required | Default / Placeholder   | Service               |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------- | -------- | ----------------------- | --------------------- |
| `NEXT_PUBLIC_APP_NAME`      | Application brand title in metadata and UI                                                                          | Optional | `SupportGPT`            | Frontend (build-time) |
| `NEXT_PUBLIC_APP_URL`       | Canonical frontend URL for Next.js `metadataBase`                                                                   | Yes      | `http://localhost:3000` | Frontend (build-time) |
| `NEXT_PUBLIC_API_BASE_URL`  | Backend base URL inlined into browser bundles (`apiFetch` & SSE)                                                    | Yes      | `http://localhost:8000` | Frontend (build-time) |
| `API_INTERNAL_URL`          | Optional server-side API URL used by Next.js `/widget` middleware before falling back to `NEXT_PUBLIC_API_BASE_URL` | Optional | `""`                    | Frontend (runtime)    |
| `NEXT_PUBLIC_CONTACT_EMAIL` | Optional public footer contact email                                                                                | Optional | `""`                    | Frontend              |
| `NEXT_PUBLIC_GITHUB_URL`    | Optional footer GitHub link                                                                                         | Optional | `""`                    | Frontend              |
| `NEXT_PUBLIC_LINKEDIN_URL`  | Optional footer LinkedIn link                                                                                       | Optional | `""`                    | Frontend              |
| `NEXT_PUBLIC_X_URL`         | Optional footer X/Twitter link                                                                                      | Optional | `""`                    | Frontend              |

---

## API Documentation

The FastAPI OpenAPI schema exposes **161 paths and 193 HTTP operations** across 16 router groups. In non-production environments (`ENVIRONMENT != "production"`), interactive Swagger UI is served at `/docs`, ReDoc at `/redoc`, and OpenAPI JSON at `/api/v1/openapi.json` (automatically disabled when `ENVIRONMENT=production`).

| Domain Group              | Key Endpoints                                                                                                                                                                                                                    | Purpose                                                                                                 | Auth / Security Boundary                                                                         |
| ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| **Health**                | `GET /health`, `GET /api/v1/health`                                                                                                                                                                                              | Liveness and PostgreSQL/Redis/Qdrant dependency probes                                                  | Public (sanitized status only)                                                                   |
| **Contact**               | `POST /api/v1/contact`                                                                                                                                                                                                           | Public enquiry persistence with duplicate & honeypot protection                                         | Public + IP rate limit                                                                           |
| **Authentication**        | `GET /api/v1/auth/csrf`, `POST /register`, `/verify-email`, `/resend-verification`, `/login`, `/refresh`, `/logout`, `/logout-all`, `/forgot-password`, `/reset-password`, `GET /me`, `GET/DELETE /sessions`                     | Full identity lifecycle, rotating cookies, and active session control                                   | Origin check on public auth; HttpOnly JWT + CSRF on mutations                                    |
| **RBAC**                  | `GET /api/v1/rbac/permissions`, `CRUD /roles`, `GET/POST/PUT/DELETE /members/*/roles`, `PATCH /members/*/status`, `GET/POST /policies`, `POST /authorization/check`, `GET /audit-logs`                                           | Role templates, custom roles, delegation rules, policies, and audit trail                               | Authenticated + `roles.*` / `members.*` / `audit_logs.read`                                      |
| **Onboarding & Invites**  | `GET/POST /api/v1/onboarding`, `/start`, `/progress`, `PUT /organization-profile`, `/workspace`, `/ai-config`, `/human-support`, `/widget`, `POST /invitations`, `/test-agent`, `/complete`, `GET/POST /api/v1/invitations/*`    | 12-step setup wizard, readiness evaluation, and team invitation lifecycle                               | Authenticated + onboarding/RBAC perms; public `/invitations/inspect` & `/accept-new-user`        |
| **Knowledge & RAG**       | `GET /api/v1/knowledge/overview`, `/readiness`, `/gaps`, `CRUD /collections`, `POST /sources/upload\|url\|manual`, `GET/POST/DELETE /documents/*`, `GET /chunks/*`, `POST /search`, `POST /citations/verify`                     | Collection ACLs, ingestion jobs, chunk inspection, semantic search, and citation verification           | Authenticated + `knowledge.*` permissions & collection ACLs                                      |
| **Conversations & Inbox** | `GET/POST /api/v1/conversations`, `/queues`, `/filters`, `POST /channels/{channel}/inbound`, `GET/POST /.../messages`, `POST /notes`, `/assign`, `/resolve`, `/close`, `/reopen`, `/escalate`, `GET/POST/PATCH /ai-suggestions*` | Multi-tenant inbox threads, internal notes, human-reviewed RAG drafts, and inbound channel ingestion    | Authenticated + `conversations.*` (`read_all` vs `read_assigned`, `ai_suggest`)                  |
| **Customer CRM**          | `GET/POST /api/v1/customers`, `GET/PATCH /{customer_id}`, `GET /activity`, `GET /conversations`, `GET /export`                                                                                                                   | Customer profile CRUD, activity timeline, and formula-safe CSV export                                   | Authenticated + `customers.*`                                                                    |
| **Tickets & SLAs**        | `GET/POST /api/v1/tickets*`, `POST /conversations/{id}/tickets*`, `GET/POST/PATCH /sla/calendars*`, `/sla/policies*`, `POST /sla/preview`, `GET/POST/PATCH /escalations/*`                                                       | Atomic `TKT-XXXXXX` lifecycle, conversation linking, IANA SLA clocks, simulation, and escalation rules  | Authenticated + `tickets.*` / `sla.*` / `escalations.*`                                          |
| **Real-Time Events**      | `GET /api/v1/realtime/status`, `GET /api/v1/realtime/inbox/events`                                                                                                                                                               | Permission-scoped inbox SSE stream via Redis Pub/Sub and transport status                               | Authenticated + inbox/customer read permissions                                                  |
| **Dashboard & Analytics** | `GET /api/v1/dashboard/*`, `GET /api/v1/analytics/{filters,overview,conversations,performance,sla,agents,tickets,ai,knowledge}`, `GET /api/v1/analytics/export/{report}`                                                         | Overview telemetry, timezone-windowed analytics, and streaming CSV reports                              | Authenticated + `analytics.view*` / `analytics.export` + collection ACLs                         |
| **Support Widget**        | `GET/PUT /api/v1/settings/widget`, `POST /settings/widget/sessions/{id}/revoke`, `GET /widget/bootstrap/{id}`, `POST /widget/sessions*`, `GET/POST /widget/conversations*`                                                       | Admin widget configuration + public customer chat, AI replies, SSE events, handoff, and ticket creation | Admin routes use JWT+CSRF; public widget uses domain allowlists + `X-Widget-Session` HS256 token |
| **Platform Admin**        | `GET /api/v1/platform/{permissions,roles,audit-logs,analytics}`, `POST /api/v1/platform/role-assignments`                                                                                                                        | Isolated platform administration and cross-tenant aggregate telemetry                                   | Isolated `require_platform_permissions(...)` (`super_admin`)                                     |

See [docs/API_CONVENTIONS.md](docs/API_CONVENTIONS.md) for pagination, `ApiErrorEnvelope` format, idempotency, and header conventions.

---

## Database & Data Model

SupportGPT uses **PostgreSQL 17** with **SQLAlchemy 2.x async ORM** (`apps/api/app/models/__init__.py` exports **49 ORM models**) and **11 Alembic migrations** (`apps/api/alembic/versions/0001_create_contact_messages.py` through `0011_enterprise_analytics.py`).

### Core Entity Groups

- **Identity & Tenancy**: `User`, `Organization`, `OrganizationMembership`, `Workspace`, `OrganizationOnboarding`, `AuthSession`, `EmailVerificationToken`, `PasswordResetToken`, `TeamInvitation`, `AuthenticationAuditEvent`.
- **RBAC & Platform Governance**: `Permission`, `Role`, `RolePermission`, `UserRoleAssignment`, `ResourceAccessPolicy`, `RbacAuditEvent`, plus isolated `PlatformPermission`, `PlatformRole`, `PlatformRolePermission`, `PlatformRoleAssignment`, `PlatformAuditEvent`.
- **Knowledge & RAG**: `KnowledgeCollection`, `KnowledgeSource`, `KnowledgeDocument`, `KnowledgeIngestionJob`, `KnowledgeChunk`, `KnowledgeRetrievalLog`.
- **CRM & Support Inbox**: `Customer`, `CustomerActivityEvent`, `ConversationSequence`, `Conversation`, `ConversationMessage`, `ConversationReadState`, `ConversationAssignmentHistory`, `ConversationTag`, `ConversationTagLink`, `ConversationAIDraft`.
- **Tickets, SLAs & Escalations**: `TicketSequence`, `Ticket`, `TicketConversationLink`, `TicketComment`, `TicketAssignmentHistory`, `TicketEvent`, `BusinessHoursCalendar`, `CalendarHoliday`, `SlaPolicy`, `SlaExecutionRecord`, `EscalationRule`, `EscalationExecution`.
- **Widget, Telemetry & Contact**: `WidgetConfig`, `WidgetVisitorSession`, `AIAgentConfig`, `HumanSupportConfig`, `AIExecutionEvent`, `OperationalEvent`, `ContactMessage`.

### Migration Workflow

`alembic/env.py` resolves `DATABASE_URL` directly from `get_settings()` and runs migrations asynchronously (`async_engine_from_config`). Common commands inside `apps/api`:

```powershell
# Apply all migrations up to 0011_enterprise_analytics
.\.venv\Scripts\alembic.exe upgrade head

# Check current head and generate offline SQL for review
.\.venv\Scripts\alembic.exe heads
.\.venv\Scripts\alembic.exe upgrade head --sql
```

See [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) for table constraints and indexing details.

---

## Testing & Quality Engineering

### CI Pipeline ([`.github/workflows/ci.yml`](.github/workflows/ci.yml))

Every push and pull request targeting `main` defines three CI jobs:

1. **`web`**: `pnpm install --frozen-lockfile` -> `pnpm lint:web` -> `pnpm typecheck:web` -> `pnpm format:check` -> `pnpm --filter @supportgpt/web test` -> `pnpm build:web`.
2. **`api`**: Python 3.11 venv via `uv` -> `ruff check .` -> `ruff format --check .` -> `mypy app` -> `pytest -v`.
3. **`docker`**: `docker compose --env-file .env.example config --quiet`.

### Local Verification Commands

```powershell
# Backend (from apps/api)
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\pytest.exe -v

# Frontend (from repository root)
pnpm.cmd lint:web
pnpm.cmd typecheck:web
pnpm.cmd format:check
pnpm.cmd --filter @supportgpt/web test
pnpm.cmd build:web
```

### Verified Test Suite Scope

- **Backend (`apps/api/tests/`, 19 test modules)**: Covers config/security guards, health probes, auth/session rotation/CSRF, Resend & SMTP email delivery (`test_email_provider.py`), RBAC/platform isolation, onboarding/invitations, contact enquiries, dashboard KPIs, knowledge extractors/chunking/RAG/Qdrant filters, inbox & AI drafts, CRM, tickets/SLA calendars/escalations, widget security/CORS/sessions, and analytics/CSV safety. Tests run against isolated async SQLite (`aiosqlite`) with mocked external HTTP/SMTP/AI/Qdrant calls so no live third-party emails or LLM requests are sent. In the latest local backend verification run, all **102 backend tests** passed (`0` failed, `0` skipped) alongside `ruff check .` and `mypy app` (`137` source files).
- **Frontend (`apps/web/src/`, Vitest + React Testing Library)**: Component and interaction test suites live alongside auth, onboarding, dashboard, inbox, knowledge, RBAC, tickets/SLA, widget, and analytics modules. Note: in the local repository state, repo-wide `eslint .` and `ruff format --check .` contain pre-existing lint/format issues in untouched dashboard/knowledge/widget files, so always verify CI job status on target commits before release.

---

## Deployment Architecture

SupportGPT's repository and `docker-compose.yml` support two deployment topologies:

### 1. Split Cloud Deployment (Current Live Demo Topology)

| Component                                      | Hosting / Configuration                                                                                               | Current Observed Status                                                                                                                                                                                                                                                                                                                                                                                                  |
| ---------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Frontend (`apps/web`)**                      | Vercel (`https://supportgpt-web.vercel.app/`)                                                                         | Deployed. Requires `NEXT_PUBLIC_API_BASE_URL` (set at build time) pointing to the backend HTTPS origin.                                                                                                                                                                                                                                                                                                                  |
| **Backend API (`apps/api`)**                   | Render (`infrastructure/docker/api.Dockerfile` runs `alembic upgrade head && exec uvicorn ... --port ${PORT:-10000}`) | Deployed (`https://supportgpt-api.onrender.com`).                                                                                                                                                                                                                                                                                                                                                                        |
| **Outbound Email**                             | **Resend HTTPS API over port 443** (`EMAIL_PROVIDER=resend`)                                                          | Supported in codebase (`ResendEmailProvider`). Render Free web services block outbound SMTP ports `25`, `465`, and `587` (causing `SMTPConnectTimeoutError` on Gmail SMTP). Requires setting `EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, and `RESEND_FROM_EMAIL` (e.g., `onboarding@resend.dev` for sandbox testing or a verified domain sender) on Render, plus `FRONTEND_PUBLIC_URL=https://supportgpt-web.vercel.app`. |
| **Cross-Origin Auth & CORS**                   | Render env vars                                                                                                       | Requires `CORS_ORIGINS=["https://supportgpt-web.vercel.app"]`, `TRUSTED_ORIGINS=["https://supportgpt-web.vercel.app"]`, `SESSION_COOKIE_SECURE=true`, and `SESSION_COOKIE_SAMESITE=none` (cross-site `vercel.app` <-> `onrender.com`).                                                                                                                                                                                   |
| **PostgreSQL, Redis, Qdrant, Celery & Gemini** | Managed/external services required by `/api/v1/health` and workers                                                    | Must be provisioned and configured via `DATABASE_URL`, `REDIS_URL`, `QDRANT_URL`/`QDRANT_API_KEY`, `GEMINI_API_KEY`, plus a dedicated Render background worker + Beat process for async knowledge indexing and 60s SLA escalations.                                                                                                                                                                                      |

### 2. Containerized All-in-One Stack (`docker-compose.yml` `--profile app`)

Includes `postgres`, `redis`, `qdrant`, `api`, `worker` (`celery -A app.workers.celery_app:celery_app worker`), `web`, and `nginx` (`infrastructure/docker/nginx/nginx.conf`) serving frontend and API behind a single origin (`http://localhost`).

---

## Roadmap

Items below are derived directly from unimplemented `planned` navigation modules (`apps/web/src/lib/app-navigation.ts`), `PLANNED_CHANNELS` (`apps/api/app/integrations/channels/base.py`), and `AIProviderRegistry` stubs (`apps/api/app/integrations/ai/`):

### Platform Foundation

- [x] Multi-tenant PostgreSQL schema (`0001`–`0011`), `TenantContext` enforcement, and 6-role Enterprise RBAC
- [x] Resumable 12-step organization onboarding, single-use team invitations, and Resend/SMTP email delivery
- [ ] Dedicated Platform Super Admin UI console (`apps/web`) over `/api/v1/platform/*`
- [ ] Dedicated organization Audit Logs viewer UI (`/app/settings/audit-logs`)
- [ ] SSO / SAML security policy management UI (`security.manage` permission defined)

### Knowledge & AI

- [x] Multi-format document ingestion, SSRF-hardened URL fetch, Celery `rag` worker, Gemini embeddings, Qdrant tenant search, and PostgreSQL citation verification
- [x] Inbox RAG-grounded reply drafts requiring human approval + customer widget RAG responder
- [ ] Live `OpenAI` and `Anthropic` chat/embedding adapters behind `LLMProvider` / `EmbeddingProvider`
- [ ] LangGraph multi-step agent orchestration (`langgraph` installed in `pyproject.toml`)
- [ ] AI Overview, Guardrails configuration, and AI Tool Action approval workflows
- [ ] Automated Evaluation runs (`evals` Celery queue), Quality Monitoring, Response Verification, and Failure Investigations UI

### Support Operations

- [x] Real-time SSE Inbox, Customer CRM, Ticket lifecycle (`TKT-XXXXXX`), IANA SLA calendars, and 60s Beat escalation worker
- [x] Timezone-aware Enterprise Analytics & formula-safe streaming CSV exports
- [ ] Rule-based Support Automation / routing workflow builder
- [ ] Customer Feedback / CSAT collection & reporting UI

### Integrations & Channels

- [x] `workspace_inbox`, `api_inbound`, and `support_widget` operational channel adapters
- [ ] Outbound email dispatch for `POST /api/v1/contact` notifications
- [ ] Inbound/outbound Email mailbox sync channel adapter
- [ ] WhatsApp Cloud API & Slack Connect channel adapters
- [ ] Developer Integrations catalog and outbound Webhook management (`integrations.*`)

### Observability, Reliability & Enterprise Readiness

- [x] Redacted structured logging (`structlog`), `/health` & `/api/v1/health?strict=true`, Redis fail-closed production rate limiting
- [ ] Dedicated Celery Beat container definition separated from worker concurrency for multi-replica deployments
- [ ] Automated Billing & Usage metering (`billing.read` / `billing.manage`)
- [ ] Independent third-party security audit & penetration testing prior to enterprise GA

---

## Engineering Decisions & Trade-offs

| Decision                                                                        | Rationale Grounded in Codebase                                                                                                                                                                                                            | Trade-off                                                                                                                                                                     |
| ------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **PostgreSQL Row-Level Tenant Filtering (`organization_id`) + `TenantContext`** | Shared schema with `TenantScopedMixin` keeps migrations, cross-org membership switching, and platform analytics manageable while enforcing tenant isolation in every repository query and `get_current_auth`.                             | Requires strict discipline so every repository method filters by `tenant.organization_id` (mitigated by explicit `TenantContext` injection and tenant-isolation test suites). |
| **Backend-Derived `TenantContext` & Granular RBAC**                             | `apps/api/app/api/deps.py` resolves roles and permissions server-side from verified sessions rather than trusting client headers or frontend guards, preventing privilege escalation and cross-tenant spoofing.                           | Adds session/membership eager loading on authenticated requests.                                                                                                              |
| **Qdrant Payload Filtering + PostgreSQL Provenance Verification**               | Qdrant returns candidate chunk IDs filtered by `organization_id` and `is_active`, and `CitationVerifier` re-verifies every hit against PostgreSQL document versions and collection role ACLs before generating replies.                   | Adds one relational verification query per retrieval, trading microseconds of latency for zero leaked restricted or stale citations.                                          |
| **Strict Human-Approval Drafts in Agent Inbox**                                 | `ConversationAIService` persists drafts to `ConversationAIDraft` and tracks explicit `inserted_at` / `sent_message_id` rather than auto-sending, preventing unreviewed hallucinations on sensitive customer threads.                      | Agents must click insert/send manually; autonomous replies are restricted to configured public widget settings.                                                               |
| **Celery + Redis + Beat Async Topology**                                        | Document parsing/embedding (`rag` queue) and periodic 60s SLA/escalation evaluation (`default` queue) are decoupled from FastAPI HTTP workers so slow PDFs or API retries do not block HTTP latency.                                      | Increases deployment footprint (requires Redis and running worker/beat processes alongside the API server).                                                                   |
| **HTTPS Email API (`ResendEmailProvider`) Alongside SMTP**                      | Standard SMTP ports (`25`, `465`, `587`) are blocked on Render Free tier instances; adding `httpx`-based Resend delivery over port `443` keeps auth flows operational while preserving `aiosmtplib` for local Mailpit / paid SMTP relays. | Sandbox testing via `onboarding@resend.dev` is limited until a custom domain is verified in Resend.                                                                           |

---

## Contributing

1. **Fork & Branch**: Fork the repository and create a feature or fix branch from `main` (e.g., `git checkout -b fix/widget-allowlist`).
2. **Preserve Boundaries**: Keep tenant isolation (`TenantContext`), RBAC checks (`require_permissions`), secret redaction, and truthful dependency reporting intact.
3. **Add Regression Tests**: Place backend tests under `apps/api/tests/` (mocking external HTTP, AI, and email calls) and frontend tests under `apps/web/src/**/__tests__/`.
4. **Run Checks Before Opening a PR**:
   - Backend: `ruff check .`, `ruff format --check .`, `mypy app`, `pytest -v`.
   - Frontend: `pnpm lint:web`, `pnpm typecheck:web`, `pnpm format:check`, `pnpm --filter @supportgpt/web test`, `pnpm build:web`.
5. **Submit a Pull Request**: Describe the root cause or capability scope, database migration impact (if any), and exact verification results.

---

## License & Project Information

- **License**: No `LICENSE` file is currently present in this repository. All rights remain reserved by the repository owner unless a license is explicitly added.
- **Repository**: [https://github.com/pratham021234/SupportGPT_Premium](https://github.com/pratham021234/SupportGPT_Premium)
- **Live Frontend Demo**: [https://supportgpt-web.vercel.app/](https://supportgpt-web.vercel.app/)
- **Detailed Module Documentation**: See [`docs/`](docs) — including [Architecture](docs/ARCHITECTURE.md), [Authentication](docs/AUTHENTICATION.md), [RBAC](docs/RBAC.md), [Onboarding](docs/ONBOARDING.md), [Database Design](docs/DATABASE_DESIGN.md), [API Conventions](docs/API_CONVENTIONS.md), [Conversations](docs/CONVERSATIONS.md), [Customer CRM](docs/CUSTOMER_CRM.md), [Inbox](docs/INBOX.md), [Tickets](docs/TICKETS.md), [SLA Engine](docs/SLA_ENGINE.md), [Escalations](docs/ESCALATIONS.md), [Knowledge Base](docs/KNOWLEDGE_BASE.md), [Customer Widget](docs/CUSTOMER_WIDGET.md), [Analytics](docs/ANALYTICS.md), [Real-Time](docs/REALTIME.md), [Channel Adapters](docs/CHANNEL_ADAPTERS.md), [Dashboard Metrics](docs/DASHBOARD_METRICS.md), [Security](docs/SECURITY.md), and [Development Guide](docs/DEVELOPMENT.md).
