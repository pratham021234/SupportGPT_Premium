"use client";

import React from "react";
import Link from "next/link";
import { Bot, Cpu, ArrowRight } from "lucide-react";
import type { DashboardAiHealthResponse } from "@/types/dashboard";

interface DashboardAiHealthProps {
  aiHealth: DashboardAiHealthResponse | null;
}

export function DashboardAiHealth({ aiHealth }: DashboardAiHealthProps) {
  if (!aiHealth) {
    return null;
  }

  const {
    configured,
    provider,
    model_name,
    total_executions_in_window,
    succeeded_executions,
    escalated_executions,
    avg_latency_ms,
  } = aiHealth;

  const successRate =
    total_executions_in_window > 0
      ? Math.round((succeeded_executions / total_executions_in_window) * 100)
      : null;

  const escalationRate =
    total_executions_in_window > 0
      ? Math.round((escalated_executions / total_executions_in_window) * 100)
      : 0;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm flex flex-col justify-between">
      <div>
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-lg bg-indigo-500/10 text-indigo-600 dark:text-indigo-400">
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                AI Agent Configuration
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Resolution model & guardrail telemetry
              </p>
            </div>
          </div>

          <span
            className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium capitalize ${
              configured
                ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20"
                : "bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/20"
            }`}
          >
            {configured ? "Configured" : "Unconfigured"}
          </span>
        </div>

        {/* Model Spec Badge */}
        <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800 mb-4">
          <div className="flex items-center justify-between text-xs">
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-slate-500" />
              <span className="font-semibold text-slate-800 dark:text-slate-200 uppercase">
                {provider || "No Provider Set"}
              </span>
            </div>
            <span className="font-mono text-slate-500 dark:text-slate-400">
              {model_name || "—"}
            </span>
          </div>
        </div>

        {/* Execution Metrics Grid */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 mb-4">
          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800">
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 block">
              Total Runs
            </span>
            <span className="text-lg font-bold text-slate-900 dark:text-white">
              {total_executions_in_window}
            </span>
          </div>

          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800">
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 block">
              Success Rate
            </span>
            <span className="text-lg font-bold text-emerald-600 dark:text-emerald-400">
              {successRate != null ? `${successRate}%` : "—"}
            </span>
          </div>

          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800">
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 block">
              Avg Latency
            </span>
            <span className="text-lg font-bold text-slate-900 dark:text-white">
              {avg_latency_ms != null ? `${Math.round(avg_latency_ms)}ms` : "—"}
            </span>
          </div>

          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800">
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 block">
              Escalation %
            </span>
            <span className="text-lg font-bold text-purple-600 dark:text-purple-400">
              {`${escalationRate}%`}
            </span>
          </div>
        </div>

        <p className="text-xs text-slate-500 dark:text-slate-400 mb-2">
          Guardrail enforcement active. System prompts grounded via dynamic RAG vectors.
        </p>
      </div>

      <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs">
        <span className="text-slate-500 dark:text-slate-400">
          Telemetry stream: Healthy
        </span>
        <Link
          href="/app/onboarding/ai"
          className="inline-flex items-center gap-1 font-medium text-indigo-600 dark:text-indigo-400 hover:text-indigo-700 dark:hover:text-indigo-300"
        >
          <span>Configure Agent</span>
          <ArrowRight className="h-3 w-3" />
        </Link>
      </div>
    </div>
  );
}
