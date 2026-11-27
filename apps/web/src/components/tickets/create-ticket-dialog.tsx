"use client";

import React, { useEffect, useState } from "react";
import { X } from "lucide-react";
import { ActionButton } from "@/components/ui/button";
import { apiClient } from "@/lib/api-client";
import type { ActorBrief, ConversationCustomerBrief, CustomerSummary, RoleBrief } from "@/types/inbox";
import type { TicketDetailResponse, TicketPriority } from "@/types/tickets";

interface CreateTicketDialogProps {
  open: boolean;
  onClose: () => void;
  onCreated: (detail: TicketDetailResponse) => Promise<void> | void;
  conversationContext?: {
    conversationId: string;
    referenceCode: string;
    defaultSubject: string;
    defaultDescription: string;
    customer: ConversationCustomerBrief;
  } | null;
  assignableAgents?: ActorBrief[];
  assignableRoles?: RoleBrief[];
}

export function CreateTicketDialog({
  open,
  onClose,
  onCreated,
  conversationContext = null,
  assignableAgents = [],
  assignableRoles = [],
}: CreateTicketDialogProps) {
  const [subject, setSubject] = useState(conversationContext?.defaultSubject ?? "");
  const [description, setDescription] = useState(conversationContext?.defaultDescription ?? "");
  const [priority, setPriority] = useState<TicketPriority>("medium");
  const [category, setCategory] = useState("");
  const [assignedUserId, setAssignedUserId] = useState("");
  const [assignedRoleId, setAssignedRoleId] = useState("");

  const [customers, setCustomers] = useState<CustomerSummary[]>([]);
  const [customerMode, setCustomerMode] = useState<"existing" | "new">("new");
  const [selectedCustomerId, setSelectedCustomerId] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [customerEmail, setCustomerEmail] = useState("");
  const [companyName, setCompanyName] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || conversationContext) return;
    const ctrl = new AbortController();
    apiClient
      .fetchCustomers({ limit: 50 }, ctrl.signal)
      .then((res) => {
        setCustomers(res.items);
        if (res.items.length > 0 && !selectedCustomerId) {
          setSelectedCustomerId(res.items[0]!.id);
          setCustomerMode("existing");
        }
      })
      .catch(() => {
        // Inline customer creation remains available even if customer directory permission is absent
      });
    return () => ctrl.abort();
  }, [open, conversationContext, selectedCustomerId]);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!subject.trim() || !description.trim() || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      let detail: TicketDetailResponse;
      if (conversationContext) {
        detail = await apiClient.createTicketFromConversation(conversationContext.conversationId, {
          subject: subject.trim(),
          description: description.trim(),
          priority,
          category: category.trim() || null,
          assigned_user_id: assignedUserId || null,
          assigned_role_id: assignedRoleId || null,
        });
      } else {
        detail = await apiClient.createTicket({
          subject: subject.trim(),
          description: description.trim(),
          priority,
          category: category.trim() || null,
          assigned_user_id: assignedUserId || null,
          assigned_role_id: assignedRoleId || null,
          ...(customerMode === "existing" && selectedCustomerId
            ? { customer_id: selectedCustomerId }
            : {
                customer: {
                  display_name: customerName.trim() || undefined,
                  email: customerEmail.trim() || undefined,
                  company_name: companyName.trim() || undefined,
                  is_anonymous: !customerEmail.trim(),
                },
              }),
        });
      }
      setSubject("");
      setDescription("");
      setCategory("");
      await onCreated(detail);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create ticket.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-ticket-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div className="w-full max-w-xl rounded-2xl border border-line bg-surface p-5 shadow-sg-card max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between border-b border-line pb-3">
          <div>
            <h2 id="create-ticket-title" className="text-base font-semibold text-ink">
              {conversationContext
                ? `Create Ticket from ${conversationContext.referenceCode}`
                : "Create Support Ticket"}
            </h2>
            {conversationContext && (
              <p className="text-[11px] text-ink-muted mt-0.5">
                Customer: {conversationContext.customer.display_name}{" "}
                {conversationContext.customer.email ? `(${conversationContext.customer.email})` : ""}
              </p>
            )}
          </div>
          <button
            type="button"
            aria-label="Close ticket dialog"
            onClick={onClose}
            className="rounded-md p-1 text-ink-muted hover:bg-elevated hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3.5 text-xs">
          {!conversationContext && (
            <div className="rounded-xl border border-line bg-canvas p-3 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-ink-secondary">Customer</span>
                {customers.length > 0 && (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setCustomerMode("existing")}
                      className={`px-2 py-0.5 rounded text-[11px] font-medium ${
                        customerMode === "existing"
                          ? "bg-accent text-white"
                          : "bg-elevated text-ink-secondary"
                      }`}
                    >
                      Existing Customer
                    </button>
                    <button
                      type="button"
                      onClick={() => setCustomerMode("new")}
                      className={`px-2 py-0.5 rounded text-[11px] font-medium ${
                        customerMode === "new"
                          ? "bg-accent text-white"
                          : "bg-elevated text-ink-secondary"
                      }`}
                    >
                      New / Resolve
                    </button>
                  </div>
                )}
              </div>

              {customerMode === "existing" && customers.length > 0 ? (
                <select
                  aria-label="Select customer"
                  value={selectedCustomerId}
                  onChange={(e) => setSelectedCustomerId(e.target.value)}
                  className="w-full rounded-lg border border-line bg-surface px-2.5 py-2 text-ink"
                >
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.display_name} {c.email ? `(${c.email})` : ""}
                    </option>
                  ))}
                </select>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <input
                    type="text"
                    placeholder="Display name"
                    value={customerName}
                    onChange={(e) => setCustomerName(e.target.value)}
                    className="rounded-lg border border-line bg-surface px-2.5 py-1.5 text-ink"
                  />
                  <input
                    type="email"
                    placeholder="Customer email"
                    value={customerEmail}
                    onChange={(e) => setCustomerEmail(e.target.value)}
                    className="rounded-lg border border-line bg-surface px-2.5 py-1.5 text-ink"
                  />
                  <input
                    type="text"
                    placeholder="Company"
                    value={companyName}
                    onChange={(e) => setCompanyName(e.target.value)}
                    className="rounded-lg border border-line bg-surface px-2.5 py-1.5 text-ink"
                  />
                </div>
              )}
            </div>
          )}

          <label className="flex flex-col gap-1">
            <span className="font-medium text-ink-secondary">Subject *</span>
            <input
              required
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Concise summary of the tracked issue"
              className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
            />
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-medium text-ink-secondary">Description *</span>
            <textarea
              required
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Steps to reproduce, customer impact, and context"
              className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
            />
          </label>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Priority</span>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value as TicketPriority)}
                className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
            </label>

            <label className="flex flex-col gap-1">
              <span className="font-medium text-ink-secondary">Category</span>
              <input
                type="text"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="e.g. billing, auth, api"
                className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
              />
            </label>
          </div>

          {(assignableAgents.length > 0 || assignableRoles.length > 0) && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="flex flex-col gap-1">
                <span className="font-medium text-ink-secondary">Assign Agent</span>
                <select
                  value={assignedUserId}
                  onChange={(e) => setAssignedUserId(e.target.value)}
                  className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                >
                  <option value="">Unassigned</option>
                  {assignableAgents.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.full_name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="font-medium text-ink-secondary">Assign Role / Team</span>
                <select
                  value={assignedRoleId}
                  onChange={(e) => setAssignedRoleId(e.target.value)}
                  className="rounded-lg border border-line bg-canvas px-2.5 py-2 text-ink"
                >
                  <option value="">None</option>
                  {assignableRoles.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}

          {error && <p className="text-danger font-medium">{error}</p>}

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-line">
            <ActionButton type="button" variant="outline" size="sm" onClick={onClose}>
              Cancel
            </ActionButton>
            <ActionButton type="submit" size="sm" disabled={submitting}>
              {submitting ? "Creating Ticket..." : "Create Ticket"}
            </ActionButton>
          </div>
        </form>
      </div>
    </div>
  );
}
