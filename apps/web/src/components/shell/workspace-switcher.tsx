"use client";

import { Building2, Check, ChevronDown, Globe } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { useAuth } from "@/providers/auth-provider";

interface WorkspaceSwitcherProps {
  workspaceName?: string | null;
  workspaceTimezone?: string | null;
  compact?: boolean;
}

export function WorkspaceSwitcher({
  workspaceName,
  workspaceTimezone,
  compact = false,
}: WorkspaceSwitcherProps) {
  const { user, switchOrganization } = useAuth();
  const [open, setOpen] = useState(false);
  const [switchingId, setSwitchingId] = useState<string | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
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

  const currentOrg = user?.current_organization;
  const memberships = user?.memberships ?? [];
  const hasMultipleOrgs = memberships.length > 1;

  if (!currentOrg) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-lg border border-warn/30 bg-warn-soft px-2.5 py-1 text-xs font-medium text-warn">
        No Active Organization
      </span>
    );
  }

  const handleSelectOrg = async (orgId: string) => {
    if (orgId === currentOrg.id) {
      setOpen(false);
      return;
    }
    setSwitchingId(orgId);
    try {
      if (switchOrganization) {
        await switchOrganization(orgId);
      }
      setOpen(false);
    } finally {
      setSwitchingId(null);
    }
  };

  return (
    <div ref={menuRef} className="relative flex items-center gap-2">
      {hasMultipleOrgs ? (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          aria-haspopup="listbox"
          aria-label="Switch active organization"
          className={cn(
            "inline-flex items-center gap-2 rounded-lg border border-line bg-elevated px-2.5 py-1.5 text-left text-xs transition-colors hover:border-line-strong hover:bg-surface",
            compact && "max-w-44",
          )}
        >
          <Building2 className="h-3.5 w-3.5 shrink-0 text-accent" aria-hidden="true" />
          <span className="max-w-36 truncate font-semibold text-ink">{currentOrg.name}</span>
          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-ink-muted" aria-hidden="true" />
        </button>
      ) : (
        <div
          className={cn(
            "inline-flex items-center gap-2 rounded-lg border border-line bg-elevated/80 px-2.5 py-1.5 text-xs",
            compact && "max-w-44",
          )}
        >
          <Building2 className="h-3.5 w-3.5 shrink-0 text-accent" aria-hidden="true" />
          <span className="max-w-40 truncate font-semibold text-ink">{currentOrg.name}</span>
        </div>
      )}

      {workspaceName && !compact && (
        <div className="hidden items-center gap-1.5 rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs text-ink-secondary xl:inline-flex">
          <Globe className="h-3 w-3 text-ink-muted" aria-hidden="true" />
          <span className="max-w-44 truncate font-medium text-ink">{workspaceName}</span>
          {workspaceTimezone && (
            <span className="font-mono text-[10px] text-ink-muted">· {workspaceTimezone}</span>
          )}
        </div>
      )}

      {open && hasMultipleOrgs && (
        <div
          role="listbox"
          aria-label="Organization memberships"
          className="shadow-sg-card absolute top-full left-0 z-50 mt-2 w-72 rounded-xl border border-line-strong bg-surface p-1.5"
        >
          <p className="px-2.5 py-1.5 font-mono text-[10px] font-semibold tracking-wider text-ink-muted uppercase">
            Verified Organizations ({memberships.length})
          </p>
          <div className="space-y-0.5">
            {memberships.map((org) => {
              const selected = org.id === currentOrg.id;
              return (
                <button
                  key={org.id}
                  type="button"
                  role="option"
                  aria-selected={selected}
                  disabled={switchingId === org.id}
                  onClick={() => void handleSelectOrg(org.id)}
                  className={cn(
                    "flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition-colors",
                    selected
                      ? "bg-accent-soft font-semibold text-accent"
                      : "text-ink hover:bg-elevated",
                  )}
                >
                  <span className="min-w-0">
                    <span className="block truncate">{org.name}</span>
                    <span className="block truncate font-mono text-[10px] text-ink-muted">
                      {(org.role_names && org.role_names.join(", ")) || org.role}
                    </span>
                  </span>
                  {selected && <Check className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
