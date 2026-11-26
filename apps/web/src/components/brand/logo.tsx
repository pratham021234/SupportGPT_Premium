import { cn } from "@/lib/cn";

interface BrandLogoProps {
  className?: string;
  compact?: boolean;
  onContrast?: boolean;
}

export function BrandLogo({ className, compact = false, onContrast = false }: BrandLogoProps) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <span
        className={cn(
          "relative flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border transition-colors",
          onContrast
            ? "border-line-contrast bg-contrast-elevated text-on-contrast"
            : "shadow-sg-xs border-line-strong bg-surface text-ink",
        )}
        aria-hidden="true"
      >
        <svg viewBox="0 0 24 24" fill="none" className="h-4.5 w-4.5">
          <path
            d="M5.5 6.5A2.5 2.5 0 0 1 8 4h8a2.5 2.5 0 0 1 2.5 2.5v6A2.5 2.5 0 0 1 16 15H10l-4.5 4v-4H8"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="15.5" cy="9.5" r="2.25" className="fill-accent" />
        </svg>
      </span>
      {!compact && (
        <span className="flex items-baseline gap-1.5">
          <span
            className={cn(
              "text-[1.0625rem] font-semibold tracking-tight",
              onContrast ? "text-on-contrast" : "text-ink",
            )}
          >
            SupportGPT
          </span>
          <span
            className={cn(
              "hidden rounded border px-1.5 py-0.5 font-mono text-[10px] font-medium tracking-wider uppercase sm:inline-block",
              onContrast
                ? "border-line-contrast text-on-contrast-muted"
                : "border-line bg-elevated text-ink-muted",
            )}
          >
            Enterprise
          </span>
        </span>
      )}
    </span>
  );
}
