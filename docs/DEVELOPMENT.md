# Development & Operations Guide

## 1. Prerequisites

- **Node.js**: `>= 22.0.0` (verified on `v24.12.0`)
- **pnpm**: `>= 10.0.0` (verified on `11.20.0`)
- **Python**: `3.11` (verified on `3.11.6`)
- **uv** (recommended Python environment & package manager, verified on `0.12.2`)
- **Docker & Docker Compose v2+** (for PostgreSQL, Redis, Qdrant, and full-stack container builds)

> **Windows PowerShell Note**: If PowerShell blocks `.ps1` shims under strict execution policy (`npm.ps1` / `pnpm.ps1`), invoke `pnpm.cmd` / `npm.cmd` directly or run commands from Command Prompt (`cmd`) / Git Bash. Similarly, use `py -3.11` or the virtual environment's `apps/api/.venv/Scripts/python.exe` if the `python` alias resolves to the Microsoft Store stub.

## 2. Initial Setup

1. **Create your local `.env` file**:

   ```bash
   cp .env.example .env
   ```

   _(On Windows PowerShell: `Copy-Item .env.example .env`)_

2. **Check prerequisites and `.env` keys**:

   ```bash
   pnpm env:check
   ```

3. **Install frontend workspace dependencies**:

   ```bash
   pnpm install
   ```

4. **Create backend virtual environment and install dependencies**:
   ```bash
   uv venv apps/api/.venv --python 3.11
   uv pip install --python apps/api/.venv/Scripts/python.exe -e "./apps/api[dev]"
   ```
   _(On macOS/Linux replace `Scripts/python.exe` with `bin/python`.)_

## 3. Running Infrastructure Services (Docker Compose)

Start PostgreSQL, Redis, and Qdrant:

```bash
pnpm infra:up
# Equivalent to: docker compose up -d
```

Check container status and stop:

```bash
pnpm infra:ps
pnpm infra:down
```

To build and run the entire containerized stack (`postgres`, `redis`, `qdrant`, `api`, `worker`, `web`, `nginx`):

```bash
docker compose --profile app up -d --build
```

## 4. Running Applications Locally

### Frontend (`apps/web`)

```bash
pnpm dev:web
# Available at http://localhost:3000
```

### Backend (`apps/api`)

Run from `apps/api` using the virtual environment:

```bash
# Windows PowerShell:
cd apps/api
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000

# macOS/Linux:
cd apps/api
.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs (non-production): `http://localhost:8000/docs`
Health endpoints:

- `GET http://localhost:8000/health`
- `GET http://localhost:8000/api/v1/health`

### Celery Worker (Optional Local Verification)

```bash
cd apps/api
# Ensure Redis is running first:
.\.venv\Scripts\celery.exe -A app.workers.celery_app:celery_app worker --loglevel=info --pool=solo
```

_(Use `--pool=solo` on Windows for Celery local development.)_

## 5. Quality Gates & Tests

### Frontend Checks

```bash
pnpm lint:web
pnpm typecheck:web
pnpm format:check
pnpm build:web
```

### Backend Checks

From `apps/api`:

```bash
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\pytest.exe -v
```

## 6. Troubleshooting

- **Port `5432` already in use on host**:
  If a local PostgreSQL service is already running on Windows/macOS, set `POSTGRES_PORT=5433` in `.env` and update the port to `5433` in `DATABASE_URL` and `DATABASE_URL_SYNC`.
- **Docker daemon not running**:
  Ensure Docker Desktop is launched before running `docker compose up -d`. You can still validate Compose syntax offline via `docker compose --env-file .env.example config --quiet`.
- **PowerShell script execution disabled**:
  Run `pnpm.cmd` instead of `pnpm` in PowerShell.
