"use client";

import { Eye, EyeOff, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useMemo, useState } from "react";
import { BrandLogo } from "@/components/brand/logo";
import { filterNavigationGroups, isNavItemActive } from "@/lib/app-navigation";
import { cn } from "@/lib/cn";
import { useAuth } from "@/providers/auth-provider";

interface AppSidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onboardingStatus?: string | null;
}

export function AppSidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  onboardingStatus,
}: AppSidebarProps) {
  const { user } = useAuth();
  const pathname = usePathname();
  const [showPlanned, setShowPlanned] = useState(true);

  const navGroups = useMemo(() => {
    const permitted = filterNavigationGroups(user);
    if (showPlanned) return permitted;
    return permitted
      .map((g) => ({
        ...g,
        items: g.items.filter((item) => item.availability !== "planned"),
      }))
      .filter((g) => g.items.length > 0);
  }, [user, showPlanned]);

  const renderSidebarBody = (isMobileDrawer: boolean) => {
    const effectiveCollapsed = !isMobileDrawer && collapsed;
    return (
      <div className="flex h-full flex-col bg-surface">
        <div
          className={cn(
            "flex h-16 shrink-0 items-center border-b border-line px-3.5",
            effectiveCollapsed ? "justify-center" : "justify-between gap-2",
          )}
        >
          {!effectiveCollapsed && (
            <Link href="/app" onClick={onCloseMobile} className="rounded-lg">
              <BrandLogo />
            </Link>
          )}
          {isMobileDrawer ? (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-line text-ink-secondary hover:bg-elevated hover:text-ink"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          ) : (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label={effectiveCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-line text-ink-secondary transition-colors hover:bg-elevated hover:text-ink"
            >
              {effectiveCollapsed ? (
                <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
              ) : (
                <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          )}
        </div>

        <nav
          aria-label="Workspace navigation"
          className="flex-1 space-y-5 overflow-y-auto px-2.5 py-4"
        >
          {navGroups.map((group) => (
            <div key={group.id} className="space-y-1">
              {!effectiveCollapsed && (
                <p className="px-2.5 font-mono text-[10px] font-semibold tracking-wider text-ink-muted uppercase">
                  {group.label}
                </p>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active = isNavItemActive(pathname, item);
                  const isPlanned = item.availability === "planned" || !item.href;

                  if (isPlanned) {
                    return (
                      <div
                        key={item.key}
                        aria-disabled="true"
                        title={
                          effectiveCollapsed
                            ? `${item.label} (${item.plannedPhaseNote ?? "Planned"})`
                            : item.plannedPhaseNote
                        }
                        className={cn(
                          "flex cursor-not-allowed items-center rounded-lg px-2.5 py-2 text-xs text-ink-muted/75",
                          effectiveCollapsed ? "justify-center" : "justify-between gap-2",
                        )}
                      >
                        <span className="flex min-w-0 items-center gap-2.5">
                          <Icon className="h-4 w-4 shrink-0 opacity-65" aria-hidden="true" />
                          {!effectiveCollapsed && <span className="truncate">{item.label}</span>}
                        </span>
                        {!effectiveCollapsed && (
                          <span className="rounded border border-line bg-elevated/70 px-1.5 py-0.5 font-mono text-[9px] text-ink-muted uppercase">
                            Planned
                          </span>
                        )}
                      </div>
                    );
                  }

                  const badgeText =
                    item.key === "onboarding" &&
                    onboardingStatus &&
                    onboardingStatus !== "completed"
                      ? "Resume"
                      : item.availability === "setup"
                        ? "Setup"
                        : null;

                  return (
                    <Link
                      key={item.key}
                      href={item.href!}
                      onClick={onCloseMobile}
                      title={effectiveCollapsed ? item.label : undefined}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "flex items-center rounded-lg px-2.5 py-2 text-xs font-medium transition-colors",
                        effectiveCollapsed ? "justify-center" : "justify-between gap-2",
                        active
                          ? "bg-ink font-semibold text-canvas"
                          : "text-ink-secondary hover:bg-elevated hover:text-ink",
                      )}
                    >
                      <span className="flex min-w-0 items-center gap-2.5">
                        <Icon
                          className={cn(
                            "h-4 w-4 shrink-0",
                            active ? "text-canvas" : "text-ink-secondary",
                          )}
                          aria-hidden="true"
                        />
                        {!effectiveCollapsed && <span className="truncate">{item.label}</span>}
                      </span>
                      {!effectiveCollapsed && badgeText && (
                        <span
                          className={cn(
                            "rounded px-1.5 py-0.5 font-mono text-[9px] uppercase",
                            active
                              ? "bg-canvas/20 text-canvas"
                              : item.key === "onboarding" &&
                                  onboardingStatus &&
                                  onboardingStatus !== "completed"
                                ? "bg-accent-soft font-semibold text-accent"
                                : "border border-line bg-canvas text-ink-muted",
                          )}
                        >
                          {badgeText}
                        </span>
                      )}
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="shrink-0 border-t border-line p-2.5">
          {!effectiveCollapsed ? (
            <button
              type="button"
              onClick={() => setShowPlanned((v) => !v)}
              className="flex w-full items-center justify-between rounded-lg border border-line bg-canvas px-2.5 py-2 text-[11px] font-medium text-ink-secondary transition-colors hover:border-line-strong hover:text-ink"
            >
              <span>{showPlanned ? "Hide planned modules" : "Show planned modules"}</span>
              {showPlanned ? (
                <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <Eye className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setShowPlanned((v) => !v)}
              aria-label={showPlanned ? "Hide planned modules" : "Show planned modules"}
              title={showPlanned ? "Hide planned modules" : "Show planned modules"}
              className="flex w-full items-center justify-center rounded-lg border border-line bg-canvas py-2 text-ink-secondary hover:text-ink"
            >
              {showPlanned ? (
                <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <Eye className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          )}
        </div>
      </div>
    );
  };

  return (
    <>
      <aside
        aria-label="Primary application sidebar"
        className={cn(
          "hidden shrink-0 border-r border-line bg-surface transition-[width] duration-200 lg:block",
          collapsed ? "w-16" : "w-64",
        )}
      >
        <div className="sticky top-0 h-dvh">{renderSidebarBody(false)}</div>
      </aside>

      {mobileOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Mobile workspace navigation"
          className="fixed inset-0 z-50 flex lg:hidden"
        >
          <div
            onClick={onCloseMobile}
            className="fixed inset-0 bg-contrast/60 backdrop-blur-xs"
            aria-hidden="true"
          />
          <div className="relative z-10 h-full w-72 max-w-[85vw] border-r border-line bg-surface shadow-2xl">
            {renderSidebarBody(true)}
          </div>
        </div>
      )}
    </>
  );
}
