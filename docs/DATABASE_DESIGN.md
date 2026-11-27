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

## Prompt 6 Additive Schema (`0006_inbox_crm_tables`)

Adds multi-tenant CRM and Support Inbox persistence on top of `0005_dashboard_events`:

- `customers` (with partial unique indexes `uq_customers_org_email_active` and `uq_customers_org_external_id_active` where `archived_at IS NULL`)
- `conversation_sequences` (atomic per-organization `CONV-XXXX` numbering)
- `conversations` (with `uq_conversations_org_ref_code` and `uq_conversations_org_channel_ext_thread`)
- `conversation_messages` (with unique `(conversation_id, message_sequence)` and idempotency partial indexes)
- `conversation_assignment_history`, `conversation_tags`, `conversation_tag_links`, `customer_activity_events`
- Additive RBAC permission seeding (`conversations.create/reassign/resolve/reopen/manage_tags`, `customers.read_all/update`) via `INSERT ... ON CONFLICT DO NOTHING`.

## Prompt 7 Additive Schema (`0007_tickets_sla_escalations`)

Adds enterprise ticket management, timezone business calendars, SLA execution ledgers, and escalation automation on top of `0006_inbox_crm_tables`:

- `business_hours_calendars` & `calendar_holidays` (IANA timezone weekly schedules + closure/override holidays)
- `sla_policies` (versioned specificity matching, FRT/resolution targets, pause & reopen configuration)
- `ticket_sequences` & `tickets` (atomic `TKT-000001` sequences, partial idempotency unique index `uq_tickets_org_idempotency`, lifecycle/resolution/reopen timestamps)
- `ticket_conversation_links`, `ticket_comments`, `ticket_assignment_history`, `ticket_events`
- `sla_execution_records` (unique `(ticket_id, clock_type, cycle_number)` immutable cycle clock tracking)
- `escalation_rules` & `escalation_executions` (unique `uq_escalation_exec_org_rule_sla` preventing concurrent duplicates and tracking bounded retry schedules)
- Additive RBAC permission seeding (`tickets.read_all/read_assigned/reply/internal_note/resolve/close/reopen/export`, `sla.read/manage`, `escalations.read/manage`).

## Prompt 8 Additive Schema (`0008_enterprise_knowledge_rag`)

Extends knowledge ingestion and adds vector/RAG governance tables on top of `0007_tickets_sla_escalations`:

- `knowledge_collections`: Tenant folders with `visibility` (`workspace` | `restricted`), `allowed_role_ids` JSON ACLs, and soft archival.
- `knowledge_sources` (extended additively) & `knowledge_documents` (extended additively with `collection_id`, `extracted_text_path`, `processing_state`, `indexing_state`, `embedding_model`, `embedding_dimensions`, `embedding_version`, `document_version`, `is_current`, `deleted_at`, `last_indexed_at`).
- `knowledge_chunks`: Ordered chunk rows with unique `(organization_id, stable_chunk_id)` UUIDv5 keys, `content_checksum`, `token_count`, `page_number`, `section_heading`, `location_metadata`, and `indexing_state`.
- `knowledge_ingestion_jobs`: Per-attempt stage ledger (`attempt_number`, `stage`, `status`, `duration_ms`, `error_code`, `safe_error_message`, `retry_count`, `worker_task_id`).
- `knowledge_retrieval_logs`: Retrieval playground and search gap audit logs (`query_text`, filters, `result_count`, `top_score`, `insufficient_evidence`).
- Additive RBAC permissions (`knowledge.manage_sources`, `knowledge.upload`, `knowledge.reprocess`, `knowledge.manage_collections`, `knowledge.inspect_chunks`, `knowledge.search`, `knowledge.manage_index`).

## Prompt 9 Additive Schema (`0009_conversation_ai_inbox`)

Adds per-user unread cursor tracking, persisted AI reply drafts, and AI assistant permissions on top of `0008_enterprise_knowledge_rag`:

- `conversation_read_states`: Unique `(conversation_id, user_id)` cursor tracking `last_read_sequence` and `last_read_at` for unread conversation badge counts.
- `conversation_ai_drafts`: Persisted draft lifecycle (`style`, `status`, `suggested_reply`, `edited_reply`, `provider`, `model_name`, `retrieval_log_id`, verified `citations_json`, `retrieved_chunk_ids`, `latency_ms`, `feedback`, `feedback_note`, `inserted_at`, `sent_message_id`, `edited_before_send`) with FK links to conversations, messages, and users.
- Additive RBAC permissions (`conversations.ai_suggest`, `conversations.ai_citations`) seeded via `INSERT ... ON CONFLICT DO NOTHING` alongside existing `conversations.close`.

## Prompt 10 Additive Schema (`0010_customer_widget_runtime`)

Extends organization widget configuration and adds signed anonymous visitor session tracking on top of `0009_conversation_ai_inbox`:

- `widget_configs` (extended additively with `brand_name`, `welcome_message`, `company_logo_url`, `ai_enabled`, `human_handoff_enabled`, `ticket_escalation_enabled`, `offline_message`, `business_hours_calendar_id` FK -> `business_hours_calendars.id`, `enforce_business_hours`, `selected_collection_ids`, `collect_visitor_name`, `collect_visitor_email`, `require_visitor_email`, and optimistic lock `version`)
- `widget_visitor_sessions`: Organization- and widget-scoped visitor identity ledger (`public_visitor_id`, unique `token_hash`, `token_version`, `status`, `customer_id`, `last_conversation_id`, `origin_domain`, `visitor_name`, `visitor_email`, masked `ip_prefix`, `user_agent`, `expires_at`, `last_seen_at`, `revoked_at`)
- Additive RBAC permissions (`widget.read`, `widget.manage`) seeded idempotently for system roles (`owner`, `admin`, and `widget.read` on `support_manager`).

## Prompt 11 Additive Schema (`0011_enterprise_analytics`)

Adds analytics reporting column support, composite time-window indexes, and granular analytics RBAC permissions on top of `0010_customer_widget_runtime`:

- `conversations`: adds `reopen_count` (`INTEGER NOT NULL DEFAULT 0`, incremented cleanly across inbox/widget reopen paths) and composite indexes (`ix_conversations_org_created`, `ix_conversations_org_resolved_at`, `ix_conversations_org_reopened_at`).
- Composite windowing indexes added across `conversation_ai_drafts` (`ix_conv_ai_drafts_org_status_created`), `tickets` (`ix_tickets_org_created`, `ix_tickets_org_resolved_at`), `sla_execution_records` (`ix_sla_exec_org_breached_at`), `ai_execution_events` (`ix_ai_execution_events_org_context_created`), and `knowledge_retrieval_logs` (`ix_knowledge_retrieval_org_created`).
- Additive RBAC permissions (`analytics.view`, `analytics.view_conversations`, `analytics.view_performance`, `analytics.view_sla`, `analytics.view_agents`, `analytics.view_tickets`, `analytics.view_ai`, `analytics.view_knowledge`) seeded idempotently via `INSERT ... ON CONFLICT DO NOTHING` and bound to `owner`, `admin`, `support_manager`, `analyst_viewer`, and `ai_knowledge_manager` (limited to `view`, `view_ai`, `view_knowledge`).


