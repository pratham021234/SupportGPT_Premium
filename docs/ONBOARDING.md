# Organization Onboarding, Team Invitations & Go-Live Wizard

This document describes SupportGPT's persisted 12-step organization onboarding workflow, secure team invitation system, knowledge ingestion foundation, AI/human/widget setup configs, and backend go-live readiness engine (Prompt 4).

---

## 1. Resumable Onboarding Architecture

- **Persistence Model (`organization_onboardings`)**: Scoped uniquely by `organization_id` with optimistic concurrency control (`version`), status (`not_started`, `in_progress`, `ready_for_review`, `completed`), stable step key (`current_step`), backend-verified `completed_steps`, `started_at`, `last_activity_at`, and `completed_at`.
- **Single Tenant Boundary**: `Organization` stays the sole tenant identity (`organizations.id`), extended with company profile metadata. A default `Workspace` (`workspaces`, linked via `organization_id`) stores workspace defaults without introducing a second tenancy domain.
- **No Frontend Bypass**: Step completion (`completed_steps`) and setup completion (`POST /api/v1/onboarding/complete`) are independently validated on the backend against real persisted records in PostgreSQL.

### Canonical Step Identifiers & Routes

| #   | Step Key               | Mandatory for Setup                                                | Route                            |
| --- | ---------------------- | ------------------------------------------------------------------ | -------------------------------- |
| 1   | `welcome`              | Yes                                                                | `/app/onboarding`                |
| 2   | `organization_profile` | Yes                                                                | `/app/onboarding/organization`   |
| 3   | `workspace_setup`      | Yes                                                                | `/app/onboarding/workspace`      |
| 4   | `team_invitations`     | Optional                                                           | `/app/onboarding/team`           |
| 5   | `team_structure`       | Optional (review)                                                  | `/app/onboarding/team-structure` |
| 6   | `knowledge_sources`    | Optional for draft setup; required for strict grounded live launch | `/app/onboarding/knowledge`      |
| 7   | `ai_setup`             | Yes                                                                | `/app/onboarding/ai-setup`       |
| 8   | `human_support`        | Yes                                                                | `/app/onboarding/human-support`  |
| 9   | `widget_customization` | Yes                                                                | `/app/onboarding/widget`         |
| 10  | `test_agent`           | Optional for draft setup; required for production go-live          | `/app/onboarding/test-agent`     |
| 11  | `install_prep`         | Optional (review)                                                  | `/app/onboarding/install`        |
| 12  | `go_live_review`       | Yes                                                                | `/app/onboarding/review`         |

---

## 2. Team Invitation Security (`team_invitations`)

- **Token Storage**: 256-bit cryptographically random URL-safe tokens generated via `generate_one_time_token()`; **only SHA-256 `token_hash` is persisted** (`raw_token` never saved to database, logs, or production API payloads).
- **Delegation Rules**:
  - Requires BOTH `members.manage` AND `roles.assign`.
  - Explicitly blocks granting `Organization Owner` (`owner`) or any `Platform Super Admin` roles through invitations.
  - Inviters can only assign roles whose permissions are a subset of their own effective permissions (`AuthorizationService.can_assign_role`).
- **State & Acceptance**:
  - Duplicate active pending invitations for `(organization_id, email)` are blocked at both service validation and partial unique index levels.
  - Resending rotates `token_hash` and invalidates prior links immediately.
  - Public inspection (`/api/v1/invitations/inspect`) exposes only organization name, invited role names, masked email, status, and expiration without leaking account existence.
  - Existing accounts must authenticate as the matching email before acceptance (`POST /api/v1/invitations/accept`); new users accept via `POST /api/v1/invitations/accept-new-user` with password policy compliance.
  - Emails reuse `AuthEmailService` (`aiosmtplib` SMTP when configured, honest `smtp_unconfigured` / `dev_outbox` reporting otherwise).

---

## 3. Knowledge Source Ingestion Foundations

- **Supported Types**: `pdf` (`pypdf`), `docx` (`python-docx`), `txt`, `markdown`, `csv`, public `website` URLs, and manual `faq` entries.
- **Security Controls**:
  - Strict file extension/MIME/signature checks, UTF-8 text checks, max upload limit (`KNOWLEDGE_MAX_FILE_SIZE_BYTES = 10 MB`), sanitized filenames, and UUID-named org-isolated storage paths preventing directory traversal.
  - **SSRF Mitigation (`app/services/url_security.py`)**: Blocks non-HTTP(S) schemes, credentials, `localhost`, internal hostnames, private/loopback/link-local/reserved IPs, and private DNS resolution outcomes.
  - Content SHA-256 deduplication prevents redundant active sources within the same organization.
- **Honest Ingestion Statuses**:
  - States: `pending`, `processing`, `indexed`, `failed`, `disabled`.
  - Uploaded/submitted sources stage parsed `knowledge_documents` chunks locally and check live **Redis/Celery** (`knowledge.ingest_source` on `rag` queue) and **Qdrant** readiness.
  - When Celery/Redis or Qdrant are unavailable, sources remain `pending` (or `failed` on manual retry) with explicit dependency errors—they are never fabricated as `indexed`.

---

## 4. AI Agent, Human Support, Widget & Readiness

- **AI Configuration (`ai_agent_configs`)**: Validates providers/models against implemented backend capabilities (`gemini`, `openai`, `anthropic` slots; live SDK adapter present for `gemini`, API keys remain strictly server-side). Defaults to `strict_grounded` responses.
- **Human Support (`human_support_configs`)**: Supports `ai_only`, `ai_with_human_handoff`, and `human_only`, surfaces real active `support_agent` / `support_manager` role counts, and records hours and escalation triggers.
- **Widget Customization (`widget_configs`)**: Validates hex brand colors, strips unsafe markup from display copy/suggestions, validates allowed domain patterns, generates public `wgt_*` key, and drives a real-time React preview.
- **Install Preparation (`GET /api/v1/onboarding/install`)**: Generates a configuration snippet using public workspace/widget keys only and explicitly reports `widget_runtime_status = "pending_implementation"` until the public widget runtime phase is built.
- **Go-Live Readiness (`GET /api/v1/onboarding/readiness`, `POST /api/v1/onboarding/complete`)**:
  - Separates `setup_checks` (mandatory persisted configuration) from `live_dependencies` (`knowledge_indexed`, `ai_provider_ready`, `test_agent_passed`, `widget_runtime_available`).
  - Setup completion requires all mandatory configuration checks (`409 onboarding_requirements_incomplete` otherwise), while `production_ready` remains `false` (`409 production_dependencies_not_ready` if `require_production_ready=true`) whenever external AI credentials, indexed vector sources, or public widget runtime dependencies are pending.

---

## 5. RBAC Permissions & Audit Trail

- Organization profile updates require `organization.update`.
- Workspace, human support, widget customization, and onboarding completion require `organization.settings.manage`.
- Invitations require `members.manage` + `roles.assign` (to create/resend) and `members.read` (to inspect).
- Knowledge source inspection/creation/retry-disable/deletion require `knowledge.read`, `knowledge.create`, `knowledge.update`, `knowledge.delete`.
- AI setup requires `ai.configure`; live test-agent accepts `ai.playground.use` or `ai.configure`.
- Support Agents are denied administrative onboarding access (`403`); Analysts remain strictly read-only.
- Profile updates, workspace updates, invitations (`created`, `resent`, `revoked`, `accepted`, `expired`), knowledge changes, AI/human/widget configs, and onboarding start/completion emit immutable `RbacAuditEvent` entries.
