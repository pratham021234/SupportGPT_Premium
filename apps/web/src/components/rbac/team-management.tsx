"use client";

import {
  AlertCircle,
  CheckCircle2,
  KeyRound,
  Loader2,
  Lock,
  Search,
  ShieldAlert,
  UserCheck,
  UserCog,
  UserMinus,
  Users,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { TeamInvitationsPanel } from "@/components/onboarding/team-invitations-panel";
import { ActionButton, ActionLink } from "@/components/ui/button";
import {
  ApiClientError,
  fetchOrganizationMembers,
  fetchRbacRoles,
  setMemberRoles,
  updateMemberStatus,
} from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { OrganizationMember, RoleSummary } from "@/types/rbac";

export function TeamManagement() {
  const router = useRouter();
  const { user, reloadUser, clearAuth } = useAuth();
  const canReadMembers = hasOrgPermission(user, "members.read");
  const canManageMembers = hasOrgPermission(user, "members.manage");
  const canAssignRoles = hasOrgPermission(user, "roles.assign");
  const canReadRoles = hasOrgPermission(user, "roles.read");
  const orgFallbackName = user?.current_organization?.name ?? "";

  const [members, setMembers] = useState<OrganizationMember[]>([]);
  const [organizationName, setOrganizationName] = useState<string>(orgFallbackName);
  const [totalCount, setTotalCount] = useState<number>(0);
  const [roles, setRoles] = useState<RoleSummary[]>([]);
  const [delegatableRoleIds, setDelegatableRoleIds] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState<boolean>(canReadMembers);
  const [searchInput, setSearchInput] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [editingMember, setEditingMember] = useState<OrganizationMember | null>(null);
  const [selectedRoleIds, setSelectedRoleIds] = useState<Set<string>>(new Set());
  const [savingRoles, setSavingRoles] = useState<boolean>(false);
  const [statusActionId, setStatusActionId] = useState<string | null>(null);

  const loadData = useCallback(
    async (search = "", status = "all") => {
      if (!canReadMembers) {
        setLoading(false);
        return;
      }
      setError(null);
      try {
        const [membersResp, rolesResp] = await Promise.all([
          fetchOrganizationMembers({ search, status }),
          fetchRbacRoles(),
        ]);
        setMembers(membersResp.members);
        setOrganizationName(membersResp.organization_name || orgFallbackName);
        setTotalCount(membersResp.total);
        setDelegatableRoleIds(new Set(membersResp.delegatable_role_ids));
        setRoles(rolesResp.roles);
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 401) {
          clearAuth();
          router.replace("/sign-in?next=/app/settings/team");
          return;
        }
        setError(
          err instanceof ApiClientError
            ? err.message
            : "Unable to load organization members right now.",
        );
      } finally {
        setLoading(false);
      }
    },
    [canReadMembers, clearAuth, orgFallbackName, router],
  );

  useEffect(() => {
    let active = true;
    const init = async () => {
      if (!canReadMembers) {
        return;
      }
      try {
        const [membersResp, rolesResp] = await Promise.all([
          fetchOrganizationMembers(),
          fetchRbacRoles(),
        ]);
        if (!active) return;
        setMembers(membersResp.members);
        setOrganizationName(membersResp.organization_name || orgFallbackName);
        setTotalCount(membersResp.total);
        setDelegatableRoleIds(new Set(membersResp.delegatable_role_ids));
        setRoles(rolesResp.roles);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiClientError && err.status === 401) {
          clearAuth();
          router.replace("/sign-in?next=/app/settings/team");
          return;
        }
        setError(
          err instanceof ApiClientError
            ? err.message
            : "Unable to load organization members right now.",
        );
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };
    void init();
    return () => {
      active = false;
    };
  }, [canReadMembers, clearAuth, orgFallbackName, router]);

  const handleFilterSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setNotice(null);
    setLoading(true);
    await loadData(searchInput, statusFilter);
  };

  const handleClearFilters = async () => {
    setSearchInput("");
    setStatusFilter("all");
    setNotice(null);
    setLoading(true);
    await loadData("", "all");
  };

  const openRoleEditor = (member: OrganizationMember) => {
    setError(null);
    setNotice(null);
    setEditingMember(member);
    setSelectedRoleIds(new Set(member.roles.map((r) => r.id)));
  };

  const toggleRoleSelection = (roleId: string) => {
    setSelectedRoleIds((prev) => {
      const next = new Set(prev);
      if (next.has(roleId)) {
        next.delete(roleId);
      } else {
        next.add(roleId);
      }
      return next;
    });
  };

  const editingMemberHasRestrictedRole = editingMember
    ? editingMember.roles.some((assigned) => !delegatableRoleIds.has(assigned.id))
    : false;

  const handleSaveRoles = async () => {
    if (!editingMember || selectedRoleIds.size === 0) {
      setError("Select at least one role for this member.");
      return;
    }
    setSavingRoles(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await setMemberRoles(
        editingMember.membership_id,
        Array.from(selectedRoleIds),
      );
      setMembers((prev) =>
        prev.map((item) => (item.membership_id === updated.membership_id ? updated : item)),
      );
      setEditingMember(null);
      setNotice(`Updated roles for ${updated.full_name}.`);
      if (updated.user_id === user?.id) {
        await reloadUser();
      }
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Unable to update member role assignments.",
      );
    } finally {
      setSavingRoles(false);
    }
  };

  const handleStatusToggle = async (member: OrganizationMember) => {
    const nextStatus = member.membership_status === "active" ? "suspended" : "active";
    setStatusActionId(member.membership_id);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateMemberStatus(member.membership_id, nextStatus);
      setMembers((prev) =>
        prev.map((item) => (item.membership_id === updated.membership_id ? updated : item)),
      );
      setNotice(
        `${updated.full_name} is now ${updated.membership_status === "active" ? "active" : "suspended"}.`,
      );
      if (updated.user_id === user?.id) {
        await reloadUser();
      }
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to update organization member status.",
      );
    } finally {
      setStatusActionId(null);
    }
  };

  if (!canReadMembers) {
    return (
      <div className="mx-auto max-w-2xl rounded-2xl border border-line bg-surface p-8 text-center">
        <ShieldAlert className="mx-auto mb-3 h-7 w-7 text-warn" aria-hidden="true" />
        <h1 className="font-display text-xl font-semibold text-ink">
          Team Directory Access Restricted
        </h1>
        <p className="mt-2 text-sm text-ink-secondary">
          Your current organization roles do not include the{" "}
          <code className="font-mono text-xs text-ink">members.read</code> permission required to
          inspect workspace members.
        </p>
        {canReadRoles && (
          <div className="mt-5">
            <ActionLink href="/app/settings/roles" variant="outline" size="sm">
              <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
              <span>View Permitted Roles</span>
            </ActionLink>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-line pb-6 sm:flex-row sm:items-end">
        <div>
          <p className="font-mono text-xs tracking-wider text-ink-muted uppercase">
            Organization Access Control
          </p>
          <h1 className="mt-1 font-display text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
            Team & Members
          </h1>
          <p className="mt-2 text-sm text-ink-secondary">
            Manage verified memberships, multi-role assignments, and active workspace access for{" "}
            <span className="font-medium text-ink">{organizationName || "your organization"}</span>.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {canReadRoles && (
            <ActionLink href="/app/settings/roles" variant="outline" size="sm">
              <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Manage Roles</span>
            </ActionLink>
          )}
        </div>
      </div>

      <form
        onSubmit={handleFilterSubmit}
        className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4 sm:flex-row sm:items-center"
      >
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-ink-muted"
            aria-hidden="true"
          />
          <input
            type="search"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Filter members by name or work email..."
            aria-label="Filter members by name or work email"
            className="h-10 w-full rounded-lg border border-line-strong bg-canvas pr-3 pl-9 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by membership status"
          className="h-10 rounded-lg border border-line-strong bg-canvas px-3 text-sm text-ink focus:border-accent focus:outline-none"
        >
          <option value="all">All statuses</option>
          <option value="active">Active only</option>
          <option value="suspended">Suspended only</option>
        </select>
        <ActionButton type="submit" variant="secondary" size="sm" className="h-10 px-4">
          Apply Filter
        </ActionButton>
      </form>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-sm text-danger"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-xl border border-ok/30 bg-ok/10 p-3.5 text-sm text-ok"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      {editingMember && (
        <section
          aria-label="Assign roles to member"
          className="shadow-sg-sm rounded-2xl border border-accent/35 bg-surface p-5 sm:p-6"
        >
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-4">
            <div>
              <p className="font-mono text-[11px] font-semibold tracking-wider text-accent uppercase">
                Multi-Role Assignment
              </p>
              <h2 className="mt-1 text-base font-semibold text-ink">
                Assign roles for {editingMember.full_name}
              </h2>
              <p className="text-xs text-ink-secondary">{editingMember.email}</p>
            </div>
            <ActionButton
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setEditingMember(null)}
            >
              Cancel
            </ActionButton>
          </div>

          {editingMemberHasRestrictedRole && (
            <div className="mt-4 flex items-start gap-2 rounded-lg border border-warn/30 bg-warn/10 p-3 text-xs text-ink">
              <Lock className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
              <span>
                This member holds at least one role containing permissions outside your current
                authorization scope. Those assignments cannot be modified by your account.
              </span>
            </div>
          )}

          <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
            {roles.map((role) => {
              const checked = selectedRoleIds.has(role.id);
              const isDelegatable = delegatableRoleIds.has(role.id) && role.delegatable;
              const disabled = !isDelegatable || editingMemberHasRestrictedRole;
              return (
                <label
                  key={role.id}
                  className={cn(
                    "flex items-start gap-3 rounded-xl border p-3.5 transition-colors",
                    checked ? "border-accent bg-accent-soft/45" : "border-line bg-canvas/70",
                    disabled
                      ? "cursor-not-allowed opacity-65"
                      : "cursor-pointer hover:border-line-strong",
                  )}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={disabled}
                    onChange={() => toggleRoleSelection(role.id)}
                    className="mt-1 h-4 w-4 rounded border-line-strong text-accent focus:ring-accent"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-ink">{role.name}</span>
                      <span className="rounded bg-elevated px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary">
                        {role.is_system ? "System" : "Custom"}
                      </span>
                      {!isDelegatable && (
                        <span className="inline-flex items-center gap-1 rounded bg-warn/10 px-1.5 py-0.5 text-[10px] font-medium text-warn">
                          <Lock className="h-2.5 w-2.5" aria-hidden="true" />
                          Restricted
                        </span>
                      )}
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs text-ink-secondary">
                      {role.description}
                    </p>
                    <p className="mt-1 font-mono text-[11px] text-ink-muted">
                      {role.permission_count} permissions
                    </p>
                  </div>
                </label>
              );
            })}
          </div>

          <div className="mt-5 flex flex-wrap items-center justify-end gap-2.5">
            <ActionButton
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setEditingMember(null)}
            >
              Close
            </ActionButton>
            <ActionButton
              type="button"
              size="sm"
              disabled={savingRoles || editingMemberHasRestrictedRole || selectedRoleIds.size === 0}
              onClick={handleSaveRoles}
            >
              {savingRoles ? "Saving Roles..." : "Save Role Assignments"}
            </ActionButton>
          </div>
        </section>
      )}

      {loading ? (
        <div
          role="status"
          className="flex items-center justify-center gap-2.5 rounded-2xl border border-line bg-surface p-12 text-sm text-ink-secondary"
        >
          <Loader2 className="h-5 w-5 animate-spin text-accent" aria-hidden="true" />
          <span>Loading workspace members...</span>
        </div>
      ) : members.length === 0 ? (
        <div className="rounded-2xl border border-line bg-surface p-10 text-center">
          <Users className="mx-auto mb-3 h-7 w-7 text-ink-muted" aria-hidden="true" />
          <h2 className="text-base font-semibold text-ink">No matching members found</h2>
          <p className="mt-1.5 text-sm text-ink-secondary">
            No organization members matched your current search or status filter.
          </p>
          <div className="mt-4">
            <ActionButton type="button" variant="outline" size="sm" onClick={handleClearFilters}>
              Reset Filters
            </ActionButton>
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          {members.map((member) => {
            const memberHoldsRestricted = member.roles.some(
              (assigned) => !delegatableRoleIds.has(assigned.id),
            );
            const isActive = member.membership_status === "active";

            return (
              <div
                key={member.membership_id}
                className="rounded-2xl border border-line bg-surface p-5 transition-colors hover:border-line-strong"
              >
                <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-base font-semibold text-ink">{member.full_name}</span>
                      <span
                        className={cn(
                          "rounded-md px-2 py-0.5 text-[11px] font-medium",
                          isActive
                            ? "border border-ok/25 bg-ok/10 text-ok"
                            : "border border-warn/30 bg-warn/10 text-warn",
                        )}
                      >
                        {isActive ? "Active" : "Suspended"}
                      </span>
                      {!member.is_email_verified && (
                        <span className="rounded-md border border-line bg-elevated px-2 py-0.5 text-[11px] text-ink-secondary">
                          Email Unverified
                        </span>
                      )}
                      {member.user_id === user?.id && (
                        <span className="rounded-md border border-accent/25 bg-accent-soft px-2 py-0.5 text-[11px] font-medium text-accent">
                          You
                        </span>
                      )}
                    </div>

                    <p className="text-xs text-ink-secondary">{member.email}</p>

                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      {member.roles.map((role) => (
                        <Link
                          key={role.id}
                          href={canReadRoles ? `/app/settings/roles/${role.id}` : "#"}
                          className={cn(
                            "inline-flex items-center gap-1 rounded-md border px-2.5 py-0.5 text-xs font-medium",
                            role.slug === "owner"
                              ? "border-accent/30 bg-accent-soft text-accent"
                              : "border-line bg-elevated text-ink",
                            !canReadRoles && "pointer-events-none",
                          )}
                        >
                          <span>{role.name}</span>
                        </Link>
                      ))}
                      <span className="pl-1 font-mono text-[11px] text-ink-muted">
                        {member.effective_permissions.length} effective permissions
                      </span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {canAssignRoles && (
                      <ActionButton
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={memberHoldsRestricted}
                        onClick={() => openRoleEditor(member)}
                      >
                        <UserCog className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Manage Roles</span>
                      </ActionButton>
                    )}

                    {canManageMembers && (
                      <ActionButton
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={statusActionId === member.membership_id || memberHoldsRestricted}
                        onClick={() => handleStatusToggle(member)}
                      >
                        {isActive ? (
                          <>
                            <UserMinus className="h-3.5 w-3.5 text-warn" aria-hidden="true" />
                            <span>
                              {statusActionId === member.membership_id ? "Updating..." : "Suspend"}
                            </span>
                          </>
                        ) : (
                          <>
                            <UserCheck className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
                            <span>
                              {statusActionId === member.membership_id ? "Updating..." : "Activate"}
                            </span>
                          </>
                        )}
                      </ActionButton>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {!loading && totalCount === 1 && !searchInput.trim() && statusFilter === "all" && (
        <div className="rounded-xl border border-line bg-elevated/60 p-4 text-xs leading-relaxed text-ink-secondary">
          Your workspace currently has 1 verified member. Invite additional team members below or
          via workspace onboarding.
        </div>
      )}

      <div className="border-t border-line pt-6">
        <TeamInvitationsPanel onChanged={() => loadData(searchInput, statusFilter)} />
      </div>
    </div>
  );
}
