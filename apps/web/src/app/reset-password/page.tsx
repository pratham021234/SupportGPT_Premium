import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthShell } from "@/components/auth/auth-shell";
import { ResetPasswordForm } from "@/components/auth/reset-password-form";

export const metadata: Metadata = {
  title: "Reset Password",
  description: "Choose a new password for your SupportGPT account.",
  robots: { index: false, follow: false },
};

export default function ResetPasswordPage() {
  return (
    <AuthShell
      eyebrow="Password Reset"
      title="Set a new password"
      description="Completing a password reset invalidates your reset link immediately and signs out all existing sessions."
    >
      <Suspense
        fallback={
          <div className="rounded-2xl border border-line bg-surface p-8 text-sm text-ink-muted">
            Loading password reset form...
          </div>
        }
      >
        <ResetPasswordForm />
      </Suspense>
    </AuthShell>
  );
}
