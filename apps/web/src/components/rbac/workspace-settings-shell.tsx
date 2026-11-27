"use client";

import {
  ArrowLeft,
  KeyRound,
  LogOut,
  MessageSquare,
  ShieldCheck,
  Sparkles,
  Timer,
  Users,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { BrandLogo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { ActionButton } from "@/components/ui/button";
import { cn } from "@/lib/cn";
import { hasAnyOrgPermission, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";

export function WorkspaceSettingsShell({ children }: { children: ReactNode }) {
  const { user, signOut } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  const handleSignOut = async () => {
    await signOut();
    router.replace("/sign-in");
  };

  const canViewMembers = hasOrgPermission(user, "members.read");
  const canViewRoles = hasOrgPermission(user, "roles.read");
  const canViewSla = hasAnyOrgPermission(user, [
    "sla.read",
    "sla.manage",
    "escalations.read",
    "escalations.manage",
  ]);
  const canViewOnboarding = hasAnyOrgPermission(user, [
    "organization.settings.manage",
    "organization.update",
    "members.manage",
    "knowledge.create",
    "ai.configure",
    "integrations.read",
  ]);

  const navItems = [
    {
      href: "/app",
      label: "Overview Dashboard",
      icon: Sparkles,
      active: pathname === "/app",
    },
    ...(canViewOnboarding
      ? [
          {
            href: "/app/onboarding",
            label: "Workspace Onboarding",
            icon: Sparkles,
            active: pathname.startsWith("/app/onboarding"),
          },
        ]
      : []),
    ...(canViewMembers
      ? [
          {
            href: "/app/settings/team",
            label: "Team & Members",
            icon: Users,
            active: pathname.startsWith("/app/settings/team"),
          },
        ]
      : []),
    ...(canViewRoles
      ? [
          {
            href: "/app/settings/roles",
            label: "Roles & Permissions",
            icon: KeyRound,
            active: pathname.startsWith("/app/settings/roles"),
          },
        ]
      : []),
    ...(canViewSla
      ? [
          {
            href: "/app/settings/sla",
            label: "SLA & Escalations",
            icon: Timer,
            active: pathname.startsWith("/app/settings/sla"),
          },
        ]
      : []),
    ...(hasAnyOrgPermission(user, [
      "widget.read",
      "widget.manage",
      "organization.settings.read",
    ])
      ? [
          {
            href: "/app/settings/widget",
            label: "Support Widget",
            icon: MessageSquare,
            active: pathname.startsWith("/app/settings/widget"),
          },
        ]
      : []),
    {
      href: "/account/sessions",
      label: "Active Sessions",
      icon: ShieldCheck,
      active: pathname.startsWith("/account/sessions"),
    },
  ];

  const org = user?.current_organization;

  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <header className="border-b border-line bg-surface">
        <div className="container-sg flex h-16 items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <Link href="/" className="rounded-lg">
              <BrandLogo />
            </Link>
            <div className="hidden items-center gap-2 sm:flex">
              <span className="rounded-md border border-line bg-elevated px-2.5 py-1 font-mono text-[11px] text-ink-secondary">
                Access Control
              </span>
              {org && (
                <span className="max-w-52 truncate rounded-md border border-accent/25 bg-accent-soft px-2.5 py-1 text-xs font-medium text-accent">
                  {org.name}
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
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

        <div className="border-t border-line bg-canvas/70">
          <div className="container-sg flex items-center gap-1 overflow-x-auto py-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={item.active ? "page" : undefined}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors",
                    item.active
                      ? "bg-ink text-canvas"
                      : "text-ink-secondary hover:bg-elevated hover:text-ink",
                  )}
                >
                  <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </div>
        </div>
      </header>

      <main id="main-content" className="container-sg flex-1 py-8 sm:py-12">
        {children}
      </main>
    </div>
  );
}
