"use client";

import React from "react";
import { Calendar, Clock, Download, RefreshCw } from "lucide-react";
import type {
  AnalyticsDatePreset,
  AnalyticsFiltersMetadataResponse,
  AnalyticsQueryParams,
  AnalyticsReportKey,
} from "@/types/analytics";

export type AnalyticsTabKey =
  | "overview"
  | "conversations"
  | "performance"
  | "sla"
  | "agents"
  | "tickets"
  | "ai"
  | "knowledge"
  | "exports";

interface AnalyticsDateBarProps {
  activeTab: AnalyticsTabKey;
  params: AnalyticsQueryParams;
  filters: AnalyticsFiltersMetadataResponse | null;
  timezoneLabel?: string;
  windowLabel?: string;
  previousLabel?: string;
  isRefreshing: boolean;
  onChangeParams: (next: Partial<AnalyticsQueryParams>) => void;
  onRefresh: () => void;
  onExportReport?: (report: AnalyticsReportKey) => void;
}

const PRESET_OPTIONS: { id: AnalyticsDatePreset; label: string }[] = [
  { id: "today", label: "Today" },
  { id: "yesterday", label: "Yesterday" },
  { id: "7d", label: "7d" },
  { id: "30d", label: "30d" },
  { id: "90d", label: "90d" },
  { id: "this_month", label: "This month" },
  { id: "last_month", label: "Previous month" },
  { id: "custom", label: "Custom" },
];

const TAB_TO_EXPORT: Partial<Record<AnalyticsTabKey, AnalyticsReportKey>> = {
  conversations: "conversations",
  sla: "sla",
  agents: "agents",
  tickets: "tickets",
  ai: "ai",
  knowledge: "knowledge",
};

