"use client";

import {
  Activity,
  Bot,
  CheckCircle2,
  Database,
  FileSearch,
  FolderKanban,
  Globe,
  MessageSquare,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { useState } from "react";
import { cn } from "@/lib/cn";

interface WorkflowStage {
  step: string;
  anchorId?: string;
  title: string;
  summary: string;
  businessValue: string;
  exampleArtifact: string;
  icon: typeof Database;
}

const WORKFLOW_STAGES: readonly WorkflowStage[] = [
  {
    step: "01",
    title: "Connect knowledge sources",
    summary:
      "Point SupportGPT to your help center articles, product documentation, onboarding guides, and internal support runbooks.",
    businessValue:
      "Teams start from existing trusted documentation instead of rewriting manuals into rigid chatbot decision trees.",
    exampleArtifact: "Sources connected: Help Center · Release Notes · Billing Policy PDF",
    icon: Database,
  },
  {
    step: "02",
    title: "Organize and index knowledge",
    summary:
      "Documents are cleaned, chunked with section context, and stored in tenant-isolated vector collections.",
    businessValue:
      "Public customer guides stay separated from internal agent handbooks, with versioned snapshots for traceability.",
    exampleArtifact: "Collection: acme_public_docs · Tenant filter enforced",
    icon: FolderKanban,
  },
  {
    step: "03",
    title: "Configure the AI agent",
    summary:
      "Define brand tone, escalation boundaries, supported topics, confidence thresholds, and which actions require human sign-off.",
    businessValue:
      "Non-technical support leads control what the AI is allowed to answer and when it must defer.",
    exampleArtifact: "Policy: Verification threshold 0.78 · Refunds require human approval",
    icon: Bot,
  },
  {
    step: "04",
    title: "Test answers and retrieval",
    summary:
      "Preview real customer questions in the retrieval playground, inspect retrieved passages, and validate behavior against test evaluations.",
    businessValue:
      "Catch ambiguous policy documents and edge cases internally before customers ever interact with changes.",
    exampleArtifact: "Playground run: 3 passages matched · Claim check passed",
    icon: FileSearch,
  },
  {
    step: "05",
    title: "Deploy the support experience",
    summary:
      "Publish SupportGPT across your customer chat widget, help center search, or API-connected support channels.",
    businessValue:
      "Roll out gradually—starting with read-only answers or specific product lines before expanding coverage.",
    exampleArtifact: "Channel target: Help Center + Customer Widget + API v1",
    icon: Globe,
  },
  {
    step: "06",
    title: "AI handles incoming conversations",
    summary:
      "Incoming customer questions trigger contextual retrieval across your active collections while tracking conversation and ticket state.",
    businessValue:
      "Customers receive fast, structured help around the clock instead of waiting in line for routine lookups.",
    exampleArtifact: "Thread active · Customer context attached · Multi-turn memory",
    icon: MessageSquare,
  },
  {
    step: "07",
    anchorId: "verification",
    title: "Verify answers and cite evidence",
    summary:
      "Before sending a reply, the verification layer checks every factual statement against retrieved passages and attaches source citations.",
    businessValue:
      "Unsupported guesses are intercepted automatically, dramatically reducing hallucinated policy promises.",
    exampleArtifact: "Verifier status: Grounded (2 citations) · Speculation blocked",
    icon: ShieldCheck,
  },
  {
    step: "08",
    title: "Escalate when human intervention is required",
    summary:
      "Low-confidence queries, complex troubleshooting, or sensitive action proposals route to the right human team with complete ticket context.",
    businessValue:
      "Agents pick up immediately with a crisp summary and relevant sources—customers never repeat themselves.",
    exampleArtifact: "Ticket SUP-4829 routed -> Tier-2 Specialists with citation bundle",
    icon: UserCheck,
  },
  {
    step: "09",
    anchorId: "monitoring",
    title: "Monitor quality and improve continuously",
    summary:
      "Review verification rates, investigate failures, identify missing documentation topics, and convert escalations into new test cases.",
    businessValue:
      "Support accuracy compounds over time as documentation gaps are closed systematically.",
    exampleArtifact: "Gap alert: 14 escalations on Webhook Key Rotation -> Doc update queued",
    icon: Activity,
  },
];

export function WorkflowStepper() {
  const [selectedStep, setSelectedStep] = useState<string>(WORKFLOW_STAGES[0]!.step);
  const activeStage =
    WORKFLOW_STAGES.find((stage) => stage.step === selectedStep) ?? WORKFLOW_STAGES[0]!;

  return (
    <div className="space-y-12">
      {/* Interactive Stage Preview */}
      <div className="shadow-sg-card rounded-2xl border border-line-strong bg-surface p-6 sm:p-8">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-mono text-xs font-medium tracking-wider text-accent uppercase">
              Interactive Stage Walkthrough
            </p>
            <h2 className="mt-1 text-xl font-semibold text-ink sm:text-2xl">
              Step {activeStage.step}: {activeStage.title}
            </h2>
          </div>

          <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Select workflow stage">
            {WORKFLOW_STAGES.map((stage) => {
              const selected = stage.step === activeStage.step;
              return (
                <button
                  key={stage.step}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => setSelectedStep(stage.step)}
                  className={cn(
                    "h-8 w-8 rounded-lg font-mono text-xs font-semibold transition-colors",
                    selected
                      ? "bg-ink text-canvas"
                      : "border border-line bg-canvas text-ink-secondary hover:border-line-strong hover:text-ink",
                  )}
                >
                  {stage.step}
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-7">
            <p className="text-base leading-relaxed text-ink-secondary">{activeStage.summary}</p>
            <div className="rounded-xl border border-line bg-canvas p-4">
              <p className="mb-1 text-xs font-semibold text-ink">Why it matters for your team</p>
              <p className="text-sm leading-relaxed text-ink-secondary">
                {activeStage.businessValue}
              </p>
            </div>
          </div>

          <div className="flex flex-col justify-between gap-4 rounded-xl border border-line bg-elevated/55 p-5 lg:col-span-5">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-line bg-surface text-accent">
                <activeStage.icon className="h-4.5 w-4.5" aria-hidden="true" />
              </div>
              <span className="text-xs font-semibold text-ink">Operational Signal</span>
            </div>
            <p className="rounded-lg border border-line bg-surface px-3.5 py-3 font-mono text-xs leading-relaxed text-ink">
              {activeStage.exampleArtifact}
            </p>
            <div className="flex items-center gap-1.5 text-xs font-medium text-ok">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Traceable inside SupportGPT lifecycle</span>
            </div>
          </div>
        </div>
      </div>

      {/* Full Nine-Step Visual Sequence */}
      <div className="space-y-4">
        <p className="font-mono text-xs tracking-wider text-ink-muted uppercase">
          Complete 9-Step End-to-End Flow
        </p>

        <ol className="divide-y divide-line rounded-2xl border border-line bg-surface">
          {WORKFLOW_STAGES.map((stage) => {
            const Icon = stage.icon;
            const isActive = stage.step === activeStage.step;
            return (
              <li
                key={stage.step}
                id={stage.anchorId}
                className={cn(
                  "scroll-mt-24 p-6 transition-colors sm:p-7",
                  isActive ? "bg-accent-soft/25" : "hover:bg-canvas/70",
                )}
              >
                <div className="grid items-start gap-5 lg:grid-cols-12">
                  <div className="flex items-center gap-4 lg:col-span-4">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-line bg-elevated font-mono text-xs font-semibold text-ink">
                      {stage.step}
                    </span>
                    <div className="flex items-center gap-2.5">
                      <Icon className="h-4.5 w-4.5 shrink-0 text-accent" aria-hidden="true" />
                      <h3 className="text-base font-semibold text-ink">{stage.title}</h3>
                    </div>
                  </div>

                  <div className="space-y-2 lg:col-span-5">
                    <p className="text-sm leading-relaxed text-ink-secondary">{stage.summary}</p>
                    <p className="text-xs leading-relaxed text-ink-muted">{stage.businessValue}</p>
                  </div>

                  <div className="flex items-center justify-between gap-3 lg:col-span-3 lg:justify-end">
                    <button
                      type="button"
                      onClick={() => setSelectedStep(stage.step)}
                      className="rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-medium text-ink transition-colors hover:border-line-strong"
                    >
                      Inspect stage
                    </button>
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}
