import { CheckCircle2, ShieldCheck } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { BrandLogo } from "@/components/brand/logo";

interface AuthShellProps {
  eyebrow: string;
  title: string;
  description: string;
  asideHeading?: string;
  asidePoints?: readonly string[];
  children: ReactNode;
}

const DEFAULT_ASIDE_POINTS = [
  "Argon2id password protection and single-use hashed verification tokens",
  "HttpOnly rotating session cookies with reuse detection",
  "Multi-organization ownership architecture built for enterprise RBAC",
] as const;

export function AuthShell({
  eyebrow,
  title,
  description,
  asideHeading = "Enterprise-grade authentication built into the SupportGPT foundation.",
  asidePoints = DEFAULT_ASIDE_POINTS,
  children,
}: AuthShellProps) {
  return (
    <section className="bg-editorial-grid py-12 sm:py-18 lg:py-20">
      <div className="container-sg">
        <div className="grid items-start gap-10 lg:grid-cols-12 lg:gap-14">
          <div className="space-y-6 lg:col-span-5 lg:pt-4">
            <Link href="/" className="inline-flex rounded-lg">
              <BrandLogo />
            </Link>

            <div className="space-y-3">
              <p className="font-mono text-xs font-medium tracking-[0.16em] text-accent uppercase">
                {eyebrow}
              </p>
              <h1 className="text-3xl leading-[1.12] font-semibold tracking-tight text-ink sm:text-4xl">
                {title}
              </h1>
              <p className="text-sm leading-relaxed text-ink-secondary sm:text-base">
                {description}
              </p>
            </div>

            <div className="shadow-sg-xs space-y-4 rounded-2xl border border-line bg-surface/90 p-6">
              <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                <ShieldCheck className="h-4.5 w-4.5 shrink-0 text-ok" aria-hidden="true" />
                <span>{asideHeading}</span>
              </div>
              <ul className="space-y-2.5">
                {asidePoints.map((point) => (
                  <li
                    key={point}
                    className="flex items-start gap-2 text-xs leading-relaxed text-ink-secondary sm:text-sm"
                  >
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden="true" />
                    <span>{point}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="lg:col-span-7">{children}</div>
        </div>
      </div>
    </section>
  );
}
