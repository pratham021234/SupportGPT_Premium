"use client";

import React, { useState } from "react";
import { X } from "lucide-react";
import { ActionButton } from "@/components/ui/button";
import type {
  ConversationFiltersMetadataResponse,
  ConversationPriority,
  ConversationCreatePayload,
} from "@/types/inbox";

interface CreateConversationDialogProps {
  open: boolean;
  filtersMeta: ConversationFiltersMetadataResponse | null;
  onClose: () => void;
  onCreate: (payload: ConversationCreatePayload) => Promise<void>;
}

export function CreateConversationDialog({
  open,
  filtersMeta,
  onClose,
  onCreate,
}: CreateConversationDialogProps) {
  const [customerName, setCustomerName] = useState("");
  const [customerEmail, setCustomerEmail] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [subject, setSubject] = useState("");
  const [priority, setPriority] = useState<ConversationPriority>("medium");
  const [assignedUserId, setAssignedUserId] = useState("");
  const [initialMessage, setInitialMessage] = useState("");
  const [initialSender, setInitialSender] = useState<"customer" | "agent">("customer");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!initialMessage.trim() || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await onCreate({
        customer: {
          display_name: customerName.trim() || undefined,
          email: customerEmail.trim() || undefined,
          company_name: companyName.trim() || undefined,
          is_anonymous: !customerEmail.trim(),
        },
        subject: subject.trim() || null,
        channel: "workspace_inbox",
        priority,
        assigned_user_id: assignedUserId || null,
        initial_message: initialMessage.trim(),
        initial_sender: initialSender,
      });
      setCustomerName("");
      setCustomerEmail("");
      setCompanyName("");
      setSubject("");
      setInitialMessage("");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create conversation.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-conversation-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div className="w-full max-w-lg rounded-2xl border border-line bg-surface p-5 shadow-sg-card">
        <div className="flex items-center justify-between border-b border-line pb-3">
          <h2 id="create-conversation-title" className="text-base font-semibold text-ink">
            Start Workspace Conversation
          </h2>
          <button
            type="button"
            aria-label="Close dialog"
            onClick={onClose}
            className="rounded-md p-1 text-ink-muted hover:bg-elevated hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3.5 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Customer Name</span>
              <input
                type="text"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                placeholder="e.g., Jordan Taylor"
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Customer Email</span>
              <input
                type="email"
                value={customerEmail}
                onChange={(e) => setCustomerEmail(e.target.value)}
                placeholder="jordan@company.com"
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Subject</span>
              <input
                type="text"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                placeholder="Concise issue summary"
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Company</span>
              <input
                type="text"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                placeholder="Optional organization"
                className="rounded-lg border border-line bg-canvas px-3 py-2 text-ink"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Priority</span>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value as ConversationPriority)}
                className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
            </label>

            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Assignee</span>
              <select
                value={assignedUserId}
                onChange={(e) => setAssignedUserId(e.target.value)}
                className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
              >
                <option value="">Unassigned</option>
                {(filtersMeta?.assignable_agents ?? []).map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.full_name}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Opening Message Role</span>
              <select
                value={initialSender}
                onChange={(e) => setInitialSender(e.target.value as "customer" | "agent")}
                className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
              >
                <option value="customer">Customer Inquiry</option>
                <option value="agent">Outbound Agent Note</option>
              </select>
            </label>
          </div>

          <label className="flex flex-col gap-1">
            <span className="font-medium text-ink-secondary">Initial Message *</span>
            <textarea
              required
              rows={4}
              value={initialMessage}
              onChange={(e) => setInitialMessage(e.target.value)}
              placeholder="Describe the customer request or inquiry..."
              className="rounded-lg border border-line bg-canvas p-3 text-sm text-ink"
            />
          </label>

          {error && (
            <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-danger">
              {error}
            </p>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <ActionButton type="button" variant="outline" size="sm" onClick={onClose}>
              Cancel
            </ActionButton>
            <ActionButton type="submit" size="sm" disabled={submitting || !initialMessage.trim()}>
              {submitting ? "Creating..." : "Create Conversation"}
            </ActionButton>
          </div>
        </form>
      </div>
    </div>
  );
}
