"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  Check,
  Copy,
  CornerDownLeft,
  ExternalLink,
  RefreshCw,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import { ActionButton as Button } from "@/components/ui/button";
import { apiClient } from "@/lib/api-client";
import type { ConversationAIDraftItem, ConversationAIStyle } from "@/types/inbox";

interface AiAssistantPanelProps {
  conversationId: string;
  canSuggest: boolean;
  canViewCitations: boolean;
  canReply: boolean;
  isThreadClosedOrResolved: boolean;
  onInsertIntoComposer: (text: string, draftId: string) => void;
}

function draftDisplayText(draft: ConversationAIDraftItem): string {
  return draft.edited_reply ?? draft.suggested_reply ?? "";
}

export function AiAssistantPanel({
  conversationId,
  canSuggest,
  canViewCitations,
  canReply,
  isThreadClosedOrResolved,
  onInsertIntoComposer,
}: AiAssistantPanelProps) {
  const [expanded, setExpanded] = useState(true);
  const [style, setStyle] = useState<ConversationAIStyle>("concise");
  const [guidance, setGuidance] = useState("");
  const [drafts, setDrafts] = useState<ConversationAIDraftItem[]>([]);
  const [activeDraftId, setActiveDraftId] = useState<string | null>(null);
  const [draftEditorText, setDraftEditorText] = useState("");
  const [loadingList, setLoadingList] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [savingDraft, setSavingDraft] = useState(false);
  const [submittingFeedback, setSubmittingFeedback] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const userMutatedRef = useRef(false);

  useEffect(() => {
    userMutatedRef.current = false;
    if (!canSuggest && !canViewCitations) return;
    let active = true;
    const ctrl = new AbortController();
    void (async () => {
      await Promise.resolve();
      if (!active) return;
      setLoadingList(true);
      setError(null);
      try {
        const res = await apiClient.fetchConversationAiSuggestions(conversationId, ctrl.signal);
        if (!active || userMutatedRef.current) return;
        setDrafts(res.items);
        const first = res.items[0] ?? null;
        setActiveDraftId(first?.id ?? null);
        setDraftEditorText(first ? draftDisplayText(first) : "");
      } catch (err: unknown) {
        if (!active || userMutatedRef.current || (err as Error)?.name === "AbortError") return;
        setDrafts([]);
        setActiveDraftId(null);
        setDraftEditorText("");
      } finally {
        if (active) setLoadingList(false);
      }
    })();

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [conversationId, canSuggest, canViewCitations]);

  if (!canSuggest && !canViewCitations) {
    return null;
  }

  const activeDraft = drafts.find((d) => d.id === activeDraftId) ?? drafts[0] ?? null;

  const upsertDraft = (updated: ConversationAIDraftItem) => {
    setDrafts((prev) => {
      const idx = prev.findIndex((item) => item.id === updated.id);
      if (idx === -1) return [updated, ...prev];
      const next = [...prev];
      next[idx] = updated;
      return next;
    });
    setActiveDraftId(updated.id);
    setDraftEditorText(draftDisplayText(updated));
  };

  const handleGenerate = async (regenerateFromId?: string | null) => {
    if (!canSuggest || generating) return;
    userMutatedRef.current = true;
    setGenerating(true);
    setError(null);
    setExpanded(true);
    try {
      const created = await apiClient.generateConversationAiSuggestion(conversationId, {
        style,
        guidance: guidance.trim() || null,
        regenerate_from_draft_id: regenerateFromId ?? null,
        include_citations: canViewCitations,
      });
      upsertDraft(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate AI reply draft.");
    } finally {
      setGenerating(false);
    }
  };

  const handleInsert = async () => {
    if (!activeDraft || !canReply || isThreadClosedOrResolved) return;
    const textToInsert = draftEditorText.trim() || draftDisplayText(activeDraft).trim();
    if (!textToInsert) return;

    setSavingDraft(true);
    setError(null);
    try {
      const updated = await apiClient.updateConversationAiDraft(conversationId, activeDraft.id, {
        edited_reply:
          textToInsert !== (activeDraft.suggested_reply ?? "").trim() ? textToInsert : undefined,
        mark_inserted: true,
      });
      upsertDraft(updated);
      onInsertIntoComposer(textToInsert, updated.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to insert AI draft into composer.");
    } finally {
      setSavingDraft(false);
    }
  };

  const handleCopy = async () => {
    const text = draftEditorText.trim() || (activeDraft ? draftDisplayText(activeDraft).trim() : "");
    if (!text) return;
    try {
      if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
      }
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setError("Clipboard copy failed in this browser context.");
    }
  };

  const handleFeedback = async (feedback: "helpful" | "not_helpful") => {
    if (!activeDraft || !canSuggest || submittingFeedback) return;
    setSubmittingFeedback(true);
    setError(null);
    try {
      const updated = await apiClient.submitConversationAiFeedback(conversationId, activeDraft.id, {
        feedback,
      });
      upsertDraft(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit feedback.");
    } finally {
      setSubmittingFeedback(false);
    }
  };

  return (
    <section
      aria-label="AI reply assistant"
      className="border-t border-line bg-surface/90 px-3.5 py-3 sm:px-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-6 w-6 items-center justify-center rounded-lg bg-accent-soft text-accent">
            <Sparkles className="h-3.5 w-3.5" />
          </span>
          <div>
            <h3 className="text-xs font-semibold text-ink">AI Reply Assistant</h3>
            <p className="text-[11px] text-ink-muted">
              RAG-grounded draft · Always reviewed and sent manually by an agent
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {canSuggest && (
            <>
              <div
                role="group"
                aria-label="AI draft style"
                className="inline-flex rounded-lg border border-line bg-canvas p-0.5 text-[11px]"
              >
                <button
                  type="button"
                  onClick={() => setStyle("concise")}
                  className={`rounded-md px-2 py-1 font-medium transition ${
                    style === "concise"
                      ? "bg-accent text-white"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  Concise
                </button>
                <button
                  type="button"
                  onClick={() => setStyle("detailed")}
                  className={`rounded-md px-2 py-1 font-medium transition ${
                    style === "detailed"
                      ? "bg-accent text-white"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  Detailed
                </button>
              </div>

              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={generating}
                onClick={() => void handleGenerate(null)}
                className="gap-1.5"
              >
                <Sparkles className="h-3.5 w-3.5 text-accent" />
                <span>{generating ? "Drafting..." : "Suggest Reply"}</span>
              </Button>

              {activeDraft && (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  disabled={generating}
                  onClick={() => void handleGenerate(activeDraft.id)}
                  className="gap-1"
                  aria-label="Regenerate AI suggestion"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Regenerate</span>
                </Button>
              )}
            </>
          )}

          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="rounded-md px-2 py-1 text-[11px] font-medium text-ink-muted hover:bg-elevated hover:text-ink"
          >
            {expanded ? "Hide" : "Show"}
          </button>
        </div>
      </div>

      {expanded && (
        <div className="mt-3 space-y-2.5">
          {canSuggest && (
            <input
              type="text"
              aria-label="Optional instruction for AI draft"
              value={guidance}
              onChange={(e) => setGuidance(e.target.value)}
              placeholder="Optional focus instruction (e.g. mention SAML cert rotation window)..."
              className="w-full rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          )}

          {error && (
            <div
              role="alert"
              className="flex items-center gap-2 rounded-lg border border-danger/30 bg-danger-soft px-3 py-2 text-xs text-danger"
            >
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {loadingList && !activeDraft ? (
            <p className="text-xs text-ink-muted">Loading saved AI suggestions...</p>
          ) : !activeDraft ? (
            <p className="text-xs text-ink-muted">
              {canSuggest
                ? "Click Suggest Reply to retrieve verified workspace knowledge and prepare a reviewable response draft."
                : "No AI reply drafts generated for this conversation yet."}
            </p>
          ) : (
            <div className="space-y-2.5 rounded-xl border border-line bg-canvas p-3">
              {/* Honest outcome metadata */}
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span
                    className={`rounded-full px-2 py-0.5 font-semibold ${
                      activeDraft.status === "generated"
                        ? "bg-ok-soft text-ok"
                        : activeDraft.status === "insufficient_evidence"
                          ? "bg-warn-soft text-warn"
                          : "bg-danger-soft text-danger"
                    }`}
                  >
                    {activeDraft.status === "generated"
                      ? "Draft ready for review"
                      : activeDraft.status === "insufficient_evidence"
                        ? "Insufficient knowledge evidence"
                        : activeDraft.status === "provider_unavailable"
                          ? "AI provider unavailable"
                          : "Generation failed"}
                  </span>
                  {activeDraft.provider && activeDraft.model_name && (
                    <span className="rounded bg-surface px-1.5 py-0.5 font-mono text-ink-secondary border border-line">
                      {activeDraft.provider} · {activeDraft.model_name}
                    </span>
                  )}
                  {activeDraft.latency_ms !== null && (
                    <span className="text-ink-muted">{activeDraft.latency_ms} ms</span>
                  )}
                  {activeDraft.sent_message_id && (
                    <span className="rounded bg-accent-soft px-1.5 py-0.5 font-medium text-accent">
                      {activeDraft.edited_before_send ? "Sent (edited)" : "Sent"}
                    </span>
                  )}
                </div>

                {drafts.length > 1 && (
                  <select
                    aria-label="Select AI draft version"
                    value={activeDraft.id}
                    onChange={(e) => {
                      const next = drafts.find((item) => item.id === e.target.value) ?? null;
                      setActiveDraftId(next?.id ?? null);
                      setDraftEditorText(next ? draftDisplayText(next) : "");
                    }}
                    className="rounded border border-line bg-surface px-1.5 py-0.5 text-[11px] text-ink"
                  >
                    {drafts.map((d, i) => (
                      <option key={d.id} value={d.id}>
                        Draft #{drafts.length - i} ({d.style})
                      </option>
                    ))}
                  </select>
                )}
              </div>

              {activeDraft.status !== "generated" ? (
                <div
                  role="status"
                  className="flex items-start gap-2 rounded-lg border border-warn/30 bg-warn-soft/50 px-3 py-2 text-xs text-ink"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn" />
                  <span>
                    {activeDraft.error_message ||
                      "No AI draft text could be produced for this conversation."}
                  </span>
                </div>
              ) : (
                <>
                  <textarea
                    aria-label="AI suggested reply draft"
                    rows={3}
                    value={draftEditorText}
                    onChange={(e) => setDraftEditorText(e.target.value)}
                    disabled={!canSuggest}
                    className="w-full rounded-lg border border-line bg-surface p-2.5 text-xs leading-relaxed text-ink focus:border-accent focus:outline-none disabled:opacity-75"
                  />

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Button
                        type="button"
                        size="sm"
                        disabled={
                          savingDraft ||
                          !canReply ||
                          isThreadClosedOrResolved ||
                          !draftEditorText.trim()
                        }
                        onClick={() => void handleInsert()}
                        className="gap-1.5"
                      >
                        <CornerDownLeft className="h-3.5 w-3.5" />
                        <span>
                          {savingDraft ? "Inserting..." : "Insert into Reply Composer"}
                        </span>
                      </Button>

                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => void handleCopy()}
                        className="gap-1.5"
                      >
                        {copied ? (
                          <Check className="h-3.5 w-3.5 text-ok" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                        <span>{copied ? "Copied" : "Copy"}</span>
                      </Button>
                    </div>

                    {canSuggest && (
                      <div className="flex items-center gap-1">
                        <span className="mr-1 text-[11px] text-ink-muted">Helpful?</span>
                        <button
                          type="button"
                          aria-label="Mark AI suggestion helpful"
                          disabled={submittingFeedback}
                          onClick={() => void handleFeedback("helpful")}
                          className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] transition ${
                            activeDraft.feedback === "helpful"
                              ? "border-ok bg-ok-soft text-ok font-semibold"
                              : "border-line bg-surface text-ink-secondary hover:text-ink"
                          }`}
                        >
                          <ThumbsUp className="h-3 w-3" />
                          <span>Yes</span>
                        </button>
                        <button
                          type="button"
                          aria-label="Mark AI suggestion not helpful"
                          disabled={submittingFeedback}
                          onClick={() => void handleFeedback("not_helpful")}
                          className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] transition ${
                            activeDraft.feedback === "not_helpful"
                              ? "border-danger bg-danger-soft text-danger font-semibold"
                              : "border-line bg-surface text-ink-secondary hover:text-ink"
                          }`}
                        >
                          <ThumbsDown className="h-3 w-3" />
                          <span>No</span>
                        </button>
                      </div>
                    )}
                  </div>

                  {isThreadClosedOrResolved && (
                    <p className="text-[11px] text-warn">
                      Conversation is resolved or closed. Reopen it before inserting an outbound
                      reply.
                    </p>
                  )}
                </>
              )}

              {/* Verified Knowledge Citations */}
              {canViewCitations &&
                activeDraft.citations_visible &&
                activeDraft.citations.length > 0 && (
                  <div className="border-t border-line pt-2.5 space-y-1.5">
                    <div className="flex items-center gap-1.5 text-[11px] font-semibold text-ink-secondary">
                      <BookOpen className="h-3.5 w-3.5 text-accent" />
                      <span>Verified Knowledge Citations ({activeDraft.citations.length})</span>
                    </div>
                    <div className="grid gap-1.5 sm:grid-cols-2">
                      {activeDraft.citations.map((cit) => (
                        <Link
                          key={`${cit.chunk_id}-${cit.rank}`}
                          href={`/app/knowledge/documents/${cit.document_id}`}
                          className="group rounded-lg border border-line bg-surface p-2 text-left transition hover:border-accent"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="truncate text-[11px] font-semibold text-ink group-hover:text-accent">
                              [{cit.rank}] {cit.document_title}
                            </span>
                            <ExternalLink className="h-3 w-3 shrink-0 text-ink-muted group-hover:text-accent" />
                          </div>
                          <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] text-ink-muted">
                            {cit.source_name && <span>{cit.source_name}</span>}
                            {cit.section_heading && <span>· {cit.section_heading}</span>}
                            <span>· Similarity {cit.similarity_score.toFixed(2)}</span>
                          </div>
                          <p className="mt-1 line-clamp-2 text-[11px] text-ink-secondary">
                            {cit.excerpt}
                          </p>
                        </Link>
                      ))}
                    </div>
                  </div>
                )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
