import { ArrowRight } from "lucide-react";
import { ActionLink } from "@/components/ui/button";

interface CtaBandProps {
  eyebrow?: string;
  title: string;
  description: string;
  primaryLabel?: string;
  primaryHref?: string;
  secondaryLabel?: string;
  secondaryHref?: string;
}

export function CtaBand({
  eyebrow = "Next Step",
  title,
  description,
  primaryLabel = "Talk to Our Team",
  primaryHref = "/contact?enquiry=sales",
  secondaryLabel = "Explore How It Works",
  secondaryHref = "/how-it-works",
}: CtaBandProps) {
  return (
    <section className="border-t border-line bg-elevated/55 py-18 sm:py-22">
      <div className="container-sg">
        <div className="shadow-sg-card flex flex-col justify-between gap-8 rounded-2xl border border-line-strong bg-surface p-8 sm:p-12 lg:flex-row lg:items-center">
          <div className="max-w-2xl space-y-3">
            <p className="font-mono text-xs font-medium tracking-[0.16em] text-accent uppercase">
              {eyebrow}
            </p>
            <h2 className="text-2xl leading-tight font-semibold tracking-tight text-ink sm:text-3xl">
              {title}
            </h2>
            <p className="text-sm leading-relaxed text-ink-secondary sm:text-base">{description}</p>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center lg:shrink-0">
            <ActionLink href={secondaryHref} variant="outline" size="lg">
              {secondaryLabel}
            </ActionLink>
            <ActionLink href={primaryHref} size="lg">
              <span>{primaryLabel}</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </ActionLink>
          </div>
        </div>
      </div>
    </section>
  );
}
