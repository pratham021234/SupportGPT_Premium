"use client";

import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useSyncExternalStore } from "react";
import { cn } from "@/lib/cn";

const emptySubscribe = () => () => {};

interface ThemeToggleProps {
  compact?: boolean;
  className?: string;
}

export function ThemeToggle({ compact = false, className }: ThemeToggleProps) {
  const { resolvedTheme, setTheme } = useTheme();
  const mounted = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  const isDark = mounted && resolvedTheme === "dark";
  const nextTheme = isDark ? "light" : "dark";

  return (
    <button
      type="button"
      onClick={() => setTheme(nextTheme)}
      aria-label={mounted ? `Switch to ${nextTheme} theme` : "Toggle color theme"}
      title={mounted ? `Switch to ${nextTheme} theme` : "Toggle color theme"}
      className={cn(
        "inline-flex h-9 items-center justify-center gap-2 rounded-lg border border-line bg-surface text-ink-secondary transition-colors hover:bg-elevated hover:text-ink",
        compact ? "w-9" : "px-3 text-xs font-medium",
        className,
      )}
    >
      {isDark ? (
        <Sun className="h-4 w-4" aria-hidden="true" />
      ) : (
        <Moon className="h-4 w-4" aria-hidden="true" />
      )}
      {!compact && <span>{mounted ? (isDark ? "Light" : "Dark") : "Theme"}</span>}
    </button>
  );
}
