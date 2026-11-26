"use client";

import {
  AlertCircle,
  CheckCircle2,
  KeyRound,
  Loader2,
  Lock,
  Plus,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Users,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ActionButton, ActionLink } from "@/components/ui/button";
import {
  ApiClientError,
  createCustomRole,
  deleteCustomRole,
  fetchRbacPermissions,
  fetchRbacRoles,
} from "@/lib/api-client";
import { ACCESS_LEVEL_LABELS, formatPermissionCategory, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { PermissionDefinition, RoleSummary } from "@/types/rbac";

export function RolesDirectory() {
  const router = useRouter();
  const { user, clearAuth } = useAuth();
  const canReadRoles = hasOrgPermission(user, "roles.read");
  const canCreateRole = hasOrgPermission(user, "roles.create");
  const canDeleteRole = hasOrgPermission(user, "roles.delete");

  const [roles, setRoles] = useState<RoleSummary[]>([]);
  const [permissionsCatalog, setPermissionsCatalog] = useState<PermissionDefinition[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [loading, setLoading] = useState<boolean>(canReadRoles);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState<boolean>(false);
  const [newRoleName, setNewRoleName] = useState<string>("");
  const [newRoleSlug, setNewRoleSlug] = useState<string>("");
  const [newRoleDescription, setNewRoleDescription] = useState<string>("");
  const [selectedPermissions, setSelectedPermissions] = useState<Set<string>>(new Set());
  const [submittingCreate, setSubmittingCreate] = useState<boolean>(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const refreshRoles = useCallback(async () => {
    try {
      const resp = await fetchRbacRoles();
      setRoles(resp.roles);
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        clearAuth();
        router.replace("/sign-in?next=/app/settings/roles");
        return;
      }
      setError(err instanceof ApiClientError ? err.message : "Failed to load roles.");
    }
  }, [clearAuth, router]);

  useEffect(() => {
    let active = true;
    const init = async () => {
      if (!canReadRoles) {
        return;
      }
      try {
        const [rolesResp, permsResp] = await Promise.all([
          fetchRbacRoles(),
          fetchRbacPermissions(),
        ]);
        if (!active) return;
        setRoles(rolesResp.roles);
        setPermissionsCatalog(permsResp.permissions);
        setCategories(permsResp.categories);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiClientError && err.status === 401) {
          clearAuth();
          router.replace("/sign-in?next=/app/settings/roles");
          return;
        }
        setError(
          err instanceof ApiClientError
            ? err.message
            : "Unable to load organization role templates.",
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
  }, [canReadRoles, clearAuth, router]);

  const toggleNewPermission = (key: string) => {
    setSelectedPermissions((prev) => {
      const next = new Set(prev);
      if (next.has(key)) {
        next.delete(key);
      } else {
        next.add(key);
      }
      return next;
    });
  };

  const handleCreateCustomRole = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setNotice(null);

    if (newRoleName.trim().length < 2) {
      setError("Role name must be at least 2 characters.");
      return;
    }
    if (selectedPermissions.size === 0) {
      setError("Select at least one delegatable permission.");
      return;
    }

    setSubmittingCreate(true);
    try {
      const created = await createCustomRole({
        name: newRoleName.trim(),
        slug: newRoleSlug.trim() || undefined,
        description: newRoleDescription.trim(),
        permissions: Array.from(selectedPermissions),
      });
      await refreshRoles();
      setCreateOpen(false);
      setNewRoleName("");
      setNewRoleSlug("");
      setNewRoleDescription("");
      setSelectedPermissions(new Set());
      setNotice(`Created custom role "${created.name}".`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Unable to create custom role.");
    } finally {
      setSubmittingCreate(false);
    }
  };

  const handleDeleteCustomRole = async (role: RoleSummary) => {
    setDeletingId(role.id);
    setError(null);
    setNotice(null);
    try {
      await deleteCustomRole(role.id);
      setConfirmDeleteId(null);
      await refreshRoles();
      setNotice(`Deleted custom role "${role.name}".`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Unable to delete custom role.");
    } finally {
      setDeletingId(null);
    }
  };

  if (!canReadRoles) {
    return (
      <div className="mx-auto max-w-2xl rounded-2xl border border-line bg-surface p-8 text-center">
        <ShieldAlert className="mx-auto mb-3 h-7 w-7 text-warn" aria-hidden="true" />
        <h1 className="font-display text-xl font-semibold text-ink">
          Roles & Permissions Access Restricted
        </h1>
        <p className="mt-2 text-sm text-ink-secondary">
          Your current workspace roles do not include{" "}
          <code className="font-mono text-xs text-ink">roles.read</code>.
        </p>
      </div>
    );
  }

  const systemRoles = roles.filter((r) => r.is_system);
  const customRoles = roles.filter((r) => !r.is_system);
  const delegatableCatalog = permissionsCatalog.filter((p) => p.delegatable);
  const restrictedCount = permissionsCatalog.length - delegatableCatalog.length;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-line pb-6 sm:flex-row sm:items-end">
        <div>
          <p className="font-mono text-xs tracking-wider text-ink-muted uppercase">
            Enterprise RBAC Policies
          </p>
          <h1 className="mt-1 font-display text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
            Roles & Permissions
          </h1>
          <p className="mt-2 text-sm text-ink-secondary">
            Inspect protected system role templates or tailor custom workspace roles within your
            delegatable permissions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {hasOrgPermission(user, "members.read") && (
            <ActionLink href="/app/settings/team" variant="outline" size="sm">
              <Users className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Team Directory</span>
            </ActionLink>
          )}
          {canCreateRole && (
            <ActionButton
              type="button"
              size="sm"
              onClick={() => {
                setError(null);
                setNotice(null);
                setCreateOpen((prev) => !prev);
              }}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{createOpen ? "Close Builder" : "Create Custom Role"}</span>
            </ActionButton>
          )}
        </div>
      </div>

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

      {createOpen && canCreateRole && (
        <form
          onSubmit={handleCreateCustomRole}
          className="shadow-sg-sm space-y-5 rounded-2xl border border-accent/35 bg-surface p-6"
        >
          <div className="border-b border-line pb-4">
            <p className="font-mono text-[11px] font-semibold tracking-wider text-accent uppercase">
              New Custom Role
            </p>
            <h2 className="mt-1 text-base font-semibold text-ink">Define Custom Workspace Role</h2>
            {restrictedCount > 0 && (
              <p className="mt-1 text-xs text-ink-secondary">
                Only permissions held by your account are available for delegation (
                {restrictedCount} elevated permissions omitted).
              </p>
            )}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-ink">Role Name</span>
              <input
                type="text"
                required
                value={newRoleName}
                onChange={(e) => setNewRoleName(e.target.value)}
                placeholder="e.g., Tier 2 Escalation Lead"
                className="h-10 w-full rounded-lg border border-line-strong bg-canvas px-3 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
              />
            </label>
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-ink">Slug (optional)</span>
              <input
                type="text"
                value={newRoleSlug}
                onChange={(e) => setNewRoleSlug(e.target.value)}
                placeholder="tier_2_escalation_lead"
                className="h-10 w-full rounded-lg border border-line-strong bg-canvas px-3 font-mono text-xs text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
              />
            </label>
          </div>

          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-ink">Description</span>
            <input
              type="text"
              value={newRoleDescription}
              onChange={(e) => setNewRoleDescription(e.target.value)}
              placeholder="Handles escalated customer conversations and QA reviews."
              className="h-10 w-full rounded-lg border border-line-strong bg-canvas px-3 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </label>

          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold tracking-wide text-ink uppercase">
                Delegatable Permissions ({selectedPermissions.size} selected)
              </span>
            </div>
            <div className="grid max-h-96 gap-4 overflow-y-auto pr-1 md:grid-cols-2">
              {categories.map((category) => {
                const items = delegatableCatalog.filter((p) => p.resource === category);
                if (items.length === 0) return null;
                return (
                  <div key={category} className="rounded-xl border border-line bg-canvas/70 p-3.5">
                    <h3 className="mb-2.5 text-xs font-semibold text-ink">
                      {formatPermissionCategory(category)}
                    </h3>
                    <div className="space-y-2">
                      {items.map((perm) => (
                        <label
                          key={perm.key}
                          className="flex cursor-pointer items-start gap-2.5 text-xs"
                        >
                          <input
                            type="checkbox"
                            checked={selectedPermissions.has(perm.key)}
                            onChange={() => toggleNewPermission(perm.key)}
                            className="mt-0.5 h-3.5 w-3.5 rounded border-line-strong text-accent"
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center justify-between gap-2">
                              <code className="font-mono text-[11px] text-ink">{perm.key}</code>
                              <span className="rounded bg-elevated px-1.5 py-0.5 text-[10px] text-ink-secondary">
                                {ACCESS_LEVEL_LABELS[perm.access_level]}
                              </span>
                            </div>
                            <p className="mt-0.5 text-[11px] text-ink-secondary">
                              {perm.description}
                            </p>
                          </div>
                        </label>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="flex items-center justify-end gap-2.5 border-t border-line pt-4">
            <ActionButton
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setCreateOpen(false)}
            >
              Cancel
            </ActionButton>
            <ActionButton type="submit" size="sm" disabled={submittingCreate}>
              {submittingCreate ? "Creating Role..." : "Create Custom Role"}
            </ActionButton>
          </div>
        </form>
      )}

      {loading ? (
        <div
          role="status"
          className="flex items-center justify-center gap-2.5 rounded-2xl border border-line bg-surface p-12 text-sm text-ink-secondary"
        >
          <Loader2 className="h-5 w-5 animate-spin text-accent" aria-hidden="true" />
          <span>Loading roles and permission templates...</span>
        </div>
      ) : (
        <div className="space-y-8">
          <section aria-label="Custom Organization Roles" className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-ink">
                Custom Workspace Roles ({customRoles.length})
              </h2>
            </div>

            {customRoles.length === 0 ? (
              <div className="rounded-2xl border border-line bg-surface p-6 text-sm text-ink-secondary">
                No custom roles have been created yet for this organization. Create a custom role
                when your workflow needs granular permission bundles beyond the built-in templates.
              </div>
            ) : (
              <div className="grid gap-3.5 md:grid-cols-2">
                {customRoles.map((role) => (
                  <div
                    key={role.id}
                    className="flex flex-col justify-between gap-4 rounded-2xl border border-line bg-surface p-5"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <h3 className="text-base font-semibold text-ink">{role.name}</h3>
                            <span className="rounded bg-accent-soft px-2 py-0.5 text-[11px] font-medium text-accent">
                              Custom
                            </span>
                          </div>
                          <p className="mt-0.5 font-mono text-[11px] text-ink-muted">{role.slug}</p>
                        </div>
                        {!role.delegatable && (
                          <span className="inline-flex items-center gap-1 rounded bg-warn/10 px-2 py-0.5 text-[11px] font-medium text-warn">
                            <Lock className="h-3 w-3" aria-hidden="true" />
                            Restricted
                          </span>
                        )}
                      </div>

                      <p className="mt-2.5 text-xs leading-relaxed text-ink-secondary">
                        {role.description || "Custom workspace permission profile."}
                      </p>

                      <div className="mt-3 flex flex-wrap items-center gap-3 font-mono text-[11px] text-ink-muted">
                        <span>{role.permission_count} permissions</span>
                        <span>{role.member_count} members assigned</span>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
                      <ActionLink
                        href={`/app/settings/roles/${role.id}`}
                        variant="outline"
                        size="sm"
                      >
                        <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{role.can_edit ? "Edit Permissions" : "Inspect Matrix"}</span>
                      </ActionLink>

                      {canDeleteRole && role.delegatable && (
                        <>
                          {confirmDeleteId === role.id ? (
                            <div className="flex items-center gap-1.5">
                              <ActionButton
                                type="button"
                                variant="secondary"
                                size="sm"
                                disabled={deletingId === role.id}
                                onClick={() => handleDeleteCustomRole(role)}
                                className="border-danger/40 text-danger"
                              >
                                {deletingId === role.id ? "Deleting..." : "Confirm Delete"}
                              </ActionButton>
                              <ActionButton
                                type="button"
                                variant="ghost"
                                size="sm"
                                onClick={() => setConfirmDeleteId(null)}
                              >
                                Cancel
                              </ActionButton>
                            </div>
                          ) : (
                            <ActionButton
                              type="button"
                              variant="ghost"
                              size="sm"
                              disabled={role.member_count > 0}
                              title={
                                role.member_count > 0
                                  ? "Unassign all members before deleting this role."
                                  : "Delete custom role"
                              }
                              onClick={() => setConfirmDeleteId(role.id)}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-danger" aria-hidden="true" />
                              <span>Delete</span>
                            </ActionButton>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section aria-label="System Role Templates" className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-ink">
                System Role Templates ({systemRoles.length})
              </h2>
              <span className="text-xs text-ink-muted">Protected templates (read-only)</span>
            </div>

            <div className="grid gap-3.5 md:grid-cols-2">
              {systemRoles.map((role) => (
                <div
                  key={role.id}
                  className="flex flex-col justify-between gap-4 rounded-2xl border border-line bg-surface p-5"
                >
                  <div>
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-base font-semibold text-ink">{role.name}</h3>
                          <span className="inline-flex items-center gap-1 rounded border border-line bg-elevated px-2 py-0.5 text-[11px] font-medium text-ink-secondary">
                            <ShieldCheck className="h-3 w-3 text-ok" aria-hidden="true" />
                            System
                          </span>
                        </div>
                        <p className="mt-0.5 font-mono text-[11px] text-ink-muted">{role.slug}</p>
                      </div>
                    </div>

                    <p className="mt-2.5 text-xs leading-relaxed text-ink-secondary">
                      {role.description}
                    </p>

                    <div className="mt-3 flex flex-wrap items-center gap-3 font-mono text-[11px] text-ink-muted">
                      <span>{role.permission_count} permissions</span>
                      <span>{role.member_count} members assigned</span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between border-t border-line pt-3">
                    <ActionLink href={`/app/settings/roles/${role.id}`} variant="outline" size="sm">
                      <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Inspect Permission Matrix</span>
                    </ActionLink>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
