# Authentication & Session Security Architecture

This document covers the SupportGPT authentication system implemented in Prompt 2.

## 1. Architecture Overview

SupportGPT uses backend-enforced, persisted cookie-based sessions decoupled from frontend client storage (`localStorage` / `sessionStorage` are never used for tokens or authentication proof).

### Core Principles

1. **Multi-Organization Ownership Model**: Users (`users`) do not carry a single `organization_id` foreign key. Instead, `organization_memberships` links users and organizations (`role="owner"` on registration), allowing future multi-organization membership and role-based access control without redesigning auth.
2. **Backend as Security Source of Truth**: Every protected endpoint independently validates the signed short-lived access JWT AND verifies that the backing `auth_sessions` row is active, unrevoked, and unexpired, and that the user is `active` and `is_email_verified=True`.
3. **Atomic Registration**: Owner account creation (`users`), workspace bootstrap (`organizations`), ownership link (`organization_memberships`), verification token creation (`email_verification_tokens`), and audit logging (`auth_audit_events`) commit within one SQLAlchemy transaction.

## 2. Password Policy (`apps/api/app/core/passwords.py`)

- **Hashing Algorithm**: Argon2id (`argon2-cffi`, `time_cost=3`, `memory_cost=65536`, `parallelism=4`, `hash_len=32`, `salt_len=16`).
- **Validation Rules**:
  - Reject empty or whitespace-only strings.
  - Minimum length: `10` characters; maximum length: `128` characters (prevents denial-of-service hashing inputs without silent truncation).
  - No arbitrary symbol-composition rules that harm passphrase usability.
- **Timing & Safety**:
  - Verification runs through `argon2.PasswordHasher.verify` in constant time, with automatic rehash checks on parameter updates.
  - Login performs a dummy Argon2id check when an email does not exist to minimize timing side channels.
  - Plaintext passwords and hashes are never logged or serialized in API responses.

## 3. Token & Session Lifecycle (`apps/api/app/core/tokens.py`, `auth_service.py`)

- **Access Token (`supportgpt_access`)**:
  - Short-lived HS256 JWT (`ACCESS_TOKEN_EXPIRE_MINUTES=15`), carrying `sub` (user ID), `sid` (session ID), `org` (active organization ID), `iat`, `exp`, `jti`, and `typ="access"`.
  - Stored in an `HttpOnly` cookie at `Path=/`.
- **Rotating Refresh Token (`supportgpt_refresh`)**:
  - Signed generation-tagged opaque secret (`{session_id}.{generation}.{nonce}.{hmac}`) whose SHA-256 hash is stored in `auth_sessions.refresh_token_hash`.
  - Stored in an `HttpOnly` cookie restricted to `Path=/api/v1/auth` so it is only transmitted on auth endpoints.
  - Lifetime: `REFRESH_SESSION_EXPIRE_DAYS=7` (or `REMEMBER_ME_EXPIRE_DAYS=30` when "Remember me" is enabled).
  - **Rotation & Reuse Detection**: Each `POST /api/v1/auth/refresh` increments `token_generation` and issues a fresh refresh token. Presenting a valid-HMAC token from an earlier generation immediately revokes the entire `AuthSession` (`revocation_reason="token_reuse_detected"`), records an audit event, and clears cookies.
- **Verification & Password Reset Tokens**:
  - High-entropy `secrets.token_urlsafe(32)` tokens; only SHA-256 digests are persisted (`email_verification_tokens`, `password_reset_tokens`).
  - Strictly single-use (`consumed_at`), time-limited (`EMAIL_VERIFICATION_EXPIRE_HOURS=24`, `PASSWORD_RESET_EXPIRE_MINUTES=30`), and older pending tokens are revoked on resend or completion.
  - Completing a password reset revokes **all active sessions** for the user (`revocation_reason="password_reset"`).

## 4. Cookie & CSRF Design (`apps/api/app/core/csrf.py`, `security.py`)

- **Cookie Flags**:
  - `HttpOnly=true` on `supportgpt_access` and `supportgpt_refresh`.
  - `SameSite=lax` (configurable via `SESSION_COOKIE_SAMESITE`).
  - `Secure` controlled by `SESSION_COOKIE_SECURE` (`false` in HTTP local development, **mandatory `true`** in `ENVIRONMENT=production`).
- **CSRF Protection**:
  - Signed double-submit CSRF cookie (`supportgpt_csrf`, `HttpOnly=false`) paired with `X-CSRF-Token` request header (`hmac.compare_digest` + server HMAC verification) enforced on cookie-authenticated mutations (`/auth/refresh`, `/auth/logout`, `/auth/logout-all`, `DELETE /auth/sessions/{id}`).
  - Origin/Referer validation (`enforce_trusted_origin`) verifies browser `Origin`/`Referer` headers against `TRUSTED_ORIGINS` and `CORS_ORIGINS` on all state-changing auth requests.
