"use client";

import React from "react";
import { ArrowDownRight, ArrowRight, ArrowUpRight, Info } from "lucide-react";
import type { AnalyticsMetricComparison } from "@/types/analytics";

interface AnalyticsKpiGridProps {
  metrics: AnalyticsMetricComparison[];
  previousLabel?: string;
}

export function AnalyticsKpiGrid({ metrics, previousLabel }: AnalyticsKpiGridProps) {
  if (!metrics.length) {
    return null;
  }

  return (
    <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
      {metrics.map((metric) => {
        const isPartial = metric.data_status === "partial" && metric.value !== null;
        const isAvailable =
          (metric.data_status === "available" || isPartial) && metric.value !== null;
        const deltaPositive = (metric.delta ?? 0) > 0;
        const deltaNegative = (metric.delta ?? 0) < 0;
        const isGood =
          deltaPositive
            ? metric.higher_is_better
            : deltaNegative
              ? !metric.higher_is_better
              : true;

        const deltaColor =
          metric.delta === null || metric.delta === 0 || metric.delta_direction === "unavailable"
            ? "text-slate-500 dark:text-slate-400 bg-slate-100 dark:bg-slate-800/80"
            : isGood
              ? "text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/40"
              : "text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/40";

        return (
          <div
            key={metric.key}
            className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <div>
              <div className="flex items-start justify-between gap-2">
                <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
                  {metric.label}
                </p>
                <span
                  title={`${metric.definition} (Source: ${metric.source})`}
                  className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800 dark:hover:text-slate-300"
                  aria-label={`${metric.label} definition: ${metric.definition}`}
                >
                  <Info className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
              </div>

              <div className="mt-2 flex items-baseline gap-2">
                {isAvailable ? (
                  <>
                    <span className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
                      {metric.formatted_value ?? String(metric.value)}
                    </span>
                    {isPartial && (
                      <span className="inline-flex items-center rounded-md bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                        Partial
                      </span>
                    )}
                  </>
                ) : (
                  <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-500 dark:bg-slate-800 dark:text-slate-400">
                    {metric.data_status === "restricted" ? "Restricted" : "Unavailable"}
                  </span>
                )}
              </div>
            </div>

            <div className="mt-3 space-y-1.5 border-t border-slate-100 pt-2.5 dark:border-slate-800/80">
              {isAvailable && metric.previous_value !== null ? (
                <div className="flex flex-wrap items-center justify-between gap-1.5 text-[11px]">
                  <span
                    className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 font-medium ${deltaColor}`}
                  >
                    {metric.delta_direction === "up" && (
                      <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
                    )}
                    {metric.delta_direction === "down" && (
                      <ArrowDownRight className="h-3 w-3" aria-hidden="true" />
                    )}
                    {metric.delta_direction === "flat" && (
                      <ArrowRight className="h-3 w-3" aria-hidden="true" />
                    )}
                    {metric.delta_percent !== null
                      ? `${metric.delta_percent > 0 ? "+" : ""}${metric.delta_percent.toFixed(1)}%`
                      : metric.delta === 0
                        ? "0% change"
                        : "Baseline 0"}
                  </span>
                  <span className="text-slate-500 dark:text-slate-400">
                    Prev: {metric.formatted_previous_value ?? String(metric.previous_value)}
                    {previousLabel ? "" : ""}
                  </span>
                </div>
              ) : (
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  {metric.availability_note || metric.definition}
                </p>
              )}
              {isAvailable && metric.availability_note && metric.previous_value !== null && (
                <p className="text-[10px] text-slate-400 dark:text-slate-500">
                  {metric.availability_note}
                </p>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
