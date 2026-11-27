"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  ExternalLink,
  History,
  Link2,
  Lock,
  MessageSquare,
  RotateCcw,
  Send,
  ShieldAlert,
  UserCheck,
  X,
} from "lucide-react";
import { ActionButton } from "@/components/ui/button";
import {
  formatRelativeDue,
  SlaStateBadge,
  TicketPriorityBadge,
  TicketStatusBadge,
} from "@/components/tickets/ticket-badges";
import { apiClient, ApiClientError } from "@/lib/api-client";
import type { ConversationSummary } from "@/types/inbox";
import type {
  TicketDetailResponse,
  TicketFiltersMetadataResponse,
  TicketPriority,
} from "@/types/tickets";

interface TicketDetailViewProps {
  ticketId: string;
}

export function TicketDetailView({ ticketId }: TicketDetailViewProps) {
  const [detail, setDetail] = useState<TicketDetailResponse | null>(null);
  const [filtersMeta, setFiltersMeta] = useState<TicketFiltersMetadataResponse | null>(null);
  const [customerConvs, setCustomerConvs] = useState<ConversationSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [composerMode, setComposerMode] = useState<"public" | "internal">("public");
  const [replyBody, setReplyBody] = useState("");
  const [deliverConvId, setDeliverConvId] = useState("");

  const [selectedAgentId, setSelectedAgentId] = useState("");
  const [selectedRoleId, setSelectedRoleId] = useState("");
  const [assignReason, setAssignReason] = useState("");

  const [resolveOpen, setResolveOpen] = useState(false);
  const [resolutionSummary, setResolutionSummary] = useState("");
  const [resolutionCode, setResolutionCode] = useState("");

  const [reopenOpen, setReopenOpen] = useState(false);
  const [reopenReason, setReopenReason] = useState("");

  const [convToLink, setConvToLink] = useState("");

  const loadAll = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const [d, f] = await Promise.all([
          apiClient.fetchTicketDetail(ticketId, signal),
          apiClient.fetchTicketFilters(signal),
        ]);
        setDetail(d);
        setFiltersMeta(f);
        setSelectedAgentId(d.ticket.assigned_user?.id ?? "");
        setSelectedRoleId(d.ticket.assigned_role?.id ?? "");
        if (!d.permissions.can_reply && d.permissions.can_internal_note) {
          setComposerMode("internal");
        }
        if (d.linked_conversations.length > 0 && !deliverConvId) {
          setDeliverConvId(d.ticket.primary_conversation_id ?? d.linked_conversations[0]!.id);
        }
        try {
          const convsRes = await apiClient.fetchCustomerConversations(
            d.ticket.customer.id,
            { limit: 25 },
            signal,
          );
          setCustomerConvs(convsRes.items);
        } catch {
          // Optional customer conversation list if permitted
        }
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return;
        setError(
          err instanceof ApiClientError && err.status === 404
            ? "Ticket not found or outside your access scope."
            : err instanceof Error
              ? err.message
              : "Could not load ticket.",
        );
      } finally {
        setLoading(false);
      }
    },
    [ticketId, deliverConvId],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      void loadAll(ctrl.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [loadAll]);

  const runMutation = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Operation failed.");
    } finally {
      setBusy(false);
    }
  };

  if (loading && !detail) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-8 text-center text-xs text-ink-muted">
        Loading ticket workspace...
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-8 text-center space-y-3">
        <ShieldAlert className="mx-auto h-8 w-8 text-warn" />
        <h1 className="text-base font-semibold text-ink">Ticket Unavailable</h1>
        <p className="text-xs text-ink-secondary">{error || "Ticket could not be loaded."}</p>
        <Link href="/app/tickets" className="inline-flex items-center gap-1.5 text-xs font-medium text-accent hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Tickets</span>
        </Link>
      </div>
    );
  }

  const { ticket, sla_executions, linked_conversations, comments, assignment_history, events, permissions } =
    detail;
  const linkedIds = new Set(linked_conversations.map((c) => c.id));
  const linkableConvs = customerConvs.filter((c) => !linkedIds.has(c.id));

  return (
    <div className="space-y-4">
      {/* Top Breadcrumb + Action Bar */}
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-line bg-surface p-4 shadow-sg-xs">
        <div className="space-y-1.5">
          <Link
            href="/app/tickets"
            className="inline-flex items-center gap-1 text-xs text-ink-muted hover:text-ink"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to Tickets</span>
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-bold text-accent">{ticket.reference_code}</span>
            <TicketStatusBadge status={ticket.status} />
            <TicketPriorityBadge priority={ticket.priority} />
            <SlaStateBadge state={ticket.sla_summary_state} />
            {ticket.reopen_count > 0 && (
              <span className="rounded-full bg-warn-soft px-2 py-0.5 text-[11px] font-medium text-warn">
                Reopened {ticket.reopen_count}x
              </span>
            )}
          </div>
          <h1 className="text-lg font-semibold text-ink">{ticket.subject}</h1>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {permissions.can_resolve && !["resolved", "closed"].includes(ticket.status) && (
            <ActionButton
              type="button"
              size="sm"
              className="gap-1.5"
              disabled={busy}
              onClick={() => setResolveOpen(true)}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Resolve Ticket</span>
            </ActionButton>
          )}
          {permissions.can_close && ticket.status !== "closed" && (
            <ActionButton
              type="button"
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() =>
                void runMutation(() =>
                  apiClient.closeTicket(ticket.id, { expected_version: ticket.version }),
                )
              }
            >
              Close Ticket
            </ActionButton>
          )}
          {permissions.can_reopen && ["resolved", "closed"].includes(ticket.status) && (
            <ActionButton
              type="button"
              size="sm"
              variant="outline"
              className="gap-1.5"
              disabled={busy}
              onClick={() => setReopenOpen(true)}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>Reopen Ticket</span>
            </ActionButton>
          )}
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-danger/30 bg-danger-soft p-3 text-xs text-danger">
          {error}
        </div>
      )}

      {/* Resolve & Reopen Inline Panels */}
      {resolveOpen && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!resolutionSummary.trim()) return;
            void runMutation(async () => {
              await apiClient.resolveTicket(ticket.id, {
                resolution_summary: resolutionSummary.trim(),
                resolution_code: resolutionCode.trim() || undefined,
                expected_version: ticket.version,
              });
              setResolveOpen(false);
              setResolutionSummary("");
            });
          }}
          className="rounded-2xl border border-ok/30 bg-surface p-4 space-y-3 text-xs shadow-sg-xs"
        >
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-ink">Resolve Ticket {ticket.reference_code}</h2>
            <button type="button" onClick={() => setResolveOpen(false)} className="text-ink-muted">
              <X className="h-4 w-4" />
            </button>
          </div>
          <textarea
            required
            rows={2}
            value={resolutionSummary}
            onChange={(e) => setResolutionSummary(e.target.value)}
            placeholder="Mandatory resolution summary for audit trail..."
            className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-ink"
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <input
              type="text"
              value={resolutionCode}
              onChange={(e) => setResolutionCode(e.target.value)}
              placeholder="Optional resolution code (e.g. fixed, refunded)"
              className="rounded-lg border border-line bg-canvas px-3 py-1.5 text-ink min-w-[240px]"
            />
            <ActionButton type="submit" size="sm" disabled={busy}>
              Confirm Resolution
            </ActionButton>
          </div>
        </form>
      )}

      {reopenOpen && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!reopenReason.trim()) return;
            void runMutation(async () => {
              await apiClient.reopenTicket(ticket.id, {
                reason: reopenReason.trim(),
                expected_version: ticket.version,
              });
              setReopenOpen(false);
              setReopenReason("");
            });
          }}
          className="rounded-2xl border border-warn/30 bg-surface p-4 space-y-3 text-xs shadow-sg-xs"
        >
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-ink">Reopen Ticket (Preserves Prior Resolution)</h2>
            <button type="button" onClick={() => setReopenOpen(false)} className="text-ink-muted">
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="flex gap-2">
            <input
              required
              type="text"
              value={reopenReason}
              onChange={(e) => setReopenReason(e.target.value)}
              placeholder="Reason for reopening..."
              className="flex-1 rounded-lg border border-line bg-canvas px-3 py-1.5 text-ink"
            />
            <ActionButton type="submit" size="sm" disabled={busy}>
              Reopen Ticket
            </ActionButton>
          </div>
        </form>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Main Column */}
        <div className="lg:col-span-8 space-y-4">
          {/* Issue Description & Historical Resolution */}
          <div className="rounded-2xl border border-line bg-surface p-4 space-y-3 shadow-sg-xs">
            <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">Description</p>
            <p className="text-sm text-ink whitespace-pre-wrap">{ticket.description}</p>

            {ticket.resolution_summary && (
              <div className="rounded-xl border border-ok/30 bg-ok-soft/40 p-3 text-xs space-y-1">
                <p className="font-semibold text-ok">
                  Resolution Summary {ticket.resolution_code ? `(${ticket.resolution_code})` : ""}
                </p>
                <p className="text-ink">{ticket.resolution_summary}</p>
                <p className="text-[11px] text-ink-muted">
                  Resolved: {ticket.resolved_at ? new Date(ticket.resolved_at).toLocaleString() : "—"}
                  {ticket.closed_at ? ` · Closed: ${new Date(ticket.closed_at).toLocaleString()}` : ""}
                </p>
              </div>
            )}
          </div>

          {/* Conversation & Internal Notes Thread */}
          <div className="rounded-2xl border border-line bg-surface p-4 space-y-4 shadow-sg-xs">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-accent" />
                <span>Replies & Notes ({comments.length})</span>
              </h2>
            </div>

            {comments.length === 0 ? (
              <p className="text-xs text-ink-muted">No comments or internal notes recorded yet.</p>
            ) : (
              <div className="space-y-3">
                {comments.map((c) => {
                  const isInternal = c.visibility === "internal";
                  return (
                    <div
                      key={c.id}
                      className={`rounded-xl border p-3 text-xs space-y-1.5 ${
                        isInternal
                          ? "border-warn/40 bg-warn-soft/40"
                          : "border-line bg-canvas"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-ink">
                            {c.author_user?.full_name || c.author_customer_name || c.author_type}
                          </span>
                          {isInternal ? (
                            <span className="inline-flex items-center gap-1 rounded-full bg-warn-soft px-2 py-0.5 text-[10px] font-semibold text-warn">
                              <Lock className="h-2.5 w-2.5" />
                              Internal Note
                            </span>
                          ) : (
                            <span className="rounded-full bg-elevated px-2 py-0.5 text-[10px] font-medium text-ink-secondary">
                              Delivery: {c.delivery_status}
                            </span>
                          )}
                          {c.counts_for_first_response && (
                            <span className="rounded-full bg-ok-soft px-2 py-0.5 text-[10px] font-medium text-ok">
                              FRT Satisfied
                            </span>
                          )}
                        </div>
                        <span className="font-mono text-[10px] text-ink-muted">
                          {new Date(c.created_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="text-ink whitespace-pre-wrap text-xs">{c.body}</p>
                      {!isInternal && c.delivery_detail && (
                        <p className="text-[11px] text-ink-muted">{c.delivery_detail}</p>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {/* Composer */}
            {(permissions.can_reply || permissions.can_internal_note) && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!replyBody.trim()) return;
                  void runMutation(async () => {
                    if (composerMode === "internal") {
                      await apiClient.postTicketInternalNote(ticket.id, { body: replyBody.trim() });
                    } else {
                      await apiClient.postTicketReply(ticket.id, {
                        body: replyBody.trim(),
                        deliver_via_conversation_id: deliverConvId || null,
                      });
                    }
                    setReplyBody("");
                  });
                }}
                className="border-t border-line pt-3 space-y-2.5 text-xs"
              >
                <div className="flex items-center gap-2">
                  {permissions.can_reply && (
                    <button
                      type="button"
                      onClick={() => setComposerMode("public")}
                      className={`px-3 py-1 rounded-lg font-medium ${
                        composerMode === "public"
                          ? "bg-accent text-white"
                          : "bg-elevated text-ink-secondary"
                      }`}
                    >
                      Public Reply
                    </button>
                  )}
                  {permissions.can_internal_note && (
                    <button
                      type="button"
                      onClick={() => setComposerMode("internal")}
                      className={`inline-flex items-center gap-1 px-3 py-1 rounded-lg font-medium ${
                        composerMode === "internal"
                          ? "bg-warn text-white"
                          : "bg-elevated text-ink-secondary"
                      }`}
                    >
                      <Lock className="h-3 w-3" />
                      Internal Note
                    </button>
                  )}
                </div>

                {composerMode === "public" && (
                  <div className="rounded-lg border border-line bg-canvas p-2 text-[11px] text-ink-muted">
                    {linked_conversations.length > 0 ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <span>Channel target:</span>
                        <select
                          aria-label="Deliver via conversation"
                          value={deliverConvId}
                          onChange={(e) => setDeliverConvId(e.target.value)}
                          className="rounded border border-line bg-surface px-2 py-0.5 text-ink"
                        >
                          {linked_conversations.map((lc) => (
                            <option key={lc.id} value={lc.id}>
                              {lc.reference_code} ({lc.channel})
                            </option>
                          ))}
                        </select>
                      </div>
                    ) : (
                      <span>
                        No conversation channel linked — reply will save truthfully with status{" "}
                        <code className="font-mono">unavailable_no_channel</code>.
                      </span>
                    )}
                  </div>
                )}

                <textarea
                  rows={3}
                  value={replyBody}
                  onChange={(e) => setReplyBody(e.target.value)}
                  placeholder={
                    composerMode === "internal"
                      ? "Private team note (never visible to customers or external channels)..."
                      : "Write public agent response..."
                  }
                  className="w-full rounded-xl border border-line bg-canvas px-3 py-2 text-ink"
                />
                <div className="flex justify-end">
                  <ActionButton type="submit" size="sm" disabled={busy || !replyBody.trim()} className="gap-1.5">
                    <Send className="h-3.5 w-3.5" />
                    <span>{composerMode === "internal" ? "Save Internal Note" : "Send Public Reply"}</span>
                  </ActionButton>
                </div>
              </form>
            )}
          </div>

          {/* Audit Timeline */}
          <div className="rounded-2xl border border-line bg-surface p-4 space-y-3 shadow-sg-xs">
            <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
              <History className="h-4 w-4 text-accent" />
              <span>Ticket Timeline & Assignment Audit</span>
            </h2>
            <ul className="space-y-2.5 text-xs">
              {events.map((ev) => (
                <li key={ev.id} className="flex items-start justify-between gap-3 border-b border-line/60 pb-2 last:border-b-0">
                  <div>
                    <p className="font-medium text-ink">{ev.summary}</p>
                    <p className="text-[11px] text-ink-muted">
                      {ev.event_type}
                      {ev.actor_user ? ` · ${ev.actor_user.full_name}` : ""}
                    </p>
                  </div>
                  <span className="shrink-0 font-mono text-[10px] text-ink-muted">
                    {new Date(ev.created_at).toLocaleString()}
                  </span>
                </li>
              ))}
            </ul>
            {assignment_history.length > 0 && (
              <details className="pt-2 border-t border-line text-xs">
                <summary className="cursor-pointer font-medium text-ink-secondary">
                  Assignment Changes ({assignment_history.length})
                </summary>
                <ul className="mt-2 space-y-1.5 text-[11px] text-ink-muted">
                  {assignment_history.map((h) => (
                    <li key={h.id}>
                      <span className="font-semibold capitalize">{h.action}</span>
                      {h.new_assigned_user ? ` -> ${h.new_assigned_user.full_name}` : ""}
                      {h.new_assigned_role ? ` [${h.new_assigned_role.name}]` : ""}
                      {h.reason ? ` · ${h.reason}` : ""}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        </div>

        {/* Right Details Rail */}
        <aside className="lg:col-span-4 space-y-4 text-xs">
          {/* SLA Countdown Panel */}
          <div className="rounded-2xl border border-line bg-surface p-4 space-y-3 shadow-sg-xs">
            <h2 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted flex items-center gap-1.5">
              <Clock className="h-3.5 w-3.5" />
              <span>SLA Clocks ({sla_executions.length})</span>
            </h2>

            {sla_executions.length === 0 ? (
              <p className="text-ink-muted">
                No SLA policy matched at creation time. Create active SLA policies to track targets.
              </p>
            ) : (
              <div className="space-y-2.5">
                {sla_executions.map((clk) => (
                  <div key={clk.id} className="rounded-xl border border-line bg-canvas p-3 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-ink capitalize">
                        {clk.clock_type.replace("_", " ")} (Cycle #{clk.cycle_number})
                      </span>
                      <SlaStateBadge state={clk.state} />
                    </div>
                    <p className="text-[11px] text-ink-secondary">
                      Policy: {clk.policy_name} (v{clk.policy_version}) ·{" "}
                      {clk.timing_mode === "business_hours" ? `Business (${clk.calendar_timezone})` : "24x7 Calendar"}
                    </p>
                    <p className="text-[11px] font-mono text-ink-muted">
                      Due: {new Date(clk.calculated_due_at).toLocaleString()} ({formatRelativeDue(clk.calculated_due_at)})
                    </p>
                    {clk.total_paused_seconds > 0 && (
                      <p className="text-[11px] text-ink-muted">
                        Paused duration: {Math.round(clk.total_paused_seconds / 60)}m
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Workflow State & Ownership */}
          <div className="rounded-2xl border border-line bg-surface p-4 space-y-3 shadow-sg-xs">
            <h2 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted flex items-center gap-1.5">
              <UserCheck className="h-3.5 w-3.5" />
              <span>Workflow & Ownership</span>
            </h2>

            {permissions.can_update && !["resolved", "closed"].includes(ticket.status) && (
              <div className="space-y-2">
                <label className="flex flex-col gap-1">
                  <span className="font-medium text-ink-secondary">Priority</span>
                  <select
                    aria-label="Ticket priority"
                    disabled={busy}
                    value={ticket.priority}
                    onChange={(e) =>
                      void runMutation(() =>
                        apiClient.updateTicket(ticket.id, {
                          priority: e.target.value as TicketPriority,
                          expected_version: ticket.version,
                        }),
                      )
                    }
                    className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-ink"
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="urgent">Urgent</option>
                  </select>
                </label>

                <div className="flex flex-wrap gap-1.5 pt-1">
                  {(["open", "pending", "on_hold"] as const).map((target) => (
                    <ActionButton
                      key={target}
                      type="button"
                      size="sm"
                      variant={ticket.status === target ? "primary" : "outline"}
                      disabled={busy || ticket.status === target}
                      onClick={() =>
                        void runMutation(() =>
                          apiClient.transitionTicketStatus(ticket.id, {
                            target_status: target,
                            expected_version: ticket.version,
                          }),
                        )
                      }
                    >
                      Mark {target.replace("_", " ")}
                    </ActionButton>
                  ))}
                </div>
              </div>
            )}

            {permissions.can_assign && (
              <div className="space-y-2 border-t border-line pt-2.5">
                <select
                  aria-label="Assign agent"
                  value={selectedAgentId}
                  onChange={(e) => setSelectedAgentId(e.target.value)}
                  className="w-full rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-ink"
                >
                  <option value="">Unassigned Agent</option>
                  {(filtersMeta?.assignable_agents ?? []).map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.full_name}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Assign role"
                  value={selectedRoleId}
                  onChange={(e) => setSelectedRoleId(e.target.value)}
                  className="w-full rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-ink"
                >
                  <option value="">No Team Role</option>
                  {(filtersMeta?.assignable_roles ?? []).map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  value={assignReason}
                  onChange={(e) => setAssignReason(e.target.value)}
                  placeholder="Assignment note (optional)"
                  className="w-full rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-ink"
                />
                <ActionButton
                  type="button"
                  size="sm"
                  variant="outline"
                  className="w-full"
                  disabled={busy}
                  onClick={() =>
                    void runMutation(async () => {
                      await apiClient.assignTicket(ticket.id, {
                        assigned_user_id: selectedAgentId || null,
                        assigned_role_id: selectedRoleId || null,
                        reason: assignReason.trim() || undefined,
                        expected_version: ticket.version,
                      });
                      setAssignReason("");
                    })
                  }
                >
                  Update Ownership
                </ActionButton>
              </div>
            )}
          </div>

          {/* Customer & Multi-Conversation Linking */}
          <div className="rounded-2xl border border-line bg-surface p-4 space-y-3 shadow-sg-xs">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                Customer CRM
              </span>
              <Link
                href={`/app/customers/${ticket.customer.id}`}
                className="inline-flex items-center gap-1 font-medium text-accent hover:underline"
              >
                <span>Profile</span>
                <ExternalLink className="h-3 w-3" />
              </Link>
            </div>
            <div>
              <p className="font-semibold text-ink">{ticket.customer.display_name}</p>
              {ticket.customer.email && <p className="text-ink-secondary">{ticket.customer.email}</p>}
              {ticket.customer.company_name && <p className="text-ink-muted">{ticket.customer.company_name}</p>}
            </div>

            <div className="border-t border-line pt-2.5 space-y-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted flex items-center gap-1.5">
                <Link2 className="h-3.5 w-3.5" />
                Linked Conversations ({linked_conversations.length})
              </span>

              {linked_conversations.length === 0 ? (
                <p className="text-ink-muted">Standalone ticket (no conversation linked).</p>
              ) : (
                <ul className="space-y-1.5">
                  {linked_conversations.map((lc) => (
                    <li
                      key={lc.id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-line bg-canvas px-2.5 py-1.5"
                    >
                      <Link href={`/app/inbox?conversationId=${lc.id}`} className="truncate hover:text-accent">
                        <span className="font-mono text-[11px] font-semibold mr-1.5">{lc.reference_code}</span>
                        <span>{lc.subject || lc.channel}</span>
                      </Link>
                      {permissions.can_update && (
                        <button
                          type="button"
                          aria-label={`Unlink ${lc.reference_code}`}
                          onClick={() =>
                            void runMutation(() => apiClient.unlinkConversationFromTicket(ticket.id, lc.id))
                          }
                          className="text-ink-muted hover:text-danger"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}

              {permissions.can_update && linkableConvs.length > 0 && (
                <div className="flex gap-1.5 pt-1">
                  <select
                    aria-label="Select conversation to link"
                    value={convToLink}
                    onChange={(e) => setConvToLink(e.target.value)}
                    className="flex-1 rounded-lg border border-line bg-canvas px-2 py-1 text-ink"
                  >
                    <option value="">Link conversation...</option>
                    {linkableConvs.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.reference_code}: {c.subject || c.channel}
                      </option>
                    ))}
                  </select>
                  <ActionButton
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={busy || !convToLink}
                    onClick={() =>
                      void runMutation(async () => {
                        await apiClient.linkConversationToTicket(ticket.id, {
                          conversation_id: convToLink,
                          link_type: "related",
                          expected_version: ticket.version,
                        });
                        setConvToLink("");
                      })
                    }
                  >
                    Link
                  </ActionButton>
                </div>
              )}
            </div>
          </div>

          {!permissions.can_reply && !permissions.can_internal_note && (
            <div className="rounded-xl border border-line bg-canvas p-3 text-ink-muted flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-warn mt-0.5" />
              <span>You have read-only access to this ticket.</span>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
