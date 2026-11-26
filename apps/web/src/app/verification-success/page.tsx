import type { Metadata } from "next";
import { ArrowRight, CheckCircle2 } from "lucide-react";
import { AuthShell } from "@/components/auth/auth-shell";
import { ActionLink } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Email Verified",
  description: "Your SupportGPT email address has been verified.",
  robots: { index: false, follow: false },
};

export default function VerificationSuccessPage() {
  return (
    <AuthShell
      eyebrow="Account Activated"
      title="Your email address is verified"
      description="Your account and workspace ownership are now active. Sign in to start an authenticated session."
    >
      <div className="shadow-sg-card space-y-6 rounded-2xl border border-line-strong bg-surface p-7 sm:p-9">
        <div className="flex items-start gap-3.5">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-ok-soft text-ok">
            <CheckCircle2 className="h-5.5 w-5.5" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <p className="font-mono text-xs font-medium tracking-wider text-ok uppercase">
              Verification Complete
            </p>
            <h2 className="text-xl font-semibold text-ink">Ready to sign in</h2>
          </div>
        </div>

        <p className="text-sm leading-relaxed text-ink-secondary">
          Your single-use verification token has been consumed and your account is active. You can
          now sign in to inspect and manage your security sessions.
        </p>

        <ActionLink href="/sign-in" size="lg" className="w-full">
          <span>Continue to Sign In</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionLink>
      </div>
    </AuthShell>
  );
}
