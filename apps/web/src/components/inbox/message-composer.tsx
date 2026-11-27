"use client";

import React, { useImperativeHandle, useRef, useState } from "react";
import { Lock, Send, Sparkles, X } from "lucide-react";
import { ActionButton } from "@/components/ui/button";

export interface MessageComposerHandle {
  insertAiDraft: (text: string, draftId: string) => void;
  resetComposer: () => void;
}

interface MessageComposerProps {
  ref?: React.Ref<MessageComposerHandle>;
  canReply: boolean;
  canInternalNote: boolean;
  isResolved: boolean;
  onSendMessage: (payload: {
    mode: "reply" | "internal_note";
    body: string;
    idempotencyKey: string;
    sourceAiDraftId?: string | null;
  }) => Promise<void>;
}

function makeIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `msg-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function MessageComposer({
  ref,
  canReply,
  canInternalNote,
  isResolved,
  onSendMessage,
}: MessageComposerProps) {
  const [mode, setMode] = useState<"reply" | "internal_note">(canReply ? "reply" : "internal_note");
  const [body, setBody] = useState("");
  const [attachedDraftId, setAttachedDraftId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const idempotencyRef = useRef<string>(makeIdempotencyKey());

  useImperativeHandle(
    ref,
    () => ({
      insertAiDraft: (text: string, draftId: string) => {
        if (canReply) {
          setMode("reply");
        }
        setBody(text);
        setAttachedDraftId(draftId);
      },
      resetComposer: () => {
        setMode(canReply ? "reply" : "internal_note");
        setBody("");
        setAttachedDraftId(null);
      },
    }),
    [canReply],
  );

  const activeAllowed =
    (mode === "reply" && canReply && !isResolved) || (mode === "internal_note" && canInternalNote);

  const handleSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = body.trim();
    if (!trimmed || !activeAllowed || submitting) return;

    setSubmitting(true);
    setError(null);
    try {
      await onSendMessage({
        mode,
        body: trimmed,
        idempotencyKey: idempotencyRef.current,
        sourceAiDraftId: mode === "reply" ? attachedDraftId ?? null : null,
      });
      setBody("");
      setAttachedDraftId(null);
      idempotencyRef.current = makeIdempotencyKey();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit message.");
    } finally {
      setSubmitting(false);
    }
  };

  if (!canReply && !canInternalNote) {
    return (
      <div className="border-t border-line bg-surface p-4 text-xs text-ink-muted">
        You have read-only access to this conversation. Contact an administrator for reply permissions.
      </div>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className={`border-t border-line p-3.5 sm:p-4 transition ${
        mode === "internal_note" ? "bg-warn-soft/45" : "bg-surface"
      }`}
    >
      {/* Mode Toggle */}
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
        <div
          role="tablist"
          aria-label="Composer mode"
          className="inline-flex rounded-lg border border-line bg-canvas p-0.5"
        >
          <button
            type="button"
            role="tab"
            aria-selected={mode === "reply"}
            disabled={!canReply}
            onClick={() => setMode("reply")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
              mode === "reply"
                ? "bg-accent text-white shadow-sg-xs"
                : "text-ink-secondary hover:text-ink disabled:opacity-40"
            }`}
          >
            <Send className="h-3 w-3" />
            <span>Public Reply</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={mode === "internal_note"}
            disabled={!canInternalNote}
            onClick={() => setMode("internal_note")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
              mode === "internal_note"
                ? "bg-warn text-white shadow-sg-xs"
                : "text-ink-secondary hover:text-ink disabled:opacity-40"
            }`}
          >
            <Lock className="h-3 w-3" />
            <span>Internal Note</span>
          </button>
        </div>

        <span className="text-[11px] text-ink-muted">
          {mode === "internal_note"
            ? "Team-only note — never exposed to customers."
            : isResolved
              ? "Reopen this conversation to send another public reply."
              : "Delivered via conversation channel adapter."}
        </span>
      </div>

      <textarea
        aria-label={mode === "internal_note" ? "Internal team note" : "Customer reply message"}
        rows={3}
        value={body}
        onChange={(e) => setBody(e.target.value)}
        onKeyDown={(e) => {
          if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
            void handleSubmit();
          }
        }}
        disabled={mode === "reply" && isResolved}
        placeholder={
          mode === "internal_note"
            ? "Write a private internal note for teammates..."
            : isResolved
              ? "Conversation is resolved or closed. Reopen to reply publicly."
              : "Write a clear, helpful reply to the customer... (Ctrl+Enter to send)"
        }
        className={`w-full rounded-xl border bg-canvas p-3 text-sm text-ink placeholder:text-ink-muted focus:outline-none disabled:opacity-60 ${
          mode === "internal_note"
            ? "border-warn/40 focus:border-warn"
            : "border-line focus:border-accent"
        }`}
      />

      {attachedDraftId && mode === "reply" && (
        <div className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-accent/30 bg-accent-soft px-2.5 py-0.5 text-[11px] font-medium text-accent">
          <Sparkles className="h-3 w-3" />
          <span>Prepared from AI Reply Assistant · Review before sending</span>
          <button
            type="button"
            onClick={() => setAttachedDraftId(null)}
            aria-label="Detach AI draft link"
            className="rounded-full p-0.5 hover:bg-surface"
          >
            <X className="h-3 w-3" />
          </button>
        </div>
      )}

      {error && (
        <p className="mt-2 rounded-lg bg-danger-soft px-3 py-1.5 text-xs text-danger" role="alert">
          {error}
        </p>
      )}

      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px] text-ink-muted">
          Attachments arrive in the object-storage milestone; paste URLs or ticket links inline.
        </span>
        <ActionButton
          type="submit"
          size="sm"
          disabled={!body.trim() || !activeAllowed || submitting}
        >
          {submitting
            ? mode === "internal_note"
              ? "Saving..."
              : "Sending..."
            : mode === "internal_note"
              ? "Save Internal Note"
              : "Send Reply"}
        </ActionButton>
      </div>
    </form>
  );
}
