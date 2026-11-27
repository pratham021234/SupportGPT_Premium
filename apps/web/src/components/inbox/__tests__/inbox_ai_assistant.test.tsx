import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { InboxWorkspace } from "@/components/inbox/inbox-workspace";
import { apiClient } from "@/lib/api-client";
import * as authProvider from "@/providers/auth-provider";
import type { UserProfile } from "@/types/auth";
import type {
  ConversationAIDraftItem,
  ConversationDetailResponse,
  ConversationFiltersMetadataResponse,
  ConversationListResponse,
  ConversationQueuesResponse,
} from "@/types/inbox";
import type { TicketsListResponse } from "@/types/tickets";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
  usePathname: () => "/app/inbox",
  useSearchParams: () => new URLSearchParams(),
}));

function makeAgentUser(): UserProfile {
  const perms = [
    "conversations.read_all",
    "conversations.create",
    "conversations.reply",
    "conversations.internal_note",
    "conversations.assign",
    "conversations.reassign",
    "conversations.resolve",
    "conversations.close",
    "conversations.reopen",
    "conversations.manage_tags",
    "conversations.ai_suggest",
    "conversations.ai_citations",
    "tickets.read_all",
    "tickets.create",
    "tickets.update",
    "customers.read_all",
    "knowledge.read",
    "knowledge.search",
  ];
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
        effective_permissions: perms,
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
      effective_permissions: perms,
      status: "active",
      is_default: true,
    },
  };
}

const FILTERS: ConversationFiltersMetadataResponse = {
  statuses: ["open", "pending", "resolved", "closed"],
  priorities: ["low", "medium", "high", "urgent"],
  channels: [{ key: "workspace_inbox", label: "Workspace Inbox", status: "operational", operational: true }],
  tags: [],
  assignable_agents: [{ id: "user-agent-1", full_name: "Maya Lin", email: "maya@acme.example" }],
  assignable_roles: [],
};

const QUEUES: ConversationQueuesResponse = {
  queues: [
    { key: "all", label: "All conversations", count: 2 },
    { key: "high_priority", label: "High priority", count: 1 },
    { key: "closed", label: "Closed", count: 1 },
  ],
};

const CONV_LIST: ConversationListResponse = {
  items: [
    {
      id: "conv-101",
      organization_id: "org-1",
      reference_code: "CONV-0101",
      sequence_number: 101,
      subject: "SAML certificate renewal steps",
      channel: "workspace_inbox",
      status: "open",
      priority: "urgent",
      customer: {
        id: "cust-101",
        display_name: "Elena Vance",
        email: "elena@northstar.example",
        phone: null,
        company_name: "Northstar Logistics",
        status: "active",
        is_anonymous: false,
      },
      assigned_user: { id: "user-agent-1", full_name: "Maya Lin", email: "maya@acme.example" },
      assigned_role: null,
      tags: [],
      last_message_at: "2026-11-27T08:00:00Z",
      last_message_preview: "How do we rotate the SAML certificate?",
      first_customer_message_at: "2026-11-27T08:00:00Z",
      first_human_response_at: null,
      resolved_at: null,
      closed_at: null,
      reopened_at: null,
      resolution_type: null,
      is_escalated: false,
      escalation_reason: null,
      ai_participated: false,
      human_participated: false,
      unread_count: 3,
      last_read_sequence: 0,
      latest_message_sequence: 3,
      version: 2,
      created_at: "2026-11-27T08:00:00Z",
      updated_at: "2026-11-27T08:00:00Z",
    },
    {
      id: "conv-102",
      organization_id: "org-1",
      reference_code: "CONV-0102",
      sequence_number: 102,
      subject: "Completed onboarding setup",
      channel: "workspace_inbox",
      status: "closed",
      priority: "low",
      customer: {
        id: "cust-102",
        display_name: "Sam Patel",
        email: "sam@example.com",
        phone: null,
        company_name: "Beta Inc",
        status: "active",
        is_anonymous: false,
      },
      assigned_user: null,
      assigned_role: null,
      tags: [],
      last_message_at: "2026-11-26T10:00:00Z",
      last_message_preview: "Thanks, everything works now.",
      first_customer_message_at: "2026-11-26T10:00:00Z",
      first_human_response_at: "2026-11-26T10:05:00Z",
      resolved_at: "2026-11-26T10:06:00Z",
      closed_at: "2026-11-26T10:07:00Z",
      reopened_at: null,
      resolution_type: "human_resolved",
      is_escalated: false,
      escalation_reason: null,
      ai_participated: false,
      human_participated: true,
      unread_count: 0,
      last_read_sequence: 2,
      latest_message_sequence: 2,
      version: 3,
      created_at: "2026-11-26T10:00:00Z",
      updated_at: "2026-11-26T10:07:00Z",
    },
  ],
  total: 2,
  limit: 25,
  offset: 0,
  has_more: false,
};

