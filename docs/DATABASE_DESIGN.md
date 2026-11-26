# Database & Storage Design

## 1. Current State (Prompt 2)

The persistence foundation is configured with Alembic async migrations across two chained revisions:

- **`0001_contact_messages` (`apps/api/alembic/versions/0001_create_contact_messages.py`)**: Creates `contact_messages` for persisted public enquiries (`ContactMessage`).
- **`0002_auth_tables` (`apps/api/alembic/versions/0002_create_auth_tables.py`)**: Creates authentication, organization bootstrap, and session security tables:
  - `users` (`User`): Unique normalized email, Argon2id `password_hash`, `is_email_verified`, `status`, timestamps (no direct `organization_id` column).
  - `organizations` (`Organization`): Workspace name, unique `slug`, creator FK.
  - `organization_memberships` (`OrganizationMembership`): Links users and organizations (`role="owner"` bootstrap, extensible for future RBAC & multi-org memberships).
  - `auth_sessions` (`AuthSession`): Server-side sessions storing SHA-256 `refresh_token_hash`, `token_generation`, device/User-Agent metadata, masked IP prefix, expiration, and revocation state.
  - `email_verification_tokens` (`EmailVerificationToken`) & `password_reset_tokens` (`PasswordResetToken`): Single-use SHA-256 token hashes with expiry and consumption/revocation timestamps.
  - `auth_audit_events` (`AuthenticationAuditEvent`): Immutable security audit log.

Implemented persistence components (`apps/api/app/db/`):

- **`Base` (`base.py`)**: SQLAlchemy 2.x `DeclarativeBase` configured with deterministic PostgreSQL constraint naming conventions (`ix_`, `uq_`, `ck_`, `fk_`, `pk_`). This prevents unnamed constraint drift across Alembic autogenerate revisions.
- **`TimestampMixin` (`base.py`)**: Standardized UTC timezone-aware `created_at` and `updated_at` columns with database `server_default=func.now()`.
- **`TenantScopedMixin` (`base.py`)**: Indexed `organization_id: Mapped[UUID]` column establishing a uniform multi-tenant ownership contract for future tenant-owned tables.
- **Async Engine & Session Lifecycle (`session.py`)**: `create_async_engine` using `asyncpg`, `pool_pre_ping=True`, configurable `DATABASE_POOL_SIZE` / `DATABASE_MAX_OVERFLOW`, FastAPI `get_db()` dependency, and `check_database_health()` (`SELECT 1`).
- **Alembic (`apps/api/alembic/env.py`)**: Async-compatible migration runner bound to `app.models.Base.metadata` and dynamically reading `Settings.DATABASE_URL` (no hardcoded credentials in `alembic.ini`).

## 2. Infrastructure Datastores

Configured via `docker-compose.yml`:

1. **PostgreSQL (`postgres:17-alpine`)**: Primary relational system of record (persistent volume `postgres_data`).
2. **Redis (`redis:8-alpine`)**: Ephemeral cache, rate-limiting store, Celery broker (`db 1`), and result backend (`db 2`) (persistent volume `redis_data`).
3. **Qdrant (`qdrant/qdrant:v1.20.2`)**: Vector similarity search store for RAG knowledge chunks (persistent volume `qdrant_data`).

## 3. Planned Schema Domains (Future Phases)

Future Alembic migrations will introduce schema domains incrementally:

- **Identity & Tenancy**: `users`, `sessions`, `organizations`, `workspaces`, `memberships`, `roles`, `permissions`, `role_permissions`.
- **Support Operations**: `customers`, `conversations`, `messages`, `tickets`, `ticket_events`, `assignments`, `sla_policies`.
- **Knowledge & RAG**: `knowledge_sources`, `documents`, `document_chunks`, `ingestion_jobs` (paired with Qdrant payload metadata containing `organization_id`).
- **AI Orchestration & Safety**: `ai_agents`, `agent_runs`, `retrieval_traces`, `guardrail_events`, `action_approvals`, `evaluation_runs`, `verification_checks`.
- **Platform & Governance**: `audit_logs`, `api_keys`, `subscriptions`, `usage_records`, `webhooks`.

## 4. Migration Workflow (When Models Are Added)

From `apps/api`:

```bash
# Generate a new migration after adding/importing models in app/models/
alembic revision --autogenerate -m "describe_change"

# Apply migrations
alembic upgrade head

# Roll back one revision
alembic downgrade -1
```
