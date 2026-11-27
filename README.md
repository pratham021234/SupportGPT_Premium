# SupportGPT

**SupportGPT** is an enterprise-grade, multi-tenant AI customer support SaaS platform.

> **Current Stage — Prompt 9 (Enterprise Conversation Management & AI-Assisted Support Inbox)**
> This repository contains the verified technical foundation, the public-facing SupportGPT website, authentication/session security, multi-tenant Enterprise RBAC (`/app/settings/team`, `/app/settings/roles`), resumable organization onboarding (`/app/onboarding/*`, `/accept-invite`), Overview Dashboard telemetry (`/app`), Customer CRM (`/app/customers/*`), Ticket & SLA/Escalation Engine (`/app/tickets/*`, `/app/settings/sla*`), Enterprise Knowledge & RAG Engine (`/app/knowledge/*`), and the AI-Assisted Enterprise Support Inbox (`/app/inbox` with per-actor unread tracking, explicit closure, date/assignee/priority filters, RAG-grounded Gemini AI reply drafts requiring human review, verified citations, and bidirectional ticket sync via Alembic migration `0009_conversation_ai_inbox`). Public embeddable widget runtime, advanced analytics, and billing automation remain planned for future phases.

---

## Architecture Overview

SupportGPT separates web presentation, backend API orchestration, background job processing, relational persistence, caching, and vector retrieval into clear, modular boundaries:

- **`apps/web` (Frontend)**: Next.js App Router, React, strict TypeScript, Tailwind CSS v4 over neutral light/dark design tokens, TanStack Query, Framer Motion (`MotionConfig`), React Hook Form + Zod, and Lucide icons.
- **`apps/api` (Backend & Workers)**: FastAPI under `/api/v1` + root `/health`, Pydantic v2 settings validation, SQLAlchemy 2.x async engine, Alembic async migrations, Redis client, Celery worker configuration, structured logging with secret redaction, centralized exception handling, and vendor-neutral AI/vector integration protocols.
- **`infrastructure/` & `docker-compose.yml`**: PostgreSQL 17, Redis 8, Qdrant `v1.20.2`, multi-stage Dockerfiles for API/Worker and Web, and an Nginx reverse-proxy template for production deployments.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the detailed system design and future module roadmap.

---

## Technology Stack (Installed & Verified)

| Layer                       | Technology                               | Installed Version                                  |
| --------------------------- | ---------------------------------------- | -------------------------------------------------- |
| **Runtime (JS)**            | Node.js / pnpm                           | `v24.12.0` / `11.20.0`                             |
| **Frontend Framework**      | Next.js / React                          | `16.4.6` / `19.3.1`                                |
| **Type Safety**             | TypeScript                               | `6.0.3`                                            |
| **Styling & Icons**         | Tailwind CSS / Lucide React              | `4.3.5` / `1.81.0`                                 |
| **Motion & State**          | Framer Motion / TanStack Query / Zustand | `14.14.0` / `5.108.4` / `5.1.0`                    |
| **Forms & Validation**      | React Hook Form / Zod                    | `7.92.0` / `4.6.7`                                 |
| **Runtime (Python)**        | Python / uv                              | `3.11.6` / `0.12.2`                                |
| **Backend Framework**       | FastAPI / Uvicorn                        | `0.165.0` / `0.54.0`                               |
| **Settings & Schemas**      | Pydantic / Pydantic Settings             | `2.14.4` / `2.16.3`                                |
| **Database & Migrations**   | SQLAlchemy / Alembic / asyncpg / psycopg | `2.1.9` / `1.20.1` / `0.32.0` / `3.3.9`            |
| **Cache & Background Jobs** | Redis client / Celery                    | `8.2.0` / `5.7.0`                                  |
| **AI & Vector Boundaries**  | Qdrant Client / LangGraph / Google GenAI | `1.20.0` / `1.2.24` / `3.6.1`                      |
| **Logging & Quality**       | Structlog / Ruff / Mypy / Pytest / HTTPX | `26.1.0` / `0.17.6` / `2.4.1` / `9.2.0` / `0.28.1` |
| **Containers**              | Docker / PostgreSQL / Redis / Qdrant     | `29.6.1` / `17-alpine` / `8-alpine` / `v1.20.2`    |

---

## Repository Structure

```text
SupportGPT_Premium/
├── apps/
│   ├── web/                        # Next.js App Router frontend
│   │   ├── public/
│   │   └── src/
│   │       ├── app/                # 8 public pages, access notice, sitemap/robots, error & 404
│   │       ├── components/         # Brand, layout, marketing showcase, motion & UI primitives
│   │       ├── data/               # Structured marketing feature & solution definitions
│   │       ├── lib/                # Env validation (Zod), cn helper, navigation, API client
│   │       ├── providers/          # ThemeProvider, QueryProvider, MotionConfig
│   │       ├── styles/             # Enterprise light/dark tokens.css & Tailwind v4 globals.css
│   │       └── types/              # Shared API health, contact & error envelope types
│   └── api/                        # FastAPI backend, Alembic, Celery workers & tests
│       ├── alembic/                # Async Alembic migration configuration & revisions
│       ├── app/
│       │   ├── api/                # Root + /api/v1 routers (health, contact)
│       │   ├── core/               # Settings validation, logging redaction, rate limit, security
│       │   ├── db/                 # DeclarativeBase, mixins, async Postgres & Redis lifecycle
│       │   ├── integrations/       # AI provider protocols & Qdrant tenant-scoped boundary
│       │   ├── models/             # ORM models (`ContactMessage`) for Alembic discovery
│       │   ├── repositories/       # Persistence repositories (`ContactRepository`)
│       │   ├── schemas/            # Pydantic v2 contracts
│       │   ├── services/           # Application service layer (`HealthService`, `ContactService`)
│       │   ├── workers/            # Celery app & diagnostic system task
│       │   └── main.py             # FastAPI app factory & middleware
│       └── tests/                  # Environment-independent pytest + httpx test suite
├── infrastructure/
│   ├── docker/                     # API & Web Dockerfiles + Nginx reverse proxy config
│   └── scripts/                    # Cross-platform environment verification script
├── docs/                           # Architecture, DB, API, Security & Development docs
├── .github/workflows/              # GitHub Actions CI checks
├── .env.example                    # Safe environment variable template
├── docker-compose.yml              # PostgreSQL, Redis, Qdrant + optional app profile
├── package.json                    # Root pnpm workspace scripts
├── pnpm-workspace.yaml
└── prettier.config.mjs
```

