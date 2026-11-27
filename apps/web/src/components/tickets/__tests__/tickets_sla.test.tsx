import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ConversationActionsPanel } from "@/components/inbox/conversation-actions-panel";
import { AppShell } from "@/components/shell/app-shell";
import { EscalationsView } from "@/components/sla/escalations-view";
import { SlaCalendarsView } from "@/components/sla/sla-calendars-view";
import { SlaPoliciesView } from "@/components/sla/sla-policies-view";
import { TicketDetailView } from "@/components/tickets/ticket-detail-view";
import { TicketsWorkspace } from "@/components/tickets/tickets-workspace";
import { apiClient } from "@/lib/api-client";
import * as authProvider from "@/providers/auth-provider";
import type { UserProfile } from "@/types/auth";
import type { ConversationSummary } from "@/types/inbox";
import type { TicketDetailResponse, TicketFiltersMetadataResponse, TicketSummary } from "@/types/tickets";

const mockPush = vi.fn();
let currentPathname = "/app/tickets";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: vi.fn(),
    refresh: vi.fn(),
  }),
  usePathname: () => currentPathname,
  useSearchParams: () => new URLSearchParams(),
}));

function makeUser(permissions: string[]): UserProfile {
  return {
    id: "user-1",
    full_name: "Maya Lin",
    email: "maya@acme.example",
    is_email_verified: true,
    status: "active",
    memberships: [
      {
        id: "org-1",
        name: "Acme Support",
        slug: "acme-support",
        role: "support_manager",
        roles: ["support_manager"],
        role_names: ["Support Manager"],
        effective_permissions: permissions,
        status: "active",
        is_default: true,
      },
    ],
    current_organization: {
      id: "org-1",
      name: "Acme Support",
      slug: "acme-support",
      role: "support_manager",
      roles: ["support_manager"],
      role_names: ["Support Manager"],
      effective_permissions: permissions,
      status: "active",
      is_default: true,
    },
  };
}

const SAMPLE_TICKET: TicketSummary = {
  id: "tkt-1",
  organization_id: "org-1",
  reference_code: "TKT-000001",
  sequence_number: 1,
  subject: "SAML assertion clock skew failure",
  description: "Customers in EU region receive InvalidAssertion errors.",
  status: "open",
  priority: "high",
  category: "auth",
  subcategory: "sso",
  source: "workspace",
  customer: {
    id: "cust-1",
    display_name: "Elena Vance",
    email: "elena@northstar.example",
    phone: "+1-555-0101",
    company_name: "Northstar Logistics",
    status: "active",
    is_anonymous: false,
  },
  primary_conversation_id: null,
  assigned_user: { id: "user-1", full_name: "Maya Lin", email: "maya@acme.example" },
  assigned_role: null,
  created_by_user: { id: "user-1", full_name: "Maya Lin", email: "maya@acme.example" },
  resolution_summary: null,
  resolution_code: null,
  first_response_at: null,
  resolved_at: null,
  closed_at: null,
  reopened_at: null,
  reopen_count: 0,
  sla_summary_state: "warning",
  next_sla_due_at: "2026-11-28T10:00:00Z",
  version: 2,
  created_at: "2026-11-27T08:00:00Z",
  updated_at: "2026-11-27T09:00:00Z",
};

const SAMPLE_FILTERS: TicketFiltersMetadataResponse = {
  statuses: ["new", "open", "pending", "on_hold", "resolved", "closed"],
  priorities: ["low", "medium", "high", "urgent"],
  sla_states: ["active", "warning", "breached", "paused", "met"],
  sources: ["workspace", "conversation", "api", "manual"],
  categories: ["auth", "billing"],
  assignable_agents: [{ id: "user-1", full_name: "Maya Lin", email: "maya@acme.example" }],
  assignable_roles: [{ id: "role-1", name: "Support Agent", slug: "support_agent" }],
};

