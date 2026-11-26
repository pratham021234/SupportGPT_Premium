"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { AlertTriangle, CheckCircle2, FileText, ShieldCheck, UserCheck } from "lucide-react";
import { useState } from "react";
import { cn } from "@/lib/cn";

interface HeroScenario {
  id: string;
  tabLabel: string;
  ticketId: string;
  tenant: string;
  customerPrompt: string;
  aiResponse: string;
  badgeType: "verified" | "handoff" | "approval";
  badgeLabel: string;
  evidenceSummary: string;
  citations: { source: string; section: string; relevance: string }[];
  actionNote: string;
}

const HERO_SCENARIOS: readonly HeroScenario[] = [
  {
    id: "grounded",
    tabLabel: "Verified Resolution",
    ticketId: "SUP-4821",
    tenant: "Workspace: Core Operations",
    customerPrompt:
      "Can we enforce domain-verified SSO before migrating all existing support agents to the new workspace?",
    aiResponse:
      "Yes. Domain verification can be completed in Staging prior to seat migration. Once verified, existing member identities are matched by primary corporate email while preserving role assignments.",
    badgeType: "verified",
    badgeLabel: "Evidence Verified · 2/2 claims grounded",
    evidenceSummary: "All assertions matched indexed policy chunks above verification threshold.",
    citations: [
      {
        source: "Identity & Access Guide",
        section: "§ 4.2 Domain Verification",
        relevance: "0.94",
      },
      { source: "Workspace Migration Runbook", section: "§ 2.1 Seat Cutover", relevance: "0.89" },
    ],
    actionNote: "Auto-reply permitted · Citation trace stored",
  },
  {
    id: "handoff",
    tabLabel: "Human Handoff",
    ticketId: "SUP-4829",
    tenant: "Workspace: Platform Engineering",
    customerPrompt:
      "Our custom webhook HMAC signature started failing after an internal key rotation twenty minutes ago. Can you inspect our raw payload logs?",
    aiResponse:
      "I do not have direct access to inspect your live inbound webhook payloads or confirm which rotation key version is active on your endpoint. I have packaged your ticket context and routed this thread to a Platform Support Specialist.",
    badgeType: "handoff",
    badgeLabel: "Confidence Gate · Escalated to Human",
    evidenceSummary:
      "Verification detected missing live-telemetry access; suppressed speculative answer.",
    citations: [
      { source: "Webhook Security Spec", section: "§ 3.4 Key Rotation Window", relevance: "0.76" },
    ],
    actionNote: "Assigned to Tier-2 Specialist · Summary & citations attached",
  },
  {
    id: "approval",
    tabLabel: "Approval Gate",
    ticketId: "SUP-4834",
    tenant: "Workspace: Billing Operations",
    customerPrompt:
      "We downgraded 14 unused seats mid-cycle on October 12—can you apply the prorated invoice credit to next month?",
    aiResponse:
      "Based on your workspace billing policy, unused mid-cycle seat reductions are eligible for a prorated credit adjustment. I have prepared the adjustment action for human finance approval before modifying the ledger.",
    badgeType: "approval",
    badgeLabel: "Action Proposed · Awaiting Approval",
    evidenceSummary:
      "Policy verified; sensitive account mutation requires explicit operator sign-off.",
    citations: [
      {
        source: "Billing & Proration Policy",
        section: "§ 5.1 Mid-Cycle Reductions",
        relevance: "0.91",
      },
    ],
    actionNote: "Pending Supervisor Approval · Audit entry queued",
  },
];

export function HeroWorkbench() {
  const [activeId, setActiveId] = useState<string>(HERO_SCENARIOS[0]!.id);
  const prefersReduced = useReducedMotion();
  const active = HERO_SCENARIOS.find((s) => s.id === activeId) ?? HERO_SCENARIOS[0]!;

  return (
    <div className="shadow-sg-frame overflow-hidden rounded-2xl border border-line-strong bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-elevated/70 px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-ok" aria-hidden="true" />
          <span className="font-mono text-xs font-medium text-ink">
            SupportGPT Verification Workbench
          </span>
        </div>
        <span className="font-mono text-[11px] text-ink-muted">Representative Interface</span>
      </div>

      <div
        role="tablist"
        aria-label="Preview AI support scenarios"
        className="flex gap-1.5 overflow-x-auto border-b border-line bg-canvas/60 px-4 py-2.5"
      >
        {HERO_SCENARIOS.map((scenario) => {
          const selected = scenario.id === active.id;
          return (
            <button
              key={scenario.id}
              type="button"
              role="tab"
              aria-selected={selected}
              onClick={() => setActiveId(scenario.id)}
              className={cn(
                "rounded-lg px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors",
                selected
                  ? "shadow-sg-xs bg-ink text-canvas"
                  : "text-ink-secondary hover:bg-elevated hover:text-ink",
              )}
            >
              {scenario.tabLabel}
            </button>
          );
        })}
      </div>

      <div className="p-5 sm:p-6">
        <AnimatePresence mode="wait">
          <motion.div
            key={active.id}
            initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={prefersReduced ? { opacity: 1 } : { opacity: 0, y: -6 }}
            transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
            className="space-y-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] text-ink-muted">
              <span>Ticket {active.ticketId}</span>
              <span>{active.tenant}</span>
            </div>

            <div className="rounded-xl border border-line bg-canvas p-3.5">
              <p className="mb-1 font-mono text-[10px] tracking-wider text-ink-muted uppercase">
                Customer Inquiry
              </p>
              <p className="text-sm leading-relaxed text-ink">{active.customerPrompt}</p>
            </div>

            <div className="shadow-sg-xs space-y-3 rounded-xl border border-line-strong bg-surface p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-ink">SupportGPT Draft & Gate</span>
                <span
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-medium",
                    active.badgeType === "verified" && "bg-ok-soft text-ok",
                    active.badgeType === "handoff" && "bg-warn-soft text-warn",
                    active.badgeType === "approval" && "bg-accent-soft text-accent",
                  )}
                >
                  {active.badgeType === "verified" && (
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  {active.badgeType === "handoff" && (
                    <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  {active.badgeType === "approval" && (
                    <UserCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  <span>{active.badgeLabel}</span>
                </span>
              </div>

              <p className="text-sm leading-relaxed text-ink-secondary">{active.aiResponse}</p>

              <div className="border-t border-line pt-3">
                <p className="mb-2 font-mono text-[10px] tracking-wider text-ink-muted uppercase">
                  Retrieved Knowledge Evidence
                </p>
                <div className="flex flex-wrap gap-2">
                  {active.citations.map((citation) => (
                    <span
                      key={citation.source + citation.section}
                      className="inline-flex items-center gap-1.5 rounded-md border border-line bg-elevated/80 px-2.5 py-1 text-[11px] text-ink"
                    >
                      <FileText className="h-3 w-3 shrink-0 text-accent" aria-hidden="true" />
                      <span className="font-medium">{citation.source}</span>
                      <span className="text-ink-muted">{citation.section}</span>
                      <span className="font-mono text-ok">({citation.relevance})</span>
                    </span>
                  ))}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-elevated/50 px-3.5 py-2.5 text-xs">
              <span className="text-ink-secondary">{active.evidenceSummary}</span>
              <span className="inline-flex items-center gap-1.5 font-mono text-[11px] font-medium text-ink">
                <CheckCircle2 className="h-3.5 w-3.5 text-ok" aria-hidden="true" />
                {active.actionNote}
              </span>
            </div>
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}
