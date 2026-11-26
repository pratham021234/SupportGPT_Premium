"use client";

import {
  AlertCircle,
  CheckCircle2,
  KeyRound,
  Loader2,
  Rocket,
  ShieldAlert,
  Users,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton, ActionLink } from "@/components/ui/button";
import {
  ApiClientError,
  completeOnboardingWorkflow,
  fetchOnboardingReadiness,
} from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { ReadinessEvaluationResponse } from "@/types/onboarding";

export function StepReview() {
  const { user } = useAuth();
  const { updateLocalState } = useOnboarding();
  const canComplete = hasOrgPermission(user, "organization.settings.manage");

  const [data, setData] = useState<ReadinessEvaluationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [completing, setCompleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const resp = await fetchOnboardingReadiness();
        if (!active) return;
        setData(resp);
        updateLocalState(resp.onboarding);
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof ApiClientError ? err.message : "Failed to evaluate readiness checks.",
        );
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [updateLocalState]);

  const handleComplete = async () => {
    if (!data) return;
    setError(null);
    setNotice(null);
    setCompleting(true);
    try {
      const resp = await completeOnboardingWorkflow({
        expected_version: data.onboarding.version,
        require_production_ready: false,
      });
      setData(resp);
      updateLocalState(resp.onboarding);
      setNotice("Workspace onboarding completed and persisted.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not complete onboarding.");
    } finally {
      setCompleting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-8 text-sm text-ink-secondary">
        <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
        <span>Running backend go-live readiness verification...</span>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="rounded-2xl border border-danger/30 bg-danger/10 p-6 text-sm text-danger">
        {error ?? "Unable to load go-live review."}
      </div>
    );
  }

  const isCompleted = data.onboarding.status === "completed";

  return (
    <div className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8">
      <div className="border-b border-line pb-5">
        <p className="font-mono text-xs text-ink-muted uppercase">Step 12 of 12</p>
        <h1 className="mt-1 font-display text-2xl font-semibold text-ink">
          Go-Live Review & Completion
        </h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          Backend readiness verification inspects saved workspace configurations separately from
          live external runtime dependencies.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-ok/30 bg-ok/10 p-3.5 text-xs text-ok"
        >
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      {isCompleted && (
        <div className="space-y-3 rounded-2xl border border-ok/35 bg-ok-soft/60 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-ok">
            <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
            <span>Onboarding Setup Complete</span>
          </div>
          <p className="text-xs leading-relaxed text-ink">
            {data.production_ready
              ? "Your workspace configuration and live dependencies are verified production-ready."
              : "Your workspace configuration is saved and marked complete. External dependencies (indexed knowledge, live AI credentials, and public widget runtime) must become healthy before routing live customer traffic."}
          </p>
          <div className="flex flex-wrap gap-2.5 pt-1">
            <ActionLink href="/app/settings/team" size="sm">
              <Users className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Team & Members</span>
            </ActionLink>
            <ActionLink href="/app/settings/roles" variant="outline" size="sm">
              <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Roles & Permissions</span>
            </ActionLink>
          </div>
        </div>
      )}

      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-semibold tracking-wider text-ink uppercase">
            Mandatory Workspace Configuration
          </h2>
          <span
            className={cn(
              "font-mono text-xs font-semibold",
              data.can_complete_setup ? "text-ok" : "text-warn",
            )}
          >
            {data.can_complete_setup ? "All mandatory setup complete" : "Action required"}
          </span>
        </div>

        <div className="divide-y divide-line rounded-xl border border-line bg-canvas">
          {data.setup_checks.map((item) => (
            <div
              key={item.key}
              className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
            >
              <div className="flex items-start gap-2.5">
                {item.passed ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden="true" />
                ) : (
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden="true" />
                )}
                <div>
                  <p className="font-semibold text-ink">{item.label}</p>
                  <p className="text-ink-secondary">{item.detail}</p>
                </div>
              </div>
              <Link
                href={item.action_route}
                className="font-medium text-accent underline-offset-4 hover:underline"
              >
                {item.passed ? "Review" : "Resolve"}
              </Link>
            </div>
          ))}
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-semibold tracking-wider text-ink uppercase">
            Production Go-Live External Dependencies
          </h2>
          <span
            className={cn(
              "font-mono text-xs font-semibold",
              data.production_ready ? "text-ok" : "text-warn",
            )}
          >
            {data.production_ready ? "Production Ready" : "Dependencies Pending"}
          </span>
        </div>

        <div className="divide-y divide-line rounded-xl border border-line bg-canvas">
          {data.live_dependencies.map((item) => (
            <div
              key={item.key}
              className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
            >
              <div className="flex items-start gap-2.5">
                {item.passed ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden="true" />
                ) : (
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
                )}
                <div>
                  <p className="font-semibold text-ink">{item.label}</p>
                  <p className="text-ink-secondary">{item.detail}</p>
                </div>
              </div>
              <Link
                href={item.action_route}
                className="font-medium text-ink-secondary underline-offset-4 hover:text-ink hover:underline"
              >
                Inspect
              </Link>
            </div>
          ))}
        </div>
      </div>

      {!isCompleted && (
        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-line pt-5">
          <p className="text-xs text-ink-muted">
            Completing setup marks configuration verified; live dependencies remain accurately
            tracked separately.
          </p>
          <ActionButton
            type="button"
            disabled={!canComplete || !data.can_complete_setup || completing}
            onClick={handleComplete}
          >
            <Rocket className="h-4 w-4" aria-hidden="true" />
            <span>{completing ? "Completing Setup..." : "Complete Workspace Onboarding"}</span>
          </ActionButton>
        </div>
      )}
    </div>
  );
}
