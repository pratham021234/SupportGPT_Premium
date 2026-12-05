<div align="center">

# SupportGPT Premium

**Enterprise-oriented AI Customer Support & Resolution Platform**

An AI-assisted customer support platform combining multi-tenant architecture, knowledge-grounded responses, support operations, and human-supervised automation.

[![Live Demo](https://img.shields.io/badge/Live%20Demo-supportgpt--web.vercel.app-0F172A?style=flat-square&logo=vercel)](https://supportgpt-web.vercel.app/)
[![GitHub](https://img.shields.io/badge/Repository-SupportGPT__Premium-1D4ED8?style=flat-square&logo=github)](https://github.com/pratham021234/SupportGPT_Premium)
[![CI](https://github.com/pratham021234/SupportGPT_Premium/actions/workflows/ci.yml/badge.svg)](https://github.com/pratham021234/SupportGPT_Premium/actions/workflows/ci.yml)
[![Next.js](https://img.shields.io/badge/Next.js-16.4-000000?style=flat-square&logo=nextdotjs)](apps/web/package.json)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.135%2B-009688?style=flat-square&logo=fastapi&logoColor=white)](apps/api/pyproject.toml)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?style=flat-square&logo=postgresql&logoColor=white)](docker-compose.yml)
[![Qdrant](https://img.shields.io/badge/Qdrant-Vector%20DB-DC244C?style=flat-square)](docker-compose.yml)
[![Redis](https://img.shields.io/badge/Redis-8-DC382D?style=flat-square&logo=redis&logoColor=white)](docker-compose.yml)

[Explore Live Demo](https://supportgpt-web.vercel.app/) · [Backend API Health](https://supportgpt-api.onrender.com/health) · [System Architecture](docs/ARCHITECTURE.md) · [Security Baseline](docs/SECURITY.md)

</div>

---

## Why This Project Is Technically Interesting

SupportGPT Premium goes beyond a single-prompt chatbot wrapper by solving the backend, data-isolation, and operational problems required in real B2B SaaS support tooling:

- **Multi-tenant security boundaries:** All tenant tables inherit `TenantScopedMixin` and every query filters by a session-resolved `TenantContext`, returning non-disclosing `404` responses on cross-tenant lookups.
- **Retrieval-grounded AI:** Qdrant vector search filters strictly on `organization_id` and `is_active`, and a PostgreSQL `CitationVerifier` re-checks document versions and collection role ACLs before generating replies.
- **Human-in-the-loop workflows:** Inbox AI reply drafts (`ConversationAIDraft`) are stored for explicit agent review, editing, and manual sending—they never auto-send and never ingest `visibility="internal"` team notes.
- **Distributed background processing:** Celery workers (`default`, `rag`, `evals` queues) decouple multi-format document extraction and Gemini embeddings from HTTP latency, while Celery Beat runs 60-second SLA/escalation sweeps.
- **Real-time application infrastructure:** Redis Pub/Sub powers permission-scoped Server-Sent Events (SSE) for both the operator Inbox and the embeddable customer support widget, with polling fallback.
- **Enterprise permission architecture:** Implements 6 seeded organization roles, custom role creation with delegation guardrails, last-owner protection, `ResourceAccessPolicy`, and an isolated `super_admin` platform domain.

---

## Product Overview

B2B support teams struggle to adopt generative AI safely because customer conversations mix public replies, internal escalations, restricted internal documentation, and strict SLA deadlines. SupportGPT Premium separates those concerns cleanly across a Next.js workspace and a FastAPI operational backend:

- **For Organization Owners & Admins:** 12-step resumable workspace onboarding, single-use team invitations, custom RBAC role policies, and embeddable widget domain allowlists.
- **For Support Agents & Managers:** Multi-channel Inbox (`workspace_inbox`, `api_inbound`, `support_widget`), private internal notes, customer CRM timelines, linked tickets (`TKT-XXXXXX`) with IANA timezone/DST SLA calendars, and human-reviewed Gemini reply drafts.
- **For AI / Knowledge Managers:** Multi-format document and SSRF-hardened URL ingestion, deterministic chunking, restricted collection ACLs, semantic search playground, and zero-hit retrieval gap logs.

### Core Capabilities & Current Status

| Capability                                                  | Status               | Scope in Codebase                                                                                                                                                                                                          |
| ----------------------------------------------------------- | -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Multi-tenant organizations & switching**                  | Implemented          | Session-derived `TenantContext` + validated `X-Organization-Id` workspace switching.                                                                                                                                       |
| **Auth, sessions & granular RBAC**                          | Implemented          | Argon2id passwords, rotating refresh cookies, CSRF/Origin guards, 6 system roles + custom roles; isolated `/api/v1/platform/*` API exists without a dedicated frontend Super Admin UI yet.                                 |
| **Knowledge ingestion & semantic retrieval**                | Implemented          | PDF, DOCX, Markdown, HTML, CSV, TXT, and SSRF-validated URLs chunked asynchronously via Celery and indexed in Qdrant with `gemini-embedding-001`.                                                                          |
| **RAG-grounded AI & citations**                             | Implemented (Gemini) | `GeminiLLMProvider` (`gemini-2.5-flash`) + PostgreSQL `CitationVerifier`; OpenAI/Anthropic keys are inspected by `AIProviderRegistry`, while live chat/embedding adapters currently support Gemini only.                   |
| **Human-reviewed AI drafts**                                | Implemented          | `ConversationAIDraft` generation, edit tracking, helpfulness feedback, and `AIExecutionEvent` audit rows.                                                                                                                  |
| **Support inbox, CRM & tickets**                            | Implemented          | Per-actor read state, internal-note isolation, customer activity/CSV export, bidirectional Inbox-Ticket sync, and SSE updates.                                                                                             |
| **Timezone SLA & escalation engine**                        | Implemented          | IANA business calendars, holidays, DST transitions, pause/resume/reopen history, and 60s Beat escalation worker.                                                                                                           |
| **Embeddable customer support widget**                      | Implemented          | Shadow DOM `public/widget.js` + sandboxed `/widget` iframe, HS256 visitor sessions, non-restricted RAG chat, SSE, handoff, and ticket creation.                                                                            |
| **Operational & executive analytics**                       | Implemented          | Timezone-windowed KPIs, historical assignment attribution, Redis caching, and streaming CSV exports (`/app`, `/app/analytics`).                                                                                            |
| **Guardrails, evaluations, automation & external channels** | Planned              | `AI Overview`, `Guardrails`, `AI Actions`, `Evaluations`, `Quality Monitoring`, `Automation`, `Integrations`, `Webhooks`, `Audit Logs` console, `Billing`, and `email`/`whatsapp`/`slack` connectors are marked `planned`. |

---

## Engineering Highlights

- **Tenant-aware data access & organization isolation:** Built `TenantScopedMixin` (`apps/api/app/db/base.py`) across tenant-owned models and scoped repository queries by `organization_id`. Cross-tenant resource lookups return `404` rather than leaking record existence.
- **Backend-derived authorization context:** Implemented `get_current_auth` (`apps/api/app/api/deps.py`) so `TenantContext` (`organization_id`, `actor_id`, `roles`, `permissions`) is always computed server-side from verified sessions and active memberships instead of trusting client claims.
- **Granular RBAC & permission enforcement:** Engineered `AuthorizationService` and `RbacService` with `can_assign_role` delegation bounds (users cannot grant permissions they lack), immutable system templates, `409 last_owner_protected` safeguards, and immutable `RbacAuditEvent` logging.
- **Secure authentication, sessions, CSRF & email delivery:** Implemented Argon2id hashing, SHA-256 one-time verification/reset tokens, HttpOnly JWT access cookies, rotating HMAC-signed refresh tokens with reuse detection, double-submit CSRF + `Origin`/`Referer` checks, and dual `SmtpEmailProvider` / `ResendEmailProvider` (HTTPS port 443) mail dispatch.
- **Qdrant retrieval with PostgreSQL provenance verification:** `QdrantVectorStore` enforces `organization_id` and `is_active=True` payload filters on every upsert/search, and `CitationVerifier` validates returned chunk IDs against PostgreSQL document versions and collection role ACLs to prevent stale or restricted leaks.
- **Knowledge ingestion & chunking pipeline:** Built staged extraction for PDF (page provenance, encrypted/empty rejection), DOCX (headings/tables), HTML, Markdown, CSV, and SSRF-checked HTTPS URLs (`url_security.py`) feeding a deterministic chunker (`KNOWLEDGE_CHUNK_SIZE=900`, `KNOWLEDGE_CHUNK_OVERLAP=120`).
- **Human-reviewed AI draft persistence:** `ConversationAIService` separates agent draft generation from outbound message sending, strips `visibility="internal"` notes from prompts, and tracks explicit edit and insertion state before an agent sends a reply.
- **Redis rate limiting & real-time SSE infrastructure:** Implemented sliding-window Redis rate limiting that fails closed (`503`) in production when Redis is unavailable, alongside Redis Pub/Sub SSE streams (`/api/v1/realtime/inbox/events` and widget `/events`) with client polling fallback.
- **Celery asynchronous processing:** Configured dedicated `default`, `rag`, and `evals` queues (`app/workers/celery_app.py`) to offload document ingestion and run idempotent 60-second SLA/escalation evaluations (`EscalationExecution`).
- **Timezone-aware SLA & escalation calculations:** Built an IANA calendar engine (`sla_engine.py`) supporting multi-interval workdays, custom holidays, DST crossovers, pause/resume clocks, reopen history, and an interactive deadline preview simulator.
- **Safe CSV exports & upload validation:** Neutralized spreadsheet formula injection (`=`, `+`, `-`, `@`, tab, CR) across CRM, ticket, and analytics streaming CSV exports, and enforced MIME/extension/size bounds with UUID-named tenant paths on knowledge uploads.

---

## System Architecture

```mermaid
flowchart TB
    subgraph Clients["Clients & Embedded Surfaces"]
        WebUser["Operator / Admin Browser"]
        Visitor["External Website (widget.js + /widget iframe)"]
    end

    subgraph Web["apps/web (Next.js 16 + React 19)"]
        UI["App Router Pages & TanStack Query"]
        MW["Widget Middleware (CSP frame-ancestors)"]
    end

    subgraph API["apps/api (FastAPI + Python 3.11)"]
        Router["/health & /api/v1/* (161 paths / 193 ops)"]
        AuthZ["Auth, CSRF, Origin & RBAC TenantContext"]
        Domain["Domain Services (Inbox, Tickets/SLA, RAG, Widget, Analytics)"]
    end

    subgraph Workers["Async Workers (Celery)"]
        CeleryW["Celery Worker (default, rag queues)"]
        CeleryB["Celery Beat (60s SLA Evaluator)"]
    end

    subgraph Stores["Data & Vector Infrastructure"]
        PG[("PostgreSQL 17 (49 ORM Models, 11 Migrations)")]
        Redis[("Redis 8 (Rate Limits, Cache, Pub/Sub, Broker)")]
        Qdrant[("Qdrant v1.20.2 (Tenant-Filtered Vectors)")]
    end

    subgraph External["External Providers"]
        Gemini["Google Gemini API (google-genai)"]
        Email["Resend HTTPS API (:443) / SMTP"]
    end

    WebUser --> UI
    Visitor --> MW --> UI
    UI -->|HTTPS JSON / SSE with credentials| Router
    Router --> AuthZ --> Domain
    Domain --> PG
    Domain --> Redis
    Domain --> Qdrant
    Domain --> Gemini
    Domain --> Email
    Domain -.->|Enqueue jobs| Redis
    Redis --> CeleryW
    CeleryB --> CeleryW
    CeleryW --> PG
    CeleryW --> Qdrant
    CeleryW --> Gemini
```

### Grounded RAG & Human-Approved Draft Flow

```mermaid
sequenceDiagram
    actor Agent as Support Agent
    participant API as FastAPI (ConversationAIService)
    participant RAG as RetrievalService + Qdrant
    participant DB as PostgreSQL (CitationVerifier)
    participant LLM as GeminiLLMProvider

    Agent->>API: POST /api/v1/conversations/{id}/ai-suggestions
    API->>DB: Load only visibility="public" conversation turns
    API->>RAG: Embed query & search Qdrant (organization_id + is_active=true)
    RAG-->>API: Candidate chunk hits
    API->>DB: Verify chunk provenance, active version & collection role ACLs
    API->>LLM: Generate concise/detailed draft from verified excerpts only
    LLM-->>API: Grounded draft text
    API->>DB: Persist ConversationAIDraft + AIExecutionEvent (never auto-sent)
    API-->>Agent: Return draft + verified citations for human review & manual send
```

**Layer Summary:** `apps/web` handles UI presentation and server-cache hydration (`src/lib/api-client.ts`, `src/lib/env.ts`); `apps/api` enforces all security, persistence, and RAG verification; PostgreSQL serves as the transactional system of record; Redis handles rate limits, analytics cache, SSE Pub/Sub, and Celery brokering; Qdrant handles tenant-filtered similarity search; and Gemini provides embeddings (`gemini-embedding-001`) and completions (`gemini-2.5-flash`).

---

## Product Screenshots

No application screenshot assets are currently committed to the repository (`apps/web/public/` contains `widget.js` only). Capture the following views from the running workspace and place them under `docs/assets/` before linking them here:

- [ ] `docs/assets/dashboard.png` — Workspace overview (`/app`) showing KPIs, AI/knowledge health, and team workload
- [ ] `docs/assets/knowledge.png` — Knowledge management console (`/app/knowledge`) showing collections, sources, and ingestion state
- [ ] `docs/assets/ai-playground.png` — Knowledge Search Playground (`/app/knowledge/playground`) or Onboarding Test Agent (`/app/onboarding/test-agent`)
- [ ] `docs/assets/inbox.png` — Support Inbox (`/app/inbox`) showing conversation queue, internal notes, and AI reply assistant with citations
- [ ] `docs/assets/widget.png` — Customer Support Widget (`/widget` or `/app/settings/widget`) showing grounded AI response and human handoff

---

## Technology Stack & Repository Structure

- **Frontend (`apps/web`):** Next.js `16.4.6` (App Router, `standalone` output), React `19.3.1`, TypeScript `6.0.3`, Tailwind CSS `4.3.5`, TanStack Query `5.108.4`, Zustand `5.1.0`, React Hook Form + Zod, Framer Motion, Lucide icons, Vitest `5.1.2`.
- **Backend (`apps/api`):** Python `>=3.11`, FastAPI `>=0.135.0`, SQLAlchemy `>=2.0.36` (async), Alembic `>=1.14.0`, PostgreSQL `17`, Redis `8`, Celery `>=5.4.0`, Qdrant `v1.20.2`, `google-genai`, `pypdf`, `python-docx`, `argon2-cffi`, `pyjwt`, `aiosmtplib`, `httpx`, `structlog`, Ruff, Mypy, Pytest.
- **Infrastructure (`infrastructure/`, `docker-compose.yml`):** Multi-stage Dockerfiles for API/Worker and Web, Nginx reverse-proxy template, Mailpit dev-mail profile, and GitHub Actions CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

```text
SupportGPT_Premium/
├── apps/
│   ├── api/                        # FastAPI API, 49 ORM models, 11 Alembic migrations, Celery workers & 19 pytest suites
│   └── web/                        # Next.js 16 frontend, /widget runtime, public/widget.js & Vitest suites
├── docs/                           # Module-level architecture, DB, security & API reference docs
├── infrastructure/
│   ├── docker/                     # api.Dockerfile, web.Dockerfile, nginx/nginx.conf
│   └── scripts/check-env.mjs       # Prerequisite & .env baseline checker (`pnpm env:check`)
├── .github/workflows/ci.yml        # CI checks for web, api, and docker compose
├── .env.example                    # Environment configuration template (no secrets)
├── docker-compose.yml              # postgres, redis, qdrant + optional app & dev-mail profiles
└── package.json                    # pnpm monorepo scripts
```

---

## Documentation Index

Deep technical documentation lives in [`docs/`](docs) rather than duplicating specifications here:

- [System Architecture](docs/ARCHITECTURE.md) · [Security Baseline](docs/SECURITY.md) · [API Conventions](docs/API_CONVENTIONS.md)
- [Authentication & Sessions](docs/AUTHENTICATION.md) · [Enterprise RBAC](docs/RBAC.md) · [Database Design](docs/DATABASE_DESIGN.md)
- [Knowledge Base & RAG](docs/KNOWLEDGE_BASE.md) · [Customer Widget](docs/CUSTOMER_WIDGET.md) · [Inbox](docs/INBOX.md) · [Conversations](docs/CONVERSATIONS.md)
- [Tickets & Lifecycle](docs/TICKETS.md) · [SLA Engine](docs/SLA_ENGINE.md) · [Escalations](docs/ESCALATIONS.md) · [Analytics](docs/ANALYTICS.md)
- [Customer CRM](docs/CUSTOMER_CRM.md) · [Real-Time SSE](docs/REALTIME.md) · [Channel Adapters](docs/CHANNEL_ADAPTERS.md) · [Development Guide](docs/DEVELOPMENT.md)

---

## Local Development Setup

### Prerequisites

- **Node.js** `>= 22.0.0` and **pnpm** `>= 10.0.0`
- **Python** `3.11` and **uv**
- **Docker & Docker Compose** (PostgreSQL 17, Redis 8, Qdrant v1.20.2)

### 1. Clone & Configure Environment (Windows CMD)

```bat
git clone https://github.com/pratham021234/SupportGPT_Premium.git
cd SupportGPT_Premium
copy .env.example .env
```

_(macOS / Linux: `cp .env.example .env`)_

All configuration variables (database, Redis, Qdrant, `GEMINI_API_KEY`, `EMAIL_PROVIDER` for `smtp`/`resend`, and `NEXT_PUBLIC_API_BASE_URL`) are documented in [`.env.example`](.env.example).

### 2. Install Dependencies & Check Prerequisites

```bat
pnpm.cmd install
uv venv apps\api\.venv --python 3.11
uv pip install --python apps\api\.venv\Scripts\python.exe -e ".\apps\api[dev]"
pnpm.cmd env:check
```

_(macOS / Linux: replace `pnpm.cmd` with `pnpm` and `apps\api\.venv\Scripts\python.exe` with `apps/api/.venv/bin/python`.)_

### 3. Start Infrastructure & Run Database Migrations

```bat
docker compose up -d
cd apps\api
.venv\Scripts\alembic.exe upgrade head
```

_(Optional Mailpit local SMTP trap: `docker compose --profile dev-mail up -d`. Full containerized stack: `docker compose --profile app up -d --build`.)_

### 4. Start Backend, Worker & Frontend

```bat
REM Terminal 1 — FastAPI API (http://localhost:8000, Swagger UI at /docs)
cd apps\api
.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000

REM Terminal 2 — Celery Worker (knowledge ingestion & SLA tasks)
cd apps\api
.venv\Scripts\celery.exe -A app.workers.celery_app:celery_app worker --pool=solo --loglevel=info

REM Terminal 3 — Next.js Frontend (http://localhost:3000)
pnpm.cmd dev:web
```

_(On macOS/Linux, run `.venv/bin/uvicorn` and `.venv/bin/celery -A app.workers.celery_app:celery_app worker --beat --loglevel=info` without `--pool=solo`.)_

### 5. Run Tests & Quality Checks

```bat
REM Backend lint, format check, static typing & pytest (from apps\api)
cd apps\api
.venv\Scripts\ruff.exe check .
.venv\Scripts\ruff.exe format --check .
.venv\Scripts\mypy.exe app
.venv\Scripts\pytest.exe -v

REM Frontend lint, typecheck, format check, Vitest & production build (from repo root)
pnpm.cmd lint:web
pnpm.cmd typecheck:web
pnpm.cmd format:check
pnpm.cmd --filter @supportgpt/web test
pnpm.cmd build:web
```

_(All backend tests run against isolated `aiosqlite` with mocked external AI, Qdrant, and email HTTP/SMTP calls so no live emails or paid API requests are executed.)_

---

## Deployment Architecture & Transparency

SupportGPT Premium uses a split cloud deployment alongside a local/containerized topology defined in [`docker-compose.yml`](docker-compose.yml):

| Layer                        | Hosting                                             | Verified Deployment & Provisioning Status                                                                                                                                                                                                                                                                                                                                                        |
| ---------------------------- | --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Frontend (`apps/web`)**    | **Vercel** (`https://supportgpt-web.vercel.app/`)   | **Deployed.** Requires build-time `NEXT_PUBLIC_API_BASE_URL` pointing to the live backend origin.                                                                                                                                                                                                                                                                                                |
| **Backend API (`apps/api`)** | **Render** (`https://supportgpt-api.onrender.com/`) | **Deployed** via [`api.Dockerfile`](infrastructure/docker/api.Dockerfile) (runs `alembic upgrade head` then Uvicorn). Health probe at `/health`.                                                                                                                                                                                                                                                 |
| **Outbound Email**           | **Resend HTTPS API** (`EMAIL_PROVIDER=resend`)      | **Code implemented & tested locally.** Render Free web services block outbound SMTP ports `25`/`465`/`587`; using Resend over HTTPS (`443`) requires configuring `EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, `RESEND_FROM_EMAIL` (with a verified domain for general external recipients), and `FRONTEND_PUBLIC_URL=https://supportgpt-web.vercel.app` on Render.                                 |
| **Cross-Origin Auth**        | Vercel + Render                                     | Cross-site cookie sessions require `CORS_ORIGINS`, `TRUSTED_ORIGINS`, `SESSION_COOKIE_SECURE=true`, and `SESSION_COOKIE_SAMESITE=none` on Render.                                                                                                                                                                                                                                                |
| **Data, Workers & AI**       | PostgreSQL, Redis, Qdrant, Celery & Gemini          | **Requires external provisioning & live validation.** Full end-to-end knowledge indexing, Qdrant retrieval, Gemini generation, and 60s Celery Beat SLA evaluation depend on live managed instances (`DATABASE_URL`, `REDIS_URL`, `QDRANT_URL`, `GEMINI_API_KEY`) and running worker/beat processes. Initial production workspace setup and full live AI/knowledge validation remain in progress. |

---

## License & Author

- **Author:** Pratham Dhakate
- **Repository:** [https://github.com/pratham021234/SupportGPT_Premium](https://github.com/pratham021234/SupportGPT_Premium)
- **Live Application:** [https://supportgpt-web.vercel.app/](https://supportgpt-web.vercel.app/)
- **License:** No `LICENSE` file is currently present in the repository; all rights remain reserved by the author unless a license is explicitly added.