- **Local Development Hostname Consistency**:
  - Use consistent hostnames (`http://localhost:3000` calling `http://localhost:8000`, or `127.0.0.1` for both) so cookies are shared across local ports.

## 5. Rate Limiting & Brute-Force Protection (`apps/api/app/core/rate_limit.py`)

- Backed by Redis when connected; enforces limits on registration, login (IP + normalized email hash lockout), verification resend, and password reset.
- In `production`, `allow_rate_limit_memory_fallback` defaults to `False`: if Redis is unavailable, auth rate-limited endpoints fail closed (`503`) instead of silently disabling protections.

## 6. Email Configuration & Local SMTP Testing (`apps/api/app/services/email_service.py`)

Required environment settings for live SMTP delivery:

- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`, `FRONTEND_PUBLIC_URL`.
- **Truthful Reporting**: If SMTP is unconfigured or fails, `POST /api/v1/auth/register` and `/verification-pending` report `verification_email_sent: false` and `delivery_status: "smtp_unconfigured"` / `"delivery_failed"` rather than pretending an email was sent.
- **Local Dev Testing Options**:
  1. **Mailpit (Recommended)**: Start Mailpit via `docker compose --profile dev-mail up -d`, set `SMTP_HOST=localhost`, `SMTP_PORT=1025`, `SMTP_USE_TLS=false`, `SMTP_FROM_EMAIL=no-reply@supportgpt.local` in `.env`, and inspect verification emails at `http://localhost:8025`.
  2. **Development-Only File Outbox**: In `ENVIRONMENT=development` only, setting `DEV_AUTH_OUTBOX_ENABLED=true` writes email previews to `apps/api/.dev_outbox/` (gitignored; strictly forbidden in `test`/`staging`/`production` by `Settings` validation).

## 7. Authentication Endpoints (`/api/v1/auth`)

| Method & Path                               | Purpose                                                          | Protection                               |
| ------------------------------------------- | ---------------------------------------------------------------- | ---------------------------------------- |
| `GET /api/v1/auth/csrf`                     | Issue/refresh double-submit CSRF cookie                          | Safe read                                |
| `POST /api/v1/auth/register`                | Create Owner + Organization + Membership + Verification token    | Trusted Origin, Rate limit               |
| `POST /api/v1/auth/verify-email`            | Consume single-use verification token & activate account         | Trusted Origin, Rate limit               |
| `POST /api/v1/auth/resend-verification`     | Re-issue verification token (non-enumerating response)           | Trusted Origin, IP + Email Rate limit    |
| `POST /api/v1/auth/login`                   | Authenticate verified account & create persisted session cookies | Trusted Origin, Brute-force lockout      |
| `POST /api/v1/auth/refresh`                 | Rotate refresh token & reissue short-lived access JWT            | Trusted Origin, Double-submit CSRF       |
| `POST /api/v1/auth/logout`                  | Revoke current session & clear cookies                           | Trusted Origin, Double-submit CSRF       |
| `POST /api/v1/auth/logout-all`              | Revoke all (or other via `?keep_current=true`) sessions          | Auth Session, Trusted Origin, CSRF       |
| `GET /api/v1/auth/me`                       | Return safe `UserProfile` & organization memberships             | Auth Session (`users` + `auth_sessions`) |
| `GET /api/v1/auth/sessions`                 | List active sessions for authenticated user                      | Auth Session                             |
| `DELETE /api/v1/auth/sessions/{session_id}` | Revoke owned session (`404` for other users' IDs)                | Auth Session, Trusted Origin, CSRF       |
| `POST /api/v1/auth/forgot-password`         | Request single-use reset email (non-enumerating response)        | Trusted Origin, IP + Email Rate limit    |
| `POST /api/v1/auth/reset-password`          | Reset password, consume token & revoke all sessions              | Trusted Origin, Rate limit               |

## 8. Production Deployment Requirements & Limitations

- Set `ENVIRONMENT=production`, `DEBUG=false`, `SESSION_COOKIE_SECURE=true`, `DEV_AUTH_OUTBOX_ENABLED=false`, a strong `SECRET_KEY` (>=32 random chars), explicit HTTPS `FRONTEND_PUBLIC_URL`, `CORS_ORIGINS`, `TRUSTED_ORIGINS`, live Redis, PostgreSQL (`alembic upgrade head`), and valid SMTP credentials.
- **Known Limitations**: Organization switching, role/permission management UI, team invitations, and customer portal authentication are intentionally scoped to future phases.
