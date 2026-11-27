"use client";

import { Menu, Sparkles } from "lucide-react";
import Link from "next/link";
import { AppBreadcrumbs } from "@/components/shell/app-breadcrumbs";
import { AppUserMenu } from "@/components/shell/app-user-menu";
import { WorkspaceSwitcher } from "@/components/shell/workspace-switcher";
import { ThemeToggle } from "@/components/theme-toggle";
import { hasAnyOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";

interface AppHeaderProps {
  onOpenMobileMenu: () => void;
  workspaceName?: string | null;
  workspaceTimezone?: string | null;
  onboardingStatus?: string | null;
  onboardingCompletedSteps?: number;
  onboardingTotalSteps?: number;
}

export function AppHeader({
  onOpenMobileMenu,
  workspaceName,
  workspaceTimezone,
  onboardingStatus,
  onboardingCompletedSteps,
  onboardingTotalSteps,
}: AppHeaderProps) {
  const { user } = useAuth();
  const canConfigureOnboarding = hasAnyOrgPermission(user, [
    "organization.settings.manage",
    "organization.update",
    "members.manage",
    "knowledge.create",
    "ai.configure",
  ]);
  const showSetupPill =
    canConfigureOnboarding && onboardingStatus && onboardingStatus !== "completed";

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur-md">
      <div className="flex h-16 items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open workspace navigation"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-line bg-elevated text-ink lg:hidden"
          >
            <Menu className="h-4 w-4" aria-hidden="true" />
          </button>

          <AppBreadcrumbs />

          <div className="hidden h-4 w-px bg-line md:block" aria-hidden="true" />

          <WorkspaceSwitcher workspaceName={workspaceName} workspaceTimezone={workspaceTimezone} />
        </div>

        <div className="flex shrink-0 items-center gap-2 sm:gap-2.5">
          {showSetupPill && (
            <Link
              href="/app/onboarding"
              className="hidden items-center gap-1.5 rounded-lg border border-accent/25 bg-accent-soft px-2.5 py-1.5 text-xs font-medium text-accent transition-colors hover:border-accent/50 sm:inline-flex"
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                Setup {onboardingCompletedSteps ?? 0}/{onboardingTotalSteps ?? 12}
              </span>
            </Link>
          )}
          <ThemeToggle compact />
          <AppUserMenu />
        </div>
      </div>
    </header>
  );
}
