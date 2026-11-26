"use client";

import {
  ArrowRight,
  Building2,
  CheckCircle2,
  Clock,
  KeyRound,
  Layers,
  Rocket,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton, ActionLink } from "@/components/ui/button";
import { startOnboardingWorkflow } from "@/lib/api-client";
import { hasAnyOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";

const PHASE_OVERVIEW = [
  {
    icon: Building2,
    title: "1. Organization & Workspace",
    detail: "Set company profile, localization timezone, support email, and workspace defaults.",
  },
  {
    icon: Users,
    title: "2. Team Invitations & Roles",
    detail: "Invite collaborators with least-privilege RBAC roles and inspect team structure.",
  },
  {
    icon: Layers,
    title: "3. Knowledge, AI & Human Support",
    detail: "Stage documents or URLs, select verified AI providers, and define escalation rules.",
  },
  {
    icon: Rocket,
    title: "4. Widget Preview, Testing & Review",
    detail: "Customize chat appearance, run live agent tests, and review go-live readiness.",
  },
];

export function StepWelcome() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const revisitMode = searchParams.get("revisit") === "1";
  const { user } = useAuth();
  const { state, updateLocalState } = useOnboarding();
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canConfigure = hasAnyOrgPermission(user, [
    "organization.settings.manage",
    "organization.update",
  ]);

  if (!state) return null;

  if (state.status === "completed" && !revisitMode) {
    return (
      <div className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line pb-5">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-ok-soft px-3 py-1 text-xs font-semibold text-ok">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Workspace Setup Complete</span>
            </div>
            <h1 className="mt-3 font-display text-2xl font-semibold text-ink">
              {state.organization_name} is configured
            </h1>
            <p className="mt-1.5 text-sm text-ink-secondary">
              Mandatory onboarding configuration has been saved and verified.
            </p>
          </div>
          <ActionLink href="/app/onboarding?revisit=1" variant="outline" size="sm">
            Revisit Configuration Wizard
          </ActionLink>
        </div>

        <div className="rounded-xl border border-line bg-canvas p-4 text-xs leading-relaxed text-ink-secondary">
          {state.production_ready ? (
            <span className="font-medium text-ok">
              All production go-live dependencies are ready.
            </span>
          ) : (
            <span>
              <strong className="text-ink">External Go-Live Dependencies Pending:</strong> Setup is
              complete, while live AI credentials, indexed vector sources, and/or public widget
              runtime remain pending. Inspect details in{" "}
              <strong className="text-ink">Go-Live Review</strong>.
            </span>
          )}
        </div>

        <div className="flex flex-wrap gap-3">
          <ActionLink href="/app/settings/team" size="sm">
            <Users className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Team & Members</span>
          </ActionLink>
          <ActionLink href="/app/settings/roles" variant="outline" size="sm">
            <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Roles & Permissions</span>
          </ActionLink>
          <ActionLink href="/app/onboarding/review" variant="ghost" size="sm">
            Inspect Go-Live Review
          </ActionLink>
        </div>
      </div>
    );
  }

  const currentMeta =
    state.steps.find((s) => s.key === state.current_step) ??
    state.steps.find((s) => s.key === "organization_profile");
  const resumeHref =
    currentMeta && currentMeta.key !== "welcome"
      ? currentMeta.route
      : "/app/onboarding/organization";
  const hasStarted = state.status !== "not_started";

  const handleStartOrContinue = async () => {
    setError(null);
    if (!hasStarted && canConfigure) {
      setStarting(true);
      try {
        const next = await startOnboardingWorkflow(state.version);
        updateLocalState(next);
        router.push("/app/onboarding/organization");
        return;
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not start onboarding.");
      } finally {
        setStarting(false);
      }
      return;
    }
    router.push(resumeHref);
  };

  return (
    <div className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8">
      <div className="space-y-3 border-b border-line pb-6">
        <div className="inline-flex items-center gap-2 rounded-full border border-accent/25 bg-accent-soft px-3 py-1 text-xs font-medium text-accent">
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Organization Onboarding</span>
        </div>
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
          Welcome, {user?.full_name ?? "Owner"}
        </h1>
        <p className="max-w-2xl text-sm leading-relaxed text-ink-secondary">
          Configure <strong className="text-ink">{state.organization_name}</strong> for reliable,
          knowledge-grounded customer support. All progress saves to your organization record so you
          and authorized team members can pause and resume safely across sessions.
        </p>
      </div>

      {hasStarted && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-accent/30 bg-accent-soft/45 px-4 py-3.5">
          <div className="flex items-center gap-2.5 text-xs text-ink">
            <Clock className="h-4 w-4 text-accent" aria-hidden="true" />
            <span>
              <strong>Resumable progress:</strong> {state.completed_steps.length} of{" "}
              {state.steps.length} steps validated · Status:{" "}
              <span className="font-mono">{state.status}</span>
            </span>
          </div>
          {currentMeta && (
            <span className="font-mono text-[11px] text-ink-secondary">
              Last step: {currentMeta.title}
            </span>
          )}
        </div>
      )}

      {!canConfigure && (
        <div className="flex items-start gap-2.5 rounded-xl border border-warn/30 bg-warn/10 p-4 text-xs text-ink">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
          <span>
            You have read-only visibility into onboarding progress. Authorized owners or admins can
            update organization settings and advance setup.
          </span>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {PHASE_OVERVIEW.map((phase) => {
          const Icon = phase.icon;
          return (
            <div key={phase.title} className="rounded-xl border border-line bg-canvas/80 p-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                <Icon className="h-4 w-4 text-accent" aria-hidden="true" />
                <span>{phase.title}</span>
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">{phase.detail}</p>
            </div>
          );
        })}
      </div>

      {error && (
        <div className="rounded-xl border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
          {error}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-5">
        <p className="text-xs text-ink-muted">
          Setup can be completed incrementally—team invitations and external keys are optional until
          go-live.
        </p>
        <ActionButton type="button" onClick={handleStartOrContinue} disabled={starting}>
          <span>
            {starting ? "Starting..." : hasStarted ? "Resume Setup" : "Start Workspace Onboarding"}
          </span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </div>
  );
}
