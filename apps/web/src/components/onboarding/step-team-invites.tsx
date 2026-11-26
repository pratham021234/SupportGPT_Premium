"use client";

import { ArrowRight } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { TeamInvitationsPanel } from "@/components/onboarding/team-invitations-panel";
import { ActionButton } from "@/components/ui/button";
import { updateOnboardingProgress } from "@/lib/api-client";

export function StepTeamInvites() {
  const router = useRouter();
  const { state, refreshState, updateLocalState } = useOnboarding();
  const [continuing, setContinuing] = useState(false);

  const handleContinue = async () => {
    setContinuing(true);
    try {
      const next = await updateOnboardingProgress({
        current_step: "team_invitations",
        mark_reviewed: true,
        expected_version: state?.version,
      });
      updateLocalState(next);
    } catch {
      // Allow navigation even for read-only visitors inspecting steps
    } finally {
      setContinuing(false);
    }
    router.push("/app/onboarding/team-structure");
  };

  return (
    <div className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8">
      <div className="border-b border-line pb-5">
        <p className="font-mono text-xs text-ink-muted uppercase">Step 4 of 12 · Optional</p>
        <h1 className="mt-1 font-display text-2xl font-semibold text-ink">Team Invitations</h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          Invite teammates with least-privilege roles now, or continue directly and add team members
          later from workspace settings.
        </p>
      </div>

      <TeamInvitationsPanel onChanged={() => refreshState().then(() => undefined)} />

      <div className="flex items-center justify-between border-t border-line pt-4">
        <span className="text-xs text-ink-muted">
          You can continue onboarding without sending invitations.
        </span>
        <ActionButton type="button" onClick={handleContinue} disabled={continuing}>
          <span>{continuing ? "Saving Progress..." : "Continue to Team Structure"}</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </div>
  );
}
