"""Granular RBAC permission registry, system role templates, and platform domain definitions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from uuid import UUID, uuid5

_RBAC_NAMESPACE = UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")

AccessLevel = Literal["read", "write", "manage"]


def deterministic_rbac_id(kind: str, key: str) -> UUID:
    """Generate a stable UUIDv5 for seeded system roles and permissions."""
    return uuid5(_RBAC_NAMESPACE, f"supportgpt:{kind}:{key}")


@dataclass(frozen=True, slots=True)
class PermissionDefinition:
    key: str
    resource: str
    action: str
    access_level: AccessLevel
    description: str


@dataclass(frozen=True, slots=True)
class SystemRoleDefinition:
    slug: str
    name: str
    description: str
    permissions: frozenset[str]


@dataclass(frozen=True, slots=True)
class PlatformPermissionDefinition:
    key: str
    resource: str
    action: str
    description: str


@dataclass(frozen=True, slots=True)
class PlatformRoleDefinition:
    slug: str
    name: str
    description: str
    permissions: frozenset[str]


ORGANIZATION_PERMISSIONS: tuple[PermissionDefinition, ...] = (
    # Organization
    PermissionDefinition(
        "organization.read",
        "organization",
        "read",
        "read",
        "View organization profile and workspace overview.",
    ),
    PermissionDefinition(
        "organization.update",
        "organization",
        "update",
        "write",
        "Update organization display name and profile attributes.",
    ),
    PermissionDefinition(
        "organization.settings.manage",
        "organization",
        "settings.manage",
        "manage",
        "Manage workspace-wide operational policies and defaults.",
    ),
    # Members
    PermissionDefinition(
        "members.read",
        "members",
        "read",
        "read",
        "View organization members, statuses, and assigned roles.",
    ),
    PermissionDefinition(
        "members.manage",
        "members",
        "manage",
        "manage",
        "Manage member activation status and membership lifecycle.",
    ),
    # Roles
    PermissionDefinition(
        "roles.read",
        "roles",
        "read",
        "read",
        "Inspect system role templates, custom roles, and permission matrices.",
    ),
    PermissionDefinition(
        "roles.create",
        "roles",
        "create",
        "write",
        "Create new custom organization roles within delegatable permissions.",
    ),
    PermissionDefinition(
        "roles.update",
        "roles",
        "update",
        "write",
        "Modify custom organization role metadata and permission assignments.",
    ),
    PermissionDefinition(
        "roles.delete",
        "roles",
        "delete",
        "manage",
        "Delete unused custom organization roles.",
    ),
    PermissionDefinition(
        "roles.assign",
        "roles",
        "assign",
        "manage",
        "Assign and unassign delegatable roles for organization members.",
    ),
    # Conversations
    PermissionDefinition(
        "conversations.read",
        "conversations",
        "read",
        "read",
        "Access the organization conversation workspace.",
    ),
    PermissionDefinition(
        "conversations.read_all",
        "conversations",
        "read_all",
        "read",
        "Read all customer conversations across the organization.",
    ),
    PermissionDefinition(
        "conversations.read_assigned",
        "conversations",
        "read_assigned",
        "read",
        "Read conversations assigned directly to the actor or their team.",
    ),
    PermissionDefinition(
        "conversations.create",
        "conversations",
        "create",
        "write",
        "Create new customer support conversations.",
    ),
    PermissionDefinition(
        "conversations.assign",
        "conversations",
        "assign",
        "write",
        "Assign or claim unassigned customer conversations.",
    ),
    PermissionDefinition(
        "conversations.reassign",
        "conversations",
        "reassign",
        "write",
        "Reassign or unassign already-owned customer conversations.",
    ),
    PermissionDefinition(
        "conversations.reply",
        "conversations",
        "reply",
        "write",
        "Send customer-facing replies in permitted conversations.",
    ),
    PermissionDefinition(
        "conversations.internal_note",
        "conversations",
        "internal_note",
        "write",
        "Add internal team notes inside customer conversations.",
    ),
    PermissionDefinition(
        "conversations.resolve",
        "conversations",
        "resolve",
        "write",
        "Resolve and close customer conversations.",
    ),
    PermissionDefinition(
        "conversations.reopen",
        "conversations",
        "reopen",
        "write",
        "Reopen previously resolved conversations.",
    ),
    PermissionDefinition(
        "conversations.manage_tags",
        "conversations",
        "manage_tags",
        "write",
        "Create and apply workspace tags to customer conversations.",
    ),
    PermissionDefinition(
        "conversations.close",
        "conversations",
        "close",
        "write",
        "Close concluded customer conversations.",
    ),
    PermissionDefinition(
        "conversations.ai_suggest",
        "conversations",
        "ai_suggest",
        "write",
        "Generate, edit, and insert RAG-grounded AI reply drafts in conversations.",
    ),
    PermissionDefinition(
        "conversations.ai_citations",
        "conversations",
        "ai_citations",
        "read",
        "View verified knowledge citations and AI suggestion provenance in conversations.",
    ),
    # Tickets
    PermissionDefinition(
        "tickets.read",
        "tickets",
        "read",
        "read",
        "View support tickets, queues, and SLA status.",
    ),
    PermissionDefinition(
        "tickets.read_all",
        "tickets",
        "read_all",
        "read",
        "Read all support tickets across the organization.",
    ),
    PermissionDefinition(
        "tickets.read_assigned",
        "tickets",
        "read_assigned",
        "read",
        "Read support tickets assigned to or created by the actor.",
    ),
    PermissionDefinition(
        "tickets.create",
        "tickets",
        "create",
        "write",
        "Create new standalone or conversation-linked support tickets.",
    ),
    PermissionDefinition(
        "tickets.update",
        "tickets",
        "update",
        "write",
        "Update permitted ticket fields, priority, category, and links.",
    ),
    PermissionDefinition(
        "tickets.assign",
        "tickets",
        "assign",
        "write",
        "Assign and reassign ticket ownership across agents and teams.",
    ),
    PermissionDefinition(
        "tickets.reply",
        "tickets",
        "reply",
        "write",
        "Add customer-visible replies on permitted support tickets.",
    ),
    PermissionDefinition(
        "tickets.internal_note",
        "tickets",
        "internal_note",
        "write",
        "Add and view private internal team notes on support tickets.",
    ),
    PermissionDefinition(
        "tickets.resolve",
        "tickets",
        "resolve",
        "write",
        "Mark support tickets as resolved with resolution details.",
    ),
    PermissionDefinition(
        "tickets.close",
        "tickets",
        "close",
        "manage",
        "Close resolved support tickets permanently.",
    ),
    PermissionDefinition(
        "tickets.reopen",
        "tickets",
        "reopen",
        "write",
        "Reopen resolved or closed support tickets.",
    ),
    PermissionDefinition(
        "tickets.export",
        "tickets",
        "export",
        "manage",
        "Export organization support ticket records as CSV.",
    ),
    PermissionDefinition(
        "tickets.delete",
        "tickets",
        "delete",
        "manage",
        "Delete or permanently remove support tickets.",
    ),
    # SLA & Escalations
    PermissionDefinition(
        "sla.read",
        "sla",
        "read",
        "read",
        "View SLA policies, business-hours calendars, and ticket SLA clocks.",
    ),
    PermissionDefinition(
        "sla.manage",
        "sla",
        "manage",
        "manage",
        "Create and configure SLA policies, business hours, and holidays.",
    ),
    PermissionDefinition(
        "escalations.read",
        "escalations",
        "read",
        "read",
        "View SLA escalation rules and execution history.",
    ),
    PermissionDefinition(
        "escalations.manage",
        "escalations",
        "manage",
        "manage",
        "Create, toggle, and run SLA escalation rules.",
    ),
    # Customers
    PermissionDefinition(
        "customers.read",
        "customers",
        "read",
        "read",
        "View customer profiles linked to permitted conversations.",
    ),
    PermissionDefinition(
        "customers.read_all",
        "customers",
        "read_all",
        "read",
        "View the organization-wide customer CRM directory and all customer profiles.",
    ),
    PermissionDefinition(
        "customers.update",
        "customers",
        "update",
        "write",
        "Edit permitted customer profile attributes and contact metadata.",
    ),
    PermissionDefinition(
        "customers.export",
        "customers",
        "export",
        "manage",
        "Export customer directory records.",
    ),
    # Knowledge
    PermissionDefinition(
        "knowledge.read",
        "knowledge",
        "read",
        "read",
        "Inspect knowledge sources, collections, and indexed chunks.",
    ),
    PermissionDefinition(
        "knowledge.create",
        "knowledge",
        "create",
        "write",
        "Upload documents and register knowledge sources.",
    ),
    PermissionDefinition(
        "knowledge.update",
        "knowledge",
        "update",
        "write",
        "Edit knowledge documents, collections, and indexing metadata.",
    ),
    PermissionDefinition(
        "knowledge.delete",
        "knowledge",
        "delete",
        "manage",
        "Delete knowledge documents and collections.",
    ),
    PermissionDefinition(
        "knowledge.publish",
        "knowledge",
        "publish",
        "manage",
        "Publish knowledge revisions to active retrieval.",
    ),
    PermissionDefinition(
        "knowledge.manage_sources",
        "knowledge",
        "manage_sources",
        "manage",
        "Manage, update, and archive enterprise knowledge sources and documents.",
    ),
    PermissionDefinition(
        "knowledge.upload",
        "knowledge",
        "upload",
        "write",
        "Upload files, import public URLs, and create manual knowledge content.",
    ),
    PermissionDefinition(
        "knowledge.reprocess",
        "knowledge",
        "reprocess",
        "write",
        "Reprocess, re-chunk, and retry failed knowledge ingestion jobs.",
    ),
    PermissionDefinition(
        "knowledge.manage_collections",
        "knowledge",
        "manage_collections",
        "manage",
        "Create, edit, archive, and delete knowledge collections.",
    ),
    PermissionDefinition(
        "knowledge.inspect_chunks",
        "knowledge",
        "inspect_chunks",
        "read",
        "Inspect extracted text chunks, provenance metadata, and ingestion logs.",
    ),
    PermissionDefinition(
        "knowledge.search",
        "knowledge",
        "search",
        "read",
        "Execute semantic retrieval queries and inspect cited passages.",
    ),
    PermissionDefinition(
        "knowledge.manage_index",
        "knowledge",
        "manage_index",
        "manage",
        "Verify vector index readiness, trigger re-indexing, and purge stale vectors.",
    ),
    # AI
    PermissionDefinition(
        "ai.configure",
        "ai",
        "configure",
        "manage",
        "Configure AI agent prompts, providers, and behavior parameters.",
    ),
    PermissionDefinition(
        "ai.playground.use",
        "ai",
        "playground.use",
        "read",
        "Test retrieval queries and AI responses in the playground.",
    ),
    PermissionDefinition(
        "ai.guardrails.manage",
        "ai",
        "guardrails.manage",
        "manage",
        "Configure AI safety guardrails, confidence gates, and handoff rules.",
    ),
    PermissionDefinition(
        "ai.evaluations.read",
        "ai",
        "evaluations.read",
        "read",
        "View AI quality evaluation suites and benchmark runs.",
    ),
    PermissionDefinition(
        "ai.evaluations.run",
        "ai",
        "evaluations.run",
        "write",
        "Execute AI quality evaluation suites.",
    ),
    PermissionDefinition(
        "ai.investigations.read",
        "ai",
        "investigations.read",
        "read",
        "Inspect AI verification failures and retrieval provenance traces.",
    ),
    PermissionDefinition(
        "ai.actions.approve",
        "ai",
        "actions.approve",
        "manage",
        "Approve or reject pending AI-proposed customer actions.",
    ),
    # Analytics
    PermissionDefinition(
        "analytics.read",
        "analytics",
        "read",
        "read",
        "View operational analytics, SLA performance, and AI quality reports.",
    ),
    PermissionDefinition(
        "analytics.view",
        "analytics",
        "view",
        "read",
        "Access the Enterprise Analytics hub and permitted executive summaries.",
    ),
    PermissionDefinition(
        "analytics.view_conversations",
        "analytics",
        "view_conversations",
        "read",
        "View conversation volume, channel mix, tag, and priority analytics.",
    ),
    PermissionDefinition(
        "analytics.view_performance",
        "analytics",
        "view_performance",
        "read",
        "View response time, resolution speed, backlog, and reopen analytics.",
    ),
    PermissionDefinition(
        "analytics.view_sla",
        "analytics",
        "view_sla",
        "read",
        "View SLA compliance, breach trends, and escalation analytics.",
    ),
    PermissionDefinition(
        "analytics.view_agents",
        "analytics",
        "view_agents",
        "read",
        "View per-agent workload, assignments, and resolution performance analytics.",
    ),
    PermissionDefinition(
        "analytics.view_tickets",
        "analytics",
        "view_tickets",
        "read",
        "View ticket backlog, throughput, priority, and resolution analytics.",
    ),
    PermissionDefinition(
        "analytics.view_ai",
        "analytics",
        "view_ai",
        "read",
        "View AI adoption, draft acceptance, escalation, refusal, and failure analytics.",
    ),
    PermissionDefinition(
        "analytics.view_knowledge",
        "analytics",
        "view_knowledge",
        "read",
        "View knowledge indexing health, retrieval volume, and permitted gap analytics.",
    ),
    PermissionDefinition(
        "analytics.export",
        "analytics",
        "export",
        "manage",
        "Export operational analytics and report datasets.",
    ),
    # Integrations
    PermissionDefinition(
        "integrations.read",
        "integrations",
        "read",
        "read",
        "View connected workspace integrations and webhook endpoints.",
    ),
    PermissionDefinition(
        "integrations.manage",
        "integrations",
        "manage",
        "manage",
        "Configure integrations, API credentials, and webhook subscriptions.",
    ),
    # Audit Logs
    PermissionDefinition(
        "audit_logs.read",
        "audit_logs",
        "read",
        "read",
        "View immutable organization security and role-change audit logs.",
    ),
    # Billing
    PermissionDefinition(
        "billing.read",
        "billing",
        "read",
        "read",
        "View workspace subscription tier, billing summary, and usage.",
    ),
    PermissionDefinition(
        "billing.manage",
        "billing",
        "manage",
        "manage",
        "Manage workspace subscriptions, billing settings, and payment controls.",
    ),
    # Security
    PermissionDefinition(
        "security.manage",
        "security",
        "manage",
        "manage",
        "Manage workspace security controls, SSO, and access policies.",
    ),
    # Customer Support Widget
    PermissionDefinition(
        "widget.read",
        "widget",
        "read",
        "read",
        "View customer support widget configuration, allowed domains, and install snippet.",
    ),
    PermissionDefinition(
        "widget.manage",
        "widget",
        "manage",
        "manage",
        "Configure customer support widget branding, AI behavior, allowed domains, and status.",
    ),
)

PERMISSION_BY_KEY: dict[str, PermissionDefinition] = {p.key: p for p in ORGANIZATION_PERMISSIONS}
ALL_ORG_PERMISSION_KEYS: frozenset[str] = frozenset(PERMISSION_BY_KEY.keys())

OWNER_ROLE_SLUG = "owner"

SYSTEM_ROLE_TEMPLATES: tuple[SystemRoleDefinition, ...] = (
    SystemRoleDefinition(
        slug="owner",
        name="Organization Owner",
        description=(
            "Full administrative control over the organization, members, roles, security, "
            "integrations, and billing."
        ),
        permissions=ALL_ORG_PERMISSION_KEYS,
    ),
    SystemRoleDefinition(
        slug="admin",
        name="Organization Admin",
        description=(
            "Manages organization settings, memberships, delegatable roles, integrations, "
            "and operational workflows without billing mutation or platform access."
        ),
        permissions=ALL_ORG_PERMISSION_KEYS - frozenset({"billing.manage"}),
    ),
    SystemRoleDefinition(
        slug="support_manager",
        name="Support Manager",
        description=(
            "Oversees support teams, conversation assignments, ticket workflows, SLAs, "
            "and operational analytics."
        ),
        permissions=frozenset(
            {
                "organization.read",
                "members.read",
                "roles.read",
                "conversations.read",
                "conversations.read_all",
                "conversations.read_assigned",
                "conversations.create",
                "conversations.assign",
                "conversations.reassign",
                "conversations.reply",
                "conversations.internal_note",
                "conversations.resolve",
                "conversations.reopen",
                "conversations.manage_tags",
                "conversations.close",
                "conversations.ai_suggest",
                "conversations.ai_citations",
                "tickets.read",
                "tickets.read_all",
                "tickets.read_assigned",
                "tickets.create",
                "tickets.update",
                "tickets.assign",
                "tickets.reply",
                "tickets.internal_note",
                "tickets.resolve",
                "tickets.close",
                "tickets.reopen",
                "tickets.export",
                "sla.read",
                "sla.manage",
                "escalations.read",
                "escalations.manage",
                "customers.read",
                "customers.read_all",
                "customers.update",
                "knowledge.read",
                "knowledge.inspect_chunks",
                "knowledge.search",
                "ai.playground.use",
                "ai.evaluations.read",
                "analytics.read",
                "analytics.view",
                "analytics.view_conversations",
                "analytics.view_performance",
                "analytics.view_sla",
                "analytics.view_agents",
                "analytics.view_tickets",
                "analytics.view_ai",
                "analytics.view_knowledge",
                "analytics.export",
                "widget.read",
            }
        ),
    ),
    SystemRoleDefinition(
        slug="support_agent",
        name="Support Agent",
        description=(
            "Handles assigned customer conversations, internal notes, ticket updates, and "
            "approved AI assistance within permitted queues."
        ),
        permissions=frozenset(
            {
                "organization.read",
                "conversations.read",
                "conversations.read_assigned",
                "conversations.create",
                "conversations.reply",
                "conversations.internal_note",
                "conversations.resolve",
                "conversations.reopen",
                "conversations.manage_tags",
                "conversations.close",
                "conversations.ai_suggest",
                "conversations.ai_citations",
                "tickets.read",
                "tickets.read_assigned",
                "tickets.create",
                "tickets.update",
                "tickets.reply",
                "tickets.internal_note",
                "tickets.resolve",
                "tickets.reopen",
                "customers.read",
                "customers.update",
                "knowledge.read",
                "knowledge.search",
                "ai.playground.use",
            }
        ),
    ),
    SystemRoleDefinition(
        slug="ai_knowledge_manager",
        name="AI / Knowledge Manager",
        description=(
            "Maintains knowledge bases, retrieval quality, AI configurations, guardrails, "
            "evaluations, and failure investigations."
        ),
        permissions=frozenset(
            {
                "organization.read",
                "knowledge.read",
                "knowledge.create",
                "knowledge.update",
                "knowledge.delete",
                "knowledge.publish",
                "knowledge.manage_sources",
                "knowledge.upload",
                "knowledge.reprocess",
                "knowledge.manage_collections",
                "knowledge.inspect_chunks",
                "knowledge.search",
                "knowledge.manage_index",
                "conversations.ai_citations",
                "ai.configure",
                "ai.playground.use",
                "ai.guardrails.manage",
                "ai.evaluations.read",
                "ai.evaluations.run",
                "ai.investigations.read",
                "ai.actions.approve",
                "analytics.read",
                "analytics.view",
                "analytics.view_ai",
                "analytics.view_knowledge",
            }
        ),
    ),
    SystemRoleDefinition(
        slug="analyst_viewer",
        name="Analyst / Viewer",
        description=(
            "Read-only visibility across permitted operational reports, conversations, "
            "tickets, and AI quality metrics."
        ),
        permissions=frozenset(
            {
                "organization.read",
                "members.read",
                "roles.read",
                "conversations.read",
                "conversations.read_all",
                "conversations.ai_citations",
                "tickets.read",
                "tickets.read_all",
                "sla.read",
                "escalations.read",
                "customers.read",
                "customers.read_all",
                "knowledge.read",
                "ai.evaluations.read",
                "ai.investigations.read",
                "analytics.read",
                "analytics.view",
                "analytics.view_conversations",
                "analytics.view_performance",
                "analytics.view_sla",
                "analytics.view_agents",
                "analytics.view_tickets",
                "analytics.view_ai",
                "analytics.view_knowledge",
            }
        ),
    ),
)

SYSTEM_ROLE_BY_SLUG: dict[str, SystemRoleDefinition] = {
    role.slug: role for role in SYSTEM_ROLE_TEMPLATES
}

PLATFORM_PERMISSIONS: tuple[PlatformPermissionDefinition, ...] = (
    PlatformPermissionDefinition(
        "platform.organizations.read",
        "platform.organizations",
        "read",
        "View tenant organizations across the SupportGPT platform.",
    ),
    PlatformPermissionDefinition(
        "platform.organizations.manage",
        "platform.organizations",
        "manage",
        "Manage tenant organization lifecycle and status.",
    ),
    PlatformPermissionDefinition(
        "platform.users.read",
        "platform.users",
        "read",
        "Inspect platform-wide user accounts and platform roles.",
    ),
    PlatformPermissionDefinition(
        "platform.users.manage",
        "platform.users",
        "manage",
        "Provision platform roles and manage platform user status.",
    ),
    PlatformPermissionDefinition(
        "platform.subscriptions.manage",
        "platform.subscriptions",
        "manage",
        "Oversee platform subscription plans and quota overrides.",
    ),
    PlatformPermissionDefinition(
        "platform.health.read",
        "platform.health",
        "read",
        "Monitor platform-wide service health and queue telemetry.",
    ),
    PlatformPermissionDefinition(
        "platform.ai_usage.read",
        "platform.ai_usage",
        "read",
        "Monitor AI provider usage and error rates across tenants.",
    ),
    PlatformPermissionDefinition(
        "platform.audit_logs.read",
        "platform.audit_logs",
        "read",
        "Inspect system-wide platform authorization and support access audits.",
    ),
    PlatformPermissionDefinition(
        "platform.settings.manage",
        "platform.settings",
        "manage",
        "Manage global platform runtime configuration.",
    ),
    PlatformPermissionDefinition(
        "platform.support_access.request",
        "platform.support_access",
        "request",
        "Execute audited, time-scoped platform support access workflows.",
    ),
)

ALL_PLATFORM_PERMISSION_KEYS: frozenset[str] = frozenset(p.key for p in PLATFORM_PERMISSIONS)

PLATFORM_ROLE_TEMPLATES: tuple[PlatformRoleDefinition, ...] = (
    PlatformRoleDefinition(
        slug="super_admin",
        name="Platform Super Admin",
        description=(
            "Isolated platform-level administrative role governing infrastructure health, "
            "tenant oversight, platform users, and audited support access."
        ),
        permissions=ALL_PLATFORM_PERMISSION_KEYS,
    ),
)
