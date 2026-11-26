import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AcceptInviteView } from "@/components/onboarding/accept-invite-view";
import * as onboardingContext from "@/components/onboarding/onboarding-context";
import { StepAiSetup } from "@/components/onboarding/step-ai-setup";
import { StepKnowledge } from "@/components/onboarding/step-knowledge";
import { StepOrgProfile } from "@/components/onboarding/step-org-profile";
import { StepReview } from "@/components/onboarding/step-review";
import { StepWelcome } from "@/components/onboarding/step-welcome";
import { StepWidget } from "@/components/onboarding/step-widget";
import { TeamInvitationsPanel } from "@/components/onboarding/team-invitations-panel";
import * as apiClient from "@/lib/api-client";
import * as authProvider from "@/providers/auth-provider";
import type { UserProfile } from "@/types/auth";
import type { OnboardingStateResponse, ReadinessEvaluationResponse } from "@/types/onboarding";

const mockPush = vi.fn();
const mockReplace = vi.fn();
const mockRouter = {
  push: mockPush,
  replace: mockReplace,
  refresh: vi.fn(),
};
let mockSearchParams = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => mockRouter,
  usePathname: () => "/app/onboarding",
  useSearchParams: () => mockSearchParams,
}));

const FULL_PERMS = [
  "organization.read",
  "organization.update",
  "organization.settings.manage",
  "members.read",
  "members.manage",
  "roles.read",
  "roles.assign",
  "knowledge.read",
  "knowledge.create",
  "knowledge.update",
  "knowledge.delete",
  "ai.configure",
  "ai.playground.use",
  "integrations.read",
];

function makeUser(perms: string[] = FULL_PERMS): UserProfile {
  return {
    id: "u-owner",
    full_name: "Elena Vance",
    email: "elena@northstar.example",
    is_email_verified: true,
    status: "active",
    memberships: [
      {
        id: "org-1",
        name: "Northstar Support",
        slug: "northstar-support",
        role: "owner",
        roles: ["owner"],
        role_names: ["Organization Owner"],
        effective_permissions: perms,
        status: "active",
        is_default: true,
      },
    ],
    current_organization: {
      id: "org-1",
      name: "Northstar Support",
      slug: "northstar-support",
      role: "owner",
      roles: ["owner"],
      role_names: ["Organization Owner"],
      effective_permissions: perms,
      status: "active",
      is_default: true,
    },
  };
}

function makeOnboardingState(
  overrides: Partial<OnboardingStateResponse> = {},
): OnboardingStateResponse {
  return {
    id: "onb-1",
    organization_id: "org-1",
    organization_name: "Northstar Support",
    status: "in_progress",
    current_step: "organization_profile",
    completed_steps: ["welcome"],
    steps: [
      {
        key: "welcome",
        title: "Welcome",
        route: "/app/onboarding",
        optional: false,
        completed: true,
      },
      {
        key: "organization_profile",
        title: "Organization Profile",
        route: "/app/onboarding/organization",
        optional: false,
        completed: false,
      },
      {
        key: "go_live_review",
        title: "Go-Live Review",
        route: "/app/onboarding/review",
        optional: false,
        completed: false,
      },
    ],
    version: 2,
    started_at: "2026-01-01T00:00:00Z",
    last_activity_at: "2026-01-01T00:05:00Z",
    completed_at: null,
    can_complete_setup: false,
    production_ready: false,
    last_test_agent_outcome: null,
    ...overrides,
  };
}

function mockOnboarding(state: OnboardingStateResponse | null) {
  const value: onboardingContext.OnboardingContextValue = {
    state,
    loading: false,
    restricted: false,
    error: null,
    refreshState: vi.fn().mockResolvedValue(state),
    updateLocalState: vi.fn(),
  };
  vi.spyOn(onboardingContext, "useOnboarding").mockReturnValue(value);
  return value;
}

function mockAuth(user: UserProfile | null, status: authProvider.AuthStatus = "authenticated") {
  vi.spyOn(authProvider, "useAuth").mockReturnValue({
    status,
    user,
    reloadUser: vi.fn().mockResolvedValue(user),
    setAuthenticatedUser: vi.fn(),
    clearAuth: vi.fn(),
    signOut: vi.fn().mockResolvedValue(undefined),
  });
}

beforeEach(() => {
  vi.restoreAllMocks();
  mockPush.mockReset();
  mockReplace.mockReset();
  mockSearchParams = new URLSearchParams();
});

