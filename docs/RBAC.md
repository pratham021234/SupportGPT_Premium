# Enterprise Role-Based Access Control (RBAC) & Authorization

This document describes SupportGPT's multi-tenant RBAC engine, isolated Platform Super Admin domain, permission matrix, delegation safeguards, and frontend settings views introduced in Prompt 3.

---

## 1. User Categories & Tenant Separation

SupportGPT separates **organization-level tenant roles**, **external customers**, and **isolated platform administration**:

| Category                   | Slug / Domain                            | Summary                                                                                                                                                                                                                           |
| -------------------------- | ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Organization Owner**     | `owner` (Org System Role)                | Highest organization-scoped authority holding all 44 tenant permissions, including `billing.manage`, `security.manage`, `members.manage`, `roles.*`, and `audit_logs.read`.                                                       |
| **Organization Admin**     | `admin` (Org System Role)                | Manages workspace configuration, members, custom roles, and operational modules (43 org permissions; excludes `billing.manage`). Cannot modify/remove Owner assignments or create roles containing `billing.manage`.              |
| **Support Manager**        | `support_manager` (Org System Role)      | Oversees support teams, all conversations (`conversations.read_all`), ticket workflows, customers, knowledge reading, AI evaluations/approvals, and analytics.                                                                    |
| **Support Agent**          | `support_agent` (Org System Role)        | Handles customer conversations assigned directly (`conversations.read_assigned`, `conversations.reply`, `conversations.internal_note`, `conversations.close`), tickets, customer context, and playground usage.                   |
| **AI / Knowledge Manager** | `ai_knowledge_manager` (Org System Role) | Owns knowledge CRUD/publishing (`knowledge.*`), AI prompts (`ai.configure`), guardrails, evaluation suites, investigations, and action approvals.                                                                                 |
| **Analyst / Viewer**       | `analyst_viewer` (Org System Role)       | Read-only analytical access (`organization.read`, `members.read`, `roles.read`, `conversations.read_all`, `tickets.read`, `customers.read`, `knowledge.read`, `ai.evaluations.read`, `ai.investigations.read`, `analytics.read`). |
| **Customer / End User**    | External (`customers` domain)            | External portal/widget participants kept strictly separate from internal `organization_memberships`.                                                                                                                              |
| **Platform Super Admin**   | `super_admin` (`platform_*` domain)      | Isolated platform-level operator stored solely in `platform_roles`, `platform_permissions`, and `platform_role_assignments`. Holds zero implicit tenant RBAC roles and cannot be provisioned via organization APIs.               |

---

## 2. Multi-Organization & Multi-Role Architecture

- **No `users.role` column**: Users exist independently of organizations (`users` table).
- **Organization memberships (`organization_memberships`)**: A user may belong to multiple organizations with independent active/suspended statuses.
- **Multiple roles per membership (`user_role_assignments`)**: Each membership can hold multiple roles (system templates and/or custom roles scoped to that organization) enforced with unique constraint `(membership_id, role_id)`.
- **Verified Tenant Switching**: `get_current_auth` resolves the active `TenantContext` strictly from verified session and active `organization_memberships` records. Optional `X-Organization-Id` headers are accepted only when matching an active verified membership for the authenticated user (otherwise `403 AuthorizationError`).
- **Session Profile Exposure (`GET /api/v1/auth/me`)**: Returns safe `roles`, `role_names`, and `effective_permissions` per `OrganizationSummary`, plus isolated `is_platform_admin`, `platform_roles`, and `platform_permissions`.

---

## 3. Canonical Permission Registry (`apps/api/app/core/rbac.py`)

SupportGPT enforces **44 granular organization permissions** across **13 resource categories** plus **10 isolated platform permissions**:

