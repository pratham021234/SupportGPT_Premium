import type { Metadata } from "next";
import { StepWidget } from "@/components/onboarding/step-widget";

export const metadata: Metadata = {
  title: "Widget Customization — Onboarding",
};

export default function OnboardingWidgetPage() {
  return <StepWidget />;
}
