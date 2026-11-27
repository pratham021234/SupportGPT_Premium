import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DashboardView } from "@/components/dashboard/dashboard-view";
import { AppShell } from "@/components/shell/app-shell";
import { WorkspaceSwitcher } from "@/components/shell/workspace-switcher";
import { AppBreadcrumbs } from "@/components/shell/app-breadcrumbs";
import { apiClient } from "@/lib/api-client";
import * as authProvider from "@/providers/auth-provider";
import type { UserProfile } from "@/types/auth";
import type { DashboardOverviewResponse } from "@/types/dashboard";

const mockPush = vi.fn();
const mockReplace = vi.fn();
let currentPathname = "/app";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: mockReplace,
    refresh: vi.fn(),
  }),
  usePathname: () => currentPathname,
  useSearchParams: () => new URLSearchParams(),
}));

function makeMockUser(): UserProfile {
  return {
    id: "usr-admin-1",
    full_name: "Sarah Chen",
    email: "sarah@acme.example",
    is_email_verified: true,
    status: "active",
    memberships: [
      {
        id: "org-1",
        name: "Acme Support Corp",
        slug: "acme-support",
        role: "owner",
        roles: ["owner"],
        role_names: ["Organization Owner"],
        effective_permissions: [
          "organization.read",
          "members.read",
          "members.manage",
          "knowledge.read",
          "ai.configure",
        ],
        status: "active",
        is_default: true,
      },
      {
        id: "org-2",
        name: "Acme EMEA Subsidiary",
        slug: "acme-emea",
        role: "agent",
        roles: ["agent"],
        role_names: ["Support Agent"],
        effective_permissions: ["organization.read"],
        status: "active",
        is_default: false,
      },
    ],
    current_organization: {
      id: "org-1",
      name: "Acme Support Corp",
      slug: "acme-support",
      role: "owner",
      roles: ["owner"],
      role_names: ["Organization Owner"],
      effective_permissions: [
        "organization.read",
        "members.read",
        "members.manage",
        "knowledge.read",
        "ai.configure",
      ],
      status: "active",
      is_default: true,
    },
  };
}

