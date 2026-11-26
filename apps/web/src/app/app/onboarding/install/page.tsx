import type { Metadata } from "next";
import { StepInstall } from "@/components/onboarding/step-install";

export const metadata: Metadata = {
  title: "Install Preparation — Onboarding",
};

export default function OnboardingInstallPage() {
  return <StepInstall />;
}
