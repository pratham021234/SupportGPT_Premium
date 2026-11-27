# Database & Storage Design

## 1. Current State (Prompt 4)

The persistence foundation is configured with Alembic async migrations across four chained revisions:

- **`0001_contact_messages` (`apps/api/alembic/versions/0001_create_contact_messages.py`)**: Creates `contact_messages` for persisted public enquiries (`ContactMessage`).
- **`0002_auth_tables` (`apps/api/alembic/versions/0002_create_auth_tables.py`)**: Creates authentication, organization bootstrap, and session security tables (`users`, `organizations`, `organization_memberships`, `auth_sessions`, `email_verification_tokens`, `password_reset_tokens`, `auth_audit_events`).
- **`0003_rbac_tables` (`apps/api/alembic/versions/0003_create_rbac_tables.py`)**: Introduces Enterprise RBAC, resource-level access policies, audit trails, and isolated platform administration (`permissions`, `roles`, `role_permissions`, `user_role_assignments`, `resource_access_policies`, `platform_*`, `rbac_audit_events`, `platform_audit_events`).
- **`0004_onboarding_tables` (`apps/api/alembic/versions/0004_create_onboarding_tables.py`)**: Adds company profile columns to `organizations` and introduces onboarding, workspace, invitation, knowledge source, and setup configuration tables:
  - `workspaces` (`Workspace`): Default workspace settings (`organization_id`-scoped without replacing organization tenancy).
  - `organization_onboardings` (`OrganizationOnboarding`): Resumable onboarding progress (`status`, `current_step`, `completed_steps`, `step_payloads`, optimistic lock `version`, timestamps).
  - `team_invitations` (`TeamInvitation`): Expiring, single-use team invitations storing SHA-256 `token_hash` with partial unique index `uq_team_invitations_org_email_pending` for `(organization_id, email) WHERE status = 'pending'`.
  - `knowledge_sources` (`KnowledgeSource`) & `knowledge_documents` (`KnowledgeDocument`): Traceable organization-scoped files/URLs/FAQs and extracted text chunks.
  - `ai_agent_configs`, `human_support_configs`, `widget_configs`: Persisted per-organization AI agent, human escalation, and chat widget customization configs.
- **`0005_dashboard_events` (`apps/api/alembic/versions/0005_create_dashboard_event_tables.py`)**: Adds additive telemetry and operational event logging tables:
  - `operational_events` (`OperationalEvent`): Organization-scoped business milestones (`event_type`, `category`, `action`, `outcome`, `description`, `actor_user_id`, `actor_name`, `metadata`, `created_at`).
  - `ai_execution_events` (`AIExecutionEvent`): Organization-scoped AI agent run logs (`provider`, `model`, `status`, `latency_ms`, `input_tokens`, `output_tokens`, `refusal_reason`, `escalation_reason`, `created_at`). Indexed by `(organization_id, created_at)` for sub-millisecond reporting bucket aggregations.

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
