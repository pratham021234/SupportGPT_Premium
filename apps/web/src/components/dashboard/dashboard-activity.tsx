"use client";

import React, { useState } from "react";
import {
  Activity,
  ShieldAlert,
  User,
  Clock,
  ChevronLeft,
  ChevronRight,
  Filter,
} from "lucide-react";
import type { DashboardActivityResponse, DashboardActivityItem } from "@/types/dashboard";

interface DashboardActivityProps {
  activity: DashboardActivityResponse;
  onPageChange?: (newPage: number) => void;
  currentPage?: number;
}

export function DashboardActivity({
  activity,
  onPageChange,
  currentPage = 1,
}: DashboardActivityProps) {
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const items: DashboardActivityItem[] = activity?.items || [];

  const categories = ["all", "operational", "audit"];
  const filteredEvents =
    selectedCategory === "all"
      ? items
      : items.filter((e: DashboardActivityItem) => e.source?.toLowerCase() === selectedCategory);

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
        <div>
          <h3 className="text-base font-semibold text-slate-900 dark:text-white">
            Workspace Activity & Operational Audit
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Real persisted milestones, membership updates, and security events.
          </p>
        </div>

        {/* Category Filter */}
        <div className="flex items-center gap-1.5 p-1 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-800/40 text-xs">
          <Filter className="h-3 w-3 text-slate-400 ml-1.5" />
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`px-2 py-0.5 rounded capitalize transition font-medium ${
                selectedCategory === cat
                  ? "bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-xs"
                  : "text-slate-500 hover:text-slate-900 dark:text-slate-400"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {/* Events List */}
      {filteredEvents.length === 0 ? (
        <div className="py-8 text-center text-xs text-slate-400">
          No activity events found for this filter.
        </div>
      ) : (
        <div className="divide-y divide-slate-100 dark:divide-slate-800">
          {filteredEvents.map((evt: DashboardActivityItem) => {
            const isAudit = evt.source === "audit";
            const dateStr = new Date(evt.created_at).toLocaleString(undefined, {
              month: "short",
              day: "numeric",
              hour: "2-digit",
              minute: "2-digit",
            });

            return (
              <div key={evt.id} className="py-3 flex items-start justify-between gap-3 text-xs">
                <div className="flex items-start gap-2.5">
                  <div
                    className={`p-1.5 rounded-lg mt-0.5 shrink-0 ${
                      isAudit
                        ? "bg-amber-500/10 text-amber-600 dark:text-amber-400"
                        : "bg-indigo-500/10 text-indigo-600 dark:text-indigo-400"
                    }`}
                  >
                    {isAudit ? <ShieldAlert className="h-3.5 w-3.5" /> : <Activity className="h-3.5 w-3.5" />}
                  </div>
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-medium text-slate-900 dark:text-white">
                        {evt.action}
                      </span>
                      <span
                        className={`text-[10px] px-1.5 py-0.2 rounded font-mono uppercase ${
                          isAudit
                            ? "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                            : "bg-indigo-100 text-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300"
                        }`}
                      >
                        {evt.category}
                      </span>
                    </div>

                    {evt.description && (
                      <p className="text-slate-500 dark:text-slate-400 mt-0.5 text-[11px] leading-relaxed">
                        {evt.description}
                      </p>
                    )}

                    <div className="flex items-center gap-3 text-[11px] text-slate-400 mt-1">
                      {evt.actor_name && (
                        <span className="flex items-center gap-1">
                          <User className="h-3 w-3" />
                          <span>{evt.actor_name}</span>
                        </span>
                      )}
                      <span className="flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        <span>{dateStr}</span>
                      </span>
                    </div>
                  </div>
                </div>

                <div className="shrink-0">
                  <span
                    className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium capitalize ${
                      evt.outcome === "failure" || evt.outcome === "error"
                        ? "bg-red-500/10 text-red-600 dark:text-red-400"
                        : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400"
                    }`}
                  >
                    {evt.outcome}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Pagination Bar */}
      {activity && activity.total > activity.limit && (
        <div className="pt-4 mt-2 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
          <span>
            Showing {filteredEvents.length} of {activity.total} events
          </span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              disabled={currentPage <= 1}
              onClick={() => onPageChange?.(currentPage - 1)}
              className="p-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-40"
              aria-label="Previous page"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <span className="px-2">Page {currentPage}</span>
            <button
              type="button"
              disabled={activity.offset + activity.limit >= activity.total}
              onClick={() => onPageChange?.(currentPage + 1)}
              className="p-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-40"
              aria-label="Next page"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
