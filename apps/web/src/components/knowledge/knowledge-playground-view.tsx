"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Search, ShieldCheck } from "lucide-react";
import { KnowledgeSubnav } from "@/components/knowledge/knowledge-subnav";
import { apiClient, getErrorMessage } from "@/lib/api-client";
import type { KnowledgeCollection, KnowledgeSearchResponse } from "@/types/knowledge";

export function KnowledgePlaygroundView() {
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(5);
  const [threshold, setThreshold] = useState(0.35);
  const [collectionId, setCollectionId] = useState("");
  const [collections, setCollections] = useState<KnowledgeCollection[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<KnowledgeSearchResponse | null>(null);

  useEffect(() => {
    void apiClient
      .fetchKnowledgeCollections()
      .then((res) => setCollections(res.items))
      .catch(() => setCollections([]));
  }, []);

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await apiClient.searchKnowledgePlayground({
        query: query.trim(),
        top_k: topK,
        similarity_threshold: threshold,
        collection_id: collectionId || undefined,
      });
      setResult(resp);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <KnowledgeSubnav />

      <form onSubmit={handleSearch} className="rounded-2xl border border-line bg-surface p-5">
        <div className="flex items-center gap-2">
          <Search className="h-4 w-4 text-accent" />
          <h2 className="text-sm font-semibold text-ink">
            Semantic Retrieval &amp; Citation Verification Playground
          </h2>
        </div>

        <div className="mt-4 grid gap-3 lg:grid-cols-4">
          <input
            type="text"
            required
            minLength={2}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask a real support question to test semantic vector retrieval..."
            className="lg:col-span-2 rounded-lg border border-line bg-background px-3 py-2 text-xs text-ink"
          />
          <select
            value={collectionId}
            onChange={(e) => setCollectionId(e.target.value)}
            className="rounded-lg border border-line bg-background px-3 py-2 text-xs text-ink"
          >
            <option value="">All Authorized Collections</option>
            {collections.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.visibility})
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
          >
            {loading ? "Searching..." : "Run Semantic Retrieval"}
          </button>
        </div>

        <div className="mt-3 flex flex-wrap gap-6 text-xs text-ink-secondary">
          <label className="flex items-center gap-2">
            <span>Top K:</span>
            <input
              type="number"
              min={1}
              max={20}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="w-16 rounded border border-line bg-background px-2 py-1 tabular-nums text-ink"
            />
          </label>
          <label className="flex items-center gap-2">
            <span>Min Similarity Threshold ({threshold.toFixed(2)}):</span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))}
            />
          </label>
        </div>
      </form>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-700 dark:text-rose-300"
        >
          {error}
        </div>
      )}

      {result && (
        <section className="space-y-4">
          <div
            className={`rounded-2xl border p-4 text-xs ${
              result.status === "ok"
                ? "border-emerald-500/30 bg-emerald-500/5"
                : "border-amber-500/30 bg-amber-500/10"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-medium text-ink">
                {result.status === "ok" ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : (
                  <AlertTriangle className="h-4 w-4 text-amber-600" />
                )}
                <span>{result.message}</span>
              </div>
              <span className="font-mono text-[11px] text-ink-muted">
                {result.total_hits} verified · {result.latency_ms}ms · {result.embedding_model}
              </span>
            </div>
          </div>

          {result.results.map((cit, idx) => (
            <article
              key={`${cit.chunk_id || cit.stable_chunk_id}-${idx}`}
              className="rounded-2xl border border-line bg-surface p-4 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                    <ShieldCheck className="h-3 w-3" />
                    Verified Citation
                  </span>
                  {cit.document_id ? (
                    <Link
                      href={`/app/knowledge/documents/${cit.document_id}`}
                      className="font-semibold text-accent hover:underline"
                    >
                      {cit.document_title} (v{cit.document_version})
                    </Link>
                  ) : (
                    <span className="font-semibold text-ink">{cit.document_title}</span>
                  )}
                  {cit.collection_name && (
                    <span className="rounded bg-elevated px-2 py-0.5 text-[11px] text-ink-secondary">
                      {cit.collection_name}
                    </span>
                  )}
                </div>
                <span className="font-mono font-semibold tabular-nums text-ink">
                  Score: {(cit.similarity_score ?? 0).toFixed(4)}
                </span>
              </div>
              <p className="mt-1 text-[11px] text-ink-muted">
                Source: {cit.source_name} ({cit.source_type})
                {cit.section_heading ? ` · ${cit.section_heading}` : ""}
                {cit.page_number !== null ? ` · Page ${cit.page_number}` : ""}
              </p>
              <p className="mt-2 whitespace-pre-wrap rounded-xl border border-line bg-background p-3 leading-relaxed text-ink">
                {cit.excerpt}
              </p>
            </article>
          ))}
        </section>
      )}
    </div>
  );
}
