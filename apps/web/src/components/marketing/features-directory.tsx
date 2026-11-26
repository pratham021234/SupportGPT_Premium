"use client";

import { CheckCircle2, Clock } from "lucide-react";
import { useState } from "react";
import { FEATURE_GROUPS } from "@/data/marketing";
import { cn } from "@/lib/cn";

export function FeaturesDirectory() {
  const [statusFilter, setStatusFilter] = useState<"all" | "Foundation Ready" | "Planned Module">(
    "all",
  );

  return (
    <div className="space-y-12">
      <div className="shadow-sg-xs flex flex-col justify-between gap-4 rounded-xl border border-line bg-surface p-4 sm:flex-row sm:items-center">
        <div className="flex flex-wrap items-center gap-2">
          {FEATURE_GROUPS.map((group) => (
            <a
              key={group.id}
              href={`#${group.id}`}
              className="rounded-lg border border-line bg-elevated/70 px-3 py-1.5 text-xs font-medium text-ink-secondary transition-colors hover:border-line-strong hover:text-ink"
            >
              {group.eyebrow.replace(/^\d+\s·\s/, "")}
            </a>
          ))}
        </div>

        <div
          role="group"
          aria-label="Filter capabilities by availability status"
          className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-line bg-canvas p-1"
        >
          {(["all", "Foundation Ready", "Planned Module"] as const).map((status) => (
            <button
              key={status}
              type="button"
              onClick={() => setStatusFilter(status)}
              aria-pressed={statusFilter === status}
              className={cn(
                "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                statusFilter === status
                  ? "bg-ink text-canvas"
                  : "text-ink-secondary hover:text-ink",
              )}
            >
              {status === "all" ? "All" : status}
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-16">
        {FEATURE_GROUPS.map((group) => {
          const filteredItems = group.items.filter(
            (item) => statusFilter === "all" || item.status === statusFilter,
          );
          if (filteredItems.length === 0) return null;

          return (
            <section
              key={group.id}
              id={group.id}
              className="scroll-mt-24 border-t border-line pt-12 first:border-t-0 first:pt-0"
            >
              <div className="grid gap-8 lg:grid-cols-12">
                <div className="space-y-3 lg:col-span-4">
                  <p className="font-mono text-xs font-medium tracking-wider text-accent uppercase">
                    {group.eyebrow}
                  </p>
                  <h2 className="text-2xl leading-tight font-semibold tracking-tight text-ink">
                    {group.title}
                  </h2>
                  <p className="text-sm leading-relaxed text-ink-secondary">{group.summary}</p>
                </div>

                <div className="grid gap-4 sm:grid-cols-2 lg:col-span-8">
                  {filteredItems.map((item) => (
                    <article
                      key={item.title}
                      className="shadow-sg-xs flex flex-col justify-between gap-4 rounded-xl border border-line bg-surface p-5"
                    >
                      <div className="space-y-2">
                        <div className="flex items-start justify-between gap-3">
                          <h3 className="text-base font-semibold text-ink">{item.title}</h3>
                        </div>
                        <p className="text-sm leading-relaxed text-ink-secondary">
                          {item.description}
                        </p>
                      </div>

                      <div>
                        <span
                          className={cn(
                            "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-[11px] font-medium",
                            item.status === "Foundation Ready"
                              ? "bg-ok-soft text-ok"
                              : "bg-elevated text-ink-secondary",
                          )}
                        >
                          {item.status === "Foundation Ready" ? (
                            <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                          ) : (
                            <Clock className="h-3 w-3" aria-hidden="true" />
                          )}
                          <span>{item.status}</span>
                        </span>
                      </div>
                    </article>
                  ))}
                </div>
              </div>
            </section>
          );
        })}
      </div>
    </div>
  );
}