describe("Prompt 4 Onboarding & Invitations Frontend", () => {
  it("shows resumable progress on Welcome step and completed summary when finished", async () => {
    mockAuth(makeUser());
    mockOnboarding(makeOnboardingState());

    const user = userEvent.setup({ delay: null });
    const { rerender } = render(<StepWelcome />);

    expect(screen.getByText(/resumable progress:/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /resume setup/i }));
    expect(mockPush).toHaveBeenCalledWith("/app/onboarding/organization");

    mockOnboarding(
      makeOnboardingState({ status: "completed", completed_at: "2026-01-02T00:00:00Z" }),
    );
    rerender(<StepWelcome />);
    expect(screen.getByText(/workspace setup complete/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /revisit configuration wizard/i })).toBeInTheDocument();
  });

  it("validates and saves organization profile fields", async () => {
    mockAuth(makeUser());
    mockOnboarding(makeOnboardingState());

    vi.spyOn(apiClient, "fetchOrganizationProfile").mockResolvedValue({
      organization_id: "org-1",
      name: "Northstar Support",
      slug: "northstar-support",
      website_url: null,
      industry: null,
      company_size: null,
      country: null,
      timezone: "UTC",
      default_language: "en",
      support_email: null,
      description: null,
      onboarding_version: 2,
    });
    const saveSpy = vi.spyOn(apiClient, "updateOrganizationProfile").mockResolvedValue({
      organization_id: "org-1",
      name: "Northstar Enterprise",
      slug: "northstar-support",
      website_url: "https://northstar.example/",
      industry: null,
      company_size: null,
      country: "United States",
      timezone: "America/New_York",
      default_language: "en",
      support_email: "help@northstar.example",
      description: null,
      onboarding_version: 3,
    });

    const user = userEvent.setup({ delay: null });
    render(<StepOrgProfile />);

    const emailField = await screen.findByPlaceholderText(/support@company\.com/i);
    await user.type(screen.getByPlaceholderText(/united states/i), "United States");
    await user.type(emailField, "help@northstar.example");
    await user.click(screen.getByRole("button", { name: /save & continue/i }));

    await waitFor(() => {
      expect(saveSpy).toHaveBeenCalled();
    });
    expect(mockPush).toHaveBeenCalledWith("/app/onboarding/workspace");
  });

  it("renders TeamInvitationsPanel with role permission preview and creates invitations", async () => {
    mockAuth(makeUser());
    vi.spyOn(apiClient, "fetchTeamInvitations").mockResolvedValue({
      total: 0,
      invitations: [],
      delegatable_roles: [
        {
          id: "role-agent",
          organization_id: null,
          slug: "support_agent",
          name: "Support Agent",
          description: "Handles assigned conversations.",
          is_system: true,
          permission_count: 2,
          member_count: 0,
          delegatable: true,
          can_edit: false,
          can_delete: false,
          permissions: ["conversations.read_assigned", "tickets.update"],
        },
      ],
    });
    const createSpy = vi.spyOn(apiClient, "createTeamInvitations").mockResolvedValue({
      invitations: [
        {
          id: "inv-1",
          organization_id: "org-1",
          email: "sam@northstar.example",
          role_ids: ["role-agent"],
          role_names: ["Support Agent"],
          status: "pending",
          expires_at: "2026-01-05T00:00:00Z",
          accepted_at: null,
          revoked_at: null,
          last_sent_at: null,
          delivery_status: "smtp_unconfigured",
          created_at: "2026-01-02T00:00:00Z",
        },
      ],
      message: "Created 1 invitation(s), but outbound SMTP is not configured.",
    });

    const user = userEvent.setup({ delay: null });
    render(<TeamInvitationsPanel />);

    const roleCheckbox = await screen.findByLabelText(/support agent/i);
    await user.click(roleCheckbox);
    expect(await screen.findByText(/permissions granted \(2\)/i)).toBeInTheDocument();
    expect(screen.getByText("conversations.read_assigned")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/work email address/i), "sam@northstar.example");
    await user.click(screen.getByRole("button", { name: /send invitations/i }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith({
        emails: ["sam@northstar.example"],
        role_ids: ["role-agent"],
      });
    });
  });

  it("displays honest dependency status on Knowledge step and saves FAQ entries", async () => {
    mockAuth(makeUser());
    mockOnboarding(makeOnboardingState());

    vi.spyOn(apiClient, "fetchKnowledgeSources").mockResolvedValue({
      total: 0,
      sources: [],
      dependencies: {
        redis_status: "unavailable",
        qdrant_status: "unavailable",
        async_worker_available: false,
        vector_index_available: false,
        message: "Knowledge source validated and staged locally; vector indexing is pending.",
      },
    });
    const faqSpy = vi.spyOn(apiClient, "createKnowledgeFaq").mockResolvedValue({
      id: "ks-1",
      organization_id: "org-1",
      workspace_id: null,
      source_type: "faq",
      name: "Refund Policy FAQ",
      status: "pending",
      source_url: null,
      original_filename: null,
      mime_type: null,
      file_size_bytes: null,
      chunk_count: 1,
      error_message: null,
      source_metadata: {},
      last_synced_at: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    });

    const user = userEvent.setup({ delay: null });
    render(<StepKnowledge />);

    expect(await screen.findByText(/redis broker: unavailable/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /manual faq entry/i }));
    await user.click(screen.getByPlaceholderText(/enterprise billing cycle/i));
    await user.paste("Refund Policy FAQ");
    await user.click(screen.getByPlaceholderText(/how can workspace owners/i));
    await user.paste("How long is the refund window?");
    await user.click(screen.getByPlaceholderText(/workspace owners can update/i));
    await user.paste("Customers have 30 calendar days to request a refund.");
    await user.click(screen.getByRole("button", { name: /save faq entry/i }));

    await waitFor(() => {
      expect(faqSpy).toHaveBeenCalled();
    });
  });

  it("renders honest AI provider states, live widget preview, and readiness review completion", async () => {
    mockAuth(makeUser());
    mockOnboarding(makeOnboardingState());

    vi.spyOn(apiClient, "fetchAiAgentConfig").mockResolvedValue({
      configured: false,
      config: null,
      onboarding_version: 2,
      provider_capabilities: [
        {
          name: "gemini",
          configured: false,
          adapter_available: true,
          supported_models: ["gemini-2.5-flash"],
          detail: "API credentials for 'gemini' are not configured.",
        },
      ],
    });
    vi.spyOn(apiClient, "fetchKnowledgeSources").mockResolvedValue({
      total: 0,
      sources: [],
      dependencies: {
        redis_status: "unavailable",
        qdrant_status: "unavailable",
        async_worker_available: false,
        vector_index_available: false,
        message: "Unavailable",
      },
    });

    const { unmount } = render(<StepAiSetup />);
    expect(await screen.findByText("Key Unconfigured")).toBeInTheDocument();
    unmount();

    vi.spyOn(apiClient, "fetchWidgetConfig").mockResolvedValue({
      configured: false,
      config: null,
      onboarding_version: 2,
    });
    const user = userEvent.setup({ delay: null });
    const { unmount: unmountWidget } = render(<StepWidget />);
    const nameInput = await screen.findByDisplayValue("SupportGPT Help");
    await user.clear(nameInput);
    await user.type(nameInput, "Northstar Desk");
    expect(screen.getByText("Northstar Desk")).toBeInTheDocument();
    unmountWidget();

    const readyEval: ReadinessEvaluationResponse = {
      can_complete_setup: true,
      production_ready: false,
      deployment_state: "ready_for_setup_completion",
      setup_checks: [
        {
          key: "organization_profile",
          label: "Organization profile complete",
          category: "setup",
          mandatory_for_setup: true,
          mandatory_for_go_live: true,
          passed: true,
          status: "complete",
          detail: "Northstar Support",
          action_route: "/app/onboarding/organization",
        },
      ],
      live_dependencies: [
        {
          key: "widget_runtime_available",
          label: "Public widget delivery runtime deployed",
          category: "dependency",
          mandatory_for_setup: false,
          mandatory_for_go_live: true,
          passed: false,
          status: "pending_implementation",
          detail: "Pending implementation.",
          action_route: "/app/onboarding/install",
        },
      ],
      onboarding: makeOnboardingState({ can_complete_setup: true }),
    };

    vi.spyOn(apiClient, "fetchOnboardingReadiness").mockResolvedValue(readyEval);
    const completeSpy = vi.spyOn(apiClient, "completeOnboardingWorkflow").mockResolvedValue({
      ...readyEval,
      onboarding: makeOnboardingState({
        status: "completed",
        completed_at: "2026-01-03T00:00:00Z",
        can_complete_setup: true,
      }),
    });

    render(<StepReview />);
    await user.click(await screen.findByRole("button", { name: /complete workspace onboarding/i }));
    await waitFor(() => {
      expect(completeSpy).toHaveBeenCalled();
    });
    expect(await screen.findByText(/onboarding setup complete/i)).toBeInTheDocument();
  });

  it("handles team invitation inspection and acceptance flows cleanly", async () => {
    mockAuth(null, "unauthenticated");
    mockSearchParams = new URLSearchParams("token=valid-invite-token-123456");

    vi.spyOn(apiClient, "inspectTeamInvitation").mockResolvedValue({
      organization_name: "Northstar Support",
      role_names: ["Support Agent"],
      email_masked: "a***@northstar.example",
      status: "pending",
      valid: true,
      expires_at: "2026-01-05T00:00:00Z",
      email_matches_current_user: null,
    });

    render(<AcceptInviteView />);
    expect(await screen.findByText(/join northstar support/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /sign in to accept invitation/i })).toBeInTheDocument();
  });
});
