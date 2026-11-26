import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthShell } from "@/components/auth/auth-shell";
import { SignInForm } from "@/components/auth/sign-in-form";

export const metadata: Metadata = {
  title: "Sign In",
  description: "Sign in to your verified SupportGPT organization workspace.",
  robots: { index: false, follow: false },
};

export default function SignInPage() {
  return (
    <AuthShell
      eyebrow="Workspace Sign In"
      title="Welcome back to SupportGPT"
      description="Sign in with your verified work email and password. Sessions use short-lived HttpOnly access tokens and rotating refresh cookies."
    >
      <Suspense
        fallback={
          <div className="rounded-2xl border border-line bg-surface p-8 text-sm text-ink-muted">
            Loading sign-in form...
          </div>
        }
      >
        <SignInForm />
      </Suspense>
    </AuthShell>
  );
}
