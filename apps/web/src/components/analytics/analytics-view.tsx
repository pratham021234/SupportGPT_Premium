"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, BarChart3, Lock, RefreshCw } from "lucide-react";
import { apiClient, ApiClientError, getErrorMessage } from "@/lib/api-client";
import type {
  AnalyticsAgentsResponse,
  AnalyticsAiResponse,
  AnalyticsConversationsResponse,
  AnalyticsFiltersMetadataResponse,
  AnalyticsKnowledgeResponse,
  AnalyticsOverviewResponse,
  AnalyticsPerformanceResponse,
  AnalyticsQueryParams,
  AnalyticsReportKey,
  AnalyticsSlaResponse,
  AnalyticsTicketsResponse,
} from "@/types/analytics";
import { AnalyticsDateBar, type AnalyticsTabKey } from "./analytics-date-bar";
import {
  AgentsSection,
  AiSection,
  ConversationsSection,
  ExportsSection,
  KnowledgeSection,
  OverviewSection,
  PerformanceSection,
  SlaSection,
  TicketsSection,
} from "./analytics-sections";

const ALL_TABS: { key: AnalyticsTabKey; label: string }[] = [
  { key: "overview", label: "Overview" },
  { key: "conversations", label: "Conversations" },
  { key: "performance", label: "Performance" },
  { key: "sla", label: "SLA & Escalations" },
  { key: "agents", label: "Team & Agents" },
  { key: "tickets", label: "Tickets" },
  { key: "ai", label: "AI Performance" },
  { key: "knowledge", label: "Knowledge & Gaps" },
  { key: "exports", label: "Reports & CSV" },
];