function makeTicketDetail(canReply = true, canInternal = true): TicketDetailResponse {
  return {
    ticket: SAMPLE_TICKET,
    sla_executions: [
      {
        id: "sla-1",
        ticket_id: "tkt-1",
        clock_type: "first_response",
        cycle_number: 1,
        policy_id: "pol-1",
        policy_name: "Enterprise High SLA",
        policy_version: 1,
        calendar_id: "cal-1",
        calendar_timezone: "America/New_York",
        timing_mode: "business_hours",
        target_minutes: 60,
        warning_threshold_percent: 80,
        pause_on_pending: true,
        pause_on_on_hold: true,
        reopen_sla_mode: "restart_resolution",
        started_at: "2026-11-27T08:00:00Z",
        warning_at: "2026-11-27T08:48:00Z",
        calculated_due_at: "2026-11-27T09:00:00Z",
        completed_at: null,
        paused_at: null,
        total_paused_seconds: 0,
        warning_triggered_at: "2026-11-27T08:49:00Z",
        breached_at: null,
        state: "warning",
        recalculation_history: [],
        version: 1,
      },
    ],
    linked_conversations: [],
    comments: [
      {
        id: "cmt-1",
        ticket_id: "tkt-1",
        comment_sequence: 1,
        author_type: "agent",
        author_user: { id: "user-1", full_name: "Maya Lin", email: "maya@acme.example" },
        author_customer_id: null,
        author_customer_name: null,
        body: "Investigating IdP metadata sync.",
        visibility: "public",
        delivery_status: "unavailable_no_channel",
        delivery_detail: "No operational outbound conversation channel is linked to this ticket.",
        counts_for_first_response: true,
        linked_conversation_id: null,
        idempotency_key: null,
        created_at: "2026-11-27T08:15:00Z",
      },
    ],
    comments_total: 1,
    comments_has_more: false,
    assignment_history: [],
    events: [
      {
        id: "ev-1",
        ticket_id: "tkt-1",
        event_type: "ticket.created",
        actor_type: "user",
        actor_user: { id: "user-1", full_name: "Maya Lin", email: "maya@acme.example" },
        summary: "Created ticket TKT-000001 (high priority).",
        event_metadata: {},
        created_at: "2026-11-27T08:00:00Z",
      },
    ],
    permissions: {
      can_update: canReply,
      can_assign: canReply,
      can_reply: canReply,
      can_internal_note: canInternal,
      can_resolve: canReply,
      can_close: canReply,
      can_reopen: canReply,
      can_export: canReply,
    },
  };
}

