"use client";

import React, { useState } from "react";
import {
  HelpCircle,
  ChevronDown,
  ChevronUp,
  Activity,
  Layers,
  Sparkles,
} from "lucide-react";
import type { DashboardKpiMetric } from "@/types/dashboard";

interface DashboardKpiGridProps {
  supportKpis: DashboardKpiMetric[];
  foundationKpis: DashboardKpiMetric[];
  onboardingCompleted?: boolean;
}

export function DashboardKpiGrid({
  supportKpis,
  foundationKpis,
}: DashboardKpiGridProps) {
  const [showFormulas, setShowFormulas] = useState(false);
  const hasLiveSupportKpis = supportKpis.some((kpi) => kpi.data_status === "available");

  return (
    <div className="space-y-6">
      {/* 1. Live Foundation Telemetry */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold tracking-wide uppercase text-slate-500 dark:text-slate-400">
              Active Foundation Telemetry
            </h2>
            <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
              Live
            </span>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5">
          {foundationKpis.map((kpi) => {
            const displayVal = kpi.formatted_value || (kpi.value != null ? String(kpi.value) : "—");
            return (
              <div
                key={kpi.key}
                className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-500 dark:text-slate-400 truncate pr-2">
                      {kpi.label}
                    </span>
                    <div className="p-1.5 rounded-lg bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 shrink-0">
                      <Sparkles className="h-4 w-4" />
                    </div>
                  </div>

                  <div className="mt-2 flex items-baseline gap-2">
                    <span className="text-2xl font-bold text-slate-900 dark:text-white">
                      {displayVal}
                    </span>
                    {kpi.unit && (
                      <span className="text-xs text-slate-500 dark:text-slate-400">
                        {kpi.unit}
                      </span>
                    )}
                  </div>
                </div>

                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400 truncate">
                  {kpi.availability_reason || kpi.formula}
                </p>
              </div>
            );
          })}
        </div>
      </div>

      {/* 2. Canonical Support KPIs (Honest Unavailable Badges) */}
      <div>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold tracking-wide uppercase text-slate-500 dark:text-slate-400">
              Canonical Support Performance
            </h2>
            <span
              className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-semibold border ${
                hasLiveSupportKpis
                  ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20"
                  : "bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/20"
              }`}
            >
              {hasLiveSupportKpis ? "Live Inbox Telemetry" : "Awaiting Inbox Module"}
            </span>
          </div>

          <button
            type="button"
            onClick={() => setShowFormulas(!showFormulas)}
            className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200 transition self-start sm:self-auto"
          >
            <HelpCircle className="h-3.5 w-3.5" />
            <span>{showFormulas ? "Hide metric formulas" : "View metric formulas & specifications"}</span>
            {showFormulas ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
        </div>

        {/* Notice Banner */}
        <div className="p-3 mb-3.5 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-900/40 text-xs text-slate-600 dark:text-slate-400 flex items-start gap-2.5">
          <HelpCircle className="h-4 w-4 text-slate-400 shrink-0 mt-0.5" />
          <div>
            <span className="font-medium text-slate-700 dark:text-slate-300">
              Honest Telemetry Notice:
            </span>{" "}
            Production customer conversation metrics require live ticket ingestion and mailbox/chat channels (scheduled in upcoming milestones). Values are marked as unavailable rather than displaying misleading zeros or fake charts.
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          {supportKpis.map((kpi) => {
            const isUnavailable = kpi.data_status === "unavailable";
            return (
              <div
                key={kpi.key}
                className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-500 dark:text-slate-400 truncate pr-2">
                      {kpi.label}
                    </span>
                    <div className="p-1.5 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-500 shrink-0">
                      <Activity className="h-4 w-4" />
                    </div>
                  </div>

                  <div className="mt-3 flex items-baseline gap-2">
                    <span
                      className={`text-2xl font-bold tracking-tight ${
                        isUnavailable
                          ? "text-slate-400 dark:text-slate-600"
                          : "text-slate-900 dark:text-slate-50"
                      }`}
                    >
                      {kpi.formatted_value || "—"}
                    </span>
                    <span
                      className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium capitalize ${
                        isUnavailable
                          ? "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                          : "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400"
                      }`}
                    >
                      {kpi.data_status}
                    </span>
                  </div>

                  <p className="mt-2 text-[11px] text-slate-500 dark:text-slate-400 line-clamp-2">
                    {kpi.availability_reason || (isUnavailable ? "No operational records yet." : kpi.data_source)}
                  </p>
                </div>

                {showFormulas && kpi.formula && (
                  <div className="mt-3 pt-2.5 border-t border-slate-100 dark:border-slate-800/80 text-[10px] font-mono text-slate-500 dark:text-slate-400">
                    <span className="text-slate-400 dark:text-slate-500">Formula: </span>
                    {kpi.formula}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
