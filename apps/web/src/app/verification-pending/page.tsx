import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthShell } from "@/components/auth/auth-shell";
import { VerificationPendingView } from "@/components/auth/verification-pending-view";

export const metadata: Metadata = {
  title: "Verification Pending",
  description: "Confirm your work email address to activate your SupportGPT workspace.",
  robots: { index: false, follow: false },
};

export default function VerificationPendingPage() {
  return (
    <AuthShell
      eyebrow="Email Verification"
      title="One step left before signing in"
      description="We require verified ownership of your work email address before granting access to workspace sessions."
    >
      <Suspense
        fallback={
          <div className="rounded-2xl border border-line bg-surface p-8 text-sm text-ink-muted">
            Loading verification status...
          </div>
        }
      >
        <VerificationPendingView />
      </Suspense>
    </AuthShell>
  );
}
