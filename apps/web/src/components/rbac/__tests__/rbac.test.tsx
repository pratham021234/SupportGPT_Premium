import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RoleEditor } from "@/components/rbac/role-editor";
import { RolesDirectory } from "@/components/rbac/roles-directory";
import { TeamManagement } from "@/components/rbac/team-management";
import * as apiClient from "@/lib/api-client";
import * as authProvider from "@/providers/auth-provider";
import type { UserProfile } from "@/types/auth";
import type {
  OrganizationMembersListResponse,
  PermissionCatalogResponse,
  RoleDetail,
  RoleSummary,
} from "@/types/rbac";

const mockPush = vi.fn();
const mockReplace = vi.fn();
const mockRefresh = vi.fn();
const mockRouter = {
  push: mockPush,
  replace: mockReplace,
  refresh: mockRefresh,
};
let mockParams: Record<string, string> = {};

vi.mock("next/navigation", () => ({
  useRouter: () => mockRouter,
  usePathname: () => "/app/settings/team",
  useParams: () => mockParams,
}));

const OWNER_PERMS = [
  "organization.read",
  "members.read",
  "members.manage",
  "roles.read",
  "roles.create",
  "roles.update",
  "roles.delete",
  "roles.assign",
  "tickets.read",
  "conversations.read",
  "billing.manage",
];

const ADMIN_PERMS = OWNER_PERMS.filter((p) => p !== "billing.manage");

function buildUser(perms: string[], roleSlug = "owner"): UserProfile {
  return {
    id: "user-actor",
    full_name: "Elena Vance",
    email: "elena@northstar.example",
    is_email_verified: true,
    status: "active",
    memberships: [
      {
        id: "org-1",
        name: "Northstar Support",
        slug: "northstar-support",
        role: roleSlug,
        roles: [roleSlug],
        role_names: [roleSlug === "owner" ? "Organization Owner" : "Organization Admin"],
        effective_permissions: perms,
        status: "active",
        is_default: true,
      },
    ],
    current_organization: {
      id: "org-1",
      name: "Northstar Support",
      slug: "northstar-support",
      role: roleSlug,
      roles: [roleSlug],
      role_names: [roleSlug === "owner" ? "Organization Owner" : "Organization Admin"],
      effective_permissions: perms,
      status: "active",
      is_default: true,
    },
  };
}

function mockAuthenticatedUser(user: UserProfile, reloadUser = vi.fn().mockResolvedValue(user)) {
  vi.spyOn(authProvider, "useAuth").mockReturnValue({
    status: "authenticated",
    user,
    reloadUser,
    setAuthenticatedUser: vi.fn(),
    clearAuth: vi.fn(),
    signOut: vi.fn().mockResolvedValue(undefined),
  });
}

const sampleCatalog: PermissionCatalogResponse = {
  categories: ["members", "roles", "tickets", "billing"],
  permissions: [
    {
      key: "members.read",
      resource: "members",
      action: "read",
      access_level: "read",
      description: "View organization members and statuses.",
      delegatable: true,
    },
    {
      key: "roles.read",
      resource: "roles",
      action: "read",
      access_level: "read",
      description: "Inspect role templates and permission matrices.",
      delegatable: true,
    },
    {
      key: "tickets.read",
      resource: "tickets",
      action: "read",
      access_level: "read",
      description: "View support tickets and queues.",
      delegatable: true,
    },
    {
      key: "billing.manage",
      resource: "billing",
      action: "manage",
      access_level: "manage",
      description: "Manage billing and subscriptions.",
      delegatable: false,
    },
  ],
};

const systemOwnerRole: RoleSummary = {
  id: "role-owner",
  organization_id: null,
  slug: "owner",
  name: "Organization Owner",
  description: "Full control including billing.",
  is_system: true,
  permission_count: 44,
  member_count: 1,
  delegatable: true,
  can_edit: false,
  can_delete: false,
  permissions: OWNER_PERMS,
};

const systemAgentRole: RoleSummary = {
  id: "role-agent",
  organization_id: null,
  slug: "support_agent",
  name: "Support Agent",
  description: "Handles assigned conversations and tickets.",
  is_system: true,
  permission_count: 10,
  member_count: 0,
  delegatable: true,
  can_edit: false,
  can_delete: false,
  permissions: ["tickets.read", "conversations.read"],
};

