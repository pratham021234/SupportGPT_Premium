"use client";

import { CheckCircle2, Layers, ShieldAlert, Sparkles } from "lucide-react";
import { useState } from "react";
import { SOLUTION_SEGMENTS } from "@/data/marketing";
import { cn } from "@/lib/cn";

export function SolutionsExplorer() {
  const [selectedId, setSelectedId] = useState<string>(SOLUTION_SEGMENTS[0]!.id);
  const current =
    SOLUTION_SEGMENTS.find((segment) => segment.id === selectedId) ?? SOLUTION_SEGMENTS[0]!;

  return (
    <div className="space-y-8">
      <div
        role="tablist"
        aria-label="Filter solutions by organization profile"
        className="flex flex-wrap gap-2"
      >
        {SOLUTION_SEGMENTS.map((segment) => {
          const active = segment.id === current.id;
          return (
            <button
              key={segment.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setSelectedId(segment.id)}
              className={cn(
                "rounded-full border px-4 py-2 text-xs font-semibold transition-all sm:text-sm",
                active
                  ? "shadow-sg-xs border-ink bg-ink text-canvas"
                  : "border-line bg-surface text-ink-secondary hover:border-line-strong hover:text-ink",
              )}
            >
              {segment.label}
            </button>
          );
        })}
      </div>

      <div className="shadow-sg-card rounded-2xl border border-line-strong bg-surface p-6 sm:p-10">
        <div className="mb-8 border-b border-line pb-6">
          <p className="mb-2 font-mono text-xs font-medium tracking-wider text-accent uppercase">
            {current.label}
          </p>
          <h2 className="text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
            {current.headline}
          </h2>
        </div>

        <div className="grid gap-8 lg:grid-cols-2">
          <div className="space-y-6">
            <div className="rounded-xl border border-line bg-canvas p-5">
              <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
                <ShieldAlert className="h-4 w-4 text-warn" aria-hidden="true" />
                <span>Support Challenge</span>
              </div>
              <p className="text-sm leading-relaxed text-ink-secondary">{current.challenge}</p>
            </div>

            <div className="rounded-xl border border-accent/25 bg-accent-soft/45 p-5">
              <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
                <Sparkles className="h-4 w-4 text-accent" aria-hidden="true" />
                <span>How SupportGPT Addresses It</span>
              </div>
              <p className="text-sm leading-relaxed text-ink-secondary">{current.approach}</p>
            </div>
          </div>

          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-1">
            <div className="rounded-xl border border-line bg-elevated/45 p-5">
              <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-ink">
                <Layers className="h-4 w-4 text-accent" aria-hidden="true" />
                <span>Relevant Product Capabilities</span>
              </div>
              <ul className="space-y-2">
                {current.capabilities.map((cap) => (
                  <li key={cap} className="flex items-start gap-2 text-sm text-ink-secondary">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
                    <span>{cap}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-xl border border-line bg-elevated/45 p-5">
              <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-ink">
                <CheckCircle2 className="h-4 w-4 text-ok" aria-hidden="true" />
                <span>Expected Operational Benefits</span>
              </div>
              <ul className="space-y-2">
                {current.benefits.map((benefit) => (
                  <li key={benefit} className="flex items-start gap-2 text-sm text-ink-secondary">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden="true" />
                    <span>{benefit}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </div>

      <div className="pt-4">
        <p className="mb-5 font-mono text-xs tracking-wider text-ink-muted uppercase">
          Complete Solutions Matrix
        </p>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {SOLUTION_SEGMENTS.map((segment) => (
            <button
              key={segment.id}
              type="button"
              onClick={() => setSelectedId(segment.id)}
              className={cn(
                "rounded-xl border p-5 text-left transition-all",
                segment.id === current.id
                  ? "shadow-sg-sm border-accent bg-surface"
                  : "border-line bg-surface/70 hover:border-line-strong hover:bg-surface",
              )}
            >
              <p className="font-mono text-[11px] font-medium text-accent uppercase">
                {segment.label}
              </p>
              <p className="mt-1.5 text-sm leading-snug font-semibold text-ink">
                {segment.headline}
              </p>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
