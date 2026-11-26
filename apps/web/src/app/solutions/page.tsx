import type { Metadata } from "next";
import { CtaBand } from "@/components/marketing/cta-band";
import { PageHero } from "@/components/marketing/page-hero";
import { SolutionsExplorer } from "@/components/marketing/solutions-explorer";

export const metadata: Metadata = {
  title: "Solutions",
  description:
    "Discover how SupportGPT supports SaaS companies, e-commerce teams, financial and professional services, education platforms, and enterprise support operations.",
};

export default function SolutionsPage() {
  return (
    <>
      <PageHero
        eyebrow="Industry & Team Solutions"
        title="Adaptable support infrastructure for teams where"
        editorialAccent="accuracy is non-negotiable."
        description="Different industries face distinct compliance boundaries, peak volumes, and escalation rules. Explore how SupportGPT adapts across six operational profiles."
      />

      <section className="py-16 sm:py-22">
        <div className="container-sg">
          <SolutionsExplorer />
        </div>
      </section>

      <CtaBand
        eyebrow="Tailored Rollout"
        title="Planning AI support around specific domain policies?"
        description="Tell us about your team structure, knowledge sources, and escalation requirements so we can share relevant rollout guidance."
        primaryLabel="Speak With Sales"
        primaryHref="/contact?enquiry=sales"
        secondaryLabel="Read FAQ"
        secondaryHref="/faq"
      />
    </>
  );
}