const CONV_101_DETAIL: ConversationDetailResponse = {
  conversation: { ...CONV_LIST.items[0]!, unread_count: 0, last_read_sequence: 3 },
  messages: [
    {
      id: "msg-1",
      conversation_id: "conv-101",
      message_sequence: 1,
      sender_type: "customer",
      sender_user: null,
      sender_customer_id: "cust-101",
      sender_customer_name: "Elena Vance",
      body: "How do we rotate the SAML certificate?",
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
    can_reply: true,
    can_internal_note: true,
    can_assign: true,
    can_reassign: true,
    can_resolve: true,
    can_close: true,
    can_reopen: true,
    can_manage_tags: true,
    can_update_customer: true,
    can_ai_suggest: true,
    can_view_ai_citations: true,
    can_link_ticket: true,
  },
};

const GENERATED_DRAFT: ConversationAIDraftItem = {
  id: "draft-1",
  organization_id: "org-1",
  conversation_id: "conv-101",
  source_customer_message_id: "msg-1",
  requested_by_user_id: "user-agent-1",
  style: "detailed",
  status: "generated",
  suggested_reply: "Upload your new SAML X.509 cert in Workspace Security before expiry.",
  edited_reply: null,
  provider: "gemini",
  model_name: "gemini-2.5-flash",
  prompt_version: "inbox_rag_v1",
  retrieval_log_id: "ret-1",
  citations: [
    {
      rank: 1,
      chunk_id: "chunk-1",
      document_id: "doc-1",
      document_title: "SAML Rotation Guide",
      source_name: "Security Docs",
      collection_id: "col-1",
      section_heading: "Certificate Rollover",
      page_number: 2,
      similarity_score: 0.92,
      excerpt: "Upload secondary certificate before removing primary IdP signing key.",
      verification_status: "verified",
    },
  ],
  citations_visible: true,
  latency_ms: 412,
  error_code: null,
  error_message: null,
  feedback: null,
  feedback_note: null,
  feedback_at: null,
  inserted_at: null,
  sent_message_id: null,
  sent_at: null,
  edited_before_send: false,
  created_at: "2026-11-27T08:02:00Z",
  updated_at: "2026-11-27T08:02:00Z",
};

describe("Prompt 9: AI Reply Assistant, Unread Counts, Date/Assignee Filters & Ticket Sync", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    const user = makeAgentUser();
    vi.spyOn(authProvider, "useAuth").mockReturnValue({
      user,
      status: "authenticated",
      reloadUser: vi.fn().mockResolvedValue(user),
      setAuthenticatedUser: vi.fn(),
      clearAuth: vi.fn(),
      signOut: vi.fn().mockResolvedValue(undefined),
      switchOrganization: vi.fn().mockResolvedValue(user),
    });
    vi.spyOn(apiClient, "fetchRealtimeStatus").mockRejectedValue(new Error("Offline test"));
    vi.spyOn(apiClient, "fetchConversationQueues").mockResolvedValue(QUEUES);
    vi.spyOn(apiClient, "fetchConversationFilters").mockResolvedValue(FILTERS);
    vi.spyOn(apiClient, "fetchConversations").mockResolvedValue(CONV_LIST);
    vi.spyOn(apiClient, "fetchConversationDetail").mockResolvedValue(CONV_101_DETAIL);
    vi.spyOn(apiClient, "fetchConversationLinkedTickets").mockResolvedValue([]);
    vi.spyOn(apiClient, "fetchConversationAiSuggestions").mockResolvedValue({
      conversation_id: "conv-101",
      items: [],
    });
  });

  it("generates human-reviewed AI drafts, shows verified citations, inserts into composer, sends with draft attribution, and records feedback", async () => {
    const actor = userEvent.setup({ delay: null });
    const genSpy = vi
      .spyOn(apiClient, "generateConversationAiSuggestion")
      .mockResolvedValue(GENERATED_DRAFT);
    const updateDraftSpy = vi
      .spyOn(apiClient, "updateConversationAiDraft")
      .mockResolvedValue({
        ...GENERATED_DRAFT,
        edited_reply: "Edited SAML instructions.",
        inserted_at: "2026-11-27T08:03:00Z",
      });
    const sendSpy = vi.spyOn(apiClient, "sendConversationReply").mockResolvedValue({
      id: "msg-2",
      conversation_id: "conv-101",
      message_sequence: 2,
      sender_type: "agent",
      sender_user: { id: "user-agent-1", full_name: "Maya Lin", email: "maya@acme.example" },
      sender_customer_id: null,
      sender_customer_name: null,
      body: "Edited SAML instructions.",
      content_format: "plain_text",
      visibility: "public",
      delivery_status: "delivered",
      external_message_id: null,
      idempotency_key: "key-1",
      message_metadata: { source_ai_draft_id: "draft-1" },
      edited_at: null,
      deleted_at: null,
      created_at: "2026-11-27T08:04:00Z",
    });
    const feedbackSpy = vi
      .spyOn(apiClient, "submitConversationAiFeedback")
      .mockResolvedValue({ ...GENERATED_DRAFT, feedback: "helpful" });

    render(<InboxWorkspace />);

    await waitFor(() => {
      expect(screen.getByText("CONV-0101")).toBeInTheDocument();
    });
    expect(screen.getByText("3 unread")).toBeInTheDocument();
    expect(screen.getByText("CONV-0102")).toBeInTheDocument();

    // Select conversation -> unread badge clears & AI Reply Assistant appears
    await actor.click(screen.getByText("SAML certificate renewal steps"));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "AI Reply Assistant" })).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.queryByText("3 unread")).not.toBeInTheDocument();
    });

    // Generate Detailed AI suggestion (never auto-sends!)
    await actor.click(screen.getByRole("button", { name: "Detailed" }));
    await actor.click(screen.getByRole("button", { name: /suggest reply/i }));
    await waitFor(() => {
      expect(genSpy).toHaveBeenCalledWith(
        "conv-101",
        expect.objectContaining({ style: "detailed" }),
      );
    });
    expect(sendSpy).not.toHaveBeenCalled();

    // Citations link to Knowledge document detail
    const citationLink = await screen.findByRole("link", { name: /\[1\] SAML Rotation Guide/i });
    expect(citationLink).toHaveAttribute("href", "/app/knowledge/documents/doc-1");

    // Edit draft & insert into reply composer, then agent sends manually
    const draftEditor = screen.getByLabelText("AI suggested reply draft");
    await actor.clear(draftEditor);
    await actor.type(draftEditor, "Edited SAML instructions.");
    await actor.click(screen.getByRole("button", { name: /insert into reply composer/i }));
    await waitFor(() => {
      expect(updateDraftSpy).toHaveBeenCalledWith("conv-101", "draft-1", {
        edited_reply: "Edited SAML instructions.",
        mark_inserted: true,
      });
    });

    const composerBox = screen.getByLabelText("Customer reply message");
    expect(composerBox).toHaveValue("Edited SAML instructions.");
    expect(screen.getByText(/Prepared from AI Reply Assistant/i)).toBeInTheDocument();

    await actor.click(screen.getByRole("button", { name: "Send Reply" }));
    await waitFor(() => {
      expect(sendSpy).toHaveBeenCalledWith(
        "conv-101",
        expect.objectContaining({
          body: "Edited SAML instructions.",
          source_ai_draft_id: "draft-1",
        }),
      );
    });

    // Submit helpful feedback
    await actor.click(screen.getByRole("button", { name: "Mark AI suggestion helpful" }));
    await waitFor(() => {
      expect(feedbackSpy).toHaveBeenCalledWith("conv-101", "draft-1", { feedback: "helpful" });
    });
  }, 15000);

  it("supports assignee/date-range filters, linking existing tickets, and closing conversations", async () => {
    const actor = userEvent.setup({ delay: null });
    const ticketsList: TicketsListResponse = {
      items: [
        {
          id: "tick-42",
          organization_id: "org-1",
          reference_code: "TICK-0042",
          sequence_number: 42,
          subject: "Root SAML key rotation tracker",
          description: "Track cert rollover",
          status: "open",
          priority: "high",
          category: "security",
          subcategory: null,
          source: "workspace",
          customer: CONV_LIST.items[0]!.customer,
          primary_conversation_id: null,
          assigned_user: null,
          assigned_role: null,
          created_by_user: null,
          resolution_summary: null,
          resolution_code: null,
          first_response_at: null,
          resolved_at: null,
          closed_at: null,
          reopened_at: null,
          reopen_count: 0,
          sla_summary_state: "active",
          next_sla_due_at: null,
          version: 1,
          created_at: "2026-11-27T07:00:00Z",
          updated_at: "2026-11-27T07:00:00Z",
        },
      ],
      total: 1,
      limit: 25,
      offset: 0,
      has_more: false,
    };
    vi.spyOn(apiClient, "fetchTickets").mockResolvedValue(ticketsList);
    const linkSpy = vi.spyOn(apiClient, "linkExistingTicketToConversation").mockResolvedValue([
      {
        id: "tick-42",
        reference_code: "TICK-0042",
        subject: "Root SAML key rotation tracker",
        status: "open",
        priority: "high",
        sla_overall_state: "active",
        created_at: "2026-11-27T07:00:00Z",
      },
    ]);
    const closeSpy = vi.spyOn(apiClient, "closeConversation").mockResolvedValue({
      ...CONV_101_DETAIL,
      conversation: { ...CONV_101_DETAIL.conversation, status: "closed", version: 3 },
    });

    render(<InboxWorkspace />);
    await waitFor(() => {
      expect(screen.getByText("CONV-0101")).toBeInTheDocument();
    });
    await actor.click(screen.getByText("SAML certificate renewal steps"));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /link existing/i })).toBeInTheDocument();
    });

    // Link Existing Ticket
    await actor.click(screen.getByRole("button", { name: /link existing/i }));
    await waitFor(() => {
      expect(screen.getByLabelText("Select existing ticket to link")).toBeInTheDocument();
    });
    await actor.click(screen.getByRole("button", { name: "Link Ticket" }));
    await waitFor(() => {
      expect(linkSpy).toHaveBeenCalledWith("conv-101", {
        ticket_id: "tick-42",
        link_type: "related",
      });
    });

    // Explicit Close action
    await actor.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => {
      expect(closeSpy).toHaveBeenCalledWith(
        "conv-101",
        expect.objectContaining({ expected_version: 2 }),
      );
    });

    // Assignee & Date range filters propagate cleanly
    await actor.selectOptions(screen.getByLabelText("Filter by assigned agent"), "me");
    await actor.type(screen.getByLabelText("Filter conversations from date"), "2026-11-20");
    await waitFor(() => {
      expect(apiClient.fetchConversations).toHaveBeenCalledWith(
        expect.objectContaining({
          assigned_to: "me",
          date_from: "2026-11-20T00:00:00Z",
        }),
        expect.any(AbortSignal),
      );
    });
  }, 15000);

  it("displays honest insufficient evidence banner when RAG finds no verified support", async () => {
    const actor = userEvent.setup({ delay: null });
    vi.spyOn(apiClient, "generateConversationAiSuggestion").mockResolvedValue({
      ...GENERATED_DRAFT,
      id: "draft-low",
      status: "insufficient_evidence",
      suggested_reply: null,
      citations: [],
      error_code: "insufficient_evidence",
      error_message:
        "No verified knowledge base evidence matched this conversation strongly enough to generate a grounded reply.",
    });

    render(<InboxWorkspace />);
    await waitFor(() => {
      expect(screen.getByText("CONV-0101")).toBeInTheDocument();
    });
    await actor.click(screen.getByText("SAML certificate renewal steps"));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /suggest reply/i })).toBeInTheDocument();
    });

    await actor.click(screen.getByRole("button", { name: /suggest reply/i }));
    await waitFor(() => {
      expect(screen.getByText("Insufficient knowledge evidence")).toBeInTheDocument();
    });
    expect(
      screen.getByText(/No verified knowledge base evidence matched this conversation/i),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("AI suggested reply draft")).not.toBeInTheDocument();
  });
});
