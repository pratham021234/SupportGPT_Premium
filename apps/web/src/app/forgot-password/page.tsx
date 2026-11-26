import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthShell } from "@/components/auth/auth-shell";
import { ForgotPasswordForm } from "@/components/auth/forgot-password-form";

export const metadata: Metadata = {
  title: "Forgot Password",
  description: "Request a single-use password reset link for your SupportGPT account.",
  robots: { index: false, follow: false },
};

export default function ForgotPasswordPage() {
  return (
    <AuthShell
      eyebrow="Password Recovery"
      title="Recover access to your account"
      description="We send short-lived, single-use reset links without exposing whether an email belongs to an existing account."
    >
      <Suspense
        fallback={
          <div className="rounded-2xl border border-line bg-surface p-8 text-sm text-ink-muted">
            Loading recovery form...
          </div>
        }
      >
        <ForgotPasswordForm />
      </Suspense>
    </AuthShell>
  );
}