function makeMockDashboardResponse(): DashboardOverviewResponse {
  return {
    context: {
      organization_id: "org-1",
      organization_name: "Acme Support Corp",
      organization_slug: "acme-support",
      workspace_id: "ws-1",
      workspace_name: "Acme Support Corp",
      workspace_timezone: "UTC",
      workspace_language: "en",
      onboarding_status: "in_progress",
      onboarding_completed_steps: 3,
      onboarding_total_steps: 5,
      onboarding_current_step: "knowledge",
      onboarding_redirect_recommended: false,
    },
    capabilities: {
      can_view_metrics: true,
      can_view_trends: true,
      can_view_knowledge: true,
      can_view_ai_health: true,
      can_view_team_workload: true,
      can_view_org_members: true,
      can_manage_team: true,
      can_view_audit_logs: true,
      can_configure_onboarding: true,
      can_configure_ai: true,
      can_create_knowledge: true,
    },
    window: {
      preset: "7d",
      start_at: "2026-11-20T00:00:00Z",
      end_at: "2026-11-27T00:00:00Z",
      label: "Last 7 Days",
      bucket_granularity: "day",
    },
    generated_at: "2026-11-27T00:00:00Z",
    cache_hit: false,
    redis_cache_status: "live_computed",
    support_kpis: [
      {
        key: "total_conversations",
        label: "Total Conversations",
        category: "support_operations",
        value: null,
        formatted_value: null,
        unit: null,
        data_status: "unavailable",
        availability_reason: "Customer conversations require Inbox & Messaging module (planned).",
        window_type: "period",
        formula: "COUNT(conversations)",
        data_source: "conversations",
        empty_behavior: "show_dash",
        detail_href: null,
      },
      {
        key: "open_conversations",
        label: "Open Conversations",
        category: "support_operations",
        value: null,
        formatted_value: null,
        unit: null,
        data_status: "unavailable",
        availability_reason: "Customer conversations require Inbox & Messaging module (planned).",
        window_type: "current_state",
        formula: "COUNT(conversations WHERE status = 'open')",
        data_source: "conversations",
        empty_behavior: "show_dash",
        detail_href: null,
      },
      {
        key: "ai_resolved_conversations",
        label: "AI Resolved",
        category: "support_operations",
        value: null,
        formatted_value: null,
        unit: null,
        data_status: "unavailable",
        availability_reason: "Customer conversations require Inbox & Messaging module (planned).",
        window_type: "period",
        formula: "COUNT(conversations WHERE resolved_by = 'ai')",
        data_source: "conversations",
        empty_behavior: "show_dash",
        detail_href: null,
      },
      {
        key: "human_escalated_conversations",
        label: "Human Escalated",
        category: "support_operations",
        value: null,
        formatted_value: null,
        unit: null,
        data_status: "unavailable",
        availability_reason: "Customer conversations require Inbox & Messaging module (planned).",
        window_type: "period",
        formula: "COUNT(conversations WHERE escalated = true)",
        data_source: "conversations",
        empty_behavior: "show_dash",
        detail_href: null,
      },
      {
        key: "avg_first_response_seconds",
        label: "Avg First Response",
        category: "support_operations",
        value: null,
        formatted_value: null,
        unit: "seconds",
        data_status: "unavailable",
        availability_reason: "Customer conversations require Inbox & Messaging module (planned).",
        window_type: "period",
        formula: "AVG(first_agent_message.created_at - conversation.created_at)",
        data_source: "conversations",
        empty_behavior: "show_dash",
        detail_href: null,
      },
      {
        key: "csat_score",
        label: "CSAT Score",
        category: "support_operations",
        value: null,
        formatted_value: null,
        unit: "/5.0",
        data_status: "unavailable",
        availability_reason: "Customer conversations require Inbox & Messaging module (planned).",
        window_type: "period",
        formula: "AVG(survey_rating)",
        data_source: "conversations",
        empty_behavior: "show_dash",
        detail_href: null,
      },
      {
        key: "resolution_rate",
        label: "Resolution Rate",
        category: "support_operations",
        value: null,
        formatted_value: null,
        unit: "%",
        data_status: "unavailable",
        availability_reason: "Customer conversations require Inbox & Messaging module (planned).",
        window_type: "period",
        formula: "(resolved / total) * 100",
        data_source: "conversations",
        empty_behavior: "show_dash",
        detail_href: null,
      },
      {
        key: "sla_breach_count",
        label: "SLA Breaches",
        category: "support_operations",
        value: null,
        formatted_value: null,
        unit: null,
        data_status: "unavailable",
        availability_reason: "Customer conversations require Inbox & Messaging module (planned).",
        window_type: "period",
        formula: "COUNT(breached_sla_tickets)",
        data_source: "conversations",
        empty_behavior: "show_dash",
        detail_href: null,
      },
    ],
    foundation_kpis: [
      {
        key: "onboarding_progress",
        label: "Setup Progress",
        category: "workspace_foundation",
        value: 60,
        formatted_value: "60%",
        unit: "%",
        data_status: "available",
        availability_reason: null,
        window_type: "current_state",
        formula: "(completed_steps / total_steps) * 100",
        data_source: "onboarding_progress",
        empty_behavior: "show_zero",
        detail_href: "/app/onboarding",
      },
      {
        key: "active_members",
        label: "Active Team",
        category: "workspace_foundation",
        value: 4,
        formatted_value: "4",
        unit: "members",
        data_status: "available",
        availability_reason: null,
        window_type: "current_state",
        formula: "COUNT(memberships WHERE status = 'active')",
        data_source: "organization_memberships",
        empty_behavior: "show_zero",
        detail_href: "/app/settings/team",
      },
      {
        key: "pending_invites",
        label: "Pending Invites",
        category: "workspace_foundation",
        value: 2,
        formatted_value: "2",
        unit: "invites",
        data_status: "available",
        availability_reason: null,
        window_type: "current_state",
        formula: "COUNT(invitations WHERE status = 'pending')",
        data_source: "team_invitations",
        empty_behavior: "show_zero",
        detail_href: "/app/settings/team",
      },
      {
        key: "indexed_sources",
        label: "Indexed Sources",
        category: "workspace_foundation",
        value: 2,
        formatted_value: "2",
        unit: "sources",
        data_status: "available",
        availability_reason: null,
        window_type: "current_state",
        formula: "COUNT(knowledge_sources WHERE status = 'indexed')",
        data_source: "knowledge_sources",
        empty_behavior: "show_zero",
        detail_href: "/app/onboarding/knowledge",
      },
      {
        key: "ai_runs",
        label: "AI Executions",
        category: "workspace_foundation",
        value: 18,
        formatted_value: "18",
        unit: "runs",
        data_status: "available",
        availability_reason: null,
        window_type: "period",
        formula: "COUNT(ai_execution_events)",
        data_source: "ai_execution_events",
        empty_behavior: "show_zero",
        detail_href: null,
      },
    ],
    trends: {
      organization_id: "org-1",
      window: {
        preset: "7d",
        start_at: "2026-11-20T00:00:00Z",
        end_at: "2026-11-27T00:00:00Z",
        label: "Last 7 Days",
        bucket_granularity: "day",
      },
      generated_at: "2026-11-27T00:00:00Z",
      support_conversations_available: false,
      support_conversations_message:
        "Customer conversations require Inbox & Messaging module (planned).",
      series: [
        {
          bucket: "2026-11-21T00:00:00Z",
          label: "Nov 21",
          ai_runs: 2,
          ai_succeeded: 2,
          ai_escalated: 0,
          ai_refused: 0,
          ai_failed: 0,
          knowledge_sources_added: 1,
          operational_events: 5,
        },
        {
          bucket: "2026-11-22T00:00:00Z",
          label: "Nov 22",
          ai_runs: 8,
          ai_succeeded: 8,
          ai_escalated: 0,
          ai_refused: 0,
          ai_failed: 0,
          knowledge_sources_added: 0,
          operational_events: 12,
        },
      ],
      totals_in_window: { operational_events: 17, ai_runs: 10 },
    },
    knowledge_health: {
      organization_id: "org-1",
      generated_at: "2026-11-27T00:00:00Z",
      total_sources: 3,
      indexed_sources: 2,
      processing_sources: 1,
      pending_sources: 0,
      failed_sources: 0,
      disabled_sources: 0,
      total_chunks: 142,
      redis_status: "healthy",
      qdrant_status: "pgvector",
      async_worker_available: true,
      vector_index_available: true,
      dependency_message: "Knowledge synchronization active.",
      recent_sources: [
        {
          id: "doc-1",
          name: "API Reference v2",
          source_type: "document",
          status: "indexed",
          chunk_count: 90,
          error_message: null,
          updated_at: "2026-11-26T12:00:00Z",
          last_synced_at: "2026-11-26T12:00:00Z",
        },
      ],
    },
    ai_health: {
      organization_id: "org-1",
      window: {
        preset: "7d",
        start_at: "2026-11-20T00:00:00Z",
        end_at: "2026-11-27T00:00:00Z",
        label: "Last 7 Days",
        bucket_granularity: "day",
      },
      generated_at: "2026-11-27T00:00:00Z",
      configured: true,
      agent_name: "Acme Assistant",
      provider: "openai",
      model_name: "gpt-4o",
      response_behavior: "grounded_rag",
      provider_ready: true,
      total_executions_in_window: 18,
      succeeded_executions: 17,
      refused_insufficient_evidence: 0,
      escalated_executions: 1,
      failed_or_unavailable_executions: 0,
      avg_latency_ms: 640.5,
      provider_capabilities: [
        {
          name: "openai",
          configured: true,
          adapter_available: true,
          detail: "OpenAI GPT-4o adapter verified",
        },
      ],
      conversation_metrics_available: false,
      instrumentation_note: "Telemetry verified.",
    },
    team_workload: {
      organization_id: "org-1",
      generated_at: "2026-11-27T00:00:00Z",
      scope: "organization",
      active_members_count: 4,
      disabled_members_count: 0,
      support_agents_count: 2,
      support_managers_count: 1,
      pending_invitations_count: 2,
      assigned_conversations_count: null,
      unassigned_conversations_count: null,
      role_distribution: [
        { role_slug: "owner", role_name: "Owner", member_count: 1 },
        { role_slug: "admin", role_name: "Admin", member_count: 1 },
        { role_slug: "agent", role_name: "Agent", member_count: 2 },
      ],
      inbox_operational: false,
      workload_note:
        "Agent live queue workloads will be displayed upon activation of the Inbox routing module.",
    },
    recent_activity: {
      organization_id: "org-1",
      generated_at: "2026-11-27T00:00:00Z",
      total: 2,
      limit: 10,
      offset: 0,
      has_more: false,
      audit_logs_included: true,
      items: [
        {
          id: "evt-1",
          source: "operational",
          category: "knowledge",
          action: "Knowledge Base Synchronized",
          outcome: "success",
          description: "Indexed 90 chunks from API Reference v2.",
          actor_user_id: "usr-admin-1",
          actor_name: "Sarah Chen",
          subject_type: "knowledge_source",
          subject_id: "doc-1",
          metadata: { chunks: 90 },
          created_at: "2026-11-26T12:00:00Z",
        },
        {
          id: "evt-2",
          source: "audit",
          category: "rbac",
          action: "Role Assigned to Member",
          outcome: "success",
          description: "Assigned Support Agent role to james@acme.example",
          actor_user_id: "usr-admin-1",
          actor_name: "Sarah Chen",
          subject_type: "membership",
          subject_id: "m-2",
          metadata: { target: "james@acme.example" },
          created_at: "2026-11-26T10:00:00Z",
        },
      ],
    },
  };
}

