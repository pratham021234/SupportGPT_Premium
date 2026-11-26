import type { Metadata } from "next";
import { StepKnowledge } from "@/components/onboarding/step-knowledge";

export const metadata: Metadata = {
  title: "Knowledge Sources — Onboarding",
};

export default function OnboardingKnowledgePage() {
  return <StepKnowledge />;
}
