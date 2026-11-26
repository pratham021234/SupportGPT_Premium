import type { Metadata } from "next";
import { ArrowRight, CheckCircle2, Info } from "lucide-react";
import { CtaBand } from "@/components/marketing/cta-band";
import { PageHero } from "@/components/marketing/page-hero";
import { ActionLink } from "@/components/ui/button";
import { SectionHeader } from "@/components/ui/section-header";
import { cn } from "@/lib/cn";

export const metadata: Metadata = {
  title: "Pricing",
  description:
    "Explore SupportGPT’s upcoming plan structure across Starter, Growth, Business, and Enterprise tiers, along with transparent pricing dimensions.",
};

interface PlanTier {
  name: string;
  positioning: string;
  audience: string;
  highlights: readonly string[];
  ctaLabel: string;
  featured?: boolean;
}

const PLAN_TIERS: readonly PlanTier[] = [
  {
    name: "Starter",
    positioning: "Early-stage & pilot teams",
    audience:
      "For focused support teams validating knowledge-grounded AI responses and basic ticket escalation.",
    highlights: [
      "Core knowledge source indexing",
      "Evidence-cited AI responses",
      "Confidence-based human handoff",
      "Standard workspace access",
    ],
    ctaLabel: "Contact us",
  },
  {
    name: "Growth",
    positioning: "Scaling support operations",
    audience:
      "For growing organizations unifying AI resolution, human ticket management, and retrieval testing.",
    highlights: [
      "Everything in Starter",
      "Retrieval playground & gap detection",
      "Unified inbox & team routing",
      "Structured customer profiles",
    ],
    ctaLabel: "Talk to sales",
    featured: true,
  },
  {
    name: "Business",
    positioning: "Multi-team governance",
    audience:
      "For organizations requiring approval-gated AI actions, continuous evaluations, and SLA workflows.",
    highlights: [
      "Everything in Growth",
      "Human-approved AI action proposals",
      "AI quality evaluations & failure traces",
      "Granular RBAC & SLA policies",
    ],
    ctaLabel: "Talk to sales",
  },
  {
    name: "Enterprise",
    positioning: "Custom scale & architecture",
    audience:
      "For multi-workspace enterprises needing tailored limits, dedicated onboarding, and architecture review.",
    highlights: [
      "Everything in Business",
      "Multi-workspace governance controls",
      "Configurable provider fallback policies",
      "Dedicated technical onboarding support",
    ],
    ctaLabel: "Contact sales",
  },
];

const PRICING_DIMENSIONS = [
  {
    dimension: "AI usage",
    description:
      "Scaled around model execution, verification passes, and evaluation workload rather than unpredictable per-click fees.",
  },
  {
    dimension: "Conversations",
    description:
      "Aligned with active support conversation volume across customer chat, widget, and ticket channels.",
  },
  {
    dimension: "Knowledge storage",
    description:
      "Based on indexed document volume, collection partitions, and version history retention.",
  },
  {
    dimension: "Team seats",
    description:
      "Reflects support agents, supervisors, and workspace administrators collaborating inside the console.",
  },
  {
    dimension: "Integrations",
    description:
      "Covers external helpdesk, CRM, webhook, and developer API connections configured for your stack.",
  },
  {
    dimension: "Advanced AI quality capabilities",
    description:
      "Includes automated regression evaluation suites, deep failure investigations, and custom verifier policies.",
  },
  {
    dimension: "Enterprise security & support",
    description:
      "Accounts for dedicated workspace controls, extended audit retention, and priority implementation assistance.",
  },
] as const;

export default function PricingPage() {
  return (
    <>
      <PageHero
        eyebrow="Commercial Positioning"
        title="Transparent plan structure designed to"
        editorialAccent="grow with your support volume."
        description="Commercial pricing tiers and self-serve billing are not yet finalized during the public preview phase. Below is our planned tier positioning and the dimensions that will inform custom quotes."
      >
        <div className="inline-flex items-start gap-2.5 rounded-xl border border-line-strong bg-surface px-4 py-3 text-xs leading-relaxed text-ink-secondary sm:text-sm">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
          <span>
            No commercial subscription rates, arbitrary limits, or self-serve checkout flows are
            published yet. Use any plan CTA below to discuss early access and tailored sizing.
          </span>
        </div>
      </PageHero>

      {/* Tier Positioning */}
      <section className="border-b border-line py-16 sm:py-22">
        <div className="container-sg grid gap-6 md:grid-cols-2 xl:grid-cols-4">
          {PLAN_TIERS.map((tier) => (
            <article
              key={tier.name}
              className={cn(
                "flex flex-col justify-between rounded-2xl border p-6 sm:p-7",
                tier.featured
                  ? "shadow-sg-card border-accent bg-surface"
                  : "shadow-sg-xs border-line bg-surface",
              )}
            >
              <div className="space-y-5">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-xl font-semibold text-ink">{tier.name}</h2>
                    {tier.featured ? (
                      <span className="rounded-full bg-accent-soft px-2.5 py-0.5 font-mono text-[10px] font-semibold text-accent uppercase">
                        Popular Fit
                      </span>
                    ) : null}
                  </div>
                  <p className="font-mono text-xs text-accent">{tier.positioning}</p>
                </div>

                <div className="border-y border-line py-4">
                  <p className="text-lg font-semibold text-ink">Custom / To Be Announced</p>
                  <p className="mt-1 text-xs text-ink-muted">
                    Final rates & quotas configured at launch
                  </p>
                </div>

                <p className="text-sm leading-relaxed text-ink-secondary">{tier.audience}</p>

                <ul className="space-y-2.5">
                  {tier.highlights.map((item) => (
                    <li
                      key={item}
                      className="flex items-start gap-2 text-xs text-ink-secondary sm:text-sm"
                    >
                      <CheckCircle2
                        className="mt-0.5 h-4 w-4 shrink-0 text-ok"
                        aria-hidden="true"
                      />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="pt-8">
                <ActionLink
                  href={`/contact?enquiry=sales&plan=${encodeURIComponent(tier.name.toLowerCase())}`}
                  variant={tier.featured ? "primary" : "outline"}
                  className="w-full"
                >
                  <span>{tier.ctaLabel}</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </ActionLink>
              </div>
            </article>
          ))}
        </div>
      </section>

      {/* Pricing Dimensions */}
      <section className="bg-elevated/55 py-16 sm:py-22">
        <div className="container-sg space-y-12">
          <SectionHeader
            eyebrow="Pricing Architecture"
            title="Seven transparent dimensions behind future plans"
            description="When billing launches, SupportGPT plans will map clearly to operational drivers—without hidden per-seat surprises or opaque AI overages."
          />

          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {PRICING_DIMENSIONS.map((item) => (
              <div
                key={item.dimension}
                className="shadow-sg-xs space-y-2 rounded-xl border border-line bg-surface p-5"
              >
                <h3 className="text-base font-semibold text-ink">{item.dimension}</h3>
                <p className="text-sm leading-relaxed text-ink-secondary">{item.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <CtaBand
        eyebrow="Commercial Enquiries"
        title="Looking for early access or enterprise scoping?"
        description="Share your anticipated conversation volume, team size, and integration requirements through our enquiry form."
        primaryLabel="Talk to Sales"
        primaryHref="/contact?enquiry=sales"
        secondaryLabel="Read Pricing FAQ"
        secondaryHref="/faq?category=pricing"
      />
    </>
  );
}
