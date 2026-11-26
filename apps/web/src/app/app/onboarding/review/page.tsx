import type { Metadata } from "next";
import { StepReview } from "@/components/onboarding/step-review";

export const metadata: Metadata = {
  title: "Go-Live Review — Onboarding",
};

export default function OnboardingReviewPage() {
  return <StepReview />;
}
