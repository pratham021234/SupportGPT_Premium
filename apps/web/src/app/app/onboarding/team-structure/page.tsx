import type { Metadata } from "next";
import { StepTeamStructure } from "@/components/onboarding/step-team-structure";

export const metadata: Metadata = {
  title: "Team Structure — Onboarding",
};

export default function OnboardingTeamStructurePage() {
  return <StepTeamStructure />;
}
