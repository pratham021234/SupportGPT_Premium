"use client";

import {
  AlertCircle,
  CheckCircle2,
  Laptop,
  Loader2,
  LogOut,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ActionButton } from "@/components/ui/button";
import {
  ApiClientError,
  fetchUserSessions,
  logoutAllSessions,
  revokeUserSession,
} from "@/lib/api-client";
import { useAuth } from "@/providers/auth-provider";
import type { SessionInfo } from "@/types/auth";

function formatTimestamp(iso: string): string {
  try {
    return new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

export function SessionsManager() {
  const router = useRouter();
  const { user, clearAuth } = useAuth();
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionId, setActionId] = useState<string | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadSessions = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const resp = await fetchUserSessions();
      setSessions(resp.sessions);
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        clearAuth();
        router.replace("/sign-in?next=/account/sessions");
        return;
      }
      setError(err instanceof ApiClientError ? err.message : "Failed to load active sessions.");
    } finally {
      setLoading(false);
    }
  }, [clearAuth, router]);

  useEffect(() => {
    let active = true;
    const initSessions = async () => {
      try {
        const resp = await fetchUserSessions();
        if (!active) return;
        setSessions(resp.sessions);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiClientError && err.status === 401) {
          clearAuth();
          router.replace("/sign-in?next=/account/sessions");
          return;
        }
        setError(err instanceof ApiClientError ? err.message : "Failed to load active sessions.");
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };
    void initSessions();
    return () => {
      active = false;
    };
  }, [clearAuth, router]);

  const handleRevokeOne = async (session: SessionInfo) => {
    setError(null);
    setNotice(null);
    setActionId(session.id);
    try {
      await revokeUserSession(session.id);
      if (session.is_current) {
        clearAuth();
        router.replace("/sign-in");
        return;
      }
      setSessions((prev) => prev.filter((item) => item.id !== session.id));
      setNotice("Selected session has been revoked.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to revoke session.");
    } finally {
      setActionId(null);
    }
  };

  const handleLogoutOthers = async () => {
    setError(null);
    setNotice(null);
    setBulkBusy(true);
    try {
      const resp = await logoutAllSessions(true);
      setNotice(resp.message);
      await loadSessions();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to sign out other sessions.");
    } finally {
      setBulkBusy(false);
    }
  };

  const handleLogoutAll = async () => {
    setError(null);
    setNotice(null);
    setBulkBusy(true);
    try {
      await logoutAllSessions(false);
      clearAuth();
      router.replace("/sign-in");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to sign out all sessions.");
      setBulkBusy(false);
    }
  };

  const otherSessionCount = sessions.filter((s) => !s.is_current).length;

  return (
    <div className="space-y-8">
      {/* User & Workspace Summary */}
      <div className="shadow-sg-xs flex flex-col justify-between gap-6 rounded-2xl border border-line bg-surface p-6 sm:flex-row sm:items-center">
        <div className="space-y-1.5">
          <p className="font-mono text-xs font-medium tracking-wider text-accent uppercase">
            Authenticated Account &amp; Sessions
          </p>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Active Security Sessions
          </h1>
          {user && (
            <p className="text-sm text-ink-secondary">
              Signed in as <strong className="text-ink">{user.full_name}</strong> ({user.email})
              {user.current_organization
                ? ` · Workspace: ${user.current_organization.name} (${user.current_organization.role})`
                : ""}
            </p>
          )}
        </div>

        <div className="flex flex-wrap gap-2.5">
          <ActionButton
            type="button"
            variant="outline"
            size="sm"
            disabled={bulkBusy || loading || otherSessionCount === 0}
            onClick={handleLogoutOthers}
          >
            Sign out other sessions
          </ActionButton>
          <ActionButton
            type="button"
            variant="secondary"
            size="sm"
            disabled={bulkBusy || loading}
            onClick={handleLogoutAll}
          >
            <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Sign out all devices</span>
          </ActionButton>
        </div>
      </div>

      {notice && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-xl border border-ok/30 bg-ok-soft p-4 text-sm text-ok"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-danger/30 bg-danger-soft p-4 text-sm text-danger"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div
          role="status"
          className="flex items-center justify-center gap-3 rounded-2xl border border-line bg-surface p-12"
        >
          <Loader2 className="h-5 w-5 animate-spin text-accent" aria-hidden="true" />
          <span className="text-sm text-ink-secondary">Loading active sessions...</span>
        </div>
      ) : sessions.length === 0 ? (
        <div className="rounded-2xl border border-line bg-surface p-10 text-center">
          <p className="text-base font-semibold text-ink">No active sessions found</p>
        </div>
      ) : (
        <ul className="space-y-3" aria-label="Active authentication sessions">
          {sessions.map((session) => (
            <li
              key={session.id}
              className="shadow-sg-xs flex flex-col justify-between gap-4 rounded-2xl border border-line-strong bg-surface p-5 sm:flex-row sm:items-center"
            >
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-2.5">
                  <Laptop className="h-4.5 w-4.5 shrink-0 text-accent" aria-hidden="true" />
                  <span className="text-sm font-semibold text-ink">
                    {session.device_label ?? "Web Session"}
                  </span>
                  {session.is_current && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-ok-soft px-2.5 py-0.5 font-mono text-[11px] font-medium text-ok">
                      <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                      Current session
                    </span>
                  )}
                  {session.remember_me && (
                    <span className="rounded-full border border-line bg-elevated px-2 py-0.5 font-mono text-[10px] text-ink-muted">
                      Extended (30d)
                    </span>
                  )}
                </div>

                <dl className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-ink-secondary">
                  <div>
                    <dt className="inline text-ink-muted">Created: </dt>
                    <dd className="inline">{formatTimestamp(session.created_at)}</dd>
                  </div>
                  <div>
                    <dt className="inline text-ink-muted">Last active: </dt>
                    <dd className="inline">{formatTimestamp(session.last_active_at)}</dd>
                  </div>
                  <div>
                    <dt className="inline text-ink-muted">Expires: </dt>
                    <dd className="inline">{formatTimestamp(session.expires_at)}</dd>
                  </div>
                  {session.ip_address_masked && (
                    <div>
                      <dt className="inline text-ink-muted">Network: </dt>
                      <dd className="inline font-mono">{session.ip_address_masked}</dd>
                    </div>
                  )}
                </dl>

                {session.user_agent && (
                  <p
                    className="truncate font-mono text-[11px] text-ink-muted"
                    title={session.user_agent}
                  >
                    {session.user_agent}
                  </p>
                )}
              </div>

              <div className="shrink-0">
                <ActionButton
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={actionId === session.id || bulkBusy}
                  onClick={() => handleRevokeOne(session)}
                >
                  {actionId === session.id ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  <span>{session.is_current ? "Sign out this session" : "Revoke session"}</span>
                </ActionButton>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
