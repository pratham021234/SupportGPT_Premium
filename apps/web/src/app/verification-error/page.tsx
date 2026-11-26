import type { Metadata } from "next";
import { AlertTriangle } from "lucide-react";
import { AuthShell } from "@/components/auth/auth-shell";
import { ActionLink } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Verification Failed",
  description: "Unable to verify your SupportGPT email verification link.",
  robots: { index: false, follow: false },
};

export default async function VerificationErrorPage({
  searchParams,
}: {
  searchParams: Promise<{ reason?: string; code?: string }>;
}) {
  const params = await searchParams;
  const reason =
    params.reason?.trim() ||
    "This verification link is invalid, expired, or has already been used.";

  return (
    <AuthShell
      eyebrow="Verification Issue"
      title="We could not verify this link"
      description="Verification links are single-use and expire automatically for security."
    >
      <div className="shadow-sg-card space-y-6 rounded-2xl border border-line-strong bg-surface p-7 sm:p-9">
        <div className="flex items-start gap-3.5">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-danger-soft text-danger">
            <AlertTriangle className="h-5.5 w-5.5" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <p className="font-mono text-xs font-medium tracking-wider text-danger uppercase">
              Verification Failed
            </p>
            <h2 className="text-xl font-semibold text-ink">Link expired or invalid</h2>
          </div>
        </div>

        <p className="text-sm leading-relaxed text-ink-secondary">{reason}</p>

        <div className="flex flex-col gap-3 sm:flex-row">
          <ActionLink href="/verification-pending" className="flex-1">
            Request Fresh Verification
          </ActionLink>
          <ActionLink href="/sign-in" variant="outline" className="flex-1">
            Back to Sign In
          </ActionLink>
        </div>
      </div>
    </AuthShell>
  );
}
