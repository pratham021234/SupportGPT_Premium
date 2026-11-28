import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AnalyticsView } from "@/components/analytics/analytics-view";
import { filterNavigationGroups } from "@/lib/app-navigation";
import { apiClient, ApiClientError } from "@/lib/api-client";
import type {
  AnalyticsAiResponse,
  AnalyticsConversationsResponse,
  AnalyticsFiltersMetadataResponse,
  AnalyticsKnowledgeResponse,
  AnalyticsOverviewResponse,
  AnalyticsSlaResponse,
} from "@/types/analytics";
import type { UserProfile } from "@/types/auth";

const mockReplace = vi.fn();
let mockSearchParams = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: mockReplace,
    refresh: vi.fn(),
  }),
  usePathname: () => "/app/analytics",
  useSearchParams: () => mockSearchParams,
}));

function makeWindow() {
  return {
    preset: "7d" as const,
    timezone: "America/New_York",
    start_at: "2026-11-21T05:00:00Z",
    end_at: "2026-11-27T18:00:00Z",
    previous_start_at: "2026-11-14T05:00:00Z",
    previous_end_at: "2026-11-21T04:59:59Z",
    start_date: "2026-11-21",
    end_date: "2026-11-27",
    bucket_granularity: "day" as const,
    label: "Last 7 days (2026-11-21 to 2026-11-27)",
    previous_label: "Previous 7 days (2026-11-14 to 2026-11-20)",
  };
}

function makeFilters(
  overrides: Partial<AnalyticsFiltersMetadataResponse["capabilities"]> = {},
): AnalyticsFiltersMetadataResponse {
  return {
    organization_id: "org-1",
    timezone: "America/New_York",
    capabilities: {
      can_view_overview: true,
      can_view_conversations: true,
      can_view_performance: true,
      can_view_sla: true,
      can_view_agents: true,
      can_view_tickets: true,
      can_view_ai: true,
      can_view_knowledge: true,
      can_export: true,
      ...overrides,
    },
    presets: [
      { id: "today", label: "Today" },
      { id: "7d", label: "Last 7 days" },
      { id: "30d", label: "Last 30 days" },
    ],
    channels: ["widget", "email"],
    priorities: ["low", "medium", "high", "urgent"],
    conversation_statuses: ["open", "pending", "resolved", "closed"],
    ticket_statuses: ["new", "open", "resolved"],
    ticket_categories: ["billing", "technical"],
    tags: [{ id: "tag-1", label: "VIP", secondary: "#2563eb" }],
    agents: [{ id: "usr-1", label: "Alice Agent", secondary: "Support Agent" }],
    sla_policies: [{ id: "pol-1", label: "Gold SLA", secondary: "Active" }],
    ai_contexts: [
      { id: "widget_chat", label: "Customer Widget AI" },
      { id: "inbox_ai_suggest", label: "Inbox AI Reply Drafts" },
    ],
    knowledge_collections: [{ id: "col-1", label: "Public Docs", secondary: "workspace" }],
  };
}

function makeOverviewResponse(): AnalyticsOverviewResponse {
  return {
    organization_id: "org-1",
    window: makeWindow(),
    generated_at: "2026-11-27T18:00:00Z",
    cache_hit: false,
    redis_cache_status: "healthy",
    capabilities: makeFilters().capabilities,
    permitted_sections: ["conversations", "performance", "tickets", "sla", "ai", "knowledge"],
    kpis: [
      {
        key: "conversations_created",
        label: "Conversations Created",
        value: 42,
        formatted_value: "42",
        previous_value: 35,
        formatted_previous_value: "35",
        delta: 7,
        delta_percent: 20.0,
        delta_direction: "up",
        higher_is_better: true,
        unit: "conversations",
        data_status: "available",
        availability_note: null,
        definition: "Conversations created within selected window.",
        source: "conversations",
      },
      {
        key: "first_human_response_avg_seconds",
        label: "Avg First Human Response",
        value: null,
        formatted_value: null,
        previous_value: null,
        formatted_previous_value: null,
        delta: null,
        delta_percent: null,
        delta_direction: "unavailable",
        higher_is_better: false,
        unit: "seconds",
        data_status: "unavailable",
        availability_note: "No human first responses recorded in window.",
        definition: "Mean public human reply time.",
        source: "conversations",
      },
      {
        key: "tickets_created",
        label: "Tickets Created",
        value: 5,
        formatted_value: "5",
        previous_value: 0,
        formatted_previous_value: "0",
        delta: 5,
        delta_percent: null,
        delta_direction: "unavailable",
        higher_is_better: true,
        unit: "tickets",
        data_status: "available",
        availability_note: "Previous period baseline was 0; percentage delta omitted.",
        definition: "Non-archived tickets created.",
        source: "tickets",
      },
    ],
    volume_series: [
      {
        bucket: "2026-11-26",
        label: "Nov 26",
        values: { conversations: 12, tickets: 2, ai_support_runs: 8, sla_breaches: 0 },
      },
      {
        bucket: "2026-11-27",
        label: "Nov 27",
        values: { conversations: 30, tickets: 3, ai_support_runs: 14, sla_breaches: 1 },
      },
    ],
    data_availability_notes: [],
  };
}