1. **organization**: `organization.read`, `organization.update`, `organization.settings.manage`
2. **members**: `members.read`, `members.manage`
3. **roles**: `roles.read`, `roles.create`, `roles.update`, `roles.delete`, `roles.assign`
4. **conversations**: `conversations.read`, `conversations.read_all`, `conversations.read_assigned`, `conversations.assign`, `conversations.reply`, `conversations.internal_note`, `conversations.close`
5. **tickets**: `tickets.read`, `tickets.create`, `tickets.update`, `tickets.assign`, `tickets.delete`
6. **customers**: `customers.read`, `customers.export`
7. **knowledge**: `knowledge.read`, `knowledge.create`, `knowledge.update`, `knowledge.delete`, `knowledge.publish`
8. **ai**: `ai.configure`, `ai.playground.use`, `ai.guardrails.manage`, `ai.evaluations.read`, `ai.evaluations.run`, `ai.investigations.read`, `ai.actions.approve`
9. **analytics**: `analytics.read`, `analytics.export`
10. **integrations**: `integrations.read`, `integrations.manage`
11. **audit_logs**: `audit_logs.read`
12. **billing**: `billing.read`, `billing.manage`
13. **security**: `security.manage`

**Platform Permissions**: `platform.organizations.read`, `platform.organizations.manage`, `platform.users.read`, `platform.users.manage`, `platform.subscriptions.manage`, `platform.health.read`, `platform.ai_usage.read`, `platform.audit_logs.read`, `platform.settings.manage`, `platform.support_access.request`.

---

## 4. Security Invariants & Safeguards

1. **Default Deny**: Missing permission keys, inactive memberships, suspended workspaces, expired/revoked platform grants, or cross-tenant IDs always deny access.
2. **Permission Delegation Safeguard**: Actors can only create custom roles, update custom roles, or assign/unassign roles whose permission set is a strict subset of the actor's own effective organization permissions (`can_delegate_permissions`). Actors cannot add `platform.*` keys or permissions they lack (`billing.manage`), nor alter members holding higher-privilege roles.
3. **Immutable Global System Roles**: System role templates (`is_system=True, organization_id=NULL`) are seeded deterministically (`ensure_rbac_seeded` / migration `0003_rbac_tables`) and reject tenant `PATCH` or `DELETE` calls (`403 system_role_immutable`).
4. **Last Active Owner Protection**: Removing `"owner"` or suspending an active `"owner"` membership verifies remaining active owners (`>= 1`); violating this returns `409 Conflict` (`code="last_owner_protected"`).
5. **Resource-Level Policy Evaluation (`AuthorizationService.evaluate_resource_access`)**: Evaluates tenant boundaries, active `ResourceAccessPolicy` rules (explicit `deny` always wins over `allow` and role grants), and scoped conversation rules (`conversations.read_all` vs `conversations.read_assigned`).
6. **Cross-Tenant Isolation**: Organization RBAC queries filter strictly by verified `TenantContext.organization_id` and return `404` for foreign role/membership UUIDs to avoid tenant enumeration.
7. **Immutable Dual Audit Trails**: Organization mutations record `RbacAuditEvent` rows; platform grants record `PlatformAuditEvent` rows with mandatory justification.

---

## 5. Backend API & Frontend Settings UI

- **Backend Routers**:
  - Organization RBAC (`/api/v1/rbac`): `/permissions`, `/roles`, `/roles/{role_id}`, `/members`, `/members/{membership_id}/roles`, `/members/{membership_id}/status`, `/authorization/check`, `/policies`, `/audit-logs`.
  - Platform Domain (`/api/v1/platform`): `/permissions`, `/roles`, `/role-assignments`, `/audit-logs` (strictly requiring `platform.*` permissions).
  - All mutating endpoints enforce trusted `Origin`/`Referer` checks and double-submit `X-CSRF-Token` validation (`enforce_csrf_protection`).
