import { cn } from "@/lib/cn";

interface SectionHeaderProps {
  eyebrow: string;
  title: string;
  editorialAccent?: string;
  description?: string;
  align?: "left" | "center";
  onContrast?: boolean;
  className?: string;
}

export function SectionHeader({
  eyebrow,
  title,
  editorialAccent,
  description,
  align = "left",
  onContrast = false,
  className,
}: SectionHeaderProps) {
  return (
    <div
      className={cn(
        "space-y-3.5",
        align === "center" ? "mx-auto max-w-2xl text-center" : "max-w-2xl",
        className,
      )}
    >
      <p
        className={cn(
          "font-mono text-xs font-medium tracking-[0.16em] uppercase",
          onContrast ? "text-on-contrast-muted" : "text-accent",
        )}
      >
        {eyebrow}
      </p>
      <h2
        className={cn(
          "text-3xl leading-[1.15] font-semibold tracking-tight sm:text-4xl",
          onContrast ? "text-on-contrast" : "text-ink",
        )}
      >
        {title}
        {editorialAccent ? (
          <>
            {" "}
            <span className="font-display font-normal italic">{editorialAccent}</span>
          </>
        ) : null}
      </h2>
      {description ? (
        <p
          className={cn(
            "text-base leading-relaxed sm:text-[1.0625rem]",
            onContrast ? "text-on-contrast-muted" : "text-ink-secondary",
          )}
        >
          {description}
        </p>
      ) : null}
    </div>
  );
}
