"use client";

import React, { useState, useEffect, useCallback } from "react";
import { useAuth } from "@/providers/auth-provider";
import { apiClient } from "@/lib/api-client";
import type { DashboardOverviewResponse, ReportingPreset } from "@/types/dashboard";
import { DashboardHeader } from "./dashboard-header";
import { DashboardKpiGrid } from "./dashboard-kpi-grid";
import { DashboardTrends } from "./dashboard-trends";
import { DashboardKnowledgeHealth } from "./dashboard-knowledge-health";
import { DashboardAiHealth } from "./dashboard-ai-health";
import { DashboardTeamWorkload } from "./dashboard-team-workload";
import { DashboardActivity } from "./dashboard-activity";
import { DashboardEmptyState } from "./dashboard-empty-state";
import { AlertCircle, RefreshCw } from "lucide-react";

export function DashboardView() {
  const { user } = useAuth();
  const [period, setPeriod] = useState<ReportingPreset>("7d");
  const [data, setData] = useState<DashboardOverviewResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(
    async (showRefreshIndicator = false) => {
      if (showRefreshIndicator) {
        setIsRefreshing(true);
      } else {
        setIsLoading(true);
      }
      setError(null);

      try {
        const response = await apiClient.fetchDashboardOverview({ period });
        setData(response);
      } catch (err: unknown) {
        const msg =
          err instanceof Error
            ? err.message
            : "Failed to load dashboard telemetry. Please try again.";
        setError(msg);
      } finally {
        setIsLoading(false);
        setIsRefreshing(false);
      }
    },
    [period]
  );

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  // Loading Skeleton
  if (isLoading && !data) {
    return (
      <div className="p-6 max-w-7xl mx-auto space-y-6 animate-pulse">
        <div className="h-10 bg-slate-200 dark:bg-slate-800 rounded-lg w-1/3" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="h-28 bg-slate-200 dark:bg-slate-800 rounded-xl" />
          ))}
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          {[...Array(8)].map((_, i) => (
            <div key={i} className="h-28 bg-slate-200 dark:bg-slate-800 rounded-xl" />
          ))}
        </div>
        <div className="h-64 bg-slate-200 dark:bg-slate-800 rounded-2xl" />
      </div>
    );
  }

  // Error State
  if (error && !data) {
    return (
      <div className="p-6 max-w-7xl mx-auto">
        <div className="p-6 rounded-2xl border border-red-200 dark:border-red-900/50 bg-red-50 dark:bg-red-950/20 text-red-900 dark:text-red-200 flex flex-col items-center justify-center text-center">
          <AlertCircle className="h-8 w-8 text-red-500 mb-2" />
          <h2 className="text-base font-semibold">Failed to Load Dashboard</h2>
          <p className="text-xs text-red-700 dark:text-red-300 mt-1 max-w-md">{error}</p>
          <button
            type="button"
            onClick={() => loadDashboard()}
            className="mt-4 inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-red-600 text-white hover:bg-red-700 transition"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Retry Connection</span>
          </button>
        </div>
      </div>
    );
  }

  if (!data) return null;

  const currentOrg = user?.current_organization;
  const activeOrgName = currentOrg?.name || data.context.workspace_name;
  const isComplete = data.context.onboarding_status === "completed";
  const onboardingPct =
    data.context.onboarding_total_steps > 0
      ? (data.context.onboarding_completed_steps / data.context.onboarding_total_steps) * 100
      : 0;

  const isBrandNewWorkspace =
    data.context.onboarding_completed_steps === 0 &&
    (data.knowledge_health?.total_sources ?? 0) === 0;

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <DashboardHeader
        workspaceName={activeOrgName}
        userRole={currentOrg?.role}
        userName={user?.full_name || user?.email}
        period={period}
        onPeriodChange={(newPeriod) => setPeriod(newPeriod)}
        onRefresh={() => loadDashboard(true)}
        isRefreshing={isRefreshing}
        onboardingCompleted={isComplete}
        onboardingPercentage={onboardingPct}
      />

      {/* Brand New Workspace Empty Helper */}
      {isBrandNewWorkspace && (
        <DashboardEmptyState workspaceName={activeOrgName} />
      )}

      {/* KPI Grids: Live Foundation + Canonical Support KPIs */}
      <DashboardKpiGrid
        supportKpis={data.support_kpis}
        foundationKpis={data.foundation_kpis}
        onboardingCompleted={isComplete}
      />

      {/* Activity & Telemetry Trends Visualizer */}
      <DashboardTrends trends={data.trends} />

      {/* Health Grids: Knowledge Base & AI Agent */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <DashboardKnowledgeHealth knowledge={data.knowledge_health} />
        <DashboardAiHealth aiHealth={data.ai_health} />
      </div>

      {/* Team Allocation & Activity Feed */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-1">
          <DashboardTeamWorkload teamWorkload={data.team_workload} />
        </div>
        <div className="lg:col-span-2">
          <DashboardActivity activity={data.recent_activity} />
        </div>
      </div>
    </div>
  );
}
