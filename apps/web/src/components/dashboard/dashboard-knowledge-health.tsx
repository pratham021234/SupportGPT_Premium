"use client";

import React from "react";
import Link from "next/link";
import { BookOpen, Database, ArrowRight } from "lucide-react";
import type { DashboardKnowledgeHealthResponse, KnowledgeSourceSummaryItem } from "@/types/dashboard";

interface DashboardKnowledgeHealthProps {
  knowledge: DashboardKnowledgeHealthResponse | null;
}

export function DashboardKnowledgeHealth({ knowledge }: DashboardKnowledgeHealthProps) {
  if (!knowledge) {
    return null;
  }

  const {
    total_sources,
    indexed_sources,
    processing_sources,
    failed_sources,
    total_chunks,
    qdrant_status,
    recent_sources,
    dependency_message,
  } = knowledge;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm flex flex-col justify-between">
      <div>
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
              <BookOpen className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                Knowledge Base Health
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Grounding readiness for AI resolution
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5 px-2 py-1 rounded-full text-xs font-medium bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
            <Database className="h-3.5 w-3.5 text-slate-400" />
            <span>{qdrant_status || "pgvector"}</span>
          </div>
        </div>

        {/* Status Counts Grid */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 mb-4">
          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800">
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 block">
              Indexed
            </span>
            <span className="text-lg font-bold text-emerald-600 dark:text-emerald-400">
              {indexed_sources}
            </span>
          </div>

          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800">
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 block">
              Processing
            </span>
            <span className="text-lg font-bold text-blue-600 dark:text-blue-400">
              {processing_sources}
            </span>
          </div>

          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800">
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 block">
              Failed
            </span>
            <span className={`text-lg font-bold ${failed_sources > 0 ? "text-red-600 dark:text-red-400" : "text-slate-400"}`}>
              {failed_sources}
            </span>
          </div>

          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800">
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 block">
              Total Chunks
            </span>
            <span className="text-lg font-bold text-slate-900 dark:text-white">
              {total_chunks}
            </span>
          </div>
        </div>

        {/* Recent Sources List */}
        <div className="space-y-2 mb-4">
          <span className="text-xs font-semibold text-slate-600 dark:text-slate-300">
            Recent Grounding Sources
          </span>
          {(!recent_sources || recent_sources.length === 0) ? (
            <p className="text-xs text-slate-400 py-3 italic">
              No knowledge sources connected yet.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800/80">
              {recent_sources.slice(0, 3).map((src: KnowledgeSourceSummaryItem) => (
                <div key={src.id} className="py-2 flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2 truncate pr-2">
                    <span className="truncate font-medium text-slate-800 dark:text-slate-200">
                      {src.name}
                    </span>
                    <span className="uppercase text-[10px] px-1 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 font-mono">
                      {src.source_type}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-[11px] text-slate-500 dark:text-slate-400">
                      {src.chunk_count} chunks
                    </span>
                    <span
                      className={`inline-flex items-center px-1.5 py-0.5 rounded-full text-[10px] font-medium capitalize ${
                        src.status === "indexed"
                          ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                          : src.status === "failed"
                          ? "bg-red-500/10 text-red-600 dark:text-red-400"
                          : "bg-blue-500/10 text-blue-600 dark:text-blue-400"
                      }`}
                    >
                      {src.status}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs">
        <span className="text-slate-500 dark:text-slate-400 truncate pr-2">
          {dependency_message || "Knowledge synchronization active."}
        </span>
        <Link
          href="/app/onboarding/knowledge"
          className="inline-flex items-center gap-1 font-medium text-indigo-600 dark:text-indigo-400 hover:text-indigo-700 dark:hover:text-indigo-300 shrink-0"
        >
          <span>Manage Knowledge</span>
          <ArrowRight className="h-3 w-3" />
        </Link>
      </div>
    </div>
  );
}
