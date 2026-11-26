import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthShell } from "@/components/auth/auth-shell";
import { VerifyEmailView } from "@/components/auth/verify-email-view";

export const metadata: Metadata = {
  title: "Verify Email",
  description: "Verifying your SupportGPT email verification token.",
  robots: { index: false, follow: false },
};

export default function VerifyEmailPage() {
  return (
    <AuthShell
      eyebrow="Email Verification"
      title="Completing email verification"
      description="Validating your single-use verification token."
    >
      <Suspense
        fallback={
          <div className="rounded-2xl border border-line bg-surface p-8 text-sm text-ink-muted">
            Validating verification link...
          </div>
        }
      >
        <VerifyEmailView />
      </Suspense>
    </AuthShell>
  );
}
