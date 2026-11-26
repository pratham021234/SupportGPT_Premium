# Security Baseline

This document defines the security controls implemented in Prompt 0 and the mandatory security invariants for all future SupportGPT modules.

## 1. Secrets & Environment Hygiene

- **Git Exclusion**: `.gitignore` ignores `.env`, `.env.local`, and `.env.*.local` while allowing `.env.example`.
- **Safe Placeholders**: `.env.example` contains non-secret local development placeholders and empty AI provider keys.
- **Startup Validation (`apps/api/app/core/config.py`)**:
  - `Settings` validates types, port ranges, URL prefixes, and security constraints at startup.
  - In `staging` and `production`:
    - `SECRET_KEY` must be at least 32 characters and must not contain placeholder markers (`dev-only`, `change-me`, `insecure`, `example`, `placeholder`).
    - Wildcard `"*"` in `CORS_ORIGINS` is forbidden and fails fast.
  - In `production`:
    - `DEBUG=true` is forbidden.
    - `SESSION_COOKIE_SECURE=false` is forbidden.

## 2. Sensitive Data & Log Redaction

- **No Secrets in Logs (`apps/api/app/core/logging.py`)**: `redact_sensitive_fields` recursively masks keys containing `password`, `secret`, `token`, `api_key`, `apikey`, `authorization`, `cookie`, `dsn`, `database_url`, or `redis_url` with `***REDACTED***`.
- **Safe Health Reporting**: Dependency probes (`check_database_health`, `check_redis_health`, `QdrantHealthClient.check_health`) report sanitized status codes/error class names (e.g., `database_timeout`, `qdrant_error:ConnectError`) and never expose connection strings, passwords, or stack traces.
- **Production Error Masking (`apps/api/app/core/exceptions.py`)**: Unhandled exceptions are logged server-side and return an opaque `internal_server_error` payload with `request_id` to clients.

## 3. HTTP & Cookie Security Defaults

- **API Security Headers (`apps/api/app/core/security.py`, `apps/api/app/main.py`)**:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
- **Frontend Security Headers (`apps/web/next.config.ts`)** & **Nginx Reverse Proxy (`infrastructure/docker/nginx/nginx.conf`)** apply matching baseline defensive headers and disable `X-Powered-By` / `server_tokens`.
- **Session & Auth Cookies**: Short-lived `HttpOnly` access JWT (`supportgpt_access`), path-scoped `HttpOnly` rotating refresh token (`supportgpt_refresh` on `/api/v1/auth`), and signed double-submit CSRF cookie (`supportgpt_csrf`). `Secure=true` is mandatory in production.
- **CSRF & Origin Controls**: State-changing auth requests validate `Origin`/`Referer` against `TRUSTED_ORIGINS`/`CORS_ORIGINS`; cookie-authenticated mutations enforce signed double-submit `X-CSRF-Token` verification.
- **Passwords & Tokens**: Passwords hashed with Argon2id (10–128 chars); verification, password reset, and refresh tokens are hashed with SHA-256 before persistence and never logged or exposed in API responses. See [AUTHENTICATION.md](AUTHENTICATION.md) for full details.

## 4. Multi-Tenant & Authorization Principles (For Upcoming Phases)

1. **Backend as Security Source of Truth**: All authentication, session verification, RBAC role resolution, and permission checks must run in FastAPI dependencies on the backend. Frontend route guards are purely UX hints.
2. **Never Trust Client-Supplied Tenant IDs**: Future routes must derive `TenantContext.organization_id` (`app/core/security.py`) from authenticated membership/session state—or verify explicit membership on backend when switching workspaces—never blindly trusting an `X-Organization-ID` header or body `organization_id`.
3. **Database & Vector Tenant Scoping**:
   - Tenant-owned SQLAlchemy models inherit `TenantScopedMixin` and every query/repository method must filter explicitly by `TenantContext.organization_id`.
   - Vector search contracts (`app/integrations/vector/base.py`) require `organization_id` on every upsert, search, and deletion call.
4. **AI Action & Prompt Injection Safety**: Future AI tool executions and action workflows will execute only within verified tenant boundaries with explicit approval gates and audit logging.
