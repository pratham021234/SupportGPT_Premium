import type { Metadata } from "next";
import { StepAiSetup } from "@/components/onboarding/step-ai-setup";

export const metadata: Metadata = {
  title: "AI Agent Setup — Onboarding",
};

export default function OnboardingAiSetupPage() {
  return <StepAiSetup />;
}