describe("Prompt 7: Tickets Workspace, SLA Policies, Calendars & Escalations", () => {
  const fullPerms = [
    "tickets.read_all",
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
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    currentPathname = "/app/tickets";
    const user = makeUser(fullPerms);
    vi.spyOn(authProvider, "useAuth").mockReturnValue({
      user,
      status: "authenticated",
      reloadUser: vi.fn().mockResolvedValue(user),
      setAuthenticatedUser: vi.fn(),
      clearAuth: vi.fn(),
      signOut: vi.fn().mockResolvedValue(undefined),
      switchOrganization: vi.fn().mockResolvedValue(user),
    });
  });

  it("activates Tickets and SLA navigation items and breadcrumbs respecting RBAC", () => {
    currentPathname = "/app/settings/sla/escalations";
    render(
      <AppShell>
        <div>SLA Inner</div>
      </AppShell>,
    );
    expect(screen.getByRole("link", { name: "Tickets" })).toHaveAttribute("href", "/app/tickets");
    expect(screen.getByRole("link", { name: "SLA & Escalations" })).toHaveAttribute(
      "href",
      "/app/settings/sla",
    );
    expect(screen.getByText("Escalation Rules")).toBeInTheDocument();
  });

  it("renders TicketsWorkspace with queues, RBAC-gated export button, and ticket rows", async () => {
    vi.spyOn(apiClient, "fetchTicketQueues").mockResolvedValue({
      queues: [
        { key: "all", label: "All Tickets", count: 1 },
        { key: "sla_at_risk", label: "SLA Warning", count: 1 },
      ],
    });
    vi.spyOn(apiClient, "fetchTicketFilters").mockResolvedValue(SAMPLE_FILTERS);
    vi.spyOn(apiClient, "fetchTickets").mockResolvedValue({
      items: [SAMPLE_TICKET],
      total: 1,
      limit: 20,
      offset: 0,
      has_more: false,
    });

    const { rerender } = render(<TicketsWorkspace />);
    await waitFor(() => {
      expect(screen.getByText("TKT-000001")).toBeInTheDocument();
    });
    expect(screen.getByRole("link", { name: /export csv/i })).toBeInTheDocument();

    // Without tickets.export -> Export CSV hidden
    const limitedUser = makeUser(["tickets.read_assigned"]);
    vi.spyOn(authProvider, "useAuth").mockReturnValue({
      user: limitedUser,
      status: "authenticated",
      reloadUser: vi.fn().mockResolvedValue(limitedUser),
      setAuthenticatedUser: vi.fn(),
      clearAuth: vi.fn(),
      signOut: vi.fn().mockResolvedValue(undefined),
      switchOrganization: vi.fn().mockResolvedValue(limitedUser),
    });
    rerender(<TicketsWorkspace />);
    expect(screen.queryByRole("link", { name: /export csv/i })).not.toBeInTheDocument();
  });

  it("renders TicketDetailView with honest delivery state, SLA countdowns, and note composer", async () => {
    vi.spyOn(apiClient, "fetchTicketDetail").mockResolvedValue(makeTicketDetail(true, true));
    vi.spyOn(apiClient, "fetchTicketFilters").mockResolvedValue(SAMPLE_FILTERS);
    vi.spyOn(apiClient, "fetchCustomerConversations").mockResolvedValue({
      items: [],
      total: 0,
      limit: 25,
      offset: 0,
      has_more: false,
    });
    const noteSpy = vi.spyOn(apiClient, "postTicketInternalNote").mockResolvedValue({
      id: "cmt-2",
      ticket_id: "tkt-1",
      comment_sequence: 2,
      author_type: "agent",
      author_user: { id: "user-1", full_name: "Maya Lin", email: "maya@acme.example" },
      author_customer_id: null,
      author_customer_name: null,
      body: "Internal check complete.",
      visibility: "internal",
      delivery_status: "internal_only",
      delivery_detail: "Internal agent note; never sent externally.",
      counts_for_first_response: false,
      linked_conversation_id: null,
      idempotency_key: null,
      created_at: "2026-11-27T09:05:00Z",
    });

    const actor = userEvent.setup({ delay: null });
    render(<TicketDetailView ticketId="tkt-1" />);

    await waitFor(() => {
      expect(screen.getByText(/Enterprise High SLA \(v1\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Delivery: unavailable_no_channel/i)).toBeInTheDocument();

    await actor.click(screen.getByRole("button", { name: /internal note/i }));
    await actor.type(
      screen.getByPlaceholderText(/private team note/i),
      "Internal check complete.",
    );
    await actor.click(screen.getByRole("button", { name: /save internal note/i }));

    await waitFor(() => {
      expect(noteSpy).toHaveBeenCalledWith("tkt-1", { body: "Internal check complete." });
    });
    cleanup();
  });

  it("supports Create Ticket directly from Inbox ConversationActionsPanel", async () => {
    const conv: ConversationSummary = {
      id: "conv-1",
      organization_id: "org-1",
      reference_code: "CONV-0001",
      sequence_number: 1,
      subject: "OAuth callback loop",
      channel: "workspace_inbox",
      status: "open",
      priority: "high",
      customer: SAMPLE_TICKET.customer,
      assigned_user: null,
      assigned_role: null,
      tags: [],
      last_message_at: "2026-11-27T08:00:00Z",
      last_message_preview: "Customer hits redirect loop.",
      first_customer_message_at: "2026-11-27T08:00:00Z",
      first_human_response_at: null,
      resolved_at: null,
      reopened_at: null,
      is_escalated: false,
      escalation_reason: null,
      human_participated: false,
      ai_participated: false,
      resolution_type: null,
      version: 1,
      created_at: "2026-11-27T08:00:00Z",
      updated_at: "2026-11-27T08:00:00Z",
    };

    vi.spyOn(apiClient, "fetchConversationLinkedTickets").mockResolvedValue([]);
    const createSpy = vi.spyOn(apiClient, "createTicketFromConversation").mockResolvedValue(
      makeTicketDetail(),
    );

    const actor = userEvent.setup({ delay: null });
    render(
      <ConversationActionsPanel
        conversation={conv}
        permissions={{
          can_reply: true,
          can_internal_note: true,
          can_assign: true,
          can_reassign: true,
          can_resolve: true,
          can_reopen: true,
          can_manage_tags: true,
          can_update_customer: true,
        }}
        assignmentHistory={[]}
        filtersMeta={null}
        onUpdateStatusOrPriority={vi.fn()}
        onResolve={vi.fn()}
        onReopen={vi.fn()}
        onAssign={vi.fn()}
        onUnassign={vi.fn()}
        onEscalate={vi.fn()}
        onApplyTag={vi.fn()}
        onRemoveTag={vi.fn()}
        onCreateTag={vi.fn()}
      />,
    );

    await actor.click(screen.getByRole("button", { name: /create ticket/i }));
    await waitFor(() => {
      expect(screen.getByText(/create ticket from conv-0001/i)).toBeInTheDocument();
    });
    await actor.click(screen.getAllByRole("button", { name: /create ticket/i }).at(-1)!);

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalled();
    });
    expect(screen.getByText("TKT-000001")).toBeInTheDocument();
  });

  it("renders SLA policies simulator, calendars, and honest escalation runtime state", async () => {
    vi.spyOn(apiClient, "fetchSlaPolicies").mockResolvedValue({ items: [] });
    vi.spyOn(apiClient, "fetchSlaCalendars").mockResolvedValue({ items: [] });
    const simSpy = vi.spyOn(apiClient, "previewSlaDeadlines").mockResolvedValue({
      matched_policy_id: null,
      matched_policy_name: "High Priority SLA",
      calendar_id: null,
      calendar_timezone: "UTC",
      timing_mode: "calendar_hours",
      started_at: "2026-11-27T10:00:00Z",
      first_response_warning_at: "2026-11-27T10:24:00Z",
      first_response_due_at: "2026-11-27T10:30:00Z",
      resolution_warning_at: "2026-11-27T11:36:00Z",
      resolution_due_at: "2026-11-27T12:00:00Z",
    });

    const actor = userEvent.setup({ delay: null });
    render(<SlaPoliciesView />);
    await actor.click(screen.getByRole("button", { name: /simulate deadlines/i }));
    await waitFor(() => {
      expect(simSpy).toHaveBeenCalled();
    });
    expect(screen.getByText(/matched: high priority sla/i)).toBeInTheDocument();
    cleanup();

    vi.spyOn(apiClient, "fetchEscalationRules").mockResolvedValue({ items: [] });
    vi.spyOn(apiClient, "fetchEscalationExecutions").mockResolvedValue({
      items: [],
      total: 0,
      limit: 30,
      offset: 0,
      has_more: false,
    });
    vi.spyOn(apiClient, "fetchSlaRuntimeStatus").mockResolvedValue({
      redis_status: "unavailable",
      celery_broker_configured: true,
      celery_workers_online: null,
      worker_status: "unavailable",
      beat_schedule_interval_seconds: 60,
      notification_provider_configured: false,
      detail: "Redis broker is unreachable in test environment.",
    });

    render(<EscalationsView />);
    await waitFor(() => {
      expect(screen.getByText(/worker: unavailable/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/external notifier: not configured/i)).toBeInTheDocument();

    render(<SlaCalendarsView />);
    await waitFor(() => {
      expect(screen.getByText(/no custom business calendars/i)).toBeInTheDocument();
    });
  });
});