const customRoleSummary: RoleSummary = {
  id: "role-custom-qa",
  organization_id: "org-1",
  slug: "qa_lead",
  name: "QA Lead",
  description: "Quality assurance review role.",
  is_system: false,
  permission_count: 2,
  member_count: 0,
  delegatable: true,
  can_edit: true,
  can_delete: true,
  permissions: ["tickets.read", "members.read"],
};

beforeEach(() => {
  vi.restoreAllMocks();
  mockPush.mockReset();
  mockReplace.mockReset();
  mockRefresh.mockReset();
  mockParams = {};
  vi.spyOn(apiClient, "fetchTeamInvitations").mockResolvedValue({
    invitations: [],
    delegatable_roles: [],
    total: 0,
  });
});

describe("Enterprise RBAC Frontend UI", () => {
  it("renders Team Management single-owner empty state and saves multi-role assignments", async () => {
    const ownerUser = buildUser(OWNER_PERMS, "owner");
    const reloadSpy = vi.fn().mockResolvedValue(ownerUser);
    mockAuthenticatedUser(ownerUser, reloadSpy);

    const baseMember = {
      membership_id: "mem-1",
      user_id: "user-actor",
      full_name: "Elena Vance",
      email: "elena@northstar.example",
      user_status: "active",
      membership_status: "active",
      is_email_verified: true,
      is_default: true,
      roles: [{ id: "role-owner", slug: "owner", name: "Organization Owner", is_system: true }],
      effective_permissions: OWNER_PERMS,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const membersResponse: OrganizationMembersListResponse = {
      organization_id: "org-1",
      organization_name: "Northstar Support",
      total: 1,
      delegatable_role_ids: ["role-owner", "role-agent"],
      members: [baseMember],
    };

    vi.spyOn(apiClient, "fetchOrganizationMembers").mockResolvedValue(membersResponse);
    vi.spyOn(apiClient, "fetchRbacRoles").mockResolvedValue({
      roles: [systemOwnerRole, systemAgentRole],
      actor_permissions: OWNER_PERMS,
    });
    const setRolesSpy = vi.spyOn(apiClient, "setMemberRoles").mockResolvedValue({
      ...baseMember,
      roles: [
        { id: "role-owner", slug: "owner", name: "Organization Owner", is_system: true },
        { id: "role-agent", slug: "support_agent", name: "Support Agent", is_system: true },
      ],
    });

    const user = userEvent.setup({ delay: null });
    render(<TeamManagement />);

    expect(await screen.findByText("Elena Vance")).toBeInTheDocument();
    expect(screen.getByText(/your workspace currently has 1 verified member/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /manage roles/i }));
    const agentCheckbox = await screen.findByLabelText(/support agent/i);
    await user.click(agentCheckbox);
    await user.click(screen.getByRole("button", { name: /save role assignments/i }));

    await waitFor(() => {
      expect(setRolesSpy).toHaveBeenCalledWith("mem-1", ["role-owner", "role-agent"]);
    });
    expect(await screen.findByText(/updated roles for elena vance/i)).toBeInTheDocument();
    expect(reloadSpy).toHaveBeenCalled();
  });

  it("displays API conflict errors cleanly when last owner protection rejects status update", async () => {
    const ownerUser = buildUser(OWNER_PERMS, "owner");
    mockAuthenticatedUser(ownerUser);

    vi.spyOn(apiClient, "fetchOrganizationMembers").mockResolvedValue({
      organization_id: "org-1",
      organization_name: "Northstar Support",
      total: 1,
      delegatable_role_ids: ["role-owner", "role-agent"],
      members: [
        {
          membership_id: "mem-1",
          user_id: "user-actor",
          full_name: "Elena Vance",
          email: "elena@northstar.example",
          user_status: "active",
          membership_status: "active",
          is_email_verified: true,
          is_default: true,
          roles: [{ id: "role-owner", slug: "owner", name: "Organization Owner", is_system: true }],
          effective_permissions: OWNER_PERMS,
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
        },
      ],
    });
    vi.spyOn(apiClient, "fetchRbacRoles").mockResolvedValue({
      roles: [systemOwnerRole, systemAgentRole],
      actor_permissions: OWNER_PERMS,
    });
    vi.spyOn(apiClient, "updateMemberStatus").mockRejectedValue(
      new apiClient.ApiClientError(
        "Organizations must retain at least one active Organization Owner.",
        409,
        "last_owner_protected",
      ),
    );

    const user = userEvent.setup({ delay: null });
    render(<TeamManagement />);

    await user.click(await screen.findByRole("button", { name: /suspend/i }));
    expect(
      await screen.findByText(/must retain at least one active organization owner/i),
    ).toBeInTheDocument();
  });

  it("blocks non-delegatable permissions in Custom Role Builder and deletes custom roles", async () => {
    const adminUser = buildUser(ADMIN_PERMS, "admin");
    mockAuthenticatedUser(adminUser);

    vi.spyOn(apiClient, "fetchRbacRoles").mockResolvedValue({
      roles: [{ ...systemOwnerRole, delegatable: false }, customRoleSummary],
      actor_permissions: ADMIN_PERMS,
    });
    vi.spyOn(apiClient, "fetchRbacPermissions").mockResolvedValue(sampleCatalog);
    const createSpy = vi.spyOn(apiClient, "createCustomRole").mockResolvedValue({
      ...customRoleSummary,
      id: "role-custom-new",
      name: "Escalation Lead",
      slug: "escalation_lead",
      permissions: ["tickets.read"],
      permission_count: 1,
      permission_details: [],
    });
    const deleteSpy = vi
      .spyOn(apiClient, "deleteCustomRole")
      .mockResolvedValue({ message: "Custom role deleted." });

    const user = userEvent.setup({ delay: null });
    render(<RolesDirectory />);

    expect(await screen.findByText("QA Lead")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /create custom role/i }));

    // billing.manage is marked delegatable: false so it is omitted from delegatable checkboxes
    expect(screen.queryByText("billing.manage")).not.toBeInTheDocument();
    expect(screen.getByText(/1 elevated permissions omitted/i)).toBeInTheDocument();

    await user.type(screen.getByPlaceholderText(/tier 2 escalation lead/i), "Escalation Lead");
    await user.click(screen.getByLabelText(/tickets\.read/i));
    await user.click(screen.getByRole("button", { name: /^create custom role$/i }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith({
        name: "Escalation Lead",
        slug: undefined,
        description: "",
        permissions: ["tickets.read"],
      });
    });

    await user.click(screen.getByRole("button", { name: /^delete$/i }));
    await user.click(screen.getByRole("button", { name: /confirm delete/i }));
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith("role-custom-qa");
    });
  });

  it("supports permission matrix edits with unsaved changes banner and enforces read-only on system roles", async () => {
    const ownerUser = buildUser(OWNER_PERMS, "owner");
    mockAuthenticatedUser(ownerUser);

    const customDetail: RoleDetail = {
      ...customRoleSummary,
      permissions: ["tickets.read"],
      permission_count: 1,
      permission_details: [],
    };
    vi.spyOn(apiClient, "fetchRbacRole").mockResolvedValue(customDetail);
    vi.spyOn(apiClient, "fetchRbacPermissions").mockResolvedValue(sampleCatalog);
    const updateSpy = vi.spyOn(apiClient, "updateCustomRole").mockResolvedValue({
      ...customDetail,
      permissions: ["tickets.read", "members.read"],
      permission_count: 2,
    });

    const user = userEvent.setup({ delay: null });
    const { unmount } = render(<RoleEditor roleId="role-custom-qa" />);

    expect(await screen.findByText("QA Lead")).toBeInTheDocument();
    await user.click(screen.getByLabelText(/members\.read/i));
    expect(screen.getByText(/unsaved permission or role metadata changes/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /save changes/i }));
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith("role-custom-qa", {
        name: "QA Lead",
        description: "Quality assurance review role.",
        permissions: ["tickets.read", "members.read"],
      });
    });

    unmount();

    // System role inspection keeps checkboxes disabled
    vi.spyOn(apiClient, "fetchRbacRole").mockResolvedValue({
      ...systemOwnerRole,
      permission_details: [],
    });
    render(<RoleEditor roleId="role-owner" />);
    expect(await screen.findByText(/system template \(read-only\)/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/tickets\.read/i)).toBeDisabled();
  });

  it("shows access restricted message cleanly when user lacks required RBAC permissions", async () => {
    const viewerUser = buildUser(["analytics.read"], "analyst_viewer");
    mockAuthenticatedUser(viewerUser);
    const fetchMembersSpy = vi.spyOn(apiClient, "fetchOrganizationMembers");

    render(<TeamManagement />);
    expect(await screen.findByText(/team directory access restricted/i)).toBeInTheDocument();
    expect(fetchMembersSpy).not.toHaveBeenCalled();
  });
});
