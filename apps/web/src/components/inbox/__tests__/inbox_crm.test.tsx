import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CustomersDirectoryView } from "@/components/customers/customers-directory-view";
import { CustomerProfileView } from "@/components/customers/customer-profile-view";
import { InboxWorkspace } from "@/components/inbox/inbox-workspace";
import { AppBreadcrumbs } from "@/components/shell/app-breadcrumbs";
import { AppShell } from "@/components/shell/app-shell";
import { apiClient } from "@/lib/api-client";
import * as authProvider from "@/providers/auth-provider";
import type { UserProfile } from "@/types/auth";
import type {
  ConversationDetailResponse,
  ConversationFiltersMetadataResponse,
  ConversationListResponse,
  ConversationQueuesResponse,
  CustomerActivityListResponse,
  CustomerListResponse,
  CustomerSummary,
} from "@/types/inbox";

const mockPush = vi.fn();
const mockReplace = vi.fn();
let currentPathname = "/app/inbox";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: mockReplace,
    refresh: vi.fn(),
  }),
  usePathname: () => currentPathname,
  useSearchParams: () => new URLSearchParams(),
}));

function makeUser(permissions: string[]): UserProfile {
  return {
    id: "user-agent-1",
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

const SAMPLE_CUSTOMER: CustomerSummary = {
  id: "cust-1",
  organization_id: "org-1",
  display_name: "Elena Vance",
  email: "elena@northstar.example",
  phone: "+1-555-0101",
  external_id: "ext-elena",
  avatar_url: null,
  preferred_language: "en",
  company_name: "Northstar Logistics",
  status: "active",
  is_anonymous: false,
  custom_attributes: { plan: "enterprise" },
  total_conversations: 2,
  open_conversations: 1,
  first_seen_at: "2026-11-25T10:00:00Z",
  last_seen_at: "2026-11-27T08:00:00Z",
  version: 1,
  created_at: "2026-11-25T10:00:00Z",
  updated_at: "2026-11-27T08:00:00Z",
};

const SAMPLE_FILTERS: ConversationFiltersMetadataResponse = {
  statuses: ["open", "pending", "resolved"],
  priorities: ["low", "medium", "high", "urgent"],
  channels: [
    { key: "workspace_inbox", label: "Workspace Inbox", status: "operational", operational: true },
    { key: "api_inbound", label: "API Inbound", status: "operational", operational: true },
    { key: "email", label: "Email", status: "planned", operational: false },
  ],
  tags: [
    {
      id: "tag-1",
      organization_id: "org-1",
      name: "Enterprise",
      slug: "enterprise",
      color: "#2563eb",
      description: "Enterprise tier",
      created_at: "2026-11-25T10:00:00Z",
    },
  ],
  assignable_agents: [{ id: "user-agent-1", full_name: "Maya Lin", email: "maya@acme.example" }],
  assignable_roles: [{ id: "role-1", slug: "support_agent", name: "Support Agent" }],
};

const SAMPLE_QUEUES: ConversationQueuesResponse = {
  queues: [
    { key: "all", label: "All Conversations", count: 1 },
    { key: "assigned_to_me", label: "Assigned to Me", count: 1 },
    { key: "unassigned", label: "Unassigned", count: 0 },
    { key: "open", label: "Open", count: 1 },
    { key: "pending", label: "Pending", count: 0 },
    { key: "resolved", label: "Resolved", count: 0 },
    { key: "escalated", label: "Escalated", count: 0 },
    { key: "ai_handled", label: "AI Handled", count: 0 },
  ],
};

const SAMPLE_CONV_LIST: ConversationListResponse = {
  items: [
    {
      id: "conv-1",
      organization_id: "org-1",
      reference_code: "CONV-0001",
      sequence_number: 1,
      subject: "SAML SSO certificate refresh",
      channel: "workspace_inbox",
      status: "open",
      priority: "high",
      customer: {
        id: "cust-1",
        display_name: "Elena Vance",
        email: "elena@northstar.example",
        phone: "+1-555-0101",
        company_name: "Northstar Logistics",
        status: "active",
        is_anonymous: false,
      },
      assigned_user: { id: "user-agent-1", full_name: "Maya Lin", email: "maya@acme.example" },
      assigned_role: null,
      tags: [],
      last_message_at: "2026-11-27T08:00:00Z",
      last_message_preview: "Our IdP certificate expired this morning.",
      first_customer_message_at: "2026-11-27T08:00:00Z",
      first_human_response_at: null,
      resolved_at: null,
      reopened_at: null,
      resolution_type: null,
      is_escalated: false,
      escalation_reason: null,
      ai_participated: false,
      human_participated: false,
      version: 1,
      created_at: "2026-11-27T08:00:00Z",
      updated_at: "2026-11-27T08:00:00Z",
    },
  ],
  total: 1,
  limit: 25,
  offset: 0,
  has_more: false,
};

function makeDetail(canReply = true, canInternal = true): ConversationDetailResponse {
  return {
    conversation: SAMPLE_CONV_LIST.items[0]!,
    messages: [
      {
        id: "msg-1",
        conversation_id: "conv-1",
        message_sequence: 1,
        sender_type: "customer",
        sender_user: null,
        sender_customer_id: "cust-1",
        sender_customer_name: "Elena Vance",
        body: "Our IdP certificate expired this morning.",
        content_format: "plain_text",
        visibility: "public",
        delivery_status: "received",
        external_message_id: null,
        idempotency_key: null,
        message_metadata: {},
        edited_at: null,
        deleted_at: null,
        created_at: "2026-11-27T08:00:00Z",
      },
    ],
    messages_total: 1,
    messages_has_more: false,
    assignment_history: [],
    permissions: {
      can_reply: canReply,
      can_internal_note: canInternal,
      can_assign: true,
      can_reassign: true,
      can_resolve: true,
      can_reopen: true,
      can_manage_tags: true,
      can_update_customer: true,
    },
  };
}

describe("Prompt 6: Inbox Workspace, Customer CRM & Activated Navigation", () => {
  const fullPerms = [
    "conversations.read_all",
    "conversations.create",
    "conversations.reply",
    "conversations.internal_note",
    "conversations.assign",
    "conversations.reassign",
    "conversations.resolve",
    "conversations.reopen",
    "conversations.manage_tags",
    "customers.read_all",
    "customers.update",
    "customers.export",
    "tickets.read",
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    currentPathname = "/app/inbox";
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

    vi.spyOn(apiClient, "fetchConversationQueues").mockResolvedValue(SAMPLE_QUEUES);
    vi.spyOn(apiClient, "fetchConversationFilters").mockResolvedValue(SAMPLE_FILTERS);
    vi.spyOn(apiClient, "fetchConversations").mockResolvedValue(SAMPLE_CONV_LIST);
    vi.spyOn(apiClient, "fetchConversationDetail").mockResolvedValue(makeDetail());
    vi.spyOn(apiClient, "fetchRealtimeStatus").mockRejectedValue(new Error("Offline test fallback"));
  });

  it("activates Inbox, Tickets, and Customers live navigation links while keeping Billing planned", () => {
    currentPathname = "/app/customers/cust-1";
    render(
      <AppShell>
        <div>Inner Page</div>
      </AppShell>,
    );

    const inboxLink = screen.getByRole("link", { name: "Inbox" });
    const ticketsLink = screen.getByRole("link", { name: "Tickets" });
    const customersLink = screen.getAllByRole("link", { name: "Customers" })[0];
    expect(inboxLink).toHaveAttribute("href", "/app/inbox");
    expect(ticketsLink).toHaveAttribute("href", "/app/tickets");
    expect(customersLink).toHaveAttribute("href", "/app/customers");
    expect(screen.getByText("Customer Profile")).toBeInTheDocument();

    currentPathname = "/app/inbox";
    render(<AppBreadcrumbs />);
    expect(screen.getAllByText("Inbox").length).toBeGreaterThanOrEqual(2);
  });

  it("renders three-column Inbox and sends public reply and internal note", async () => {
    const actor = userEvent.setup({ delay: null });
    const replySpy = vi.spyOn(apiClient, "sendConversationReply").mockResolvedValue({
      id: "msg-2",
      conversation_id: "conv-1",
      message_sequence: 2,
      sender_type: "agent",
      sender_user: { id: "user-agent-1", full_name: "Maya Lin", email: "maya@acme.example" },
      sender_customer_id: null,
      sender_customer_name: null,
      body: "Uploaded refreshed cert instructions.",
      content_format: "plain_text",
      visibility: "public",
      delivery_status: "delivered",
      external_message_id: null,
      idempotency_key: "k-1",
      message_metadata: {},
      edited_at: null,
      deleted_at: null,
      created_at: "2026-11-27T08:05:00Z",
    });
    const noteSpy = vi.spyOn(apiClient, "addConversationInternalNote").mockResolvedValue({
      id: "msg-3",
      conversation_id: "conv-1",
      message_sequence: 3,
      sender_type: "agent",
      sender_user: { id: "user-agent-1", full_name: "Maya Lin", email: "maya@acme.example" },
      sender_customer_id: null,
      sender_customer_name: null,
      body: "Internal: verified SAML tenant ID.",
      content_format: "plain_text",
      visibility: "internal",
      delivery_status: "internal_only",
      external_message_id: null,
      idempotency_key: "k-2",
      message_metadata: {},
      edited_at: null,
      deleted_at: null,
      created_at: "2026-11-27T08:06:00Z",
    });

    render(<InboxWorkspace />);

    await waitFor(() => {
      expect(screen.getByText("CONV-0001")).toBeInTheDocument();
    });
    expect(screen.getByText(/polling every 15s/i)).toBeInTheDocument();

    // Select conversation
    await actor.click(screen.getByText("SAML SSO certificate refresh"));
    await waitFor(() => {
      expect(
        screen.getAllByText("Our IdP certificate expired this morning.").length,
      ).toBeGreaterThanOrEqual(2);
    });

    // Send Public Reply
    const textarea = screen.getByLabelText("Customer reply message");
    await actor.type(textarea, "Uploaded refreshed cert instructions.");
    await actor.click(screen.getByRole("button", { name: "Send Reply" }));
    await waitFor(() => {
      expect(replySpy).toHaveBeenCalledWith(
        "conv-1",
        expect.objectContaining({
          body: "Uploaded refreshed cert instructions.",
        }),
      );
    });

    // Switch to Internal Note tab and save internal note
    await actor.click(screen.getByRole("tab", { name: /internal note/i }));
    const noteBox = screen.getByLabelText("Internal team note");
    await actor.type(noteBox, "Internal: verified SAML tenant ID.");
    await actor.click(screen.getByRole("button", { name: "Save Internal Note" }));
    await waitFor(() => {
      expect(noteSpy).toHaveBeenCalledWith(
        "conv-1",
        expect.objectContaining({
          body: "Internal: verified SAML tenant ID.",
        }),
      );
    });
  }, 10000);

  it("switches inbox queues and triggers conversation resolve action", async () => {
    const actor = userEvent.setup({ delay: null });
    const resolveSpy = vi.spyOn(apiClient, "resolveConversation").mockResolvedValue({
      ...makeDetail(),
      conversation: { ...SAMPLE_CONV_LIST.items[0]!, status: "resolved", version: 2 },
    });

    render(<InboxWorkspace />);

    await waitFor(() => {
      expect(screen.getByText("CONV-0001")).toBeInTheDocument();
    });

    await actor.click(screen.getByText("SAML SSO certificate refresh"));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Resolve" })).toBeInTheDocument();
    });

    // Resolve conversation
    await actor.click(screen.getByRole("button", { name: "Resolve" }));
    await waitFor(() => {
      expect(resolveSpy).toHaveBeenCalledWith(
        "conv-1",
        expect.objectContaining({ resolution_type: "human_resolved" }),
      );
    });

    // Switch queues
    await actor.click(screen.getByRole("button", { name: /unassigned/i }));
    await waitFor(() => {
      expect(apiClient.fetchConversations).toHaveBeenCalledWith(
        expect.objectContaining({ queue: "unassigned" }),
        expect.any(AbortSignal),
      );
    });
  }, 10000);

  it("hides composer actions for read-only viewers and gates Customer CSV export by permission", async () => {
    vi.spyOn(apiClient, "fetchConversationDetail").mockResolvedValueOnce(makeDetail(false, false));

    render(<InboxWorkspace />);
    await waitFor(() => {
      expect(screen.getByText("CONV-0001")).toBeInTheDocument();
    });
    await userEvent.click(screen.getByText("SAML SSO certificate refresh"));
    await waitFor(() => {
      expect(screen.getByText(/read-only access to this conversation/i)).toBeInTheDocument();
    });
    cleanup();

    // Customer Directory with export permission
    const customersList: CustomerListResponse = {
      items: [SAMPLE_CUSTOMER],
      total: 1,
      limit: 25,
      offset: 0,
      has_more: false,
    };
    vi.spyOn(apiClient, "fetchCustomers").mockResolvedValue(customersList);

    const { rerender } = render(<CustomersDirectoryView />);
    await waitFor(() => {
      expect(screen.getByText("Elena Vance")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /export csv/i })).toBeInTheDocument();

    // Without customers.export -> export button hidden
    const limitedUser = makeUser(["customers.read"]);
    vi.spyOn(authProvider, "useAuth").mockReturnValue({
      user: limitedUser,
      status: "authenticated",
      reloadUser: vi.fn().mockResolvedValue(limitedUser),
      setAuthenticatedUser: vi.fn(),
      clearAuth: vi.fn(),
      signOut: vi.fn().mockResolvedValue(undefined),
      switchOrganization: vi.fn().mockResolvedValue(limitedUser),
    });
    rerender(<CustomersDirectoryView />);
    expect(screen.queryByRole("button", { name: /export csv/i })).not.toBeInTheDocument();
  });

  it("renders Customer CRM Profile with conversations, timeline, and update action", async () => {
    const actResp: CustomerActivityListResponse = {
      customer_id: "cust-1",
      items: [
        {
          id: "act-1",
          customer_id: "cust-1",
          conversation_id: "conv-1",
          event_type: "customer.created",
          summary: "Customer CRM record created",
          actor_user_id: "user-agent-1",
          actor_name: "Maya Lin",
          event_metadata: {},
          created_at: "2026-11-25T10:00:00Z",
        },
      ],
      total: 1,
      limit: 25,
      offset: 0,
      has_more: false,
    };
    vi.spyOn(apiClient, "fetchCustomerDetail").mockResolvedValue(SAMPLE_CUSTOMER);
    vi.spyOn(apiClient, "fetchCustomerConversations").mockResolvedValue(SAMPLE_CONV_LIST);
    vi.spyOn(apiClient, "fetchCustomerActivity").mockResolvedValue(actResp);
    const updateSpy = vi.spyOn(apiClient, "updateCustomer").mockResolvedValue({
      ...SAMPLE_CUSTOMER,
      company_name: "Northstar Global",
      version: 2,
    });

    render(<CustomerProfileView customerId="cust-1" />);

    await waitFor(() => {
      expect(screen.getByText("Elena Vance")).toBeInTheDocument();
    });
    expect(screen.getByText("Customer CRM record created")).toBeInTheDocument();
    expect(screen.getByText("SAML SSO certificate refresh")).toBeInTheDocument();

    const companyInput = screen.getByDisplayValue("Northstar Logistics");
    await userEvent.clear(companyInput);
    await userEvent.type(companyInput, "Northstar Global");
    await userEvent.click(screen.getByRole("button", { name: /save profile/i }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        "cust-1",
        expect.objectContaining({ company_name: "Northstar Global", expected_version: 1 }),
      );
    });
  });
});
