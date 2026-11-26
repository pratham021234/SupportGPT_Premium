"use client";

import { AlertCircle, ArrowRight, KeyRound, Loader2, Users } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton, ActionLink } from "@/components/ui/button";
import { ApiClientError, fetchTeamOverview, updateOnboardingProgress } from "@/lib/api-client";
import type { TeamStructureOverviewResponse } from "@/types/onboarding";

export function StepTeamStructure() {
  const router = useRouter();
  const { state, updateLocalState } = useOnboarding();
  const [data, setData] = useState<TeamStructureOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [continuing, setContinuing] = useState(false);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const overview = await fetchTeamOverview();
        if (!active) return;
        setData(overview);
      } catch (err) {
        if (!active) return;
        setError(err instanceof ApiClientError ? err.message : "Failed to load team structure.");
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, []);

  const handleConfirmContinue = async () => {
    setContinuing(true);
    try {
      const next = await updateOnboardingProgress({
        current_step: "team_structure",
        mark_reviewed: true,
        expected_version: state?.version,
      });
      updateLocalState(next);
    } catch {
      // Read-only navigation safe
    } finally {
      setContinuing(false);
    }
    router.push("/app/onboarding/knowledge");
  };

  return (
    <div className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-5">
        <div>
          <p className="font-mono text-xs text-ink-muted uppercase">Step 5 of 12</p>
          <h1 className="mt-1 font-display text-2xl font-semibold text-ink">Team Structure</h1>
          <p className="mt-1.5 text-sm text-ink-secondary">
            Verified overview of active organization members, pending invitations, and assigned RBAC
            roles.
          </p>
        </div>
        <ActionLink href="/app/settings/team" variant="outline" size="sm">
          <Users className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Full Team Directory</span>
        </ActionLink>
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

      {loading ? (
        <div className="flex items-center gap-2 py-8 text-sm text-ink-secondary">
          <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
          <span>Loading workspace team overview...</span>
        </div>
      ) : data ? (
        <div className="space-y-6">
          <div className="grid gap-3.5 sm:grid-cols-3">
            <div className="rounded-xl border border-line bg-canvas p-4">
              <p className="font-mono text-[11px] text-ink-muted uppercase">Active Team Size</p>
              <p className="mt-1 text-2xl font-semibold text-ink">{data.team_size}</p>
            </div>
            <div className="rounded-xl border border-line bg-canvas p-4">
              <p className="font-mono text-[11px] text-ink-muted uppercase">Pending Invitations</p>
              <p className="mt-1 text-2xl font-semibold text-ink">
                {data.pending_invitations_count}
              </p>
            </div>
            <div className="rounded-xl border border-line bg-canvas p-4">
              <p className="font-mono text-[11px] text-ink-muted uppercase">Active Roles</p>
              <p className="mt-1 text-2xl font-semibold text-ink">
                {data.role_distribution.filter((r) => r.member_count > 0).length}
              </p>
            </div>
          </div>

          <div className="space-y-2.5">
            <h2 className="text-xs font-semibold tracking-wider text-ink uppercase">
              Role Distribution
            </h2>
            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {data.role_distribution.map((item) => (
                <div
                  key={item.role_id}
                  className="flex items-center justify-between rounded-xl border border-line bg-canvas px-3.5 py-2.5 text-xs"
                >
                  <span className="font-medium text-ink">{item.name}</span>
                  <span className="rounded bg-elevated px-2 py-0.5 font-mono text-[11px] text-ink-secondary">
                    {item.member_count}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-semibold tracking-wider text-ink uppercase">
                Current Organization Members
              </h2>
              <ActionLink href="/app/settings/roles" variant="ghost" size="sm">
                <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Manage Roles</span>
              </ActionLink>
            </div>
            <div className="divide-y divide-line rounded-xl border border-line bg-canvas">
              {data.members.map((member) => (
                <div
                  key={member.membership_id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
                >
                  <div>
                    <p className="font-semibold text-ink">{member.full_name}</p>
                    <p className="text-ink-secondary">{member.email}</p>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {member.roles.map((r) => (
                      <span
                        key={r.id}
                        className="rounded border border-accent/25 bg-accent-soft px-2 py-0.5 font-medium text-accent"
                      >
                        {r.name}
                      </span>
                    ))}
                    <span className="rounded border border-line bg-surface px-2 py-0.5 font-mono text-[10px] text-ink-secondary">
                      {member.membership_status}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      <div className="flex justify-end border-t border-line pt-4">
        <ActionButton type="button" onClick={handleConfirmContinue} disabled={continuing}>
          <span>{continuing ? "Saving..." : "Continue to Knowledge Sources"}</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </div>
  );
}
