import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthShell } from "@/components/auth/auth-shell";
import { AcceptInviteView } from "@/components/onboarding/accept-invite-view";

export const metadata: Metadata = {
  title: "Accept Team Invitation",
  description: "Inspect and accept your SupportGPT organization invitation.",
  robots: { index: false, follow: false },
};

export default function AcceptInvitePage() {
  return (
    <AuthShell
      eyebrow="Team Invitation"
      title="Join your organization workspace"
      description="Accept your role-scoped invitation to collaborate in SupportGPT."
    >
      <Suspense
        fallback={
          <div className="rounded-2xl border border-line bg-surface p-8 text-sm text-ink-muted">
            Loading invitation details...
          </div>
        }
      >
        <AcceptInviteView />
      </Suspense>
    </AuthShell>
  );
}