export function AnalyticsDateBar({
  activeTab,
  params,
  filters,
  timezoneLabel,
  windowLabel,
  previousLabel,
  isRefreshing,
  onChangeParams,
  onRefresh,
  onExportReport,
}: AnalyticsDateBarProps) {
  const showChannel =
    activeTab === "overview" ||
    activeTab === "conversations" ||
    activeTab === "performance" ||
    activeTab === "agents";
  const showPriority =
    activeTab === "overview" ||
    activeTab === "conversations" ||
    activeTab === "performance" ||
    activeTab === "sla" ||
    activeTab === "agents" ||
    activeTab === "tickets";
  const showAgent =
    (filters?.agents?.length ?? 0) > 0 &&
    (activeTab === "conversations" ||
      activeTab === "performance" ||
      activeTab === "sla" ||
      activeTab === "tickets");
  const showStatus = activeTab === "conversations" || activeTab === "tickets";
  const showTag = activeTab === "conversations" || activeTab === "performance";
  const showCategory = activeTab === "tickets" || activeTab === "sla";
  const showSlaPolicy = activeTab === "sla";
  const showAiContext = activeTab === "ai";
  const showCollection = activeTab === "knowledge";

  const exportKey = TAB_TO_EXPORT[activeTab];
  const canExport = Boolean(filters?.capabilities.can_export && exportKey && onExportReport);

  return (
    <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-col justify-between gap-3 lg:flex-row lg:items-center">
        <div
          className="flex flex-wrap items-center gap-1.5"
          role="group"
          aria-label="Date range presets"
        >
          {PRESET_OPTIONS.map((p) => {
            const selected = params.preset === p.id;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => onChangeParams({ preset: p.id })}
                aria-pressed={selected}
                className={`rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                  selected
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {timezoneLabel && (
            <span className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono text-[11px] text-slate-600 dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-300">
              <Clock className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {timezoneLabel}
            </span>
          )}

          {canExport && exportKey && onExportReport && (
            <button
              type="button"
              onClick={() => onExportReport(exportKey)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Export CSV
            </button>
          )}

          <button
            type="button"
            onClick={onRefresh}
            disabled={isRefreshing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            Refresh
          </button>
        </div>
      </div>

      {params.preset === "custom" && (
        <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 pt-3 dark:border-slate-800">
          <div className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300">
            <Calendar className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            <label htmlFor="analytics-start-date">From</label>
            <input
              id="analytics-start-date"
              type="date"
              value={params.start_date ?? ""}
              onChange={(e) => onChangeParams({ start_date: e.target.value })}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300">
            <label htmlFor="analytics-end-date">To</label>
            <input
              id="analytics-end-date"
              type="date"
              value={params.end_date ?? ""}
              onChange={(e) => onChangeParams({ end_date: e.target.value })}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
        </div>
      )}

      {/* Dimension Filters */}
      <div className="flex flex-wrap items-center gap-2.5 border-t border-slate-100 pt-3 dark:border-slate-800">
        {showChannel && (filters?.channels?.length ?? 0) > 0 && (
          <select
            aria-label="Filter by channel"
            value={params.channel ?? ""}
            onChange={(e) => onChangeParams({ channel: e.target.value || undefined })}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="">All channels</option>
            {filters?.channels.map((ch) => (
              <option key={ch} value={ch}>
                Channel: {ch}
              </option>
            ))}
          </select>
        )}

        {showPriority && (
          <select
            aria-label="Filter by priority"
            value={params.priority ?? ""}
            onChange={(e) => onChangeParams({ priority: e.target.value || undefined })}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="">All priorities</option>
            {(filters?.priorities ?? ["low", "medium", "high", "urgent"]).map((p) => (
              <option key={p} value={p}>
                Priority: {p}
              </option>
            ))}
          </select>
        )}

        {showStatus && (
          <select
            aria-label="Filter by status"
            value={params.status ?? ""}
            onChange={(e) => onChangeParams({ status: e.target.value || undefined })}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="">All statuses</option>
            {(activeTab === "tickets"
              ? filters?.ticket_statuses ?? []
              : filters?.conversation_statuses ?? []
            ).map((s) => (
              <option key={s} value={s}>
                Status: {s}
              </option>
            ))}
          </select>
        )}

        {showAgent && (
          <select
            aria-label="Filter by agent"
            value={params.agent_user_id ?? ""}
            onChange={(e) => onChangeParams({ agent_user_id: e.target.value || undefined })}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="">All agents</option>
            {filters?.agents.map((ag) => (
              <option key={ag.id} value={ag.id}>
                Agent: {ag.label}
              </option>
            ))}
          </select>
        )}

        {showTag && (filters?.tags?.length ?? 0) > 0 && (
          <select
            aria-label="Filter by tag"
            value={params.tag_id ?? ""}
            onChange={(e) => onChangeParams({ tag_id: e.target.value || undefined })}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="">All tags</option>
            {filters?.tags.map((t) => (
              <option key={t.id} value={t.id}>
                Tag: {t.label}
              </option>
            ))}
          </select>
        )}

        {showCategory && (filters?.ticket_categories?.length ?? 0) > 0 && (
          <select
            aria-label="Filter by category"
            value={params.category ?? ""}
            onChange={(e) => onChangeParams({ category: e.target.value || undefined })}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="">All categories</option>
            {filters?.ticket_categories.map((cat) => (
              <option key={cat} value={cat}>
                Category: {cat}
              </option>
            ))}
          </select>
        )}

        {showSlaPolicy && (filters?.sla_policies?.length ?? 0) > 0 && (
          <select
            aria-label="Filter by SLA policy"
            value={params.sla_policy_id ?? ""}
            onChange={(e) => onChangeParams({ sla_policy_id: e.target.value || undefined })}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="">All SLA policies</option>
            {filters?.sla_policies.map((p) => (
              <option key={p.id} value={p.id}>
                Policy: {p.label}
              </option>
            ))}
          </select>
        )}

        {showAiContext && (filters?.ai_contexts?.length ?? 0) > 0 && (
          <select
            aria-label="Filter by AI context"
            value={params.ai_context ?? ""}
            onChange={(e) => onChangeParams({ ai_context: e.target.value || undefined })}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="">Support AI (Excludes Tests)</option>
            {filters?.ai_contexts.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        )}

        {showCollection && (filters?.knowledge_collections?.length ?? 0) > 0 && (
          <select
            aria-label="Filter by collection"
            value={params.collection_id ?? ""}
            onChange={(e) => onChangeParams({ collection_id: e.target.value || undefined })}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="">All permitted collections</option>
            {filters?.knowledge_collections.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        )}

        {windowLabel && (
          <span className="ml-auto text-[11px] text-slate-500 dark:text-slate-400">
            Active: <strong className="font-medium text-slate-700 dark:text-slate-200">{windowLabel}</strong>
            {previousLabel ? ` • vs ${previousLabel}` : ""}
          </span>
        )}
      </div>
    </div>
  );
}
