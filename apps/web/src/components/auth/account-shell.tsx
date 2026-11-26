"use client";

import { ArrowLeft, KeyRound, LogOut, Sparkles, Users } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { BrandLogo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { ActionButton } from "@/components/ui/button";
import { hasAnyOrgPermission, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";

export function AccountShell({ children }: { children: ReactNode }) {
  const { user, signOut } = useAuth();
  const router = useRouter();

  const handleSignOut = async () => {
    await signOut();
    router.replace("/sign-in");
  };

  const canManageWorkspaceRbac = hasAnyOrgPermission(user, ["members.read", "roles.read"]);
  const canViewOnboarding = hasAnyOrgPermission(user, [
    "organization.settings.manage",
    "organization.update",
    "members.manage",
    "knowledge.create",
    "ai.configure",
    "integrations.read",
  ]);
  const rbacHref = hasOrgPermission(user, "members.read")
    ? "/app/settings/team"
    : "/app/settings/roles";

  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <header className="border-b border-line bg-surface">
        <div className="container-sg flex h-16 items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <Link href="/" className="rounded-lg">
              <BrandLogo />
            </Link>
            <span className="hidden rounded-md border border-line bg-elevated px-2.5 py-1 font-mono text-[11px] text-ink-secondary sm:inline-block">
              Account Security
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            {canViewOnboarding && (
              <Link
                href="/app/onboarding"
                className="inline-flex items-center gap-1.5 rounded-lg border border-accent/25 bg-accent-soft px-2.5 py-1.5 text-xs font-medium text-accent transition-colors hover:border-accent/50"
              >
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Onboarding</span>
              </Link>
            )}
            {canManageWorkspaceRbac && (
              <Link
                href={rbacHref}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-elevated px-2.5 py-1.5 text-xs font-medium text-ink transition-colors hover:border-line-strong"
              >
                {hasOrgPermission(user, "members.read") ? (
                  <Users className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                ) : (
                  <KeyRound className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                )}
                <span>Team & Roles</span>
              </Link>
            )}
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-ink-secondary transition-colors hover:text-ink"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Back to Public Site</span>
              <span className="sm:hidden">Site</span>
            </Link>
            <ThemeToggle compact />
            {user && (
              <ActionButton type="button" variant="outline" size="sm" onClick={handleSignOut}>
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Sign Out</span>
              </ActionButton>
            )}
          </div>
        </div>
      </header>

      <main id="main-content" className="container-sg flex-1 py-10 sm:py-14">
        {children}
      </main>
    </div>
  );
}
