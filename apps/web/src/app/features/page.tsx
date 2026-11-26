import type { Metadata } from "next";
import { CtaBand } from "@/components/marketing/cta-band";
import { FeaturesDirectory } from "@/components/marketing/features-directory";
import { PageHero } from "@/components/marketing/page-hero";

export const metadata: Metadata = {
  title: "Features",
  description:
    "Explore SupportGPT capabilities across AI-powered support, knowledge intelligence, support operations, AI quality & reliability, and human-approved automation.",
};

export default function FeaturesPage() {
  return (
    <>
      <PageHero
        eyebrow="Platform Capabilities"
        title="Engineered for verifiable AI resolution and"
        editorialAccent="human control."
        description="SupportGPT organizes support automation, knowledge management, ticket operations, verification, and governance into modular capabilities. Items below distinguish foundational interfaces ready today from upcoming product modules."
      />

      <section className="py-16 sm:py-22">
        <div className="container-sg">
          <FeaturesDirectory />
        </div>
      </section>

      <CtaBand
        eyebrow="Architecture Walkthrough"
        title="See how these capabilities connect end to end."
        description="Walk through the nine-stage operational lifecycle from knowledge ingestion to continuous evaluation—or reach out with specific technical questions."
        primaryLabel="Discuss Your Requirements"
        primaryHref="/contact?enquiry=product"
        secondaryLabel="View How It Works"
        secondaryHref="/how-it-works"
      />
    </>
  );
}