---

## Prerequisites

- **Node.js** `>= 22.0.0` and **pnpm** `>= 10.0.0`
- **Python** `3.11` and **uv** (`>= 0.5`)
- **Docker** & **Docker Compose** (for PostgreSQL, Redis, and Qdrant)

---

## Installation

1. **Copy environment template**:

   ```bash
   cp .env.example .env
   ```

   _(Windows PowerShell: `Copy-Item .env.example .env`)_

2. **Install Node.js dependencies**:

   ```bash
   pnpm install
   ```

3. **Create Python 3.11 virtual environment and install backend dependencies**:

   ```bash
   uv venv apps/api/.venv --python 3.11
   uv pip install --python apps/api/.venv/Scripts/python.exe -e "./apps/api[dev]"
   ```

   _(On macOS/Linux use `apps/api/.venv/bin/python`.)_

4. **Verify environment prerequisites**:
   ```bash
   pnpm env:check
   ```

---

## Environment Configuration

All runtime settings are driven via environment variables documented in [`.env.example`](.env.example).

- Never commit `.env` or production credentials (`.gitignore` excludes `.env*` except `.env.example`).
- Staging and production modes enforce strong `SECRET_KEY` values (`>= 32` chars, non-placeholder), non-wildcard `CORS_ORIGINS`, `DEBUG=false`, and `SESSION_COOKIE_SECURE=true`.
- AI provider API keys (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) remain blank during Prompt 0; no live LLM calls are executed.

---

## Docker Startup (PostgreSQL, Redis, Qdrant)

Start backing infrastructure services:

```bash
docker compose up -d
```

Check service health and stop containers:

```bash
docker compose ps
docker compose down
```

Optionally build and run the full containerized stack (API, Celery worker, Next.js web, and Nginx):

```bash
docker compose --profile app up -d --build
```

---

## Local Development Startup

### Frontend (`apps/web`)

```bash
pnpm dev:web
```

Opens at `http://localhost:3000`.

### Backend (`apps/api`)

From `apps/api`:

```bash
# Windows PowerShell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000

# macOS / Linux
.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Liveness check: `GET http://localhost:8000/health`
- Versioned readiness check: `GET http://localhost:8000/api/v1/health`
- Contact enquiry endpoint: `POST http://localhost:8000/api/v1/contact` (persisted via Alembic migration `0001_contact_messages`; run `alembic upgrade head` inside `apps/api` once PostgreSQL is running)
- Interactive OpenAPI docs (non-production): `http://localhost:8000/docs`

---

## Testing & Quality Checks

### Frontend

```bash
pnpm lint:web
pnpm typecheck:web
pnpm format:check
pnpm build:web
```

### Backend

From `apps/api`:

```bash
# Windows PowerShell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\pytest.exe -v
```

_(Replace `.\.venv\Scripts\...` with `.venv/bin/...` on macOS/Linux.)_

---

## Documentation Index

- [Architecture Overview](docs/ARCHITECTURE.md)
- [Authentication & Session Security](docs/AUTHENTICATION.md)
- [Enterprise RBAC & Authorization](docs/RBAC.md)
- [Organization Onboarding & Setup](docs/ONBOARDING.md)
- [Database & Storage Design](docs/DATABASE_DESIGN.md)
- [API Conventions](docs/API_CONVENTIONS.md)
- [Conversations Engine](docs/CONVERSATIONS.md)
- [Customer CRM](docs/CUSTOMER_CRM.md)
- [Support Inbox](docs/INBOX.md)
- [Tickets & Lifecycle](docs/TICKETS.md)
- [Timezone-Aware SLA Engine](docs/SLA_ENGINE.md)
- [Escalations & Worker Architecture](docs/ESCALATIONS.md)
- [Enterprise Knowledge & RAG Engine](docs/KNOWLEDGE_BASE.md)
- [Customer Support Widget](docs/CUSTOMER_WIDGET.md)
- [Enterprise Analytics & Reporting](docs/ANALYTICS.md)
- [Real-Time Streaming](docs/REALTIME.md)
- [Channel Adapters](docs/CHANNEL_ADAPTERS.md)
- [Security Baseline](docs/SECURITY.md)
- [Development & Operations Guide](docs/DEVELOPMENT.md)

---

## Troubleshooting

- **Docker daemon is not running**: Start Docker Desktop before running `docker compose up -d`. Offline Compose syntax can still be verified with `docker compose --env-file .env.example config --quiet`.
- **Host port `5432` already in use**: If a local PostgreSQL service binds port `5432`, set `POSTGRES_PORT=5433` in `.env` and update `DATABASE_URL` and `DATABASE_URL_SYNC` to port `5433`.
- **Windows PowerShell execution policy blocks `pnpm` / `npm`**: Use `pnpm.cmd` / `npm.cmd` in PowerShell, or run inside Command Prompt / Git Bash.
