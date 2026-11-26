"use client";

import {
  ArrowLeft,
  Check,
  Circle,
  Loader2,
  LogOut,
  ShieldAlert,
  Sparkles,
  Users,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { BrandLogo } from "@/components/brand/logo";
import { OnboardingProvider, useOnboarding } from "@/components/onboarding/onboarding-context";
import { ThemeToggle } from "@/components/theme-toggle";
import { ActionButton, ActionLink } from "@/components/ui/button";
import { cn } from "@/lib/cn";
import { useAuth } from "@/providers/auth-provider";

const PHASE_GROUPS = [
  {
    label: "1. Foundation",
    keys: ["welcome", "organization_profile", "workspace_setup"],
  },
  {
    label: "2. Team & Access",
    keys: ["team_invitations", "team_structure"],
  },
  {
    label: "3. Knowledge & AI",
    keys: ["knowledge_sources", "ai_setup", "human_support"],
  },
  {
    label: "4. Widget & Launch",
    keys: ["widget_customization", "test_agent", "install_prep", "go_live_review"],
  },
];

function OnboardingShellInner({ children }: { children: ReactNode }) {
  const { user, signOut } = useAuth();
  const { state, loading, restricted, error } = useOnboarding();
  const pathname = usePathname();
  const router = useRouter();

  const handleSignOut = async () => {
    await signOut();
    router.replace("/sign-in");
  };

  const orgName = state?.organization_name || user?.current_organization?.name || "Workspace";
  const completedCount = state?.completed_steps.length ?? 0;
  const totalSteps = state?.steps.length ?? 12;
  const progressPct = Math.round((completedCount / totalSteps) * 100);

  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <header className="sticky top-0 z-40 border-b border-line bg-surface/95 backdrop-blur-md">
        <div className="container-sg flex h-16 items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <Link href="/" className="rounded-lg">
              <BrandLogo />
            </Link>
            <span className="hidden rounded-md border border-line bg-elevated px-2.5 py-1 font-mono text-[11px] text-ink-secondary sm:inline-block">
              Workspace Setup
            </span>
            <span className="hidden max-w-52 truncate rounded-md border border-accent/25 bg-accent-soft px-2.5 py-1 text-xs font-medium text-accent md:inline-block">
              {orgName}
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            {state && (
              <span className="hidden font-mono text-[11px] text-ink-muted lg:inline-block">
                {completedCount}/{totalSteps} steps · v{state.version}
              </span>
            )}
            <Link
              href="/app/settings/team"
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink transition-colors hover:border-line-strong"
            >
              <Users className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
              <span className="hidden sm:inline">Save & Exit</span>
            </Link>
            <ThemeToggle compact />
            {user && (
              <ActionButton type="button" variant="outline" size="sm" onClick={handleSignOut}>
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Sign Out</span>
              </ActionButton>
            )}
          </div>
        </div>

        <div className="h-1 w-full bg-elevated" aria-hidden="true">
          <div
            className="h-full bg-accent transition-all duration-300"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </header>

      <div className="container-sg grid flex-1 gap-8 py-8 lg:grid-cols-[260px_minmax(0,1fr)] lg:py-10">
        <aside aria-label="Onboarding steps" className="space-y-5">
          <div className="shadow-sg-xs rounded-2xl border border-line bg-surface p-4">
            <div className="mb-3 flex items-center justify-between border-b border-line pb-3">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-accent" aria-hidden="true" />
                <span className="text-xs font-semibold text-ink">Setup Progress</span>
              </div>
              <span className="font-mono text-xs font-semibold text-accent">{progressPct}%</span>
            </div>

            {state ? (
              <nav aria-label="Wizard navigation" className="space-y-4">
                {PHASE_GROUPS.map((group) => {
                  const stepsInGroup = state.steps.filter((s) => group.keys.includes(s.key));
                  return (
                    <div key={group.label} className="space-y-1">
                      <p className="px-2 font-mono text-[10px] font-semibold tracking-wider text-ink-muted uppercase">
                        {group.label}
                      </p>
                      <div className="space-y-0.5">
                        {stepsInGroup.map((step) => {
                          const isActive =
                            step.route === "/app/onboarding"
                              ? pathname === "/app/onboarding"
                              : pathname.startsWith(step.route);
                          return (
                            <Link
                              key={step.key}
                              href={
                                step.key === "welcome" && state.status === "completed"
                                  ? "/app/onboarding?revisit=1"
                                  : step.route
                              }
                              aria-current={isActive ? "step" : undefined}
                              className={cn(
                                "flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-xs transition-colors",
                                isActive
                                  ? "bg-ink font-semibold text-canvas"
                                  : "text-ink-secondary hover:bg-elevated hover:text-ink",
                              )}
                            >
                              <span className="flex items-center gap-2 truncate">
                                {step.completed ? (
                                  <span
                                    className={cn(
                                      "flex h-4 w-4 shrink-0 items-center justify-center rounded-full",
                                      isActive ? "bg-canvas text-ink" : "bg-ok/15 text-ok",
                                    )}
                                  >
                                    <Check className="h-2.5 w-2.5" aria-hidden="true" />
                                  </span>
                                ) : (
                                  <Circle
                                    className={cn(
                                      "h-3.5 w-3.5 shrink-0",
                                      isActive ? "text-canvas" : "text-ink-muted",
                                    )}
                                    aria-hidden="true"
                                  />
                                )}
                                <span className="truncate">{step.title}</span>
                              </span>
                              {step.optional && !step.completed && (
                                <span
                                  className={cn(
                                    "rounded px-1 text-[9px] uppercase",
                                    isActive ? "text-canvas/80" : "text-ink-muted",
                                  )}
                                >
                                  Opt
                                </span>
                              )}
                            </Link>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </nav>
            ) : (
              <p className="text-xs text-ink-secondary">Loading onboarding steps...</p>
            )}
          </div>
        </aside>

        <main id="main-content" className="min-w-0">
          {loading ? (
            <div
              role="status"
              className="flex items-center justify-center gap-2.5 rounded-2xl border border-line bg-surface p-12 text-sm text-ink-secondary"
            >
              <Loader2 className="h-5 w-5 animate-spin text-accent" aria-hidden="true" />
              <span>Loading persisted workspace setup...</span>
            </div>
          ) : restricted ? (
            <div className="mx-auto max-w-2xl rounded-2xl border border-line bg-surface p-8 text-center">
              <ShieldAlert className="mx-auto mb-3 h-7 w-7 text-warn" aria-hidden="true" />
              <h1 className="font-display text-xl font-semibold text-ink">
                Onboarding Access Restricted
              </h1>
              <p className="mt-2 text-sm text-ink-secondary">
                Your current organization role does not include administrative permissions to view
                or configure workspace onboarding.
              </p>
              <div className="mt-5 flex justify-center gap-3">
                <ActionLink href="/account/sessions" variant="outline" size="sm">
                  <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Go to Sessions</span>
                </ActionLink>
              </div>
            </div>
          ) : error && !state ? (
            <div
              role="alert"
              className="rounded-2xl border border-danger/30 bg-danger/10 p-6 text-sm text-danger"
            >
              {error}
            </div>
          ) : (
            children
          )}
        </main>
      </div>
    </div>
  );
}

export function OnboardingShell({ children }: { children: ReactNode }) {
  return (
    <OnboardingProvider>
      <OnboardingShellInner>{children}</OnboardingShellInner>
    </OnboardingProvider>
  );
}
