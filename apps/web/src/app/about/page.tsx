import type { Metadata } from "next";
import { Eye, Lock, Scale, ShieldCheck, Users, Workflow } from "lucide-react";
import { CtaBand } from "@/components/marketing/cta-band";
import { PageHero } from "@/components/marketing/page-hero";
import { SectionHeader } from "@/components/ui/section-header";

export const metadata: Metadata = {
  title: "About SupportGPT",
  description:
    "SupportGPT’s mission, product philosophy, approach to AI and human collaboration, and engineering principles for trustworthy enterprise customer support.",
};

const PRODUCT_PRINCIPLES = [
  {
    icon: ShieldCheck,
    title: "Evidence before eloquence",
    description:
      "A fluent response that cannot be traced back to verified organizational knowledge is a liability. Verification must sit in the critical path before replies reach customers.",
  },
  {
    icon: Users,
    title: "Humans remain accountable",
    description:
      "AI excels at rapid retrieval, drafting, and routine resolution. Complex edge cases, empathetic judgement, and sensitive account mutations belong with accountable human specialists.",
  },
  {
    icon: Lock,
    title: "Backend-enforced isolation",
    description:
      "Multi-tenancy and RBAC are architectural invariants, not UI afterthoughts. Tenant boundaries apply across databases, vector stores, background workers, and APIs.",
  },
  {
    icon: Eye,
    title: "Inspectable over opaque",
    description:
      "Support leaders should never have to guess why an AI system gave an answer or escalated a ticket. Citations, retrieval traces, and evaluation checks keep behavior transparent.",
  },
  {
    icon: Workflow,
    title: "Honest operational boundaries",
    description:
      "Confidence gates and explicit uncertainty handling build long-term customer trust far better than forcing an AI agent to answer every question regardless of evidence.",
  },
  {
    icon: Scale,
    title: "Engineered for steady evolution",
    description:
      "Vendor-neutral LLM and vector abstractions allow organizations to adopt better models and evaluation practices without rewriting their support operations.",
  },
] as const;

export default function AboutPage() {
  return (
    <>
      <PageHero
        eyebrow="About SupportGPT"
        title="Built on a simple conviction: AI support should earn trust"
        editorialAccent="through evidence."
        description="SupportGPT exists to bridge the gap between generic conversational bots and the operational rigor required by real customer support organizations."
      />

      {/* Mission & Philosophy */}
      <section className="border-b border-line py-18 sm:py-22">
        <div className="container-sg grid gap-12 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-5">
            <p className="font-mono text-xs font-medium tracking-wider text-accent uppercase">
              Mission & Product Philosophy
            </p>
            <h2 className="text-3xl leading-tight font-semibold tracking-tight text-ink">
              Replacing brittle chatbot guesses with accountable support operations
            </h2>
          </div>

          <div className="space-y-5 text-base leading-relaxed text-ink-secondary lg:col-span-7">
            <p>
              Businesses adopted first-generation AI chatbots expecting lower ticket queues, only to
              discover a harder problem: convincing answers that invent policies, cite nonexistent
              controls, or trap frustrated customers inside dead-end loops.
            </p>
            <p>
              SupportGPT is architected around a stricter standard. Our mission is to give support
              organizations an enterprise-grade platform where AI answers are grounded in curated
              knowledge, verified before delivery, seamlessly escalated when human expertise is
              needed, and continuously audited for quality.
            </p>
            <p>
              Instead of treating AI as a standalone widget bolted onto a helpdesk, SupportGPT
              unifies retrieval, verification, human ticket operations, approval workflows, and
              quality evaluations into one coherent architecture.
            </p>
          </div>
        </div>
      </section>

      {/* AI + Human Collaboration Stance */}
      <section className="border-b border-line bg-elevated/55 py-18 sm:py-22">
        <div className="container-sg grid gap-8 lg:grid-cols-2">
          <article className="shadow-sg-xs space-y-4 rounded-2xl border border-line-strong bg-surface p-7 sm:p-9">
            <p className="font-mono text-xs font-medium tracking-wider text-accent uppercase">
              Why Reliable AI Matters
            </p>
            <h3 className="text-2xl font-semibold tracking-tight text-ink">
              Every customer interaction reflects your company’s credibility
            </h3>
            <p className="text-sm leading-relaxed text-ink-secondary sm:text-base">
              In customer support, a single fabricated billing promise, outdated security
              instruction, or broken handoff damages customer confidence immediately. SupportGPT
              treats certainty and provenance as core product features—ensuring that knowing when to
              escalate is just as important as knowing how to answer.
            </p>
          </article>

          <article className="shadow-sg-xs space-y-4 rounded-2xl border border-line-strong bg-surface p-7 sm:p-9">
            <p className="font-mono text-xs font-medium tracking-wider text-ok uppercase">
              AI & Human Collaboration
            </p>
            <h3 className="text-2xl font-semibold tracking-tight text-ink">
              Amplifying support specialists instead of isolating them
            </h3>
            <p className="text-sm leading-relaxed text-ink-secondary sm:text-base">
              Support teams do their best work when repetitive, well-documented enquiries are
              resolved accurately upfront and complex tickets arrive with clear diagnostic
              summaries, relevant source passages, and explicit human approval gates for high-impact
              actions.
            </p>
          </article>
        </div>
      </section>

      {/* Trust, Transparency, Principles */}
      <section id="principles" className="scroll-mt-20 py-18 sm:py-24">
        <div className="container-sg space-y-12">
          <div id="trust" className="scroll-mt-24">
            <SectionHeader
              eyebrow="Trust, Transparency & Accountability"
              title="Architectural principles that guide every product decision"
              description="Our roadmap and engineering standards emphasize explicit boundaries, inspectable verification, and honest product communication."
            />
          </div>

          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {PRODUCT_PRINCIPLES.map((principle) => (
              <article
                key={principle.title}
                className="shadow-sg-xs space-y-3 rounded-2xl border border-line bg-surface p-6"
              >
                <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-elevated text-accent">
                  <principle.icon className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-lg font-semibold text-ink">{principle.title}</h3>
                <p className="text-sm leading-relaxed text-ink-secondary">
                  {principle.description}
                </p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <CtaBand
        eyebrow="Start a Conversation"
        title="Want to learn how SupportGPT fits your support roadmap?"
        description="Share your use case or ask product architecture questions directly through our contact page."
        primaryLabel="Contact Our Team"
        primaryHref="/contact?enquiry=product"
        secondaryLabel="Explore Features"
        secondaryHref="/features"
      />
    </>
  );
}
