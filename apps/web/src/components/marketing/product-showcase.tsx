"use client";

import {
  CheckCircle2,
  FileSearch,
  Inbox,
  Layers,
  ShieldCheck,
  SlidersHorizontal,
  UserCheck,
} from "lucide-react";
import { useState } from "react";
import { cn } from "@/lib/cn";

type InspectorTab = "citations" | "verification" | "handoff";

const QUEUE_ITEMS = [
  {
    id: "TKT-2094",
    subject: "SCIM group sync mapping behavior",
    status: "Verified AI Reply",
    priority: "Normal",
    selected: true,
  },
  {
    id: "TKT-2095",
    subject: "Refund approval above tier threshold",
    status: "Approval Pending",
    priority: "High",
    selected: false,
  },
  {
    id: "TKT-2096",
    subject: "Custom domain DNS propagation check",
    status: "Human Assigned",
    priority: "Urgent",
    selected: false,
  },
] as const;

export function ProductShowcase() {
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("citations");

  return (
    <div className="shadow-sg-frame overflow-hidden rounded-2xl border border-line-strong bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-elevated/80 px-5 py-3.5">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5" aria-hidden="true">
            <span className="h-2.5 w-2.5 rounded-full bg-line-strong" />
            <span className="h-2.5 w-2.5 rounded-full bg-line-strong" />
            <span className="h-2.5 w-2.5 rounded-full bg-line-strong" />
          </div>
          <span className="font-mono text-xs font-medium text-ink">
            SupportGPT Unified Operations Console · Conceptual Workspace Layout
          </span>
        </div>
        <div className="flex items-center gap-2 font-mono text-[11px] text-ink-muted">
          <Layers className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
          <span>Tenant Isolation Active</span>
        </div>
      </div>

      <div className="grid lg:grid-cols-12">
        {/* Left Queue Rail */}
        <aside className="border-b border-line bg-canvas/55 p-4 lg:col-span-3 lg:border-r lg:border-b-0">
          <div className="mb-3 flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink">
              <Inbox className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
              Active Conversations
            </span>
            <span className="rounded border border-line bg-surface px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
              Inbox
            </span>
          </div>

          <div className="space-y-2">
            {QUEUE_ITEMS.map((item) => (
              <div
                key={item.id}
                className={cn(
                  "rounded-xl border p-3 transition-colors",
                  item.selected
                    ? "shadow-sg-xs border-accent/40 bg-surface"
                    : "border-line bg-surface/60",
                )}
              >
                <div className="mb-1 flex items-center justify-between font-mono text-[10px] text-ink-muted">
                  <span>{item.id}</span>
                  <span>{item.priority}</span>
                </div>
                <p className="text-xs leading-snug font-medium text-ink">{item.subject}</p>
                <p className="mt-1.5 text-[11px] text-ink-secondary">{item.status}</p>
              </div>
            ))}
          </div>
        </aside>

        {/* Center Conversation Thread */}
        <div className="flex flex-col justify-between border-b border-line p-5 lg:col-span-5 lg:border-r lg:border-b-0">
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
              <div>
                <h3 className="text-sm font-semibold text-ink">SCIM group sync mapping behavior</h3>
                <p className="text-xs text-ink-muted">
                  Customer Profile: Enterprise Plan · Workspace Admin
                </p>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-ok-soft px-2.5 py-1 text-[11px] font-medium text-ok">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                Verified
              </span>
            </div>

            <div className="space-y-3">
              <div className="rounded-xl border border-line bg-canvas p-3.5">
                <p className="mb-1 font-mono text-[10px] text-ink-muted uppercase">Customer</p>
                <p className="text-xs leading-relaxed text-ink sm:text-[13px]">
                  When our IdP pushes a new SCIM group, does SupportGPT automatically assign a
                  workspace admin role or default to standard agent permissions?
                </p>
              </div>

              <div className="rounded-xl border border-accent/25 bg-accent-soft/45 p-4">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="font-mono text-[10px] font-semibold text-ink uppercase">
                    SupportGPT AI Response
                  </span>
                  <span className="font-mono text-[10px] text-ok">Evidence Checked</span>
                </div>
                <p className="text-xs leading-relaxed text-ink sm:text-[13px]">
                  Newly provisioned SCIM groups always default to least-privilege viewer permissions
                  until mapped explicitly inside Role Assignments{" "}
                  <span className="mx-0.5 inline-flex rounded border border-line bg-surface px-1 font-mono text-[10px] text-accent">
                    [1]
                  </span>
                  . Admin roles require an explicit workspace owner mapping rule{" "}
                  <span className="mx-0.5 inline-flex rounded border border-line bg-surface px-1 font-mono text-[10px] text-accent">
                    [2]
                  </span>
                  .
                </p>
              </div>
            </div>
          </div>

          <div className="mt-5 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-elevated/60 px-3 py-2 text-[11px] text-ink-secondary">
            <span>Human escalation threshold: 0.78</span>
            <span className="font-mono font-medium text-ink">Action policy: Read-only answer</span>
          </div>
        </div>

        {/* Right Evidence & Operations Inspector */}
        <div className="bg-canvas/35 p-5 lg:col-span-4">
          <div
            role="tablist"
            aria-label="Inspect ticket context panels"
            className="mb-4 grid grid-cols-3 gap-1 rounded-lg border border-line bg-surface p-1"
          >
            {(
              [
                { id: "citations", label: "Citations" },
                { id: "verification", label: "Verify" },
                { id: "handoff", label: "Ticket" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={inspectorTab === tab.id}
                onClick={() => setInspectorTab(tab.id)}
                className={cn(
                  "rounded-md px-2 py-1.5 text-xs font-medium transition-colors",
                  inspectorTab === tab.id
                    ? "bg-ink text-canvas"
                    : "text-ink-secondary hover:text-ink",
                )}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {inspectorTab === "citations" && (
            <div className="space-y-3">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                <FileSearch className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                <span>Grounded Passages (2)</span>
              </div>
              <div className="space-y-1.5 rounded-xl border border-line bg-surface p-3">
                <p className="text-xs font-semibold text-ink">[1] SCIM Provisioning Spec §2.3</p>
                <p className="text-xs leading-relaxed text-ink-secondary">
                  &ldquo;Unmapped directory groups resolve to lowest-privilege membership by default
                  to prevent accidental privilege escalation.&rdquo;
                </p>
              </div>
              <div className="space-y-1.5 rounded-xl border border-line bg-surface p-3">
                <p className="text-xs font-semibold text-ink">[2] RBAC Policy Matrix §1.4</p>
                <p className="text-xs leading-relaxed text-ink-secondary">
                  &ldquo;Administrative role elevation requires explicit workspace owner approval
                  and audit log attribution.&rdquo;
                </p>
              </div>
            </div>
          )}

          {inspectorTab === "verification" && (
            <div className="space-y-2.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                <SlidersHorizontal className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                <span>Claim-Level Checks</span>
              </div>
              {[
                { claim: "Default SCIM role is least-privilege", result: "Supported by [1]" },
                { claim: "Admin elevation requires explicit rule", result: "Supported by [2]" },
                { claim: "No unsupported policy extrapolation", result: "Pass" },
              ].map((row) => (
                <div
                  key={row.claim}
                  className="flex items-start justify-between gap-2 rounded-xl border border-line bg-surface p-3 text-xs"
                >
                  <span className="leading-snug text-ink">{row.claim}</span>
                  <span className="inline-flex shrink-0 items-center gap-1 font-mono text-[10px] text-ok">
                    <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                    {row.result}
                  </span>
                </div>
              ))}
            </div>
          )}

          {inspectorTab === "handoff" && (
            <div className="space-y-2.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                <UserCheck className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                <span>Ticket & Handoff State</span>
              </div>
              <div className="divide-y divide-line rounded-xl border border-line bg-surface text-xs">
                <div className="flex justify-between px-3 py-2.5">
                  <span className="text-ink-muted">Queue</span>
                  <span className="font-medium text-ink">Identity & Access</span>
                </div>
                <div className="flex justify-between px-3 py-2.5">
                  <span className="text-ink-muted">SLA Policy</span>
                  <span className="font-medium text-ink">Enterprise Tier</span>
                </div>
                <div className="flex justify-between px-3 py-2.5">
                  <span className="text-ink-muted">Handoff Trigger</span>
                  <span className="font-medium text-ink">Available on request</span>
                </div>
                <div className="flex justify-between px-3 py-2.5">
                  <span className="text-ink-muted">Sensitive Action</span>
                  <span className="font-medium text-ink">Approval required</span>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
