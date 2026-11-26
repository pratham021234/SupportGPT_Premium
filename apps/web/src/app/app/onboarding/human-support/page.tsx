import type { Metadata } from "next";
import { StepHumanSupport } from "@/components/onboarding/step-human-support";

export const metadata: Metadata = {
  title: "Human Support — Onboarding",
};

export default function OnboardingHumanSupportPage() {
  return <StepHumanSupport />;
}
