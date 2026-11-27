"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { KnowledgeSubnav } from "@/components/knowledge/knowledge-subnav";
import { apiClient, getErrorMessage } from "@/lib/api-client";
import type { KnowledgeChunkItem, KnowledgeCollection } from "@/types/knowledge";

export function KnowledgeChunksView() {
  const [chunks, setChunks] = useState<KnowledgeChunkItem[]>([]);
  const [total, setTotal] = useState(0);
  const [collections, setCollections] = useState<KnowledgeCollection[]>([]);
  const [collectionId, setCollectionId] = useState("");
  const [indexingState, setIndexingState] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<KnowledgeChunkItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    Promise.all([
      apiClient.fetchKnowledgeChunks(
        {
          collection_id: collectionId || undefined,
          indexing_state: indexingState || undefined,
          search: search.trim() || undefined,
          limit: 50,
        },
        controller.signal,
      ),
      apiClient.fetchKnowledgeCollections(false, controller.signal),
    ])
      .then(([chunkResp, colResp]) => {
        if (active) {
          setChunks(chunkResp.items);
          setTotal(chunkResp.total);
          setCollections(colResp.items);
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
  }, [collectionId, indexingState, search]);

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

      <div className="flex flex-wrap items-center gap-3">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Filter chunks by text, heading, or title..."
          className="min-w-[240px] flex-1 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs text-ink"
        />
        <select
          value={collectionId}
          onChange={(e) => setCollectionId(e.target.value)}
          className="rounded-lg border border-line bg-surface px-3 py-1.5 text-xs text-ink"
        >
          <option value="">All Collections</option>
          {collections.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <select
          value={indexingState}
          onChange={(e) => setIndexingState(e.target.value)}
          className="rounded-lg border border-line bg-surface px-3 py-1.5 text-xs text-ink"
        >
          <option value="">All Vector States</option>
          <option value="indexed">Indexed</option>
          <option value="blocked_unconfigured">Blocked (Unconfigured)</option>
          <option value="pending">Pending</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="lg:col-span-2 rounded-2xl border border-line bg-surface p-5">
          <h2 className="text-sm font-semibold text-ink">Active Chunks ({total})</h2>
          {loading && chunks.length === 0 ? (
            <p className="mt-4 text-xs text-ink-muted">Loading chunks...</p>
          ) : chunks.length === 0 ? (
            <p className="mt-4 text-xs text-ink-muted">No chunks match current filters.</p>
          ) : (
            <ul className="mt-3 space-y-2.5">
              {chunks.map((chunk) => (
                <li
                  key={chunk.id}
                  onClick={() => setSelected(chunk)}
                  className={`cursor-pointer rounded-xl border p-3.5 text-xs transition ${
                    selected?.id === chunk.id
                      ? "border-accent bg-accent/5"
                      : "border-line bg-background hover:bg-elevated"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-muted">
                    <span className="font-medium text-ink">
                      {chunk.document_title || "Document"} · Chunk #{chunk.chunk_index}
                    </span>
                    <span className="font-mono">
                      {chunk.token_count} tok · {chunk.indexing_state}
                    </span>
                  </div>
                  {chunk.section_heading && (
                    <p className="mt-1 text-[11px] text-ink-secondary">{chunk.section_heading}</p>
                  )}
                  <p className="mt-1.5 line-clamp-2 text-ink-secondary">{chunk.content_text}</p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <aside className="rounded-2xl border border-line bg-surface p-5">
          <h2 className="text-sm font-semibold text-ink">Chunk Metadata Inspector</h2>
          {selected ? (
            <div className="mt-3 space-y-3 text-xs">
              <div>
                <p className="text-[11px] text-ink-muted">Document</p>
                <Link
                  href={`/app/knowledge/documents/${selected.document_id}`}
                  className="font-medium text-accent hover:underline"
                >
                  {selected.document_title || selected.document_id}
                </Link>
              </div>
              <div>
                <p className="text-[11px] text-ink-muted">Stable Vector Point ID</p>
                <p className="font-mono text-[11px] break-all text-ink">
                  {selected.stable_chunk_id}
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <p className="text-[11px] text-ink-muted">Embedding</p>
                  <p className="text-ink">{selected.embedding_model || "None"}</p>
                </div>
                <div>
                  <p className="text-[11px] text-ink-muted">Index State</p>
                  <p className="text-ink">{selected.indexing_state}</p>
                </div>
              </div>
              <div>
                <p className="text-[11px] text-ink-muted">Full Chunk Body</p>
                <pre className="mt-1 max-h-64 overflow-auto whitespace-pre-wrap rounded-lg border border-line bg-background p-3 text-xs text-ink">
                  {selected.content_text}
                </pre>
              </div>
            </div>
          ) : (
            <p className="mt-4 text-xs text-ink-muted">
              Select a chunk to inspect provenance, token count, vector identity &amp; full text.
            </p>
          )}
        </aside>
      </div>
    </div>
  );
}
