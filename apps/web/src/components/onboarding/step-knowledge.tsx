"use client";

import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FileText,
  Globe,
  HelpCircle,
  Loader2,
  Power,
  RefreshCw,
  Trash2,
  Upload,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { useOnboarding } from "@/components/onboarding/onboarding-context";
import { ActionButton } from "@/components/ui/button";
import {
  ApiClientError,
  createKnowledgeFaq,
  createKnowledgeWebsite,
  deleteKnowledgeSource,
  fetchKnowledgeSources,
  updateKnowledgeSourceStatus,
  updateOnboardingProgress,
  uploadKnowledgeFile,
} from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type { KnowledgeSource, KnowledgeSourcesListResponse } from "@/types/onboarding";

type SourceTab = "file" | "website" | "faq";

export function StepKnowledge() {
  const router = useRouter();
  const { user } = useAuth();
  const { state, refreshState, updateLocalState } = useOnboarding();
  const canRead = hasOrgPermission(user, "knowledge.read");
  const canCreate = hasOrgPermission(user, "knowledge.create");
  const canUpdate = hasOrgPermission(user, "knowledge.update");
  const canDelete = hasOrgPermission(user, "knowledge.delete");

  const [data, setData] = useState<KnowledgeSourcesListResponse | null>(null);
  const [loading, setLoading] = useState(canRead);
  const [activeTab, setActiveTab] = useState<SourceTab>("file");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [fileTitle, setFileTitle] = useState("");
  const [siteName, setSiteName] = useState("");
  const [siteUrl, setSiteUrl] = useState("");
  const [faqName, setFaqName] = useState("");
  const [faqQuestion, setFaqQuestion] = useState("");
  const [faqAnswer, setFaqAnswer] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [busySourceId, setBusySourceId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const reloadSources = useCallback(async () => {
    if (!canRead) return;
    try {
      const resp = await fetchKnowledgeSources();
      setData(resp);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load knowledge sources.");
    } finally {
      setLoading(false);
    }
  }, [canRead]);

  useEffect(() => {
    let active = true;
    const init = async () => {
      if (!canRead) return;
      try {
        const resp = await fetchKnowledgeSources();
        if (!active) return;
        setData(resp);
      } catch (err) {
        if (!active) return;
        setError(err instanceof ApiClientError ? err.message : "Failed to load knowledge sources.");
      } finally {
        if (active) setLoading(false);
      }
    };
    void init();
    return () => {
      active = false;
    };
  }, [canRead]);

  const handleUploadSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    if (!selectedFile) {
      setError("Choose a PDF, DOCX, TXT, Markdown, or CSV file first.");
      return;
    }
    setSubmitting(true);
    try {
      const created = await uploadKnowledgeFile(selectedFile, fileTitle || undefined);
      setSelectedFile(null);
      setFileTitle("");
      setNotice(`Added file source "${created.name}" (${created.status}).`);
      await Promise.all([reloadSources(), refreshState()]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to upload document.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleWebsiteSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      const created = await createKnowledgeWebsite({ name: siteName, source_url: siteUrl });
      setSiteName("");
      setSiteUrl("");
      setNotice(`Registered website source "${created.name}" (${created.status}).`);
      await Promise.all([reloadSources(), refreshState()]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to register website URL.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleFaqSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      const created = await createKnowledgeFaq({
        name: faqName,
        question: faqQuestion,
        answer: faqAnswer,
      });
      setFaqName("");
      setFaqQuestion("");
      setFaqAnswer("");
      setNotice(`Saved FAQ source "${created.name}" (${created.status}).`);
      await Promise.all([reloadSources(), refreshState()]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save FAQ entry.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSourceAction = async (
    src: KnowledgeSource,
    action: "retry" | "disable" | "enable",
  ) => {
    setBusySourceId(src.id);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateKnowledgeSourceStatus(src.id, action);
      setNotice(`Updated "${updated.name}" status to ${updated.status}.`);
      await reloadSources();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Action failed.");
    } finally {
      setBusySourceId(null);
    }
  };

  const handleDelete = async (src: KnowledgeSource) => {
    setBusySourceId(src.id);
    setError(null);
    setNotice(null);
    try {
      await deleteKnowledgeSource(src.id);
      setConfirmDeleteId(null);
      setNotice(`Removed knowledge source "${src.name}".`);
      await Promise.all([reloadSources(), refreshState()]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to delete source.");
    } finally {
      setBusySourceId(null);
    }
  };

  const handleContinue = async () => {
    try {
      const next = await updateOnboardingProgress({
        current_step: "knowledge_sources",
        mark_reviewed: true,
        expected_version: state?.version,
      });
      updateLocalState(next);
    } catch {
      // Optional review transition
    }
    router.push("/app/onboarding/ai-setup");
  };

  return (
    <div className="shadow-sg-card space-y-6 rounded-2xl border border-line bg-surface p-6 sm:p-8">
      <div className="border-b border-line pb-5">
        <p className="font-mono text-xs text-ink-muted uppercase">Step 6 of 12</p>
        <h1 className="mt-1 font-display text-2xl font-semibold text-ink">
          Knowledge Source Setup
        </h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          Stage verified documents, public documentation URLs, or FAQ entries for grounded AI
          support retrieval.
        </p>
      </div>

      {data && (
        <div
          className={cn(
            "rounded-xl border p-4 text-xs leading-relaxed",
            data.dependencies.async_worker_available && data.dependencies.vector_index_available
              ? "border-ok/30 bg-ok-soft text-ink"
              : "border-warn/30 bg-warn/10 text-ink",
          )}
        >
          <p className="font-semibold">Ingestion & Indexing Infrastructure Status</p>
          <p className="mt-1 text-ink-secondary">{data.dependencies.message}</p>
          <div className="mt-2 flex flex-wrap gap-3 font-mono text-[11px]">
            <span>Redis broker: {data.dependencies.redis_status}</span>
            <span>Qdrant vector DB: {data.dependencies.qdrant_status}</span>
          </div>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div className="flex items-center gap-2 rounded-xl border border-ok/30 bg-ok/10 p-3 text-xs text-ok">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      {canCreate && (
        <div className="space-y-4 rounded-xl border border-line bg-canvas p-4 sm:p-5">
          <div className="flex flex-wrap gap-2 border-b border-line pb-3">
            <button
              type="button"
              onClick={() => setActiveTab("file")}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium",
                activeTab === "file" ? "bg-ink text-canvas" : "bg-surface text-ink-secondary",
              )}
            >
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Upload File</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("website")}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium",
                activeTab === "website" ? "bg-ink text-canvas" : "bg-surface text-ink-secondary",
              )}
            >
              <Globe className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Public Website URL</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("faq")}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium",
                activeTab === "faq" ? "bg-ink text-canvas" : "bg-surface text-ink-secondary",
              )}
            >
              <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Manual FAQ Entry</span>
            </button>
          </div>

          {activeTab === "file" && (
            <form onSubmit={handleUploadSubmit} className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block space-y-1">
                  <span className="text-xs font-medium text-ink">Document Title (optional)</span>
                  <input
                    type="text"
                    value={fileTitle}
                    onChange={(e) => setFileTitle(e.target.value)}
                    placeholder="Refund Policy 2026"
                    className="h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-xs text-ink"
                  />
                </label>
                <label className="block space-y-1">
                  <span className="text-xs font-medium text-ink">
                    Select File (PDF, DOCX, TXT, MD, CSV — max 10 MB)
                  </span>
                  <input
                    type="file"
                    accept=".pdf,.docx,.txt,.md,.markdown,.csv"
                    onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                    className="block w-full text-xs text-ink-secondary file:mr-3 file:rounded-lg file:border file:border-line file:bg-elevated file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-ink"
                  />
                </label>
              </div>
              <ActionButton type="submit" size="sm" disabled={submitting}>
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{submitting ? "Uploading & Parsing..." : "Upload Knowledge File"}</span>
              </ActionButton>
            </form>
          )}

          {activeTab === "website" && (
            <form onSubmit={handleWebsiteSubmit} className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block space-y-1">
                  <span className="text-xs font-medium text-ink">Source Name</span>
                  <input
                    type="text"
                    required
                    value={siteName}
                    onChange={(e) => setSiteName(e.target.value)}
                    placeholder="Help Center Documentation"
                    className="h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-xs text-ink"
                  />
                </label>
                <label className="block space-y-1">
                  <span className="text-xs font-medium text-ink">Public HTTPS URL</span>
                  <input
                    type="url"
                    required
                    value={siteUrl}
                    onChange={(e) => setSiteUrl(e.target.value)}
                    placeholder="https://docs.company.com/support"
                    className="h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-xs text-ink"
                  />
                </label>
              </div>
              <ActionButton type="submit" size="sm" disabled={submitting}>
                <Globe className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{submitting ? "Validating..." : "Register Website URL"}</span>
              </ActionButton>
            </form>
          )}

          {activeTab === "faq" && (
            <form onSubmit={handleFaqSubmit} className="space-y-3">
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink">Entry Title</span>
                <input
                  type="text"
                  required
                  value={faqName}
                  onChange={(e) => setFaqName(e.target.value)}
                  placeholder="Enterprise Billing Cycle FAQ"
                  className="h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-xs text-ink"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink">Customer Question</span>
                <input
                  type="text"
                  required
                  value={faqQuestion}
                  onChange={(e) => setFaqQuestion(e.target.value)}
                  placeholder="How can workspace owners update annual invoice details?"
                  className="h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-xs text-ink"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-xs font-medium text-ink">Verified Answer</span>
                <textarea
                  rows={3}
                  required
                  value={faqAnswer}
                  onChange={(e) => setFaqAnswer(e.target.value)}
                  placeholder="Workspace owners can update billing contacts prior to renewal..."
                  className="w-full rounded-lg border border-line-strong bg-surface px-3 py-2 text-xs text-ink"
                />
              </label>
              <ActionButton type="submit" size="sm" disabled={submitting}>
                <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{submitting ? "Saving..." : "Save FAQ Entry"}</span>
              </ActionButton>
            </form>
          )}
        </div>
      )}

      <div className="space-y-3">
        <h2 className="text-sm font-semibold text-ink">
          Configured Knowledge Sources ({data?.total ?? 0})
        </h2>
        {loading ? (
          <div className="flex items-center gap-2 py-6 text-xs text-ink-secondary">
            <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
            <span>Loading sources...</span>
          </div>
        ) : !data || data.sources.length === 0 ? (
          <div className="rounded-xl border border-line bg-canvas p-6 text-xs text-ink-secondary">
            No knowledge sources have been added yet. Add a document, public URL, or manual FAQ
            above.
          </div>
        ) : (
          <div className="divide-y divide-line rounded-xl border border-line bg-canvas">
            {data.sources.map((src) => (
              <div
                key={src.id}
                className="flex flex-col justify-between gap-3 p-4 sm:flex-row sm:items-center"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <FileText className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                    <span className="text-sm font-medium text-ink">{src.name}</span>
                    <span className="rounded bg-elevated px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary uppercase">
                      {src.source_type}
                    </span>
                    <span
                      className={cn(
                        "rounded px-2 py-0.5 font-mono text-[10px] font-semibold uppercase",
                        src.status === "indexed"
                          ? "bg-ok/15 text-ok"
                          : src.status === "failed"
                            ? "bg-danger/10 text-danger"
                            : src.status === "disabled"
                              ? "bg-elevated text-ink-muted"
                              : "bg-warn/15 text-warn",
                      )}
                    >
                      {src.status}
                    </span>
                  </div>
                  <p className="font-mono text-[11px] text-ink-muted">
                    {src.chunk_count} chunk(s) staged
                    {src.source_url ? ` · ${src.source_url}` : ""}
                  </p>
                  {src.error_message && <p className="text-xs text-danger">{src.error_message}</p>}
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {canUpdate && (
                    <>
                      <ActionButton
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={busySourceId === src.id}
                        onClick={() => handleSourceAction(src, "retry")}
                      >
                        <RefreshCw className="h-3 w-3" aria-hidden="true" />
                        <span>Retry</span>
                      </ActionButton>
                      <ActionButton
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={busySourceId === src.id}
                        onClick={() =>
                          handleSourceAction(src, src.status === "disabled" ? "enable" : "disable")
                        }
                      >
                        <Power className="h-3 w-3" aria-hidden="true" />
                        <span>{src.status === "disabled" ? "Enable" : "Disable"}</span>
                      </ActionButton>
                    </>
                  )}
                  {canDelete &&
                    (confirmDeleteId === src.id ? (
                      <div className="flex items-center gap-1">
                        <ActionButton
                          type="button"
                          variant="secondary"
                          size="sm"
                          onClick={() => handleDelete(src)}
                          className="border-danger/40 text-danger"
                        >
                          Confirm
                        </ActionButton>
                        <ActionButton
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => setConfirmDeleteId(null)}
                        >
                          Cancel
                        </ActionButton>
                      </div>
                    ) : (
                      <ActionButton
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => setConfirmDeleteId(src.id)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-danger" aria-hidden="true" />
                      </ActionButton>
                    ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="flex justify-end border-t border-line pt-4">
        <ActionButton type="button" onClick={handleContinue}>
          <span>Continue to AI Agent Setup</span>
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </ActionButton>
      </div>
    </div>
  );
}
