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

## 4. Multi-Tenant RBAC & Authorization Controls (Implemented in Prompt 3)

1. **Backend as Security Source of Truth (`apps/api/app/api/deps.py`, `apps/api/app/services/authorization_service.py`)**: All authentication, session verification, multi-role aggregation, permission checks (`require_permissions`, `require_any_permission`, `require_platform_permissions`), and resource-level policy evaluations execute on the backend. Frontend route guards and permission helpers are UX hints only.
2. **Never Trust Unverified Client Tenant Headers**: `get_current_auth` populates `TenantContext` strictly from verified session and active `organization_memberships` records. When optional `X-Organization-Id` is sent for multi-org selection, the backend validates active membership for that workspace and rejects unauthorized IDs with `403`.
3. **Delegation, Last-Owner & Cross-Tenant Protections**: Actors cannot grant permissions they do not hold, cannot assign platform permissions inside org roles, cannot modify/delete global system templates, and cannot leave an organization without at least one active Organization Owner (`409 last_owner_protected`). Cross-tenant resource lookups return non-disclosing `404` responses. See [RBAC.md](RBAC.md).
4. **Isolated Platform Administration**: Platform Super Admin roles (`platform_roles`, `platform_permissions`, `platform_role_assignments`) are strictly isolated from tenant tables and require explicit expiration/justification tracking plus `platform_audit_events`.
5. **Database & Vector Tenant Scoping**:
   - Tenant-owned SQLAlchemy models inherit `TenantScopedMixin` and every query/repository method filters explicitly by `TenantContext.organization_id`.
   - Vector search contracts (`app/integrations/vector/base.py`) require `organization_id` on every upsert, search, and deletion call.
6. **Onboarding, Invitation & Ingestion Controls (Prompt 4)**:
   - Team invitation tokens are hashed with SHA-256 before persistence, enforce single-use and expiration, forbid granting `Organization Owner` or `Platform Super Admin` roles via invitations, enforce role-delegation bounds (`can_assign_role`), and require matching email authentication when an invited user already holds an account.
   - Public website knowledge URLs are validated by `apps/api/app/services/url_security.py` to block `localhost`, private/loopback/link-local/reserved IP ranges, non-HTTP(S) schemes, and private DNS destinations (SSRF mitigation).
   - Knowledge file uploads enforce extension/MIME/signature checks, size caps (`KNOWLEDGE_MAX_FILE_SIZE_BYTES`), sanitized filenames, and UUID-named org-isolated paths preventing path traversal.
   - Widget customization strips unsafe HTML markup and validates hex colors and allowed domain patterns; embed snippets expose only public `organization_id`/`public_widget_key` identifiers and never secret keys.
7. **AI Action & Prompt Injection Safety**: Future AI tool executions and action workflows will execute only within verified tenant boundaries with explicit approval gates and audit logging.