- **Frontend Settings Views (`apps/web`)**:
  - [`/app/settings/team`](../apps/web/src/app/app/settings/team/page.tsx): Member list, status/search filters, multi-role assignment panel hiding/locking non-delegatable roles, member status toggle, honest single-owner empty state, and embedded reusable team invitation panel.
  - [`/app/settings/roles`](../apps/web/src/app/app/settings/roles/page.tsx): Protected system role templates, custom workspace roles, custom role builder limited to delegatable permissions, and safe deletion controls.
  - [`/app/settings/roles/[roleId]`](../apps/web/src/app/app/settings/roles/%5BroleId%5D/page.tsx): Grouped 13-category permission matrix with access-level badges, search/category filters, unsaved-change bar, and system-role read-only enforcement.
  - [`/app/onboarding/*`](ONBOARDING.md): Enforces granular permissions (`organization.update`, `organization.settings.manage`, `members.manage`, `roles.assign`, `knowledge.create`/`update`/`delete`, `ai.configure`, `integrations.read`), blocks `Support Agent` administrative access (`403`), keeps `Analyst / Viewer` read-only, and blocks granting `Organization Owner` or `Platform Super Admin` via invitations.
  - [`/app`](../apps/web/src/app/app/page.tsx): Enterprise Overview Dashboard filtering telemetry by effective RBAC permissions (e.g., scoping `team_workload` to self vs organization, gating audit feeds via `audit_logs.read`, and filtering navigation groups in `AppSidebar`).
  - [`/app/inbox` & `/app/customers`](INBOX.md): Adds additive permissions `conversations.create`, `conversations.reassign`, `conversations.resolve`, `conversations.reopen`, `conversations.manage_tags`, `customers.read_all`, and `customers.update`. Enforces resource-level agent scoping (`conversations.read_assigned` returns `404` outside assigned scope), isolates internal notes via `conversations.internal_note`, scopes SSE frames per event in `InboxRealtimeBroker.is_event_authorized`, and blocks Platform Super Admins without active tenant membership.
  - [`/app/tickets` & `/app/settings/sla*`](TICKETS.md): Adds additive permissions `tickets.read_all`, `tickets.read_assigned`, `tickets.reply`, `tickets.internal_note`, `tickets.resolve`, `tickets.close`, `tickets.reopen`, `tickets.export`, `sla.read`, `sla.manage`, `escalations.read`, and `escalations.manage`. `AuthorizationService` enforces identical resource-level isolation for `"tickets"` (`tickets.read_assigned` returns `404` for unassigned/foreign tickets), isolates ticket internal notes from non-permitted viewers, and restricts CSV export strictly to `tickets.export`.
  - [`/app/knowledge/*`](KNOWLEDGE_BASE.md): Adds granular permissions `knowledge.manage_sources`, `knowledge.upload`, `knowledge.reprocess`, `knowledge.manage_collections`, `knowledge.inspect_chunks`, `knowledge.search`, and `knowledge.manage_index`. `ai_knowledge_manager` holds full knowledge lifecycle permissions; `support_manager` can inspect chunks (`knowledge.inspect_chunks`) and run retrieval (`knowledge.search`); `support_agent` can search permitted collections (`knowledge.search`) without accessing `knowledge.inspect_chunks` or mutations; `analyst_viewer` remains read-only (`knowledge.read`). Restricted collections enforce `allowed_role_ids` and `ResourceAccessPolicy` checks before Qdrant vector filtering and citation verification.
  - [`/app/inbox` AI Assistant & Closure (`0009_conversation_ai_inbox`)](CONVERSATIONS.md): Adds `conversations.ai_suggest` and `conversations.ai_citations` alongside existing `conversations.close`. `owner`, `admin`, `support_manager`, and `support_agent` can generate, edit, insert, and rate AI reply drafts scoped strictly to permitted conversations (`conversations.read_all` vs `conversations.read_assigned`) and permitted knowledge collections (`knowledge.search`). `analyst_viewer` and `ai_knowledge_manager` receive `conversations.ai_citations` read visibility without `conversations.ai_suggest` generation/feedback mutation access.
  - [`/app/settings/widget` (`0010_customer_widget_runtime`)](CUSTOMER_WIDGET.md): Adds `widget.read` and `widget.manage`. `owner` and `admin` manage widget settings, allowed domains, and non-restricted collection bindings; `support_manager` holds read visibility (`widget.read`); unauthenticated website visitors access only signed-session `/api/v1/widget/*` endpoints isolated to their own `WidgetVisitorSession` without organization permissions.
  - [`/app/analytics` (`0011_enterprise_analytics`)](ANALYTICS.md): Adds granular `analytics.view`, `analytics.view_conversations`, `analytics.view_performance`, `analytics.view_sla`, `analytics.view_agents`, `analytics.view_tickets`, `analytics.view_ai`, and `analytics.view_knowledge`. `owner`, `admin`, and `support_manager` receive all section permissions plus `analytics.export`; `analyst_viewer` receives all analytics section view permissions without `analytics.export`; `ai_knowledge_manager` receives only `analytics.view`, `analytics.view_ai`, and `analytics.view_knowledge`; `support_agent` retains zero analytics permissions; `/api/v1/platform/analytics` requires `platform.health.read` + `platform.ai_usage.read`.


