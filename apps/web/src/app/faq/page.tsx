import type { Metadata } from "next";
import { Suspense } from "react";
import { CtaBand } from "@/components/marketing/cta-band";
import { FaqBrowser } from "@/components/marketing/faq-browser";
import { PageHero } from "@/components/marketing/page-hero";

export const metadata: Metadata = {
  title: "FAQ",
  description:
    "Answers to common questions about SupportGPT, AI knowledge verification, human handoff, multi-tenant security architecture, integrations, and upcoming pricing.",
};

export default function FaqPage() {
  return (
    <>
      <PageHero
        eyebrow="Frequently Asked Questions"
        title="Clear answers on how SupportGPT"
        editorialAccent="works and scales."
        description="Browse questions across getting started, AI reliability, support operations, human handoff, security architecture, integrations, and commercial plans."
      />

      <section className="py-16 sm:py-22">
        <div className="container-sg max-w-4xl">
          <Suspense
            fallback={
              <div className="rounded-2xl border border-line bg-surface p-8 text-sm text-ink-muted">
                Loading questions...
              </div>
            }
          >
            <FaqBrowser />
          </Suspense>
        </div>
      </section>

      <CtaBand
        eyebrow="Still Have Questions?"
        title="Ask our product or sales team directly."
        description="If your question relates to specific architecture constraints, integrations, or pilot planning, send us an enquiry."
        primaryLabel="Go to Contact Page"
        primaryHref="/contact?enquiry=general"
        secondaryLabel="Explore Features"
        secondaryHref="/features"
      />
    </>
  );
}
