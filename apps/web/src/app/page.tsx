import type { Metadata } from "next";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Database,
  FileCheck2,
  GitBranch,
  Lock,
  ShieldCheck,
  Users,
} from "lucide-react";
import Link from "next/link";
import { CtaBand } from "@/components/marketing/cta-band";
import { HeroWorkbench } from "@/components/marketing/hero-workbench";
import { ProductShowcase } from "@/components/marketing/product-showcase";
import { Reveal } from "@/components/motion/reveal";
import { ActionLink } from "@/components/ui/button";
import { SectionHeader } from "@/components/ui/section-header";

export const metadata: Metadata = {
  title: "SupportGPT — Reliable AI Customer Support Platform",
  description:
    "Reliable AI-powered customer support, built for real businesses. Knowledge-grounded responses, evidence verification, human handoff, and continuous AI quality monitoring.",
};

const CORE_BENEFITS = [
  {
    index: "01",
    title: "Resolve customer questions faster",
    description:
      "Retrieve exact documentation, policy sections, and help articles automatically so customers get accurate, structured answers in seconds instead of waiting in queue backlogs.",
  },
  {
    index: "02",
    title: "Reduce unsupported AI answers",
    description:
      "Every response passes through an evidence-verification step before release. When retrieved sources do not support a claim, SupportGPT withholds the guess.",
  },
  {
    index: "03",
    title: "Improve human-agent productivity",
    description:
      "Specialists never start cold. Escalated conversations arrive inside a unified ticket workspace complete with conversation history, citations, and customer profile context.",
  },
  {
    index: "04",
    title: "Maintain control over sensitive actions",
    description:
      "Billing adjustments, account state updates, and external tool calls operate through structured AI action proposals requiring explicit human approval.",
  },
] as const;

const VERIFICATION_PIPELINE = [
  {
    step: "01",
    label: "Retrieve Tenant Knowledge",
    detail: "Query isolated Qdrant vector partitions scoped strictly to the verified workspace.",
  },
  {
    step: "02",
    label: "Draft Grounded Response",
    detail: "Synthesize an answer constrained exclusively to retrieved evidence passages.",
  },
  {
    step: "03",
    label: "Verify Claims & Confidence",
    detail: "Cross-check factual assertions against source chunks and enforce threshold gates.",
  },
  {
    step: "04",
    label: "Cite, Approve, or Escalate",
    detail: "Deliver cited replies, pause sensitive mutations for sign-off, or route to humans.",
  },
] as const;

