import type { Metadata } from "next";
import { StepOrgProfile } from "@/components/onboarding/step-org-profile";

export const metadata: Metadata = {
  title: "Organization Profile — Onboarding",
};

export default function OnboardingOrganizationPage() {
  return <StepOrgProfile />;
}
