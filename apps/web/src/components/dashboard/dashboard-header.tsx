"use client";

import React from "react";
import Link from "next/link";
import { ArrowRight, RefreshCw, Sparkles, CheckCircle2 } from "lucide-react";
import type { DashboardPeriod } from "@/types/dashboard";

interface DashboardHeaderProps {
  workspaceName: string;
  userRole?: string;
  userName?: string;
  period: DashboardPeriod;
  onPeriodChange: (period: DashboardPeriod) => void;
  onRefresh: () => void;
  isRefreshing: boolean;
  onboardingCompleted: boolean;
  onboardingPercentage: number;
}

const PERIOD_OPTIONS: { value: DashboardPeriod; label: string }[] = [
  { value: "24h", label: "Last 24 Hours" },
  { value: "7d", label: "Last 7 Days" },
  { value: "30d", label: "Last 30 Days" },
  { value: "90d", label: "Last 90 Days" },
];

export function DashboardHeader({
  workspaceName,
  userRole,
  userName,
  period,
  onPeriodChange,
  onRefresh,
  isRefreshing,
  onboardingCompleted,
  onboardingPercentage,
}: DashboardHeaderProps) {
  return (
    <div className="space-y-4">
      {/* Top Banner if Onboarding is Incomplete */}
      {!onboardingCompleted && (
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 p-4 rounded-xl border border-indigo-500/20 bg-indigo-500/5 dark:bg-indigo-950/20 text-indigo-950 dark:text-indigo-200">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-indigo-500/10 text-indigo-600 dark:text-indigo-400">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900 dark:text-white">
                Workspace Setup in Progress ({Math.round(onboardingPercentage)}% Complete)
              </p>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Configure your knowledge base, AI provider, and channels to unlock automated tier-1 customer resolution.
              </p>
            </div>
          </div>
          <Link
            href="/app/onboarding"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg bg-indigo-600 text-white hover:bg-indigo-700 transition shadow-sm shrink-0"
          >
            <span>Resume Setup</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      )}

      {/* Main Header Area */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              {workspaceName || "Workspace"} Overview
            </h1>
            {userRole && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium capitalize bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300 border border-slate-200 dark:border-slate-700">
                {userRole.toLowerCase()}
              </span>
            )}
          </div>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            {userName ? `Welcome back, ${userName}. ` : ""}
            Real-time telemetry and operational status for this workspace.
          </p>
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-2.5 flex-wrap">
          {/* Period Selector Tabs */}
          <div className="inline-flex items-center p-1 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm">
            {PERIOD_OPTIONS.map((opt) => {
              const active = period === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => onPeriodChange(opt.value)}
                  className={`px-3 py-1 text-xs font-medium rounded-md transition ${
                    active
                      ? "bg-slate-900 text-white dark:bg-slate-800 dark:text-slate-100 shadow-sm"
                      : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          {/* Refresh Button */}
          <button
            type="button"
            onClick={onRefresh}
            disabled={isRefreshing}
            className="p-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-800/80 transition shadow-sm disabled:opacity-50"
            title="Refresh dashboard data"
            aria-label="Refresh dashboard data"
          >
            <RefreshCw className={`h-4 w-4 ${isRefreshing ? "animate-spin text-indigo-600" : ""}`} />
          </button>
        </div>
      </div>
    </div>
  );
}
