"use client";

import Link from "next/link";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import {
  FileText,
  Globe,
  RefreshCw,
  Trash2,
  Upload,
} from "lucide-react";
import { KnowledgeSubnav } from "@/components/knowledge/knowledge-subnav";
import { apiClient, getErrorMessage } from "@/lib/api-client";
import { hasAnyOrgPermission, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type {
  KnowledgeCollection,
  KnowledgeDocumentSummary,
  KnowledgeSourceItem,
} from "@/types/knowledge";

type CreateTab = "upload" | "url" | "manual";

function badgeClass(val: string): string {
  if (val === "indexed" || val === "extracted" || val === "completed") {
    return "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30";
  }
  if (val === "blocked_unconfigured") {
    return "bg-orange-500/15 text-orange-700 dark:text-orange-300 border-orange-500/30";
  }
  if (val === "pending" || val === "processing") {
    return "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30";
  }
  return "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30";
}

export function KnowledgeSourcesView() {
  const { user } = useAuth();
  const canUpload = hasOrgPermission(user, "knowledge.upload");
  const canManage = hasOrgPermission(user, "knowledge.manage_sources");
  const canReprocess = hasOrgPermission(user, "knowledge.reprocess");
  const canDeleteDocs = hasAnyOrgPermission(user, ["knowledge.manage_index"]);

  const [sources, setSources] = useState<KnowledgeSourceItem[]>([]);
  const [documents, setDocuments] = useState<KnowledgeDocumentSummary[]>([]);
  const [collections, setCollections] = useState<KnowledgeCollection[]>([]);
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ kind: "error" | "ok"; text: string } | null>(null);

  const [filterCollection, setFilterCollection] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [activeTab, setActiveTab] = useState<CreateTab>("upload");

  // Forms
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadName, setUploadName] = useState("");
  const [urlName, setUrlName] = useState("");
  const [urlValue, setUrlValue] = useState("");
  const [manualName, setManualName] = useState("");
  const [manualType, setManualType] = useState<"manual" | "faq">("manual");
  const [manualContent, setManualContent] = useState("");
  const [targetCollectionId, setTargetCollectionId] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [srcResp, docResp, colResp] = await Promise.all([
        apiClient.fetchKnowledgeSourcesList({
          collection_id: filterCollection || undefined,
          status: filterStatus || undefined,
          search: searchTerm.trim() || undefined,
        }),
        apiClient.fetchKnowledgeDocuments({
          collection_id: filterCollection || undefined,
          search: searchTerm.trim() || undefined,
        }),
        apiClient.fetchKnowledgeCollections(),
      ]);
      setSources(srcResp.items);
      setDocuments(docResp.items);
      setCollections(colResp.items);
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    } finally {
      setLoading(false);
    }
  }, [filterCollection, filterStatus, searchTerm]);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    Promise.all([
      apiClient.fetchKnowledgeSourcesList(
        {
          collection_id: filterCollection || undefined,
          status: filterStatus || undefined,
          search: searchTerm.trim() || undefined,
        },
        controller.signal,
      ),
      apiClient.fetchKnowledgeDocuments(
        {
          collection_id: filterCollection || undefined,
          search: searchTerm.trim() || undefined,
        },
        controller.signal,
      ),
      apiClient.fetchKnowledgeCollections(false, controller.signal),
    ])
      .then(([srcResp, docResp, colResp]) => {
        if (active) {
          setSources(srcResp.items);
          setDocuments(docResp.items);
          setCollections(colResp.items);
        }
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
  }, [filterCollection, filterStatus, searchTerm]);

  async function handleFileUpload(e: FormEvent) {
    e.preventDefault();
    if (!selectedFile) return;
    setSubmitting(true);
    setBanner(null);
    try {
      const res = await apiClient.uploadKnowledgeFileSource({
        file: selectedFile,
        name: uploadName.trim() || undefined,
        collection_id: targetCollectionId || undefined,
        process_now: true,
      });
      setSelectedFile(null);
      setUploadName("");
      setBanner({ kind: "ok", text: res.message });
      await loadData();
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleUrlCreate(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setBanner(null);
    try {
      const res = await apiClient.createKnowledgeUrlSource({
        name: urlName.trim(),
        url: urlValue.trim(),
        collection_id: targetCollectionId || undefined,
        process_now: true,
      });
      setUrlName("");
      setUrlValue("");
      setBanner({ kind: "ok", text: res.message });
      await loadData();
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleManualCreate(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setBanner(null);
    try {
      const res = await apiClient.createKnowledgeManualSource({
        name: manualName.trim(),
        content: manualContent,
        source_type: manualType,
        collection_id: targetCollectionId || undefined,
        process_now: true,
      });
      setManualName("");
      setManualContent("");
      setBanner({ kind: "ok", text: res.message });
      await loadData();
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReprocess(sourceId: string) {
    setBanner(null);
    try {
      const res = await apiClient.reprocessKnowledgeSource(sourceId);
      setBanner({ kind: "ok", text: res.message });
      await loadData();
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    }
  }

  async function handleDeleteSource(sourceId: string) {
    setBanner(null);
    try {
      const res = await apiClient.deleteKnowledgeSourceRecord(sourceId);
      setBanner({ kind: "ok", text: res.message });
      await loadData();
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    }
  }

  async function handleDeleteDoc(docId: string) {
    setBanner(null);
    try {
      const res = await apiClient.deleteKnowledgeDocumentRecord(docId);
      setBanner({ kind: "ok", text: res.message });
      await loadData();
    } catch (err) {
      setBanner({ kind: "error", text: getErrorMessage(err) });
    }
  }

  return (
    <div className="space-y-6">
      <KnowledgeSubnav />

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

      {canUpload && (
        <section className="rounded-2xl border border-line bg-surface p-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
            <h2 className="text-sm font-semibold text-ink">Ingest New Knowledge</h2>
            <div className="flex gap-1.5">
              {(
                [
                  { id: "upload", label: "Upload File", icon: Upload },
                  { id: "url", label: "Website URL", icon: Globe },
                  { id: "manual", label: "Manual / FAQ", icon: FileText },
                ] as const
              ).map((t) => {
                const Icon = t.icon;
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setActiveTab(t.id)}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                      activeTab === t.id
                        ? "bg-accent text-white"
                        : "border border-line bg-elevated text-ink-secondary hover:text-ink"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {t.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="mt-4">
            <div className="mb-3 max-w-xs">
              <label className="mb-1 block text-[11px] font-medium text-ink-secondary">
                Target Collection (optional)
              </label>
              <select
                value={targetCollectionId}
                onChange={(e) => setTargetCollectionId(e.target.value)}
                className="w-full rounded-lg border border-line bg-background px-3 py-1.5 text-xs text-ink"
              >
                <option value="">Workspace Default (Unassigned)</option>
                {collections.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.visibility})
                  </option>
                ))}
              </select>
            </div>

            {activeTab === "upload" && (
              <form onSubmit={handleFileUpload} className="flex flex-wrap items-end gap-3">
                <div className="min-w-[220px] flex-1">
                  <label className="mb-1 block text-[11px] font-medium text-ink-secondary">
                    Document File (.pdf, .docx, .md, .txt, .csv, .html)
                  </label>
                  <input
                    type="file"
                    accept=".pdf,.docx,.md,.markdown,.txt,.csv,.html,.htm"
                    onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                    className="w-full rounded-lg border border-line bg-background px-2.5 py-1.5 text-xs text-ink"
                    required
                  />
                </div>
                <div className="min-w-[200px] flex-1">
                  <label className="mb-1 block text-[11px] font-medium text-ink-secondary">
                    Display Name (optional)
                  </label>
                  <input
                    type="text"
                    value={uploadName}
                    onChange={(e) => setUploadName(e.target.value)}
                    placeholder="e.g. Enterprise SLA Policy"
                    className="w-full rounded-lg border border-line bg-background px-3 py-1.5 text-xs text-ink"
                  />
                </div>
                <button
                  type="submit"
                  disabled={submitting || !selectedFile}
                  className="rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
                >
                  {submitting ? "Ingesting..." : "Upload & Ingest"}
                </button>
              </form>
            )}

            {activeTab === "url" && (
              <form onSubmit={handleUrlCreate} className="flex flex-wrap items-end gap-3">
                <div className="min-w-[180px] flex-1">
                  <label className="mb-1 block text-[11px] font-medium text-ink-secondary">
                    Source Title
                  </label>
                  <input
                    type="text"
                    required
                    value={urlName}
                    onChange={(e) => setUrlName(e.target.value)}
                    placeholder="Help Docs Security Guide"
                    className="w-full rounded-lg border border-line bg-background px-3 py-1.5 text-xs text-ink"
                  />
                </div>
                <div className="min-w-[260px] flex-[2]">
                  <label className="mb-1 block text-[11px] font-medium text-ink-secondary">
                    Public HTTPS URL (SSRF-validated)
                  </label>
                  <input
                    type="url"
                    required
                    value={urlValue}
                    onChange={(e) => setUrlValue(e.target.value)}
                    placeholder="https://docs.example.com/security"
                    className="w-full rounded-lg border border-line bg-background px-3 py-1.5 text-xs text-ink"
                  />
                </div>
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
                >
                  {submitting ? "Fetching..." : "Fetch & Ingest URL"}
                </button>
              </form>
            )}

            {activeTab === "manual" && (
              <form onSubmit={handleManualCreate} className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-3">
                  <input
                    type="text"
                    required
                    value={manualName}
                    onChange={(e) => setManualName(e.target.value)}
                    placeholder="Article or FAQ Title"
                    className="sm:col-span-2 rounded-lg border border-line bg-background px-3 py-1.5 text-xs text-ink"
                  />
                  <select
                    value={manualType}
                    onChange={(e) => setManualType(e.target.value as "manual" | "faq")}
                    className="rounded-lg border border-line bg-background px-3 py-1.5 text-xs text-ink"
                  >
                    <option value="manual">Manual Article</option>
                    <option value="faq">FAQ Entry</option>
                  </select>
                </div>
                <textarea
                  required
                  minLength={10}
                  rows={4}
                  value={manualContent}
                  onChange={(e) => setManualContent(e.target.value)}
                  placeholder="Enter authoritative policy text or FAQ answer..."
                  className="w-full rounded-lg border border-line bg-background p-3 text-xs text-ink"
                />
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
                >
                  {submitting ? "Processing..." : "Create & Ingest Article"}
                </button>
              </form>
            )}
          </div>
        </section>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <input
          type="search"
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          placeholder="Search sources or documents..."
          className="min-w-[220px] flex-1 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs text-ink"
        />
        <select
          value={filterCollection}
          onChange={(e) => setFilterCollection(e.target.value)}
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
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="rounded-lg border border-line bg-surface px-3 py-1.5 text-xs text-ink"
        >
          <option value="">All Statuses</option>
          <option value="indexed">Indexed</option>
          <option value="processing">Processing</option>
          <option value="pending">Pending</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      <section className="rounded-2xl border border-line bg-surface p-5">
        <h2 className="text-sm font-semibold text-ink">Sources ({sources.length})</h2>
        {loading && sources.length === 0 ? (
          <p className="mt-3 text-xs text-ink-muted">Loading sources...</p>
        ) : sources.length === 0 ? (
          <p className="mt-3 text-xs text-ink-muted">No sources match your current filter.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-[11px] uppercase text-ink-muted">
                <tr>
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Chunks</th>
                  <th className="py-2 pr-3">Error / Diagnostics</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {sources.map((src) => (
                  <tr key={src.id}>
                    <td className="py-2.5 pr-3 font-medium text-ink">
                      <div>{src.name}</div>
                      {src.source_url && (
                        <div className="max-w-[260px] truncate text-[11px] text-ink-muted">
                          {src.source_url}
                        </div>
                      )}
                    </td>
                    <td className="py-2.5 pr-3 uppercase text-ink-secondary">{src.source_type}</td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${badgeClass(
                          src.status,
                        )}`}
                      >
                        {src.status}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums">{src.chunk_count}</td>
                    <td className="max-w-[260px] truncate py-2.5 pr-3 text-[11px] text-rose-600 dark:text-rose-400">
                      {src.error_message || "—"}
                    </td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex gap-1.5">
                        {canReprocess && (
                          <button
                            type="button"
                            onClick={() => void handleReprocess(src.id)}
                            title="Reprocess source"
                            className="inline-flex items-center gap-1 rounded border border-line px-2 py-1 text-[11px] text-ink hover:bg-elevated"
                          >
                            <RefreshCw className="h-3 w-3" />
                            Reprocess
                          </button>
                        )}
                        {canManage && (
                          <button
                            type="button"
                            onClick={() => void handleDeleteSource(src.id)}
                            title="Delete source"
                            className="inline-flex items-center gap-1 rounded border border-rose-500/30 px-2 py-1 text-[11px] text-rose-600 hover:bg-rose-500/10"
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="rounded-2xl border border-line bg-surface p-5">
        <h2 className="text-sm font-semibold text-ink">
          Active Documents ({documents.length})
        </h2>
        {documents.length === 0 ? (
          <p className="mt-3 text-xs text-ink-muted">No documents extracted yet.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-[11px] uppercase text-ink-muted">
                <tr>
                  <th className="py-2 pr-3">Title</th>
                  <th className="py-2 pr-3">Version</th>
                  <th className="py-2 pr-3">Extraction</th>
                  <th className="py-2 pr-3">Indexing</th>
                  <th className="py-2 pr-3">Chunks</th>
                  <th className="py-2 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {documents.map((doc) => (
                  <tr key={doc.id}>
                    <td className="py-2.5 pr-3">
                      <Link
                        href={`/app/knowledge/documents/${doc.id}`}
                        className="font-medium text-accent hover:underline"
                      >
                        {doc.title}
                      </Link>
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums">v{doc.document_version}</td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${badgeClass(
                          doc.processing_state,
                        )}`}
                      >
                        {doc.processing_state}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${badgeClass(
                          doc.indexing_state,
                        )}`}
                      >
                        {doc.indexing_state}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums">{doc.chunk_count}</td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex gap-1.5">
                        <Link
                          href={`/app/knowledge/documents/${doc.id}`}
                          className="rounded border border-line px-2 py-1 text-[11px] text-ink hover:bg-elevated"
                        >
                          Inspect
                        </Link>
                        {canDeleteDocs && (
                          <button
                            type="button"
                            onClick={() => void handleDeleteDoc(doc.id)}
                            className="rounded border border-rose-500/30 px-2 py-1 text-[11px] text-rose-600 hover:bg-rose-500/10"
                          >
                            Delete
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