describe("Enterprise Analytics Module", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSearchParams = new URLSearchParams();
  });

  it("activates live navigation items for analytics & reports only for permitted roles", () => {
    const managerUser = {
      id: "u1",
      full_name: "Manager",
      email: "m@example.com",
      is_email_verified: true,
      status: "active",
      memberships: [],
      current_organization: {
        id: "org-1",
        name: "Acme",
        slug: "acme",
        role: "support_manager",
        roles: ["support_manager"],
        role_names: ["Support Manager"],
        effective_permissions: ["organization.read", "analytics.view", "analytics.export"],
        status: "active",
        is_default: true,
      },
      is_platform_admin: false,
      platform_roles: [],
      platform_permissions: [],
    } as UserProfile;

    const groups = filterNavigationGroups(managerUser);
    const insights = groups.find((g) => g.id === "insights");
    expect(insights).toBeDefined();
    const analyticsNav = insights?.items.find((i) => i.key === "analytics");
    const reportsNav = insights?.items.find((i) => i.key === "reports");
    expect(analyticsNav?.availability).toBe("live");
    expect(analyticsNav?.href).toBe("/app/analytics");
    expect(reportsNav?.availability).toBe("live");
    expect(reportsNav?.href).toBe("/app/analytics?tab=exports");

    const agentUser: UserProfile = {
      ...managerUser,
      current_organization: {
        ...managerUser.current_organization!,
        roles: ["support_agent"],
        effective_permissions: ["organization.read", "conversations.reply"],
      },
    };
    const agentInsights = filterNavigationGroups(agentUser).find((g) => g.id === "insights");
    expect(agentInsights).toBeUndefined();
  });

  it("renders KPI comparisons, honest baseline-0 & unavailable states, and switches presets", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "fetchAnalyticsFilters").mockResolvedValue(makeFilters());
    const overviewSpy = vi
      .spyOn(apiClient, "fetchAnalyticsOverview")
      .mockResolvedValue(makeOverviewResponse());

    render(<AnalyticsView />);

    expect(await screen.findByText("Enterprise Analytics & Reporting")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("+20.0%")).toBeInTheDocument();
    expect(screen.getByText("Unavailable")).toBeInTheDocument();
    expect(screen.getByText("Baseline 0")).toBeInTheDocument();
    expect(screen.getByText("America/New_York")).toBeInTheDocument();

    // Switch preset to 30d
    await user.click(screen.getByRole("button", { name: "30d" }));
    await waitFor(() => {
      expect(overviewSpy).toHaveBeenCalledWith(expect.objectContaining({ preset: "30d" }));
    });
  });

  it("enforces granular RBAC visibility on section tabs and exports", async () => {
    vi.spyOn(apiClient, "fetchAnalyticsFilters").mockResolvedValue(
      makeFilters({
        can_view_conversations: false,
        can_view_performance: false,
        can_view_sla: false,
        can_view_agents: false,
        can_view_tickets: false,
        can_view_ai: true,
        can_view_knowledge: true,
        can_export: false,
      }),
    );
    vi.spyOn(apiClient, "fetchAnalyticsOverview").mockResolvedValue(makeOverviewResponse());

    render(<AnalyticsView />);

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "AI Performance" })).toBeInTheDocument();
    });
    expect(screen.getByRole("tab", { name: "Knowledge & Gaps" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "SLA & Escalations" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Team & Agents" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Tickets" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Conversations" })).not.toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "Reports & CSV" }));
    expect(await screen.findByText("CSV Export Permission Required")).toBeInTheDocument();
  });

  it("switches tabs to Knowledge, AI, SLA & exports and surfaces restricted ACL badge", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "fetchAnalyticsFilters").mockResolvedValue(makeFilters());
    vi.spyOn(apiClient, "fetchAnalyticsOverview").mockResolvedValue(makeOverviewResponse());
    vi.spyOn(apiClient, "fetchAnalyticsKnowledge").mockResolvedValue({
      organization_id: "org-1",
      window: makeWindow(),
      generated_at: "2026-11-27T18:00:00Z",
      cache_hit: false,
      metrics: [],
      retrieval_series: [],
      document_states: [],
      source_types: [],
      collections_coverage: [
        {
          collection_id: "col-1",
          collection_name: "Public Docs",
          visibility: "workspace",
          source_count: 2,
          document_count: 4,
          indexed_document_count: 4,
          chunk_count: 28,
        },
      ],
      top_gaps: [
        {
          query_text: "SSO configuration",
          occurrence_count: 3,
          last_seen_at: "2026-11-27T17:00:00Z",
          collection_id: "col-1",
          collection_name: "Public Docs",
          latest_status: "no_evidence",
        },
      ],
      restricted_collections_excluded_count: 1,
      data_notes: ["1 restricted knowledge collection(s) excluded from analytics per ACL policy."],
    } as AnalyticsKnowledgeResponse);

    vi.spyOn(apiClient, "fetchAnalyticsSla").mockResolvedValue({
      organization_id: "org-1",
      window: makeWindow(),
      generated_at: "2026-11-27T18:00:00Z",
      cache_hit: false,
      metrics: [],
      trend_series: [],
      by_policy: [
        {
          policy_id: "pol-1",
          policy_name: "Gold SLA",
          total_clocks: 4,
          met_count: 3,
          breached_count: 1,
          warning_count: 0,
          active_count: 0,
          compliance_rate_percent: 75.0,
        },
      ],
      by_priority: [],
      by_agent: [],
      data_notes: [],
    } as AnalyticsSlaResponse);

    vi.spyOn(apiClient, "fetchAnalyticsConversations").mockResolvedValue({
      organization_id: "org-1",
      window: makeWindow(),
      generated_at: "2026-11-27T18:00:00Z",
      cache_hit: false,
      metrics: [],
      volume_series: [],
      by_channel: [],
      by_status: [],
      by_priority: [],
      by_tag: [],
      data_notes: [],
    } as AnalyticsConversationsResponse);

    vi.spyOn(apiClient, "fetchAnalyticsAi").mockResolvedValue({
      organization_id: "org-1",
      window: makeWindow(),
      generated_at: "2026-11-27T18:00:00Z",
      cache_hit: false,
      metrics: [],
      usage_series: [],
      by_context: [],
      draft_lifecycle: [],
      feedback_breakdown: [],
      error_breakdown: [],
      onboarding_test_runs_excluded_count: 2,
      data_notes: [],
    } as AnalyticsAiResponse);

    const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);

    render(<AnalyticsView />);
    await screen.findByText("42");

    await user.click(screen.getByRole("tab", { name: "Knowledge & Gaps" }));
    expect(await screen.findByText("1 restricted excluded")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Public Docs" })).toBeInTheDocument();
    expect(screen.getByText("SSO configuration")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "SLA & Escalations" }));
    expect(await screen.findByText("Gold SLA")).toBeInTheDocument();
    expect(screen.getByText("75.0%")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Reports & CSV" }));
    const exportBtn = await screen.findByRole("button", { name: "Download sla CSV" });
    await user.click(exportBtn);
    expect(openSpy).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/analytics/export/sla?"),
      "_blank",
      "noopener,noreferrer",
    );
  });

  it("displays clean restricted message when backend returns 403", async () => {
    vi.spyOn(apiClient, "fetchAnalyticsFilters").mockRejectedValue(
      new ApiClientError("Insufficient organization permissions.", 403, "authorization_error"),
    );

    render(<AnalyticsView />);
    expect(await screen.findByText("Analytics Section Restricted")).toBeInTheDocument();
    expect(screen.getByText("Insufficient organization permissions.")).toBeInTheDocument();
  });

  it("distinguishes partial historical coverage badge cleanly alongside zero and unavailable", async () => {
    const partialOverview = makeOverviewResponse();
    partialOverview.kpis.push({
      key: "reopened_conversations_count",
      label: "Reopened Conversations",
      value: 0,
      formatted_value: "0",
      previous_value: 2,
      formatted_previous_value: "2",
      delta: -2,
      delta_percent: -100.0,
      delta_direction: "down",
      higher_is_better: false,
      unit: "conversations",
      data_status: "partial",
      availability_note: "Pre-analytics reopen records retain only latest reopened_at.",
      definition: "Distinct reopened conversations.",
      source: "conversations",
    });
    vi.spyOn(apiClient, "fetchAnalyticsFilters").mockResolvedValue(makeFilters());
    vi.spyOn(apiClient, "fetchAnalyticsOverview").mockResolvedValue(partialOverview);

    render(<AnalyticsView />);
    expect(await screen.findByText("Partial")).toBeInTheDocument();
    expect(screen.getByText("0")).toBeInTheDocument();
  });
});
