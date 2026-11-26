import type { Metadata } from "next";
import { StepTeamInvites } from "@/components/onboarding/step-team-invites";

export const metadata: Metadata = {
  title: "Team Invitations — Onboarding",
};

export default function OnboardingTeamInvitesPage() {
  return <StepTeamInvites />;
}
