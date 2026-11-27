"use client";

import { type ReactNode, useCallback, useEffect, useState } from "react";
import { AppHeader } from "@/components/shell/app-header";
import { AppSidebar } from "@/components/shell/app-sidebar";

const SIDEBAR_STORAGE_KEY = "supportgpt:ui:sidebar-collapsed";

export interface AppShellContextMeta {
  workspaceName?: string | null;
  workspaceTimezone?: string | null;
  onboardingStatus?: string | null;
  onboardingCompletedSteps?: number;
  onboardingTotalSteps?: number;
}

interface AppShellProps extends AppShellContextMeta {
  children: ReactNode;
}

export function AppShell({
  children,
  workspaceName,
  workspaceTimezone,
  onboardingStatus,
  onboardingCompletedSteps,
  onboardingTotalSteps,
}: AppShellProps) {
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    if (typeof window === "undefined") return false;
    try {
      return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [mobileOpen, setMobileOpen] = useState(false);

  const toggleCollapse = useCallback(() => {
    setCollapsed((prev) => {
      const next = !prev;
      if (typeof window !== "undefined") {
        try {
          window.localStorage.setItem(SIDEBAR_STORAGE_KEY, next ? "1" : "0");
        } catch {
          // Ignore storage failures cleanly.
        }
      }
      return next;
    });
  }, []);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileOpen]);

  return (
    <div className="flex min-h-dvh w-full bg-canvas text-ink">
      <AppSidebar
        collapsed={collapsed}
        onToggleCollapse={toggleCollapse}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        onboardingStatus={onboardingStatus}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <AppHeader
          onOpenMobileMenu={() => setMobileOpen(true)}
          workspaceName={workspaceName}
          workspaceTimezone={workspaceTimezone}
          onboardingStatus={onboardingStatus}
          onboardingCompletedSteps={onboardingCompletedSteps}
          onboardingTotalSteps={onboardingTotalSteps}
        />

        <main id="main-content" className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <div className="mx-auto w-full max-w-7xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
