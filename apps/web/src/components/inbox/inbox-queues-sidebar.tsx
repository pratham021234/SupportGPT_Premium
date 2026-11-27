"use client";

import React from "react";
import { Radio, RefreshCw } from "lucide-react";
import type { RealtimeConnectionMode } from "@/hooks/use-inbox-realtime";
import type {
  ConversationFiltersMetadataResponse,
  ConversationQueueCount,
  InboxQueueKey,
} from "@/types/inbox";

interface InboxQueuesSidebarProps {
  queues: ConversationQueueCount[];
  selectedQueue: InboxQueueKey;
  onSelectQueue: (queue: InboxQueueKey) => void;
  filtersMeta: ConversationFiltersMetadataResponse | null;
  selectedPriority: string;
  onSelectPriority: (priority: string) => void;
  selectedChannel: string;
  onSelectChannel: (channel: string) => void;
  selectedTagId: string;
  onSelectTagId: (tagId: string) => void;
  selectedAssignee: string;
  onSelectAssignee: (assignee: string) => void;
  selectedDateFrom: string;
  onSelectDateFrom: (dateFrom: string) => void;
  selectedDateTo: string;
  onSelectDateTo: (dateTo: string) => void;
  onClearFilters?: () => void;
  realtimeMode: RealtimeConnectionMode;
  realtimeDetail: string;
  onManualRefresh: () => void;
}

export function InboxQueuesSidebar({
  queues,
  selectedQueue,
  onSelectQueue,
  filtersMeta,
  selectedPriority,
  onSelectPriority,
  selectedChannel,
  onSelectChannel,
  selectedTagId,
  onSelectTagId,
  selectedAssignee,
  onSelectAssignee,
  selectedDateFrom,
  onSelectDateFrom,
  selectedDateTo,
  onSelectDateTo,
  onClearFilters,
  realtimeMode,
  realtimeDetail,
  onManualRefresh,
}: InboxQueuesSidebarProps) {
  const modePillClass =
    realtimeMode === "sse_redis" || realtimeMode === "sse_in_memory"
      ? "bg-ok-soft text-ok border-ok/20"
      : realtimeMode === "connecting"
        ? "bg-accent-soft text-accent border-accent/20"
        : "bg-warn-soft text-warn border-warn/20";

  return (
    <aside
      aria-label="Inbox queues and filters"
      className="flex flex-col gap-5 border-b lg:border-b-0 lg:border-r border-line bg-surface p-4 lg:w-64 shrink-0"
    >
      {/* Real-time Transport Status */}
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Stream Status
          </span>
          <button
            type="button"
            onClick={onManualRefresh}
            aria-label="Refresh inbox data"
            className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] font-medium text-ink-secondary hover:bg-elevated hover:text-ink transition"
          >
            <RefreshCw className="h-3 w-3" />
            <span>Refresh</span>
          </button>
        </div>
        <div
          className={`flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs font-medium ${modePillClass}`}
        >
          <Radio className="h-3.5 w-3.5 shrink-0" />
          <span className="truncate" title={realtimeDetail}>
            {realtimeDetail}
          </span>
        </div>
      </div>

      {/* Queues */}
      <div className="flex flex-col gap-1">
        <h2 className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
          Queues
        </h2>
        <div className="grid grid-cols-2 lg:grid-cols-1 gap-1">
          {queues.map((q) => {
            const active = selectedQueue === q.key;
            return (
              <button
                key={q.key}
                type="button"
                onClick={() => onSelectQueue(q.key)}
                aria-current={active ? "page" : undefined}
                className={`flex items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs font-medium transition ${
                  active
                    ? "bg-accent-soft text-accent border border-accent/25 shadow-sg-xs"
                    : "text-ink-secondary hover:bg-elevated hover:text-ink border border-transparent"
                }`}
              >
                <span className="truncate">{q.label}</span>
                <span
                  className={`ml-2 rounded-md px-1.5 py-0.5 font-mono text-[11px] ${
                    active ? "bg-surface text-accent" : "bg-elevated text-ink-muted"
                  }`}
                >
                  {q.count}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Facet Filters */}
      <div className="flex flex-col gap-3 border-t border-line pt-4">
        <div className="flex items-center justify-between gap-2 px-1">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Filters
          </h2>
          {onClearFilters &&
            (selectedPriority ||
              selectedChannel ||
              selectedTagId ||
              selectedAssignee ||
              selectedDateFrom ||
              selectedDateTo) && (
              <button
                type="button"
                onClick={onClearFilters}
                className="text-[11px] font-medium text-accent hover:underline"
              >
                Reset
              </button>
            )}
        </div>

        <label className="flex flex-col gap-1 text-xs">
          <span className="text-ink-secondary font-medium">Assigned agent</span>
          <select
            aria-label="Filter by assigned agent"
            value={selectedAssignee}
            onChange={(e) => onSelectAssignee(e.target.value)}
            className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
          >
            <option value="">All assignees</option>
            <option value="me">Assigned to me</option>
            <option value="unassigned">Unassigned</option>
            {(filtersMeta?.assignable_agents ?? []).map((ag) => (
              <option key={ag.id} value={ag.id}>
                {ag.full_name}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span className="text-ink-secondary font-medium">Priority</span>
          <select
            aria-label="Filter by priority"
            value={selectedPriority}
            onChange={(e) => onSelectPriority(e.target.value)}
            className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
          >
            <option value="">All priorities</option>
            {(filtersMeta?.priorities ?? ["low", "medium", "high", "urgent"]).map((p) => (
              <option key={p} value={p} className="capitalize">
                {p.charAt(0).toUpperCase() + p.slice(1)}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span className="text-ink-secondary font-medium">Channel</span>
          <select
            aria-label="Filter by channel"
            value={selectedChannel}
            onChange={(e) => onSelectChannel(e.target.value)}
            className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
          >
            <option value="">All channels</option>
            {(filtersMeta?.channels ?? []).map((ch) => (
              <option key={ch.key} value={ch.key}>
                {ch.label}
                {ch.operational ? "" : " (Planned)"}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span className="text-ink-secondary font-medium">Tag</span>
          <select
            aria-label="Filter by tag"
            value={selectedTagId}
            onChange={(e) => onSelectTagId(e.target.value)}
            className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
          >
            <option value="">All tags</option>
            {(filtersMeta?.tags ?? []).map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
        </label>

        <div className="grid grid-cols-2 gap-2">
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-ink-secondary font-medium">From date</span>
            <input
              type="date"
              aria-label="Filter conversations from date"
              value={selectedDateFrom}
              onChange={(e) => onSelectDateFrom(e.target.value)}
              className="rounded-lg border border-line bg-canvas px-2 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-ink-secondary font-medium">To date</span>
            <input
              type="date"
              aria-label="Filter conversations to date"
              value={selectedDateTo}
              onChange={(e) => onSelectDateTo(e.target.value)}
              className="rounded-lg border border-line bg-canvas px-2 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
            />
          </label>
        </div>
      </div>
    </aside>
  );
}
