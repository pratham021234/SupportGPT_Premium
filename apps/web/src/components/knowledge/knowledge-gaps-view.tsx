"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertTriangle, HelpCircle } from "lucide-react";
import { KnowledgeSubnav } from "@/components/knowledge/knowledge-subnav";
import { apiClient, getErrorMessage } from "@/lib/api-client";
import type { KnowledgeGapsResponse } from "@/types/knowledge";

export function KnowledgeGapsView() {
  const [gaps, setGaps] = useState<KnowledgeGapsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void apiClient
      .fetchKnowledgeGaps()
      .then((res) => setGaps(res))
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <KnowledgeSubnav />

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-700 dark:text-rose-300"
        >
          {error}
        </div>
      )}

      {loading && !gaps ? (
        <div className="rounded-2xl border border-line bg-surface p-8 text-center text-xs text-ink-muted">
          Analyzing retrieval logs &amp; unindexed knowledge gaps...
        </div>
      ) : gaps ? (
        <>
          <section className="rounded-2xl border border-line bg-surface p-5">
            <div className="flex items-center gap-2">
              <HelpCircle className="h-4 w-4 text-amber-500" />
              <h2 className="text-sm font-semibold text-ink">
                Queries with Insufficient Evidence ({gaps.insufficient_queries.length})
              </h2>
            </div>
            <p className="mt-1 text-xs text-ink-muted">
              Derived exclusively from persisted semantic retrieval logs where zero verified chunks
              met the similarity threshold.
            </p>
            {gaps.insufficient_queries.length === 0 ? (
              <p className="mt-4 text-xs text-ink-muted">
                No insufficient-evidence queries logged yet.
              </p>
            ) : (
              <ul className="mt-3 divide-y divide-line text-xs">
                {gaps.insufficient_queries.map((item) => (
                  <li key={item.query_text} className="flex items-center justify-between gap-3 py-2.5">
                    <div>
                      <p className="font-medium text-ink">&ldquo;{item.query_text}&rdquo;</p>
                      <p className="text-[11px] text-ink-muted">
                        Occurrences: {item.occurrence_count} · Best score:{" "}
                        {item.best_score !== null ? item.best_score.toFixed(3) : "none"}
                      </p>
                    </div>
                    <Link
                      href="/app/knowledge/sources"
                      className="rounded-lg border border-line px-3 py-1 text-[11px] font-medium text-accent hover:bg-elevated"
                    >
                      Add Article &rarr;
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-line bg-surface p-5">
              <div className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-rose-500" />
                <h2 className="text-sm font-semibold text-ink">
                  Failed Knowledge Sources ({gaps.failed_sources.length})
                </h2>
              </div>
              {gaps.failed_sources.length === 0 ? (
                <p className="mt-3 text-xs text-ink-muted">Zero failed sources.</p>
              ) : (
                <ul className="mt-3 divide-y divide-line text-xs">
                  {gaps.failed_sources.map((src) => (
                    <li key={src.id} className="py-2.5">
                      <p className="font-medium text-ink">{src.name}</p>
                      <p className="text-[11px] text-rose-600 dark:text-rose-400">
                        {src.error_message || src.last_error_code || "Ingestion failed"}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-2xl border border-line bg-surface p-5">
              <h2 className="text-sm font-semibold text-ink">
                Unindexed / Blocked Documents ({gaps.blocked_documents.length})
              </h2>
              {gaps.blocked_documents.length === 0 ? (
                <p className="mt-3 text-xs text-ink-muted">
                  Zero documents waiting on embedding configuration.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-line text-xs">
                  {gaps.blocked_documents.map((doc) => (
                    <li key={doc.id} className="flex items-center justify-between py-2.5">
                      <div>
                        <Link
                          href={`/app/knowledge/documents/${doc.id}`}
                          className="font-medium text-accent hover:underline"
                        >
                          {doc.title}
                        </Link>
                        <p className="text-[11px] text-ink-muted">
                          {doc.chunk_count} extracted chunks awaiting vector indexing
                        </p>
                      </div>
                      <span className="rounded-full border border-orange-500/30 bg-orange-500/10 px-2 py-0.5 text-[11px] text-orange-700 dark:text-orange-300">
                        {doc.indexing_state}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}
