"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, RefreshCw, Trash2 } from "lucide-react";
import { KnowledgeSubnav } from "@/components/knowledge/knowledge-subnav";
import { apiClient, getErrorMessage } from "@/lib/api-client";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { KnowledgeDocumentDetailResponse } from "@/types/knowledge";

export function KnowledgeDocumentDetailView({ documentId }: { documentId: string }) {
  const router = useRouter();
  const { user } = useAuth();
  const canReprocess = hasOrgPermission(user, "knowledge.reprocess");
  const canDelete = hasOrgPermission(user, "knowledge.manage_index");

  const [detail, setDetail] = useState<KnowledgeDocumentDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ kind: "error" | "ok"; text: string } | null>(null);

  const loadDetail = useCallback(async () => {
    setLoading(true);
    try {
      const resp = await apiClient.fetchKnowledgeDocumentDetail(documentId);
      setDetail(resp);
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    } finally {
      setLoading(false);
    }
  }, [documentId]);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    apiClient
      .fetchKnowledgeDocumentDetail(documentId, controller.signal)
      .then((resp) => {
        if (active) setDetail(resp);
      })
      .catch((err) => {
        if (active && !(err instanceof DOMException && err.name === "AbortError")) {
          setBanner({ kind: "error", text: getErrorMessage(err) });
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [documentId]);

  async function handleReprocess() {
    setBanner(null);
    try {
      const res = await apiClient.reprocessKnowledgeDocument(documentId);
      setBanner({ kind: "ok", text: res.message });
      await loadDetail();
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    }
  }

  async function handleDelete() {
    setBanner(null);
    try {
      await apiClient.deleteKnowledgeDocumentRecord(documentId);
      router.push("/app/knowledge/sources");
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    }
  }

  return (
    <div className="space-y-6">
      <KnowledgeSubnav />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/app/knowledge/sources"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-secondary hover:text-ink"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Sources &amp; Documents
        </Link>

        {detail && (
          <div className="flex gap-2">
            {canReprocess && (
              <button
                type="button"
                onClick={() => void handleReprocess()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:bg-elevated"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Reprocess Document
              </button>
            )}
            {canDelete && (
              <button
                type="button"
                onClick={() => void handleDelete()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-700 dark:text-rose-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete Document
              </button>
            )}
          </div>
        )}
      </div>

      {banner && (
        <div
          role={banner.kind === "error" ? "alert" : "status"}
          className={`rounded-xl border p-3 text-xs ${
            banner.kind === "error"
              ? "border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-300"
              : "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
          }`}
        >
          {banner.text}
        </div>
      )}

      {loading && !detail ? (
        <div className="rounded-2xl border border-line bg-surface p-8 text-center text-xs text-ink-muted">
          Loading document inspection details...
        </div>
      ) : detail ? (
        <>
          <section className="rounded-2xl border border-line bg-surface p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h2 className="text-lg font-bold text-ink">{detail.document.title}</h2>
                <p className="mt-1 text-xs text-ink-muted">
                  Source: {detail.source.name} ({detail.source.source_type.toUpperCase()}) ·{" "}
                  {detail.document.char_count.toLocaleString()} chars ·{" "}
                  {detail.document.token_estimate.toLocaleString()} tokens ·{" "}
                  {detail.document.chunk_count} chunks
                </p>
              </div>
              <div className="flex flex-wrap gap-2 text-xs">
                <span className="rounded-full border border-line bg-elevated px-2.5 py-0.5 font-medium">
                  v{detail.document.document_version}{" "}
                  {detail.document.is_current ? "(current)" : "(historical)"}
                </span>
                <span className="rounded-full border border-line bg-elevated px-2.5 py-0.5 font-medium">
                  Extraction: {detail.document.processing_state}
                </span>
                <span className="rounded-full border border-line bg-elevated px-2.5 py-0.5 font-medium">
                  Indexing: {detail.document.indexing_state}
                </span>
              </div>
            </div>
            {detail.document.error_message && (
              <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-700 dark:text-rose-300">
                {detail.document.error_code ? `[${detail.document.error_code}] ` : ""}
                {detail.document.error_message}
              </p>
            )}
          </section>

          <section className="rounded-2xl border border-line bg-surface p-5">
            <h3 className="text-sm font-semibold text-ink">
              Normalized Extracted Text
            </h3>
            <pre className="mt-3 max-h-80 overflow-auto whitespace-pre-wrap rounded-xl border border-line bg-background p-4 text-xs leading-relaxed text-ink-secondary">
              {detail.full_text}
            </pre>
          </section>

          <section className="rounded-2xl border border-line bg-surface p-5">
            <h3 className="text-sm font-semibold text-ink">
              Generated Chunks ({detail.chunks.length})
            </h3>
            {detail.chunks.length === 0 ? (
              <p className="mt-3 text-xs text-ink-muted">
                No chunks generated for this document version.
              </p>
            ) : (
              <div className="mt-3 space-y-3">
                {detail.chunks.map((chunk) => (
                  <div
                    key={chunk.id}
                    className="rounded-xl border border-line bg-background p-3.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-muted">
                      <span>
                        Chunk #{chunk.chunk_index}
                        {chunk.section_heading ? ` · ${chunk.section_heading}` : ""}
                        {chunk.page_number !== null ? ` · Page ${chunk.page_number}` : ""}
                      </span>
                      <span className="font-mono">
                        {chunk.token_count} tok · {chunk.indexing_state} ·{" "}
                        {chunk.stable_chunk_id.slice(0, 8)}
                      </span>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap text-ink">{chunk.content_text}</p>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-line bg-surface p-5">
            <h3 className="text-sm font-semibold text-ink">
              Document Version History ({detail.versions.length})
            </h3>
            <ul className="mt-3 divide-y divide-line text-xs">
              {detail.versions.map((ver) => (
                <li key={ver.id} className="flex items-center justify-between py-2">
                  <Link
                    href={`/app/knowledge/documents/${ver.id}`}
                    className="font-medium text-accent hover:underline"
                  >
                    Version v{ver.document_version} {ver.is_current ? "(Active)" : ""}
                  </Link>
                  <span className="text-ink-muted">
                    {ver.processing_state} · {ver.indexing_state} · {ver.chunk_count} chunks
                  </span>
                </li>
              ))}
            </ul>
          </section>
        </>
      ) : null}
    </div>
  );
}
