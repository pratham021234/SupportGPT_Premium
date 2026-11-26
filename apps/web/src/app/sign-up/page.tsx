import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthShell } from "@/components/auth/auth-shell";
import { SignUpForm } from "@/components/auth/sign-up-form";

export const metadata: Metadata = {
  title: "Create Account",
  description: "Register an Organization Owner account and workspace for SupportGPT.",
  robots: { index: false, follow: false },
};

export default function SignUpPage() {
  return (
    <AuthShell
      eyebrow="Organization Registration"
      title="Start your SupportGPT workspace"
      description="Create an Organization Owner account, initialize your workspace boundary, and verify your work email before signing in."
    >
      <Suspense
        fallback={
          <div className="rounded-2xl border border-line bg-surface p-8 text-sm text-ink-muted">
            Loading registration form...
          </div>
        }
      >
        <SignUpForm />
      </Suspense>
    </AuthShell>
  );
}
