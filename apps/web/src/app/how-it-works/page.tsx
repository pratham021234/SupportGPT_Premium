import type { Metadata } from "next";
import { CtaBand } from "@/components/marketing/cta-band";
import { PageHero } from "@/components/marketing/page-hero";
import { WorkflowStepper } from "@/components/marketing/workflow-stepper";

export const metadata: Metadata = {
  title: "How It Works",
  description:
    "Follow the complete nine-step SupportGPT workflow from connecting knowledge sources and testing retrieval to evidence verification, human handoff, and continuous quality monitoring.",
};

export default function HowItWorksPage() {
  return (
    <>
      <PageHero
        eyebrow="Operational Workflow"
        title="From raw documentation to verified support"
        editorialAccent="in nine clear stages."
        description="SupportGPT turns existing company knowledge into reliable customer answers while preserving human control, escalation clarity, and ongoing quality visibility."
      />

      <section className="py-16 sm:py-22">
        <div className="container-sg">
          <WorkflowStepper />
        </div>
      </section>

      <CtaBand
        eyebrow="Explore Further"
        title="Ready to map SupportGPT onto your support workflows?"
        description="Compare capability modules, review industry solutions, or send us your workflow questions directly."
        primaryLabel="Contact Our Team"
        primaryHref="/contact?enquiry=product"
        secondaryLabel="Review Solutions"
        secondaryHref="/solutions"
      />
    </>
  );
}
