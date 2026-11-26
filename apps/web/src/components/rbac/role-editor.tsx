"use client";

import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Loader2,
  Lock,
  RotateCcw,
  Save,
  Search,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ActionButton } from "@/components/ui/button";
import {
  ApiClientError,
  fetchRbacPermissions,
  fetchRbacRole,
  updateCustomRole,
} from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { ACCESS_LEVEL_LABELS, formatPermissionCategory, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { PermissionDefinition, RoleDetail } from "@/types/rbac";

function setsEqual(a: Set<string>, b: Set<string>): boolean {
  if (a.size !== b.size) return false;
  for (const item of a) {
    if (!b.has(item)) return false;
  }
  return true;
}

export function RoleEditor({ roleId: explicitRoleId }: { roleId?: string }) {
  const params = useParams<{ roleId?: string }>();
  const resolvedRoleId = explicitRoleId ?? params?.roleId ?? "";
  const router = useRouter();
  const { user, reloadUser, clearAuth } = useAuth();
  const canReadRoles = hasOrgPermission(user, "roles.read");

  const [role, setRole] = useState<RoleDetail | null>(null);
  const [catalog, setCatalog] = useState<PermissionDefinition[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [loading, setLoading] = useState<boolean>(canReadRoles && Boolean(resolvedRoleId));
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [draftName, setDraftName] = useState<string>("");
  const [draftDescription, setDraftDescription] = useState<string>("");
  const [draftPermissions, setDraftPermissions] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState<boolean>(false);

  const [searchFilter, setSearchFilter] = useState<string>("");
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [grantedOnly, setGrantedOnly] = useState<boolean>(false);

  useEffect(() => {
    let active = true;
    const init = async () => {
      if (!canReadRoles || !resolvedRoleId) {
        return;
      }
      try {
        const [roleDetail, permsCatalog] = await Promise.all([
          fetchRbacRole(resolvedRoleId),
          fetchRbacPermissions(),
        ]);
        if (!active) return;
        setRole(roleDetail);
        setCatalog(permsCatalog.permissions);
        setCategories(permsCatalog.categories);
        setDraftName(roleDetail.name);
        setDraftDescription(roleDetail.description);
        setDraftPermissions(new Set(roleDetail.permissions));
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiClientError && err.status === 401) {
          clearAuth();
          router.replace(`/sign-in?next=/app/settings/roles/${resolvedRoleId}`);
          return;
        }
        setError(
          err instanceof ApiClientError ? err.message : "Unable to load role permission matrix.",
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
  }, [canReadRoles, clearAuth, resolvedRoleId, router]);

  const savedPermissions = useMemo(() => new Set(role?.permissions ?? []), [role?.permissions]);

  const isDirty = useMemo(() => {
    if (!role || !role.can_edit) return false;
    if (draftName.trim() !== role.name) return true;
    if (draftDescription.trim() !== role.description) return true;
    return !setsEqual(draftPermissions, savedPermissions);
  }, [draftDescription, draftName, draftPermissions, role, savedPermissions]);

  const isEditable = Boolean(role && !role.is_system && role.can_edit);

  const togglePermission = (perm: PermissionDefinition) => {
    if (!isEditable || !perm.delegatable) return;
    setNotice(null);
    setDraftPermissions((prev) => {
      const next = new Set(prev);
      if (next.has(perm.key)) {
        next.delete(perm.key);
      } else {
        next.add(perm.key);
      }
      return next;
    });
  };

  const handleReset = () => {
    if (!role) return;
    setDraftName(role.name);
    setDraftDescription(role.description);
    setDraftPermissions(new Set(role.permissions));
    setError(null);
    setNotice(null);
  };

  const handleSave = async () => {
    if (!role || !isEditable) return;
    setError(null);
    setNotice(null);

    if (draftName.trim().length < 2) {
      setError("Role name must be at least 2 characters.");
      return;
    }
    if (draftPermissions.size === 0) {
      setError("A role must retain at least one permission.");
      return;
    }

    setSaving(true);
    try {
      const updated = await updateCustomRole(role.id, {
        name: draftName.trim(),
        description: draftDescription.trim(),
        permissions: Array.from(draftPermissions),
      });
      setRole(updated);
      setDraftName(updated.name);
      setDraftDescription(updated.description);
      setDraftPermissions(new Set(updated.permissions));
      setNotice(`Saved changes to "${updated.name}".`);
      await reloadUser();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save role changes.");
    } finally {
      setSaving(false);
    }
  };

  if (!canReadRoles) {
    return (
      <div className="mx-auto max-w-2xl rounded-2xl border border-line bg-surface p-8 text-center">
        <ShieldAlert className="mx-auto mb-3 h-7 w-7 text-warn" aria-hidden="true" />
        <h1 className="font-display text-xl font-semibold text-ink">Access Restricted</h1>
        <p className="mt-2 text-sm text-ink-secondary">
          Your current organization roles do not include{" "}
          <code className="font-mono text-xs text-ink">roles.read</code>.
        </p>
      </div>
    );
  }

  if (loading) {
    return (
      <div
        role="status"
        className="mx-auto flex max-w-5xl items-center justify-center gap-2.5 rounded-2xl border border-line bg-surface p-12 text-sm text-ink-secondary"
      >
        <Loader2 className="h-5 w-5 animate-spin text-accent" aria-hidden="true" />
        <span>Loading permission matrix...</span>
      </div>
    );
  }

  if (!role) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 rounded-2xl border border-line bg-surface p-8 text-center">
        <AlertCircle className="mx-auto h-7 w-7 text-danger" aria-hidden="true" />
        <h1 className="font-display text-xl font-semibold text-ink">Role Not Found</h1>
        <p className="text-sm text-ink-secondary">
          {error ?? "The requested role could not be found in this organization."}
        </p>
        <Link
          href="/app/settings/roles"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-accent hover:underline"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>Back to Roles Directory</span>
        </Link>
      </div>
    );
  }

  const queryLower = searchFilter.trim().toLowerCase();

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <Link
          href="/app/settings/roles"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-secondary transition-colors hover:text-ink"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Back to Roles Directory</span>
        </Link>

        <div className="mt-3 flex flex-col justify-between gap-4 border-b border-line pb-5 sm:flex-row sm:items-end">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-display text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
                {role.name}
              </h1>
              {role.is_system ? (
                <span className="inline-flex items-center gap-1 rounded-md border border-line bg-elevated px-2.5 py-0.5 text-xs font-medium text-ink-secondary">
                  <ShieldCheck className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
                  System Template (Read-Only)
                </span>
              ) : (
                <span className="rounded-md border border-accent/30 bg-accent-soft px-2.5 py-0.5 text-xs font-medium text-accent">
                  Custom Role
                </span>
              )}
            </div>
            <p className="mt-1.5 font-mono text-xs text-ink-muted">
              slug: {role.slug} · {draftPermissions.size} permissions selected · {role.member_count}{" "}
              members assigned
            </p>
          </div>
        </div>
      </div>

      {role.is_system && (
        <div className="flex items-start gap-2.5 rounded-xl border border-line bg-elevated/70 p-4 text-xs text-ink-secondary">
          <Lock className="mt-0.5 h-4 w-4 shrink-0 text-ink-muted" aria-hidden="true" />
          <span>
            Global system role templates are immutable across organizations. Create a custom role in
            the Roles Directory when you need tailored permissions.
          </span>
        </div>
      )}

      {!role.is_system && !role.can_edit && (
        <div className="flex items-start gap-2.5 rounded-xl border border-warn/30 bg-warn/10 p-4 text-xs text-ink">
          <Lock className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
          <span>
            This role is read-only for your account because you lack{" "}
            <code className="font-mono">roles.update</code> or one or more permissions held by this
            role.
          </span>
        </div>
      )}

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

      {isDirty && (
        <div
          role="region"
          aria-label="Unsaved changes"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-accent/40 bg-accent-soft/60 px-4 py-3"
        >
          <span className="text-xs font-medium text-ink">
            You have unsaved permission or role metadata changes.
          </span>
          <div className="flex items-center gap-2">
            <ActionButton type="button" variant="outline" size="sm" onClick={handleReset}>
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Reset</span>
            </ActionButton>
            <ActionButton type="button" size="sm" disabled={saving} onClick={handleSave}>
              <Save className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{saving ? "Saving..." : "Save Changes"}</span>
            </ActionButton>
          </div>
        </div>
      )}

      <section className="grid gap-4 rounded-2xl border border-line bg-surface p-5 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Role Name</span>
          <input
            type="text"
            disabled={!isEditable}
            value={draftName}
            onChange={(e) => setDraftName(e.target.value)}
            className="h-10 w-full rounded-lg border border-line-strong bg-canvas px-3 text-sm text-ink focus:border-accent focus:outline-none disabled:cursor-not-allowed disabled:opacity-65"
          />
        </label>
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-ink">Description</span>
          <input
            type="text"
            disabled={!isEditable}
            value={draftDescription}
            onChange={(e) => setDraftDescription(e.target.value)}
            className="h-10 w-full rounded-lg border border-line-strong bg-canvas px-3 text-sm text-ink focus:border-accent focus:outline-none disabled:cursor-not-allowed disabled:opacity-65"
          />
        </label>
      </section>

      <div className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-ink-muted"
            aria-hidden="true"
          />
          <input
            type="search"
            value={searchFilter}
            onChange={(e) => setSearchFilter(e.target.value)}
            placeholder="Filter permission keys or descriptions..."
            aria-label="Filter permissions"
            className="h-10 w-full rounded-lg border border-line-strong bg-canvas pr-3 pl-9 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
          />
        </div>
        <select
          value={selectedCategory}
          onChange={(e) => setSelectedCategory(e.target.value)}
          aria-label="Filter by permission category"
          className="h-10 rounded-lg border border-line-strong bg-canvas px-3 text-sm text-ink focus:border-accent focus:outline-none"
        >
          <option value="all">All 13 Categories</option>
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              {formatPermissionCategory(cat)}
            </option>
          ))}
        </select>
        <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-line px-3 py-2 text-xs font-medium text-ink">
          <input
            type="checkbox"
            checked={grantedOnly}
            onChange={(e) => setGrantedOnly(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-line-strong text-accent"
          />
          <span>Granted Only</span>
        </label>
      </div>

      <div className="space-y-4">
        {categories
          .filter((cat) => selectedCategory === "all" || cat === selectedCategory)
          .map((category) => {
            const categoryPerms = catalog.filter((perm) => {
              if (perm.resource !== category) return false;
              if (grantedOnly && !draftPermissions.has(perm.key)) return false;
              if (
                queryLower &&
                !perm.key.toLowerCase().includes(queryLower) &&
                !perm.description.toLowerCase().includes(queryLower)
              ) {
                return false;
              }
              return true;
            });
            if (categoryPerms.length === 0) return null;

            return (
              <section
                key={category}
                className="overflow-hidden rounded-2xl border border-line bg-surface"
              >
                <div className="flex items-center justify-between border-b border-line bg-elevated/60 px-5 py-3">
                  <h2 className="text-sm font-semibold text-ink">
                    {formatPermissionCategory(category)}
                  </h2>
                  <span className="font-mono text-[11px] text-ink-muted">
                    {categoryPerms.filter((p) => draftPermissions.has(p.key)).length} /{" "}
                    {categoryPerms.length} enabled
                  </span>
                </div>

                <div className="divide-y divide-line">
                  {categoryPerms.map((perm) => {
                    const checked = draftPermissions.has(perm.key);
                    const restrictedForActor = !perm.delegatable;
                    const disabled = !isEditable || restrictedForActor;

                    return (
                      <label
                        key={perm.key}
                        className={cn(
                          "flex items-start justify-between gap-4 px-5 py-3.5 transition-colors",
                          disabled ? "cursor-default" : "cursor-pointer hover:bg-canvas/60",
                        )}
                      >
                        <div className="flex items-start gap-3">
                          <input
                            type="checkbox"
                            checked={checked}
                            disabled={disabled}
                            onChange={() => togglePermission(perm)}
                            className="mt-1 h-4 w-4 rounded border-line-strong text-accent disabled:opacity-60"
                          />
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <code className="font-mono text-xs font-medium text-ink">
                                {perm.key}
                              </code>
                              <span
                                className={cn(
                                  "rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase",
                                  perm.access_level === "manage"
                                    ? "bg-warn/10 text-warn"
                                    : perm.access_level === "write"
                                      ? "bg-accent-soft text-accent"
                                      : "bg-elevated text-ink-secondary",
                                )}
                              >
                                {ACCESS_LEVEL_LABELS[perm.access_level]}
                              </span>
                              {restrictedForActor && (
                                <span className="inline-flex items-center gap-1 rounded bg-elevated px-1.5 py-0.5 text-[10px] text-ink-muted">
                                  <Lock className="h-2.5 w-2.5" aria-hidden="true" />
                                  Not delegatable
                                </span>
                              )}
                            </div>
                            <p className="mt-1 text-xs text-ink-secondary">{perm.description}</p>
                          </div>
                        </div>

                        <span
                          className={cn(
                            "shrink-0 rounded-md px-2 py-0.5 font-mono text-[11px]",
                            checked
                              ? "border border-ok/30 bg-ok/10 text-ok"
                              : "border border-line bg-canvas text-ink-muted",
                          )}
                        >
                          {checked ? "Granted" : "Denied"}
                        </span>
                      </label>
                    );
                  })}
                </div>
              </section>
            );
          })}
      </div>
    </div>
  );
}
