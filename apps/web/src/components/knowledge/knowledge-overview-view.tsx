"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  FileSearch,
  FolderKanban,
  RefreshCw,
} from "lucide-react";
import { KnowledgeSubnav } from "@/components/knowledge/knowledge-subnav";
import { apiClient, getErrorMessage } from "@/lib/api-client";
import type { KnowledgeOverviewResponse } from "@/types/knowledge";

function statusTone(status: string): string {
  switch (status) {
    case "indexed":
    case "completed":
    case "healthy":
    case "ready":
      return "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30";
    case "processing":
    case "running":
    case "pending":
    case "queued":
      return "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30";
    case "blocked_unconfigured":
    case "unconfigured":
    case "disabled":
      return "bg-orange-500/15 text-orange-700 dark:text-orange-300 border-orange-500/30";
    default:
      return "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30";
  }
}

export function KnowledgeOverviewView() {
  const [data, setData] = useState<KnowledgeOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadOverview() {
    setLoading(true);
    setError(null);
    try {
      const resp = await apiClient.fetchKnowledgeOverview();
      setData(resp);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    apiClient
      .fetchKnowledgeOverview(controller.signal)
      .then((resp) => {
        if (active) {
          setData(resp);
          setError(null);
        }
      })
      .catch((err) => {
        if (active && !(err instanceof DOMException && err.name === "AbortError")) {
          setError(getErrorMessage(err));
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  return (
    <div className="space-y-6">
      <KnowledgeSubnav />

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-700 dark:text-rose-300"
        >
          {error}
        </div>
      )}

      {loading && !data ? (
        <div className="rounded-2xl border border-line bg-surface p-8 text-center text-xs text-ink-muted">
          Loading knowledge telemetry &amp; vector readiness...
        </div>
      ) : data ? (
        <>
          <div
            className={`rounded-2xl border p-4 ${
              data.readiness.pipeline_ready
                ? "border-emerald-500/30 bg-emerald-500/5"
                : "border-amber-500/30 bg-amber-500/10"
            }`}
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex items-start gap-2.5">
                {data.readiness.pipeline_ready ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                ) : (
                  <AlertTriangle className="mt-0.5 h-4 w-4 text-amber-600 dark:text-amber-400" />
                )}
                <div>
                  <h2 className="text-sm font-semibold text-ink">
                    RAG Pipeline &amp; Embedding Readiness:{" "}
                    {data.readiness.pipeline_ready ? "Ready" : "Action Required"}
                  </h2>
                  <p className="mt-1 text-xs text-ink-secondary">
                    {data.readiness.embedding_message} {data.readiness.dependency_message}
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span
                  className={`rounded-full border px-2.5 py-0.5 font-medium ${statusTone(
                    data.readiness.embedding_status,
                  )}`}
                >
                  Embedding: {data.readiness.embedding_provider} ({data.readiness.embedding_model})
                </span>
                <span
                  className={`rounded-full border px-2.5 py-0.5 font-medium ${statusTone(
                    data.readiness.qdrant_status,
                  )}`}
                >
                  Qdrant: {data.readiness.qdrant_status}
                </span>
                <button
                  type="button"
                  onClick={() => void loadOverview()}
                  className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-2.5 py-1 text-xs font-medium text-ink hover:bg-elevated"
                >
                  <RefreshCw className="h-3 w-3" />
                  Refresh
                </button>
              </div>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-2xl border border-line bg-surface p-4">
              <p className="text-xs text-ink-muted">Indexed Documents</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-ink">
                {data.indexed_documents}
                <span className="ml-1 text-xs font-normal text-ink-muted">
                  / {data.total_documents}
                </span>
              </p>
              <p className="mt-1 text-[11px] text-ink-secondary">
                {data.blocked_documents} unconfigured · {data.failed_documents} failed
              </p>
            </div>

            <div className="rounded-2xl border border-line bg-surface p-4">
              <p className="text-xs text-ink-muted">Active Chunks</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-ink">
                {data.indexed_chunks}
              </p>
              <p className="mt-1 text-[11px] text-ink-secondary">
                Total chunk records: {data.total_chunks}
              </p>
            </div>

            <div className="rounded-2xl border border-line bg-surface p-4">
              <p className="text-xs text-ink-muted">Sources &amp; Collections</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-ink">
                {data.total_sources}
              </p>
              <p className="mt-1 text-[11px] text-ink-secondary">
                Across {data.total_collections} active collections
              </p>
            </div>

            <div className="rounded-2xl border border-line bg-surface p-4">
              <p className="text-xs text-ink-muted">Insufficient Evidence Queries</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-ink">
                {data.insufficient_evidence_queries}
              </p>
              <Link
                href="/app/knowledge/gaps"
                className="mt-1 inline-block text-[11px] font-medium text-accent hover:underline"
              >
                Inspect retrieval gaps &rarr;
              </Link>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <Link
              href="/app/knowledge/sources"
              className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3.5 py-2 text-xs font-semibold text-white hover:opacity-95"
            >
              <Database className="h-3.5 w-3.5" />
              Manage Sources &amp; Upload
            </Link>
            <Link
              href="/app/knowledge/collections"
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3.5 py-2 text-xs font-medium text-ink hover:bg-elevated"
            >
              <FolderKanban className="h-3.5 w-3.5" />
              Manage Collections
            </Link>
            <Link
              href="/app/knowledge/playground"
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3.5 py-2 text-xs font-medium text-ink hover:bg-elevated"
            >
              <FileSearch className="h-3.5 w-3.5" />
              Open Search Playground
            </Link>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-line bg-surface p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink">Recent Knowledge Sources</h2>
                <Link
                  href="/app/knowledge/sources"
                  className="text-xs font-medium text-accent hover:underline"
                >
                  View all
                </Link>
              </div>
              {data.recent_sources.length === 0 ? (
                <p className="mt-4 text-xs text-ink-muted">
                  No knowledge sources uploaded or registered yet.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-line">
                  {data.recent_sources.map((src) => (
                    <li key={src.id} className="flex items-center justify-between gap-3 py-2.5">
                      <div className="min-w-0">
                        <p className="truncate text-xs font-medium text-ink">{src.name}</p>
                        <p className="text-[11px] text-ink-muted">
                          {src.source_type.toUpperCase()} · {src.chunk_count} chunks
                        </p>
                      </div>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${statusTone(
                          src.status,
                        )}`}
                      >
                        {src.status}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-2xl border border-line bg-surface p-5">
              <h2 className="text-sm font-semibold text-ink">Recent Ingestion Jobs</h2>
              {data.recent_jobs.length === 0 ? (
                <p className="mt-4 text-xs text-ink-muted">
                  No pipeline ingestion attempts recorded yet.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-line">
                  {data.recent_jobs.map((job) => (
                    <li key={job.id} className="space-y-1 py-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-ink">
                          Attempt #{job.attempt_number} · Stage: {job.stage}
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${statusTone(
                            job.status,
                          )}`}
                        >
                          {job.status}
                        </span>
                      </div>
                      {job.safe_error_message && (
                        <p className="text-[11px] text-rose-600 dark:text-rose-400">
                          {job.safe_error_message}
                        </p>
                      )}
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