export function AnalyticsView() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const [params, setParams] = useState<AnalyticsQueryParams>({ preset: "7d" });
  const [filters, setFilters] = useState<AnalyticsFiltersMetadataResponse | null>(null);
  const [selectedTab, setSelectedTab] = useState<AnalyticsTabKey>(() => {
    const t = searchParams.get("tab") as AnalyticsTabKey | null;
    return ALL_TABS.some((item) => item.key === t) ? (t as AnalyticsTabKey) : "overview";
  });
  const activeTab = useMemo<AnalyticsTabKey>(() => {
    const paramTab = searchParams.get("tab") as AnalyticsTabKey | null;
    if (paramTab && ALL_TABS.some((t) => t.key === paramTab)) {
      return paramTab;
    }
    return selectedTab;
  }, [searchParams, selectedTab]);

  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [forbiddenMessage, setForbiddenMessage] = useState<string | null>(null);

  const [overviewData, setOverviewData] = useState<AnalyticsOverviewResponse | null>(null);
  const [convData, setConvData] = useState<AnalyticsConversationsResponse | null>(null);
  const [perfData, setPerfData] = useState<AnalyticsPerformanceResponse | null>(null);
  const [slaData, setSlaData] = useState<AnalyticsSlaResponse | null>(null);
  const [agentsData, setAgentsData] = useState<AnalyticsAgentsResponse | null>(null);
  const [ticketsData, setTicketsData] = useState<AnalyticsTicketsResponse | null>(null);
  const [aiData, setAiData] = useState<AnalyticsAiResponse | null>(null);
  const [knowledgeData, setKnowledgeData] = useState<AnalyticsKnowledgeResponse | null>(null);

  const visibleTabs = useMemo(() => {
    const caps = filters?.capabilities;
    if (!caps) return ALL_TABS;
    return ALL_TABS.filter((t) => {
      if (t.key === "overview") return caps.can_view_overview;
      if (t.key === "conversations") return caps.can_view_conversations;
      if (t.key === "performance") return caps.can_view_performance;
      if (t.key === "sla") return caps.can_view_sla;
      if (t.key === "agents") return caps.can_view_agents;
      if (t.key === "tickets") return caps.can_view_tickets;
      if (t.key === "ai") return caps.can_view_ai;
      if (t.key === "knowledge") return caps.can_view_knowledge;
      if (t.key === "exports") return caps.can_export || caps.can_view_overview;
      return false;
    });
  }, [filters]);

  const [refreshSeq, setRefreshSeq] = useState<number>(0);

  const handleTabSelect = useCallback(
    (tabKey: AnalyticsTabKey) => {
      setSelectedTab(tabKey);
      setIsLoading(true);
      setError(null);
      setForbiddenMessage(null);
      const next = new URLSearchParams(searchParams.toString());
      next.set("tab", tabKey);
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
    },
    [pathname, router, searchParams],
  );

  const handleChangeParams = useCallback((next: Partial<AnalyticsQueryParams>) => {
    setIsLoading(true);
    setError(null);
    setForbiddenMessage(null);
    setParams((prev) => ({
      ...prev,
      ...next,
      refresh: false,
    }));
  }, []);

  const handleRefresh = useCallback(() => {
    setIsRefreshing(true);
    setError(null);
    setForbiddenMessage(null);
    setParams((prev) => ({ ...prev, refresh: true }));
    setRefreshSeq((n) => n + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function syncActiveTab() {
      try {
        const filterMeta = filters ?? (await apiClient.fetchAnalyticsFilters());
        if (cancelled) return;
        if (!filters) {
          setFilters(filterMeta);
        }

        if (activeTab === "exports") {
          await Promise.resolve();
          if (!cancelled) {
            setIsLoading(false);
            setIsRefreshing(false);
          }
          return;
        }

        if (params.preset === "custom" && (!params.start_date || !params.end_date)) {
          await Promise.resolve();
          if (!cancelled) {
            setIsLoading(false);
            setIsRefreshing(false);
          }
          return;
        }

        if (activeTab === "overview") {
          const data = await apiClient.fetchAnalyticsOverview(params);
          if (!cancelled) setOverviewData(data);
        } else if (activeTab === "conversations") {
          const data = await apiClient.fetchAnalyticsConversations(params);
          if (!cancelled) setConvData(data);
        } else if (activeTab === "performance") {
          const data = await apiClient.fetchAnalyticsPerformance(params);
          if (!cancelled) setPerfData(data);
        } else if (activeTab === "sla") {
          const data = await apiClient.fetchAnalyticsSla(params);
          if (!cancelled) setSlaData(data);
        } else if (activeTab === "agents") {
          const data = await apiClient.fetchAnalyticsAgents(params);
          if (!cancelled) setAgentsData(data);
        } else if (activeTab === "tickets") {
          const data = await apiClient.fetchAnalyticsTickets(params);
          if (!cancelled) setTicketsData(data);
        } else if (activeTab === "ai") {
          const data = await apiClient.fetchAnalyticsAi(params);
          if (!cancelled) setAiData(data);
        } else if (activeTab === "knowledge") {
          const data = await apiClient.fetchAnalyticsKnowledge(params);
          if (!cancelled) setKnowledgeData(data);
        }
      } catch (err: unknown) {
        if (cancelled) return;
        if (err instanceof ApiClientError && err.status === 403) {
          setForbiddenMessage(err.message);
        } else {
          setError(getErrorMessage(err));
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
          setIsRefreshing(false);
        }
      }
    }

    void syncActiveTab();
    return () => {
      cancelled = true;
    };
  }, [activeTab, filters, params, refreshSeq]);

  const handleExport = useCallback(
    (report: AnalyticsReportKey) => {
      const url = apiClient.getAnalyticsExportUrl(report, params);
      window.open(url, "_blank", "noopener,noreferrer");
    },
    [params],
  );

  const activeWindow =
    (activeTab === "overview" && overviewData?.window) ||
    (activeTab === "conversations" && convData?.window) ||
    (activeTab === "performance" && perfData?.window) ||
    (activeTab === "sla" && slaData?.window) ||
    (activeTab === "agents" && agentsData?.window) ||
    (activeTab === "tickets" && ticketsData?.window) ||
    (activeTab === "ai" && aiData?.window) ||
    (activeTab === "knowledge" && knowledgeData?.window) ||
    null;

  if (forbiddenMessage) {
    return (
      <div className="mx-auto max-w-6xl p-6">
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center dark:border-slate-800 dark:bg-slate-900">
          <Lock className="mx-auto mb-2 h-7 w-7 text-amber-500" aria-hidden="true" />
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">
            Analytics Section Restricted
          </h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{forbiddenMessage}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-5 p-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2">
            <BarChart3 className="h-5 w-5 text-indigo-600 dark:text-indigo-400" aria-hidden="true" />
            <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-white">
              Enterprise Analytics & Reporting
            </h1>
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Tenant-scoped operational intelligence across conversations, SLAs, agents, tickets, AI, and knowledge health.
          </p>
        </div>
      </div>

      {/* Section Tabs */}
      <div
        role="tablist"
        aria-label="Analytics sections"
        className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-2 dark:border-slate-800"
      >
        {visibleTabs.map((tab) => {
          const isSelected = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={isSelected}
              onClick={() => handleTabSelect(tab.key)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                isSelected
                  ? "bg-slate-900 text-white dark:bg-indigo-600"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      <AnalyticsDateBar
        activeTab={activeTab}
        params={params}
        filters={filters}
        timezoneLabel={activeWindow?.timezone ?? filters?.timezone}
        windowLabel={activeWindow?.label}
        previousLabel={activeWindow?.previous_label}
        isRefreshing={isRefreshing}
        onChangeParams={handleChangeParams}
        onRefresh={handleRefresh}
        onExportReport={handleExport}
      />

      {error && (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-rose-200 bg-rose-50 p-6 text-center dark:border-rose-900/50 dark:bg-rose-950/20">
          <AlertCircle className="mb-2 h-6 w-6 text-rose-500" aria-hidden="true" />
          <p className="text-xs font-medium text-rose-800 dark:text-rose-200">{error}</p>
          <button
            type="button"
            onClick={handleRefresh}
            className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </button>
        </div>
      )}

      {isLoading ? (
        <div className="space-y-4 animate-pulse" aria-busy="true">
          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="h-28 rounded-2xl bg-slate-200 dark:bg-slate-800" />
            ))}
          </div>
          <div className="h-56 rounded-2xl bg-slate-200 dark:bg-slate-800" />
        </div>
      ) : (
        !error && (
          <>
            {activeTab === "overview" && overviewData && <OverviewSection data={overviewData} />}
            {activeTab === "conversations" && convData && <ConversationsSection data={convData} />}
            {activeTab === "performance" && perfData && <PerformanceSection data={perfData} />}
            {activeTab === "sla" && slaData && <SlaSection data={slaData} />}
            {activeTab === "agents" && agentsData && <AgentsSection data={agentsData} />}
            {activeTab === "tickets" && ticketsData && <TicketsSection data={ticketsData} />}
            {activeTab === "ai" && aiData && <AiSection data={aiData} />}
            {activeTab === "knowledge" && knowledgeData && (
              <KnowledgeSection data={knowledgeData} />
            )}
            {activeTab === "exports" && filters && (
              <ExportsSection capabilities={filters.capabilities} onExport={handleExport} />
            )}
          </>
        )
      )}
    </div>
  );
}
