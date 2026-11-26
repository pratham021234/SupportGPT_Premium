import type { Metadata } from "next";
import { StepTestAgent } from "@/components/onboarding/step-test-agent";

export const metadata: Metadata = {
  title: "Test AI Agent — Onboarding",
};

export default function OnboardingTestAgentPage() {
  return <StepTestAgent />;
}
