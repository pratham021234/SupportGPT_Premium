"use client";

import { ArrowUpRight, ChevronDown, LogOut, ShieldCheck, Sparkles, UserCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { hasAnyOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";

export function AppUserMenu() {
  const { user, signOut } = useAuth();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  if (!user) return null;

  const initials = user.full_name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");

  const roleLabels =
    user.current_organization?.role_names?.join(", ") ||
    user.current_organization?.role ||
    "Member";

  const canConfigureOnboarding = hasAnyOrgPermission(user, [
    "organization.settings.manage",
    "organization.update",
    "knowledge.create",
    "ai.configure",
  ]);

  const handleSignOut = async () => {
    setOpen(false);
    await signOut();
    router.replace("/sign-in");
  };

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label="Account menu"
        className={cn(
          "inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-2 py-1 text-left transition-colors hover:border-line-strong hover:bg-elevated",
        )}
      >
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-contrast font-mono text-[11px] font-semibold text-on-contrast">
          {initials || "SG"}
        </span>
        <span className="hidden min-w-0 sm:block">
          <span className="block max-w-28 truncate text-xs font-semibold text-ink">
            {user.full_name}
          </span>
          <span className="block max-w-28 truncate font-mono text-[10px] text-ink-muted">
            {roleLabels}
          </span>
        </span>
        <ChevronDown className="h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />
      </button>

      {open && (
        <div
          role="menu"
          className="shadow-sg-card absolute right-0 z-50 mt-2 w-64 rounded-xl border border-line-strong bg-surface p-1.5"
        >
          <div className="border-b border-line px-3 py-2.5">
            <p className="truncate text-xs font-semibold text-ink">{user.full_name}</p>
            <p className="truncate text-[11px] text-ink-secondary">{user.email}</p>
            <div className="mt-1.5 inline-flex items-center gap-1 rounded-md bg-elevated px-2 py-0.5 font-mono text-[10px] text-ink-secondary">
              <UserCheck className="h-3 w-3 text-ok" aria-hidden="true" />
              <span>{roleLabels}</span>
            </div>
          </div>

          <div className="space-y-0.5 py-1">
            {canConfigureOnboarding && (
              <Link
                href="/app/onboarding"
                role="menuitem"
                onClick={() => setOpen(false)}
                className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-ink transition-colors hover:bg-elevated"
              >
                <Sparkles className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                <span>Setup Wizard</span>
              </Link>
            )}
            <Link
              href="/account/sessions"
              role="menuitem"
              onClick={() => setOpen(false)}
              className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-ink transition-colors hover:bg-elevated"
            >
              <ShieldCheck className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
              <span>Account & Active Sessions</span>
            </Link>
            <Link
              href="/"
              role="menuitem"
              onClick={() => setOpen(false)}
              className="flex items-center justify-between rounded-lg px-3 py-2 text-xs font-medium text-ink-secondary transition-colors hover:bg-elevated hover:text-ink"
            >
              <span>Public Website</span>
              <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>

          <div className="border-t border-line pt-1">
            <button
              type="button"
              role="menuitem"
              onClick={() => void handleSignOut()}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-danger transition-colors hover:bg-danger-soft"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Sign Out</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