export default function HomePage() {
  return (
    <>
      {/* 1. HERO */}
      <section className="bg-editorial-grid relative overflow-hidden border-b border-line pt-12 pb-16 sm:pt-16 sm:pb-22 lg:pt-20 lg:pb-24">
        <div className="container-sg">
          <div className="grid items-center gap-12 lg:grid-cols-12 lg:gap-10">
            <div className="space-y-7 lg:col-span-6">
              <div className="shadow-sg-xs inline-flex items-center gap-2 rounded-full border border-line-strong bg-surface px-3.5 py-1.5 text-xs font-medium text-ink-secondary">
                <ShieldCheck className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
                <span>Enterprise AI Customer Support Platform</span>
              </div>

              <div className="space-y-5">
                <h1 className="text-4xl leading-[1.07] font-semibold tracking-tight text-ink sm:text-5xl lg:text-[3.25rem]">
                  Customer support that knows the answer — and{" "}
                  <span className="font-display font-normal italic">
                    knows when it doesn&apos;t.
                  </span>
                </h1>
                <p className="max-w-xl text-base leading-relaxed text-ink-secondary sm:text-lg">
                  Reliable AI-powered customer support, built for real businesses. Automate routine
                  resolutions with knowledge-grounded responses, evidence verification, seamless
                  human handoff, and continuous quality monitoring.
                </p>
              </div>

              <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                <ActionLink href="/contact?enquiry=sales" size="lg">
                  <span>Get Started</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </ActionLink>
                <ActionLink href="/how-it-works" variant="outline" size="lg">
                  Explore How It Works
                </ActionLink>
              </div>

              <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-line pt-6 font-mono text-xs text-ink-muted">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
                  Evidence-backed citations
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
                  Approval-gated actions
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
                  Multi-tenant isolation
                </span>
              </div>
            </div>

            <div className="lg:col-span-6">
              <Reveal delay={0.08}>
                <HeroWorkbench />
              </Reveal>
            </div>
          </div>
        </div>
      </section>

      {/* 2. PRODUCT SHOWCASE */}
      <section className="border-b border-line bg-elevated/55 py-18 sm:py-24">
        <div className="container-sg space-y-10">
          <SectionHeader
            eyebrow="Unified Support Workspace"
            title="Every conversation, citation, and ticket context"
            editorialAccent="in one place."
            description="Inspect how SupportGPT connects customer dialogue, retrieved knowledge passages, verification checks, and human escalation queues inside a single operational console."
          />
          <Reveal>
            <ProductShowcase />
          </Reveal>
        </div>
      </section>

      {/* 3. CORE BENEFITS (Asymmetric Sticky Editorial Split) */}
      <section className="border-b border-line py-18 sm:py-24">
        <div className="container-sg">
          <div className="grid gap-12 lg:grid-cols-12 lg:gap-16">
            <div className="lg:col-span-5">
              <div className="space-y-5 lg:sticky lg:top-28">
                <SectionHeader
                  eyebrow="Operational Outcomes"
                  title="Built for support teams who cannot afford guesswork"
                  description="Generic bots optimize for sounding fluent. SupportGPT optimizes for being verifiable, controllable, and genuinely helpful to both customers and support agents."
                />
                <div className="pt-2">
                  <Link
                    href="/features"
                    className="inline-flex items-center gap-2 text-sm font-semibold text-accent transition-colors hover:text-accent-hover"
                  >
                    <span>Inspect all platform capabilities</span>
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                </div>
              </div>
            </div>

            <div className="divide-y divide-line border-t border-b border-line lg:col-span-7">
              {CORE_BENEFITS.map((benefit) => (
                <Reveal key={benefit.index} className="py-7 first:pt-6 last:pb-6">
                  <div className="flex flex-col gap-3 sm:flex-row sm:gap-6">
                    <span className="shrink-0 font-mono text-sm font-semibold text-accent">
                      {benefit.index}
                    </span>
                    <div className="space-y-2">
                      <h3 className="text-xl font-semibold tracking-tight text-ink">
                        {benefit.title}
                      </h3>
                      <p className="text-sm leading-relaxed text-ink-secondary sm:text-base">
                        {benefit.description}
                      </p>
                    </div>
                  </div>
                </Reveal>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* 4. AI RELIABILITY (Dark Obsidian Contrast Section) */}
      <section className="bg-contrast py-20 text-on-contrast sm:py-26">
        <div className="container-sg space-y-14">
          <div className="grid items-end gap-8 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <SectionHeader
                onContrast
                eyebrow="AI Reliability Architecture"
                title="Generating text is easy. Verifying truth against evidence"
                editorialAccent="is the hard part."
                description="SupportGPT treats generation and verification as separate architectural stages so unsubstantiated claims are caught before reaching your customer."
              />
            </div>
            <div className="lg:col-span-5 lg:text-right">
              <ActionLink href="/how-it-works#verification" variant="contrast" size="md">
                <span>Read Verification Flow</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </ActionLink>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-line-contrast bg-contrast-elevated/60 p-7">
              <p className="mb-3 font-mono text-xs tracking-wider text-on-contrast-muted uppercase">
                Standard Chatbot Approach
              </p>
              <h3 className="mb-4 text-xl font-semibold text-on-contrast">
                Single-pass generation without provenance
              </h3>
              <ul className="space-y-3 text-sm leading-relaxed text-on-contrast-muted">
                <li>• Confidently blends stale training priors with partial help snippets</li>
                <li>• No structured claim check against retrieved tenant evidence</li>
                <li>• Dead-end chats leave human agents re-asking the customer everything</li>
                <li>• Mutates external APIs without deterministic operator approval</li>
              </ul>
            </div>

            <div className="rounded-2xl border border-accent/40 bg-contrast-elevated p-7">
              <p className="mb-3 font-mono text-xs tracking-wider text-ok uppercase">
                SupportGPT Verification Pipeline
              </p>
              <h3 className="mb-4 text-xl font-semibold text-on-contrast">
                Evidence-checked, auditable resolution
              </h3>
              <div className="grid gap-3 sm:grid-cols-2">
                {VERIFICATION_PIPELINE.map((item) => (
                  <div
                    key={item.step}
                    className="rounded-xl border border-line-contrast bg-contrast/70 p-4"
                  >
                    <span className="font-mono text-xs font-semibold text-ok">{item.step}</span>
                    <p className="mt-1 text-sm font-semibold text-on-contrast">{item.label}</p>
                    <p className="mt-1 text-xs leading-relaxed text-on-contrast-muted">
                      {item.detail}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 5. PRODUCT CAPABILITIES (Varied Bento Layout) */}
      <section className="border-b border-line py-18 sm:py-24">
        <div className="container-sg space-y-12">
          <SectionHeader
            eyebrow="Platform Capabilities"
            title="Ten core disciplines engineered as one cohesive system"
            description="Designed beyond standalone chat widgets—connecting knowledge indexing, operational ticketing, safety guardrails, and enterprise governance."
          />

          <div className="grid gap-6 lg:grid-cols-12">
            {/* Wide Featured Card */}
            <article className="shadow-sg-sm flex flex-col justify-between gap-6 rounded-2xl border border-line-strong bg-surface p-7 lg:col-span-7">
              <div className="space-y-3">
                <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-accent-soft text-accent">
                  <Database className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-xl font-semibold text-ink">
                  Knowledge Management & Tenant-Isolated Retrieval
                </h3>
                <p className="text-sm leading-relaxed text-ink-secondary">
                  Ingest documents and website sources into organized Qdrant collections scoped
                  strictly by organization ID. Test retrieval quality in the playground and uncover
                  missing documentation automatically.
                </p>
              </div>
              <div className="flex flex-wrap gap-2 border-t border-line pt-4 font-mono text-[11px]">
                <span className="rounded-md bg-elevated px-2.5 py-1 text-ink">
                  Collection Partitioning
                </span>
                <span className="rounded-md bg-elevated px-2.5 py-1 text-ink">
                  Reranking Boundaries
                </span>
                <span className="rounded-md bg-elevated px-2.5 py-1 text-ink">
                  Document Versioning
                </span>
              </div>
            </article>

            {/* Right Stack */}
            <article className="shadow-sg-xs flex flex-col justify-between gap-5 rounded-2xl border border-line bg-surface p-7 lg:col-span-5">
              <div className="space-y-3">
                <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-ok-soft text-ok">
                  <FileCheck2 className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-xl font-semibold text-ink">Human-Approved AI Actions</h3>
                <p className="text-sm leading-relaxed text-ink-secondary">
                  AI agents propose structured actions—such as refunds, plan updates, or CRM
                  mutations—while backend approval workflows ensure humans retain final authority.
                </p>
              </div>
              <Link
                href="/features#automation-integrations"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-accent hover:underline"
              >
                <span>See action approval controls</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </article>

            {/* Bottom Left */}
            <article className="shadow-sg-xs flex flex-col justify-between gap-5 rounded-2xl border border-line bg-surface p-7 lg:col-span-5">
              <div className="space-y-3">
                <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-elevated text-ink">
                  <Lock className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-xl font-semibold text-ink">Multi-Tenant Architecture & RBAC</h3>
                <p className="text-sm leading-relaxed text-ink-secondary">
                  Backend-verified tenant context, configurable role permissions, structured audit
                  trails, and strict isolation across workspaces.
                </p>
              </div>
              <Link
                href="/about#principles"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-accent hover:underline"
              >
                <span>Review architectural security principles</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </article>

            {/* Bottom Right Wide */}
            <article className="flex flex-col justify-between gap-6 rounded-2xl border border-line bg-elevated/65 p-7 lg:col-span-7">
              <div className="space-y-3">
                <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-surface text-ink">
                  <GitBranch className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-xl font-semibold text-ink">
                  Unified Conversations, Tickets & SLA Operations
                </h3>
                <p className="text-sm leading-relaxed text-ink-secondary">
                  Combine automated resolution, customer profiles, team assignment, SLA tracking,
                  and seamless human escalations so nothing slips between chat and ticketing.
                </p>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-4 border-t border-line pt-4">
                <span className="font-mono text-xs text-ink-muted">
                  Designed for Tier-1 automation & Tier-2 specialists
                </span>
                <ActionLink href="/solutions" variant="outline" size="sm">
                  Browse Industry Solutions
                </ActionLink>
              </div>
            </article>
          </div>
        </div>
      </section>

      {/* 6. HUMAN COLLABORATION + ANALYTICS & QUALITY */}
      <section className="py-18 sm:py-24">
        <div className="container-sg">
          <div className="grid gap-12 lg:grid-cols-12">
            {/* Human Collaboration */}
            <div className="space-y-6 lg:col-span-6">
              <SectionHeader
                eyebrow="Human + AI Collaboration"
                title="Smooth handoffs that respect your team’s time"
                description="When an inquiry falls outside verified documentation or triggers an escalation policy, SupportGPT transfers complete context rather than dumping raw transcripts."
              />

              <div className="space-y-4">
                {[
                  {
                    icon: Users,
                    title: "Structured escalation brief",
                    body: "Human specialists see the customer question, attempted retrieval sources, why verification held back, and recommended next checks.",
                  },
                  {
                    icon: ShieldCheck,
                    title: "Role-aware queue routing",
                    body: "Route billing, security, or technical issues directly to authorized teams governed by backend RBAC permissions.",
                  },
                  {
                    icon: Activity,
                    title: "Closed-loop learning",
                    body: "Human resolutions feed back into knowledge-gap queues and regression evaluation sets so accuracy improves continuously.",
                  },
                ].map((item) => (
                  <div
                    key={item.title}
                    className="flex items-start gap-4 rounded-xl border border-line bg-surface p-4.5"
                  >
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-elevated text-accent">
                      <item.icon className="h-4.5 w-4.5" aria-hidden="true" />
                    </div>
                    <div className="space-y-1">
                      <h3 className="text-sm font-semibold text-ink">{item.title}</h3>
                      <p className="text-sm leading-relaxed text-ink-secondary">{item.body}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Analytics & Quality Preview */}
            <div className="lg:col-span-6">
              <div className="shadow-sg-card flex h-full flex-col justify-between rounded-2xl border border-line-strong bg-surface p-6 sm:p-8">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-xs font-medium tracking-wider text-accent uppercase">
                      AI Quality & Failure Investigation
                    </span>
                    <span className="rounded border border-line bg-elevated px-2 py-0.5 font-mono text-[10px] text-ink-muted">
                      Illustrative Preview
                    </span>
                  </div>
                  <h3 className="text-xl font-semibold text-ink">
                    Diagnose knowledge gaps and verification failures
                  </h3>
                  <p className="text-sm leading-relaxed text-ink-secondary">
                    Instead of guessing why a bot underperformed, inspect verification passes,
                    unanswered topics, and evaluation regressions side by side.
                  </p>
                </div>

                <div className="my-6 space-y-3">
                  {[
                    {
                      signal: "Response Verification Gate",
                      state: "Active Policy",
                      note: "Blocks ungrounded assertions prior to customer delivery",
                    },
                    {
                      signal: "Knowledge Gap Queue",
                      state: "Topic Clustering",
                      note: "Groups escalated threads lacking indexed documentation",
                    },
                    {
                      signal: "Failure Investigation Trace",
                      state: "Chunk Provenance",
                      note: "Captures query, retrieved passages, and verifier reasoning",
                    },
                    {
                      signal: "Evaluation Regression Suite",
                      state: "Pre-Release Gate",
                      note: "Validates prompt & model changes before workspace rollout",
                    },
                  ].map((row) => (
                    <div
                      key={row.signal}
                      className="flex flex-col justify-between gap-2 rounded-xl border border-line bg-canvas p-3.5 sm:flex-row sm:items-center"
                    >
                      <div>
                        <p className="text-xs font-semibold text-ink">{row.signal}</p>
                        <p className="text-xs text-ink-secondary">{row.note}</p>
                      </div>
                      <span className="shrink-0 rounded-md border border-line bg-surface px-2.5 py-1 font-mono text-[11px] text-ink">
                        {row.state}
                      </span>
                    </div>
                  ))}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
                  <span className="text-xs text-ink-muted">
                    Built on traceable provider and retrieval boundaries.
                  </span>
                  <Link
                    href="/features#quality-reliability"
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-accent hover:underline"
                  >
                    <span>Explore Quality Suite</span>
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 7. FINAL CONVERSION CTA */}
      <CtaBand
        eyebrow="Get Started With SupportGPT"
        title="Bring verifiable, human-aligned AI support to your organization."
        description="Speak with our team about your support workflows, knowledge architecture, and rollout requirements—or review the complete nine-step product workflow first."
        primaryLabel="Contact Sales & Product"
        primaryHref="/contact?enquiry=sales"
        secondaryLabel="Review Pricing Approach"
        secondaryHref="/pricing"
      />
    </>
  );
}