describe("Enterprise Application Shell & Dashboard UI", () => {
  let user: UserProfile;
  let switchOrgMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.clearAllMocks();
    currentPathname = "/app";
    user = makeMockUser();
    switchOrgMock = vi.fn().mockImplementation(async () => Promise.resolve(user));

    vi.spyOn(authProvider, "useAuth").mockReturnValue({
      user,
      status: "authenticated",
      reloadUser: vi.fn().mockResolvedValue(user),
      setAuthenticatedUser: vi.fn(),
      clearAuth: vi.fn(),
      signOut: vi.fn().mockResolvedValue(undefined),
      switchOrganization: switchOrgMock as any,
    });

    vi.spyOn(apiClient, "fetchDashboardOverview").mockResolvedValue(
      makeMockDashboardResponse(),
    );
  });

  describe("Application Shell & Navigation", () => {
    it("renders sidebar with navigation items and toggle for planned modules", async () => {
      render(
        <AppShell>
          <div>Shell Content</div>
        </AppShell>,
      );

      // Verify workspace brand and content
      expect(screen.getByText("Shell Content")).toBeInTheDocument();
      expect(screen.getByText("SupportGPT")).toBeInTheDocument();

      // Verify active navigation items exist
      expect(screen.getAllByText("Overview").length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText("Sources")).toBeInTheDocument();
      expect(screen.getByText("Team")).toBeInTheDocument();

      // Planned items toggle exists (initially shows planned modules)
      const hideToggle = screen.getByRole("button", { name: /hide planned modules/i });
      expect(hideToggle).toBeInTheDocument();
      expect(screen.getByText("Collections")).toBeInTheDocument();

      // Click to hide planned modules
      await userEvent.click(hideToggle);
      expect(screen.getByRole("button", { name: /show planned modules/i })).toBeInTheDocument();
      expect(screen.queryByText("Collections")).not.toBeInTheDocument();
    });

    it("renders workspace switcher with multi-tenant org list and switch action", async () => {
      render(
        <WorkspaceSwitcher
          workspaceName="Acme Support Corp"
        />,
      );

      // Current workspace name is visible on switch button
      const button = screen.getByRole("button", { name: /switch active organization/i });
      expect(button).toBeInTheDocument();
      expect(screen.getAllByText("Acme Support Corp").length).toBeGreaterThanOrEqual(1);

      // Open switcher dropdown
      await userEvent.click(button);

      // Shows alternate orgs
      expect(screen.getByText("Acme EMEA Subsidiary")).toBeInTheDocument();

      // Click alternate org triggers switch callback
      const emeaOption = screen.getByRole("option", { name: /acme emea subsidiary/i });
      await userEvent.click(emeaOption);
      expect(switchOrgMock).toHaveBeenCalledWith("org-2");
    });

    it("renders dynamic breadcrumbs based on pathname", () => {
      currentPathname = "/app/settings/team";
      render(<AppBreadcrumbs />);

      expect(screen.getByText("Workspace")).toBeInTheDocument();
      expect(screen.getByText("Administration")).toBeInTheDocument();
      expect(screen.getByText("Team")).toBeInTheDocument();
    });
  });

  describe("Overview Dashboard Telemetry & Metrics", () => {
    it("renders live foundation metrics and honest unavailable support KPIs", async () => {
      render(<DashboardView />);

      // Wait for data load
      await waitFor(() => {
        expect(screen.getByText("Acme Support Corp Overview")).toBeInTheDocument();
      });

      // Greeting
      expect(screen.getByText(/welcome back, sarah chen/i)).toBeInTheDocument();

      // Live Foundation KPIs
      expect(screen.getByText("Active Foundation Telemetry")).toBeInTheDocument();
      expect(screen.getByText("60%")).toBeInTheDocument();
      expect(screen.getByText("4")).toBeInTheDocument(); // active team

      // Canonical Support KPIs are honestly unavailable with formula view
      expect(screen.getByText("Canonical Support Performance")).toBeInTheDocument();
      expect(screen.getByText("Awaiting Inbox Module")).toBeInTheDocument();
      const dashes = screen.getAllByText("—");
      expect(dashes.length).toBeGreaterThanOrEqual(8);

      // Toggle metric formulas
      const formulaToggle = screen.getByRole("button", {
        name: /view metric formulas & specifications/i,
      });
      await userEvent.click(formulaToggle);
      expect(screen.getByText("Hide metric formulas")).toBeInTheDocument();
      expect(screen.getByText(/COUNT\(conversations\)/i)).toBeInTheDocument();
    });

    it("allows period switching and calls API with the selected window", async () => {
      render(<DashboardView />);

      await waitFor(() => {
        expect(screen.getByText("Acme Support Corp Overview")).toBeInTheDocument();
      });

      // Click "Last 24 Hours" tab
      const last24hButton = screen.getByRole("button", { name: "Last 24 Hours" });
      await userEvent.click(last24hButton);

      expect(apiClient.fetchDashboardOverview).toHaveBeenCalledWith({ period: "24h" });
    });

    it("renders knowledge health, AI agent configuration, and filterable activity stream", async () => {
      render(<DashboardView />);

      await waitFor(() => {
        expect(screen.getByText("Knowledge Base Health")).toBeInTheDocument();
      });

      // Knowledge Health Card
      expect(screen.getByText("pgvector")).toBeInTheDocument();
      expect(screen.getByText("API Reference v2")).toBeInTheDocument();
      expect(screen.getByText("90 chunks")).toBeInTheDocument();

      // AI Agent Configuration Card
      expect(screen.getByText("AI Agent Configuration")).toBeInTheDocument();
      expect(screen.getByText(/openai/i)).toBeInTheDocument();
      expect(screen.getByText("gpt-4o")).toBeInTheDocument();
      expect(screen.getByText(/641ms/i)).toBeInTheDocument();

      // Team Workload
      expect(screen.getByText("Team & Role Distribution")).toBeInTheDocument();
      expect(screen.getByText("4 Active")).toBeInTheDocument();

      // Activity Feed & Category Filter
      expect(screen.getByText("Workspace Activity & Operational Audit")).toBeInTheDocument();
      expect(screen.getByText("Knowledge Base Synchronized")).toBeInTheDocument();
      expect(screen.getByText("Role Assigned to Member")).toBeInTheDocument();

      // Filter by "audit"
      const auditFilterBtn = screen.getByRole("button", { name: "audit" });
      await userEvent.click(auditFilterBtn);

      expect(screen.getByText("Role Assigned to Member")).toBeInTheDocument();
      expect(screen.queryByText("Knowledge Base Synchronized")).not.toBeInTheDocument();
    });

    it("renders error state with retry connection button on failure", async () => {
      vi.spyOn(apiClient, "fetchDashboardOverview").mockRejectedValueOnce(
        new Error("Network connection lost"),
      );

      render(<DashboardView />);

      await waitFor(() => {
        expect(screen.getByText("Failed to Load Dashboard")).toBeInTheDocument();
      });

      expect(screen.getByText("Network connection lost")).toBeInTheDocument();

      // Click retry
      const retryBtn = screen.getByRole("button", { name: /retry connection/i });
      expect(retryBtn).toBeInTheDocument();
    });
  });
});
