import type { Metadata } from "next";
import { Suspense } from "react";
import { StepWelcome } from "@/components/onboarding/step-welcome";

export const metadata: Metadata = {
  title: "Workspace Onboarding",
};

export default function OnboardingWelcomePage() {
  return (
    <Suspense
      fallback={
        <div className="rounded-2xl border border-line bg-surface p-8 text-sm text-ink-muted">
          Loading onboarding summary...
        </div>
      }
    >
      <StepWelcome />
    </Suspense>
  );
}
