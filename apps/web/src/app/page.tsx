import { ThemeToggle } from "@/components/theme-toggle";
import { env } from "@/lib/env";

const FOUNDATION_CHECKS = [
  { label: "Framework", detail: "Next.js App Router + React + TypeScript (strict)" },
  { label: "Styling", detail: "Tailwind CSS v4 + light/dark semantic CSS tokens" },
  { label: "Client State & Data", detail: "TanStack Query + MotionConfig + Zod env validation" },
  { label: "API Target", detail: env.NEXT_PUBLIC_API_BASE_URL },
] as const;

export default function VerificationPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-2xl flex-col justify-center px-6 py-16">
      <div className="space-y-6 rounded-xl border border-line bg-surface p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <p className="font-mono text-xs tracking-wider text-ink-muted uppercase">
              Prompt 0 · Technical Foundation
            </p>
            <h1 className="text-2xl font-semibold tracking-tight">{env.NEXT_PUBLIC_APP_NAME}</h1>
          </div>
          <ThemeToggle />
        </div>

        <p className="text-sm leading-relaxed text-ink-secondary">
          Frontend technical foundation verified. Public website design, authentication, and product
          modules are intentionally deferred to subsequent phases.
        </p>

        <dl className="divide-y divide-line border-t border-b border-line">
          {FOUNDATION_CHECKS.map((item) => (
            <div
              key={item.label}
              className="flex flex-col justify-between gap-1 py-3 text-sm sm:flex-row sm:items-center"
            >
              <dt className="font-medium text-ink-muted">{item.label}</dt>
              <dd className="font-mono text-xs text-ink">{item.detail}</dd>
            </div>
          ))}
        </dl>
      </div>
    </main>
  );
}
