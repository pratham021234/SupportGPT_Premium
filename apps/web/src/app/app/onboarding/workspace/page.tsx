import type { Metadata } from "next";
import { StepWorkspace } from "@/components/onboarding/step-workspace";

export const metadata: Metadata = {
  title: "Workspace Setup — Onboarding",
};

export default function OnboardingWorkspacePage() {
  return <StepWorkspace />;
}
