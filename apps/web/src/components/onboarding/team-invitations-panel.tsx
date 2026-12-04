"use client";

import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  MailPlus,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { ActionButton } from "@/components/ui/button";
import {
  ApiClientError,
  createTeamInvitations,
  fetchTeamInvitations,
  resendTeamInvitation,
  revokeTeamInvitation,
} from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { TeamInvitation, TeamInvitationsListResponse } from "@/types/onboarding";

function parseEmailList(raw: string): string[] {
  return Array.from(
    new Set(
      raw
        .split(/[\s,;]+/)
        .map((s) => s.trim().toLowerCase())
        .filter(Boolean),
    ),
  );
}

export function TeamInvitationsPanel({ onChanged }: { onChanged?: () => void | Promise<void> }) {
  const { user } = useAuth();
  const canReadInvites =
    hasOrgPermission(user, "members.read") || hasOrgPermission(user, "members.manage");
  const canSendInvites =
    hasOrgPermission(user, "members.manage") && hasOrgPermission(user, "roles.assign");
  const canManageInvites = hasOrgPermission(user, "members.manage");

  const [data, setData] = useState<TeamInvitationsListResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(canReadInvites);
  const [emailsInput, setEmailsInput] = useState<string>("");
  const [selectedRoleIds, setSelectedRoleIds] = useState<Set<string>>(new Set());
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [actionBusyId, setActionBusyId] = useState<string | null>(null);
  const [confirmRevokeId, setConfirmRevokeId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadInvitations = useCallback(async () => {
    if (!canReadInvites) {
      setLoading(false);
      return;
    }
    try {
      const resp = await fetchTeamInvitations();
      setData(resp);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load invitations.");
    } finally {
      setLoading(false);
    }
  }, [canReadInvites]);

  useEffect(() => {
    let active = true;
    const init = async () => {
      if (!canReadInvites) return;
      try {
        const resp = await fetchTeamInvitations();
        if (!active) return;
        setData(resp);
      } catch (err) {
        if (!active) return;
        setError(err instanceof ApiClientError ? err.message : "Failed to load invitations.");
      } finally {
        if (active) setLoading(false);
      }
    };
    void init();
    return () => {
      active = false;
    };
  }, [canReadInvites]);

  const representedPermissions = useMemo(() => {
    if (!data) return [];
    const perms = new Set<string>();
    for (const role of data.delegatable_roles) {
      if (selectedRoleIds.has(role.id)) {
        for (const key of role.permissions) {
          perms.add(key);
        }
      }
    }
    return Array.from(perms).sort();
  }, [data, selectedRoleIds]);

  const toggleRole = (roleId: string) => {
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

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setNotice(null);

    const parsedEmails = parseEmailList(emailsInput);
    if (parsedEmails.length === 0) {
      setError("Enter at least one work email address.");
      return;
    }
    if (selectedRoleIds.size === 0) {
      setError("Select at least one delegatable role for the invitation.");
      return;
    }

    setSubmitting(true);
    try {
      const resp = await createTeamInvitations({
        emails: parsedEmails,
        role_ids: Array.from(selectedRoleIds),
      });
      setEmailsInput("");
      setSelectedRoleIds(new Set());
      const hasFailedDelivery = resp.invitations.some(
        (inv) => inv.delivery_status === "delivery_failed",
      );
      if (hasFailedDelivery) {
        setError(resp.message);
      } else {
        setNotice(resp.message);
      }
      await loadInvitations();
      await onChanged?.();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Unable to send invitations.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleResend = async (inv: TeamInvitation) => {
    setActionBusyId(inv.id);
    setError(null);
    setNotice(null);
    try {
      const updated = await resendTeamInvitation(inv.id);
      if (updated.delivery_status === "sent") {
        setNotice(`Resent invitation email to ${updated.email}.`);
      } else if (updated.delivery_status === "delivery_failed") {
        setError(`Could not deliver invitation email to ${updated.email}. Please try again.`);
      } else {
        setNotice(
          `Rotated invitation token for ${updated.email} (delivery status: ${updated.delivery_status ?? "provider_unconfigured"}).`,
        );
      }
      await loadInvitations();
      await onChanged?.();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to resend invitation.");
    } finally {
      setActionBusyId(null);
    }
  };

  const handleRevoke = async (inv: TeamInvitation) => {
    setActionBusyId(inv.id);
    setError(null);
    setNotice(null);
    try {
      await revokeTeamInvitation(inv.id);
      setConfirmRevokeId(null);
      setNotice(`Revoked invitation for ${inv.email}.`);
      await loadInvitations();
      await onChanged?.();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to revoke invitation.");
    } finally {
      setActionBusyId(null);
    }
  };

  if (!canReadInvites) {
    return (
      <div className="rounded-xl border border-line bg-surface p-6 text-xs text-ink-secondary">
        Your organization role does not allow inspecting team invitations.
      </div>
    );
  }

  return (
    <div className="space-y-6">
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

      {canSendInvites && (
        <form
          onSubmit={handleSubmit}
          className="space-y-5 rounded-2xl border border-line bg-surface p-5 sm:p-6"
        >
          <div className="flex items-center gap-2 border-b border-line pb-3">
            <MailPlus className="h-4 w-4 text-accent" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-ink">Invite Team Members</h2>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="invite-emails" className="block text-xs font-medium text-ink">
              Work email address(es)
            </label>
            <textarea
              id="invite-emails"
              rows={2}
              value={emailsInput}
              onChange={(e) => setEmailsInput(e.target.value)}
              placeholder="alex@company.com, maya@company.com"
              className="w-full rounded-xl border border-line-strong bg-canvas px-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
            <p className="text-[11px] text-ink-muted">
              Enter one or multiple addresses separated by commas or new lines (max 10 per batch).
            </p>
          </div>

          <div className="space-y-2">
            <span className="block text-xs font-medium text-ink">
              Select delegatable role(s) (Organization Owner cannot be granted by invite)
            </span>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {data?.delegatable_roles.map((role) => {
                const checked = selectedRoleIds.has(role.id);
                return (
                  <label
                    key={role.id}
                    className={cn(
                      "flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-xs transition-colors",
                      checked ? "border-accent bg-accent-soft/45" : "border-line bg-canvas/70",
                    )}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleRole(role.id)}
                      className="mt-0.5 h-4 w-4 rounded border-line-strong text-accent"
                    />
                    <div>
                      <span className="font-semibold text-ink">{role.name}</span>
                      <p className="mt-0.5 line-clamp-2 text-[11px] text-ink-secondary">
                        {role.description}
                      </p>
                      <span className="mt-1 inline-block font-mono text-[10px] text-ink-muted">
                        {role.permission_count} permissions
                      </span>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>

          {representedPermissions.length > 0 && (
            <div className="rounded-xl border border-line bg-elevated/60 p-3.5">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-ink">
                <ShieldCheck className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
                <span>Permissions Granted ({representedPermissions.length})</span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {representedPermissions.slice(0, 18).map((perm) => (
                  <code
                    key={perm}
                    className="rounded border border-line bg-surface px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary"
                  >
                    {perm}
                  </code>
                ))}
                {representedPermissions.length > 18 && (
                  <span className="font-mono text-[10px] text-ink-muted">
                    +{representedPermissions.length - 18} more
                  </span>
                )}
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <ActionButton type="submit" size="sm" disabled={submitting}>
              <MailPlus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{submitting ? "Creating Invitations..." : "Send Invitations"}</span>
            </ActionButton>
          </div>
        </form>
      )}

      <div className="space-y-3 rounded-2xl border border-line bg-surface p-5 sm:p-6">
        <div className="flex items-center justify-between border-b border-line pb-3">
          <h3 className="text-sm font-semibold text-ink">Invitations ({data?.total ?? 0})</h3>
        </div>

        {loading ? (
          <div className="flex items-center gap-2 py-6 text-xs text-ink-secondary">
            <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
            <span>Loading invitations...</span>
          </div>
        ) : !data || data.invitations.length === 0 ? (
          <p className="py-4 text-xs text-ink-secondary">
            No pending or historical team invitations yet.
          </p>
        ) : (
          <div className="divide-y divide-line">
            {data.invitations.map((inv) => {
              const isPending = inv.status === "pending";
              const isExpired = inv.status === "expired";
              return (
                <div
                  key={inv.id}
                  className="flex flex-col justify-between gap-3 py-3.5 sm:flex-row sm:items-center"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-ink">{inv.email}</span>
                      <span
                        className={cn(
                          "rounded px-2 py-0.5 text-[10px] font-semibold uppercase",
                          inv.status === "accepted"
                            ? "bg-ok/15 text-ok"
                            : inv.status === "pending"
                              ? "bg-accent-soft text-accent"
                              : inv.status === "expired"
                                ? "bg-warn/15 text-warn"
                                : "bg-danger/10 text-danger",
                        )}
                      >
                        {inv.status}
                      </span>
                      {inv.delivery_status && (
                        <span className="font-mono text-[10px] text-ink-muted">
                          delivery: {inv.delivery_status}
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {inv.role_names.map((rname) => (
                        <span
                          key={rname}
                          className="rounded border border-line bg-canvas px-2 py-0.5 text-[11px] text-ink-secondary"
                        >
                          {rname}
                        </span>
                      ))}
                    </div>
                  </div>

                  {canManageInvites && (isPending || isExpired) && (
                    <div className="flex flex-wrap items-center gap-2">
                      {canSendInvites && (
                        <ActionButton
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={actionBusyId === inv.id}
                          onClick={() => handleResend(inv)}
                        >
                          <RefreshCw className="h-3 w-3" aria-hidden="true" />
                          <span>Resend</span>
                        </ActionButton>
                      )}
                      {isPending &&
                        (confirmRevokeId === inv.id ? (
                          <div className="flex items-center gap-1.5">
                            <ActionButton
                              type="button"
                              variant="secondary"
                              size="sm"
                              disabled={actionBusyId === inv.id}
                              onClick={() => handleRevoke(inv)}
                              className="border-danger/40 text-danger"
                            >
                              Confirm Revoke
                            </ActionButton>
                            <ActionButton
                              type="button"
                              variant="ghost"
                              size="sm"
                              onClick={() => setConfirmRevokeId(null)}
                            >
                              Cancel
                            </ActionButton>
                          </div>
                        ) : (
                          <ActionButton
                            type="button"
                            variant="ghost"
                            size="sm"
                            onClick={() => setConfirmRevokeId(inv.id)}
                          >
                            <XCircle className="h-3.5 w-3.5 text-danger" aria-hidden="true" />
                            <span>Revoke</span>
                          </ActionButton>
                        ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
