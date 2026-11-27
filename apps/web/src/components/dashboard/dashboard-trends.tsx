"use client";

import React from "react";
import { Info } from "lucide-react";
import type { DashboardTrendsResponse, TrendBucketPoint } from "@/types/dashboard";

interface DashboardTrendsProps {
  trends: DashboardTrendsResponse | null;
}

export function DashboardTrends({ trends }: DashboardTrendsProps) {
  if (!trends) {
    return null;
  }

  const series = trends.series || [];
  const maxEvents = Math.max(1, ...series.map((b: TrendBucketPoint) => b.operational_events));

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-base font-semibold text-slate-900 dark:text-white">
              Activity & Telemetry Trends
            </h3>
            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400">
              {trends.window.bucket_granularity} interval
            </span>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            System operational events and telemetry distribution across reporting window ({trends.window.label}).
          </p>
        </div>

        <div className="flex items-center gap-4 text-xs text-slate-500 dark:text-slate-400">
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-sm bg-indigo-500 inline-block" />
            <span>Operational Events</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span
              className={`w-3 h-3 rounded-sm inline-block ${
                trends.support_conversations_available
                  ? "bg-emerald-500"
                  : "bg-slate-200 dark:bg-slate-700"
              }`}
            />
            <span>
              {trends.support_conversations_available
                ? "Conversations Created"
                : "Conversations (Planned)"}
            </span>
          </div>
        </div>
      </div>

      {/* Honest Banner */}
      <div
        className={`p-3 mb-5 rounded-xl border text-xs flex items-start gap-2.5 ${
          trends.support_conversations_available
            ? "border-emerald-500/20 bg-emerald-500/5 dark:bg-emerald-950/20 text-emerald-900 dark:text-emerald-300"
            : "border-amber-500/20 bg-amber-500/5 dark:bg-amber-950/20 text-amber-900 dark:text-amber-300"
        }`}
      >
        <Info
          className={`h-4 w-4 shrink-0 mt-0.5 ${
            trends.support_conversations_available
              ? "text-emerald-600 dark:text-emerald-400"
              : "text-amber-600 dark:text-amber-400"
          }`}
        />
        <div>
          {trends.support_conversations_message ||
            "Customer conversation volume channels are scheduled for future Inbox milestone. The chart below reflects verified platform audit and operational milestone events."}
        </div>
      </div>

      {trends.support_conversations_available &&
        trends.channel_distribution &&
        Object.keys(trends.channel_distribution).length > 0 && (
          <div className="mb-4 flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold text-slate-600 dark:text-slate-300">
              Channel Mix:
            </span>
            {Object.entries(trends.channel_distribution).map(([channel, count]) => (
              <span
                key={channel}
                className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-0.5 text-[11px] font-medium text-slate-700 dark:text-slate-200"
              >
                <span>{channel}</span>
                <span className="font-mono font-bold">{count}</span>
              </span>
            ))}
          </div>
        )}

      {/* Chart visualization */}
      {series.length === 0 ? (
        <div className="h-48 flex items-center justify-center text-xs text-slate-400">
          No activity recorded in this period window.
        </div>
      ) : (
        <div className="space-y-2">
          <div className="h-48 flex items-end gap-1.5 sm:gap-2 pt-6 pb-2 border-b border-slate-100 dark:border-slate-800 px-2 overflow-x-auto">
            {series.map((b: TrendBucketPoint, idx: number) => {
              const heightPercent = Math.max(8, (b.operational_events / maxEvents) * 100);
              return (
                <div
                  key={b.bucket || idx}
                  className="flex-1 flex flex-col items-center gap-2 group min-w-[28px]"
                  title={`${b.label}: ${b.operational_events} events, ${b.ai_runs} AI runs`}
                >
                  <div className="relative w-full flex flex-col items-center">
                    <span className="text-[10px] font-semibold text-slate-600 dark:text-slate-300 opacity-0 group-hover:opacity-100 transition absolute -top-5">
                      {b.operational_events}
                    </span>
                    <div
                      style={{ height: `${heightPercent}%` }}
                      className="w-full max-w-[24px] bg-indigo-500 hover:bg-indigo-600 dark:bg-indigo-600 dark:hover:bg-indigo-500 rounded-t transition"
                    />
                  </div>
                </div>
              );
            })}
          </div>

          {/* Time axis labels */}
          <div className="flex justify-between text-[10px] text-slate-400 px-2 pt-1 font-mono">
            <span>{series[0]?.label || ""}</span>
            <span>{series[series.length - 1]?.label || ""}</span>
          </div>
        </div>
      )}
    </div>
  );
}
