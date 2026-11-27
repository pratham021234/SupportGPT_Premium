"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  ExternalLink,
  History,
  Link2,
  Plus,
  RotateCcw,
  Tag,
  Ticket as TicketIcon,
  UserCheck,
  X,
  XCircle,
} from "lucide-react";
import { ActionButton as Button } from "@/components/ui/button";
import { CreateTicketDialog } from "@/components/tickets/create-ticket-dialog";
import { SlaStateBadge, TicketStatusBadge } from "@/components/tickets/ticket-badges";
import { apiClient } from "@/lib/api-client";
import { hasAnyOrgPermission, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type {
  ConversationAssignmentHistoryItem,
  ConversationDetailPermissions,
  ConversationFiltersMetadataResponse,
  ConversationPriority,
  ConversationSummary,
  ResolutionType,
} from "@/types/inbox";
import type { LinkedTicketBrief, TicketSummary } from "@/types/tickets";

interface ConversationActionsPanelProps {
  conversation: ConversationSummary;
  permissions: ConversationDetailPermissions;
  assignmentHistory: ConversationAssignmentHistoryItem[];
  filtersMeta: ConversationFiltersMetadataResponse | null;
  onUpdateStatusOrPriority: (patch: {
    status?: "open" | "pending";
    priority?: ConversationPriority;
  }) => Promise<void>;
  onResolve: (resolutionType: ResolutionType, note?: string) => Promise<void>;
  onCloseConversation?: (reason?: string) => Promise<void>;
  onReopen: (reason?: string) => Promise<void>;
  onTicketLinked?: () => void;
  onAssign: (payload: {
    assigned_user_id?: string | null;
    assigned_role_id?: string | null;
    reason?: string | null;
  }) => Promise<void>;
  onUnassign: () => Promise<void>;
  onEscalate: (payload: { reason: string; priority?: ConversationPriority | null }) => Promise<void>;
  onApplyTag: (tagId: string) => Promise<void>;
  onRemoveTag: (tagId: string) => Promise<void>;
  onCreateTag: (payload: { name: string; color: string }) => Promise<void>;
}

export function ConversationActionsPanel({
  conversation,
  permissions,
  assignmentHistory,
  filtersMeta,
  onUpdateStatusOrPriority,
  onResolve,
  onCloseConversation,
  onReopen,
  onTicketLinked,
  onAssign,
  onUnassign,
  onEscalate,
  onApplyTag,
  onRemoveTag,
  onCreateTag,
}: ConversationActionsPanelProps) {
  const { user } = useAuth();
  const canReadTickets = hasAnyOrgPermission(user, [
    "tickets.read",
    "tickets.read_all",
    "tickets.read_assigned",
  ]);
  const canCreateTicket = hasOrgPermission(user, "tickets.create");

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedAgentId, setSelectedAgentId] = useState(conversation.assigned_user?.id ?? "");
  const [selectedRoleId, setSelectedRoleId] = useState(conversation.assigned_role?.id ?? "");
  const [escalateOpen, setEscalateOpen] = useState(false);
  const [escalateReason, setEscalateReason] = useState("");
  const [newTagName, setNewTagName] = useState("");
  const [newTagColor, setNewTagColor] = useState("#2563eb");
  const [tagToAdd, setTagToAdd] = useState("");
  const [linkedTickets, setLinkedTickets] = useState<LinkedTicketBrief[]>([]);
  const [ticketDialogOpen, setTicketDialogOpen] = useState(false);
  const [linkPickerOpen, setLinkPickerOpen] = useState(false);
  const [linkCandidates, setLinkCandidates] = useState<TicketSummary[]>([]);
  const [selectedExistingTicketId, setSelectedExistingTicketId] = useState("");
  const [loadingCandidates, setLoadingCandidates] = useState(false);

  useEffect(() => {
    if (!canReadTickets) return;
    const ctrl = new AbortController();
    apiClient
      .fetchConversationLinkedTickets(conversation.id, ctrl.signal)
      .then((res) => setLinkedTickets(res))
      .catch(() => {
        setLinkedTickets([]);
      });
    return () => ctrl.abort();
  }, [canReadTickets, conversation.id, conversation.version]);

  const handleOpenLinkPicker = async () => {
    const nextOpen = !linkPickerOpen;
    setLinkPickerOpen(nextOpen);
    if (!nextOpen) return;
    setLoadingCandidates(true);
    setError(null);
    try {
      const res = await apiClient.fetchTickets({
        customer_id: conversation.customer.id,
        limit: 25,
      });
      setLinkCandidates(res.items);
      const linkedSet = new Set(linkedTickets.map((t) => t.id));
      const firstUnlinked = res.items.find((t) => !linkedSet.has(t.id));
      setSelectedExistingTicketId(firstUnlinked?.id ?? "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load customer tickets.");
    } finally {
      setLoadingCandidates(false);
    }
  };

  const handleLinkSelectedTicket = async () => {
    if (!selectedExistingTicketId) return;
    await runAction(async () => {
      const updated = await apiClient.linkExistingTicketToConversation(conversation.id, {
        ticket_id: selectedExistingTicketId,
        link_type: "related",
      });
      setLinkedTickets(updated);
      setLinkPickerOpen(false);
      setSelectedExistingTicketId("");
      onTicketLinked?.();
    });
  };

  const runAction = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  };

  const canAssignOrReassign = permissions.can_assign || permissions.can_reassign;
  const attachedTagIds = new Set(conversation.tags.map((t) => t.id));
  const availableTags = (filtersMeta?.tags ?? []).filter((t) => !attachedTagIds.has(t.id));

  return (
    <aside
      aria-label="Conversation workflow and CRM details"
      className="flex flex-col gap-4 border-t xl:border-t-0 xl:border-l border-line bg-surface p-4 xl:w-80 shrink-0 overflow-y-auto"
    >
      {error && (
        <div role="alert" className="rounded-lg border border-danger/30 bg-danger-soft p-2.5 text-xs text-danger">
          {error}
        </div>
      )}

      {/* Lifecycle Controls */}
      <div className="rounded-xl border border-line bg-canvas p-3.5 space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Lifecycle
          </span>
          <span className="font-mono text-[11px] text-ink-muted">
            v{conversation.version}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-ink-muted">Status</span>
            <select
              aria-label="Conversation status"
              disabled={busy || conversation.status === "resolved" || conversation.status === "closed"}
              value={conversation.status}
              onChange={(e) => {
                const val = e.target.value;
                if (val === "open" || val === "pending") {
                  void runAction(() => onUpdateStatusOrPriority({ status: val }));
                }
              }}
              className="rounded-lg border border-line bg-surface px-2 py-1.5 text-xs text-ink"
            >
              <option value="open">Open</option>
              <option value="pending">Pending</option>
              {conversation.status === "resolved" && <option value="resolved">Resolved</option>}
              {conversation.status === "closed" && <option value="closed">Closed</option>}
            </select>
          </label>

          <label className="flex flex-col gap-1 text-xs">
            <span className="text-ink-muted">Priority</span>
            <select
              aria-label="Conversation priority"
              disabled={busy}
              value={conversation.priority}
              onChange={(e) =>
                void runAction(() =>
                  onUpdateStatusOrPriority({ priority: e.target.value as ConversationPriority }),
                )
              }
              className="rounded-lg border border-line bg-surface px-2 py-1.5 text-xs text-ink"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
          </label>
        </div>

        <div className="flex flex-wrap gap-2">
          {conversation.status !== "resolved" && conversation.status !== "closed" && permissions.can_resolve && (
            <Button
              type="button"
              size="sm"
              className="flex-1"
              disabled={busy}
              onClick={() => void runAction(() => onResolve("human_resolved"))}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Resolve</span>
            </Button>
          )}

          {conversation.status !== "closed" &&
            onCloseConversation &&
            (permissions.can_close ?? permissions.can_resolve) && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => void runAction(() => onCloseConversation())}
              >
                <XCircle className="h-3.5 w-3.5" />
                <span>Close</span>
              </Button>
            )}

          {(conversation.status === "resolved" || conversation.status === "closed") &&
            permissions.can_reopen && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="flex-1"
                disabled={busy}
                onClick={() => void runAction(() => onReopen("Reopened from workspace"))}
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>Reopen</span>
              </Button>
            )}

          {!conversation.is_escalated && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => setEscalateOpen((v) => !v)}
            >
              <AlertTriangle className="h-3.5 w-3.5 text-warn" />
              <span>Escalate</span>
            </Button>
          )}
        </div>

        {escalateOpen && (
          <div className="space-y-2 rounded-lg border border-warn/30 bg-warn-soft/50 p-2.5">
            <input
              type="text"
              aria-label="Escalation reason"
              value={escalateReason}
              onChange={(e) => setEscalateReason(e.target.value)}
              placeholder="Reason (e.g., Tier 2 engineering review)"
              className="w-full rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs text-ink"
            />
            <div className="flex justify-end gap-1.5">
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => setEscalateOpen(false)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                size="sm"
                disabled={busy || escalateReason.trim().length < 3}
                onClick={() =>
                  void runAction(async () => {
                    await onEscalate({ reason: escalateReason.trim(), priority: "high" });
                    setEscalateReason("");
                    setEscalateOpen(false);
                  })
                }
              >
                Confirm Escalate
              </Button>
            </div>
          </div>
        )}
      </div>

      {/* Assignment */}
      <div className="rounded-xl border border-line bg-canvas p-3.5 space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            <UserCheck className="h-3.5 w-3.5" />
            Assignment
          </span>
          {canAssignOrReassign && (conversation.assigned_user || conversation.assigned_role) && (
            <button
              type="button"
              onClick={() => void runAction(() => onUnassign())}
              className="text-[11px] font-medium text-ink-muted hover:text-danger transition"
            >
              Unassign
            </button>
          )}
        </div>

        <label className="flex flex-col gap-1 text-xs">
          <span className="text-ink-muted">Assignee</span>
          <select
            aria-label="Assign conversation agent"
            disabled={!canAssignOrReassign || busy}
            value={selectedAgentId}
            onChange={(e) => setSelectedAgentId(e.target.value)}
            className="rounded-lg border border-line bg-surface px-2 py-1.5 text-xs text-ink disabled:opacity-60"
          >
            <option value="">Unassigned</option>
            {(filtersMeta?.assignable_agents ?? []).map((ag) => (
              <option key={ag.id} value={ag.id}>
                {ag.full_name}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span className="text-ink-muted">Team Role Queue</span>
          <select
            aria-label="Assign conversation team role"
            disabled={!canAssignOrReassign || busy}
            value={selectedRoleId}
            onChange={(e) => setSelectedRoleId(e.target.value)}
            className="rounded-lg border border-line bg-surface px-2 py-1.5 text-xs text-ink disabled:opacity-60"
          >
            <option value="">No team queue</option>
            {(filtersMeta?.assignable_roles ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </label>

        {canAssignOrReassign && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="w-full"
            disabled={busy || (!selectedAgentId && !selectedRoleId)}
            onClick={() =>
              void runAction(() =>
                onAssign({
                  assigned_user_id: selectedAgentId || null,
                  assigned_role_id: selectedRoleId || null,
                }),
              )
            }
          >
            Apply Assignment
          </Button>
        )}
      </div>

      {/* Tags */}
      <div className="rounded-xl border border-line bg-canvas p-3.5 space-y-2.5">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
          <Tag className="h-3.5 w-3.5" />
          Tags
        </span>

        <div className="flex flex-wrap gap-1.5">
          {conversation.tags.length === 0 ? (
            <span className="text-xs text-ink-muted">No tags applied.</span>
          ) : (
            conversation.tags.map((t) => (
              <span
                key={t.id}
                className="inline-flex items-center gap-1 rounded-full border border-line bg-surface px-2 py-0.5 text-xs text-ink"
              >
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: t.color }} />
                <span>{t.name}</span>
                {permissions.can_manage_tags && (
                  <button
                    type="button"
                    aria-label={`Remove tag ${t.name}`}
                    onClick={() => void runAction(() => onRemoveTag(t.id))}
                    className="text-ink-muted hover:text-danger"
                  >
                    <X className="h-3 w-3" />
                  </button>
                )}
              </span>
            ))
          )}
        </div>

        {permissions.can_manage_tags && (
          <div className="space-y-2 pt-1 border-t border-line">
            {availableTags.length > 0 && (
              <div className="flex gap-1.5">
                <select
                  aria-label="Add existing tag"
                  value={tagToAdd}
                  onChange={(e) => setTagToAdd(e.target.value)}
                  className="flex-1 rounded-lg border border-line bg-surface px-2 py-1 text-xs text-ink"
                >
                  <option value="">Attach tag...</option>
                  {availableTags.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={!tagToAdd || busy}
                  onClick={() =>
                    void runAction(async () => {
                      await onApplyTag(tagToAdd);
                      setTagToAdd("");
                    })
                  }
                >
                  Add
                </Button>
              </div>
            )}

            <div className="flex items-center gap-1.5">
              <input
                type="color"
                aria-label="New tag color"
                value={newTagColor}
                onChange={(e) => setNewTagColor(e.target.value)}
                className="h-7 w-7 cursor-pointer rounded border border-line bg-surface p-0.5"
              />
              <input
                type="text"
                aria-label="Create new tag name"
                value={newTagName}
                onChange={(e) => setNewTagName(e.target.value)}
                placeholder="New tag name"
                className="flex-1 rounded-lg border border-line bg-surface px-2 py-1 text-xs text-ink"
              />
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={!newTagName.trim() || busy}
                onClick={() =>
                  void runAction(async () => {
                    await onCreateTag({ name: newTagName.trim(), color: newTagColor });
                    setNewTagName("");
                  })
                }
              >
                <Plus className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        )}
      </div>

      {/* Linked Support Tickets */}
      {(canReadTickets || canCreateTicket) && (
        <div className="rounded-xl border border-line bg-canvas p-3.5 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              <TicketIcon className="h-3.5 w-3.5" />
              Linked Tickets ({linkedTickets.length})
            </span>
            <div className="flex items-center gap-1">
              {(permissions.can_link_ticket ?? (canCreateTicket && canReadTickets)) && (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => void handleOpenLinkPicker()}
                  className="h-7 px-2 text-[11px] gap-1"
                >
                  <Link2 className="h-3 w-3" />
                  <span>Link Existing</span>
                </Button>
              )}
              {canCreateTicket && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setTicketDialogOpen(true)}
                  className="h-7 px-2 text-[11px] gap-1"
                >
                  <Plus className="h-3 w-3" />
                  <span>Create Ticket</span>
                </Button>
              )}
            </div>
          </div>

          {linkPickerOpen && (
            <div className="space-y-2 rounded-lg border border-line bg-surface p-2.5 text-xs">
              {loadingCandidates ? (
                <p className="text-[11px] text-ink-muted">Loading customer tickets...</p>
              ) : (
                <>
                  <select
                    aria-label="Select existing ticket to link"
                    value={selectedExistingTicketId}
                    onChange={(e) => setSelectedExistingTicketId(e.target.value)}
                    disabled={busy}
                    className="w-full rounded-md border border-line bg-canvas px-2 py-1.5 text-xs text-ink"
                  >
                    <option value="">Select a customer ticket...</option>
                    {linkCandidates
                      .filter((t) => !linkedTickets.some((lt) => lt.id === t.id))
                      .map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.reference_code} — {t.subject} ({t.status})
                        </option>
                      ))}
                  </select>
                  <div className="flex justify-end gap-1.5">
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => setLinkPickerOpen(false)}
                    >
                      Cancel
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      disabled={busy || !selectedExistingTicketId}
                      onClick={() => void handleLinkSelectedTicket()}
                    >
                      Link Ticket
                    </Button>
                  </div>
                </>
              )}
            </div>
          )}

          {linkedTickets.length === 0 ? (
            <p className="text-[11px] text-ink-muted">No support tickets linked to this thread yet.</p>
          ) : (
            <ul className="space-y-1.5">
              {linkedTickets.map((t) => (
                <li
                  key={t.id}
                  className="rounded-lg border border-line bg-surface p-2 text-xs space-y-1"
                >
                  <Link
                    href={`/app/tickets/${t.id}`}
                    className="flex items-center justify-between gap-2 font-semibold text-ink hover:text-accent"
                  >
                    <span className="font-mono text-[11px] text-accent">{t.reference_code}</span>
                    <TicketStatusBadge status={t.status} />
                  </Link>
                  <p className="truncate text-[11px] text-ink-secondary">{t.subject}</p>
                  {t.sla_overall_state && <SlaStateBadge state={t.sla_overall_state} />}
                </li>
              ))}
            </ul>
          )}

          <CreateTicketDialog
            key={`${conversation.id}-${ticketDialogOpen ? "open" : "closed"}`}
            open={ticketDialogOpen}
            onClose={() => setTicketDialogOpen(false)}
            conversationContext={{
              conversationId: conversation.id,
              referenceCode: conversation.reference_code,
              defaultSubject: conversation.subject || `Issue from ${conversation.reference_code}`,
              defaultDescription:
                conversation.last_message_preview ||
                `Created from conversation ${conversation.reference_code}.`,
              customer: conversation.customer,
            }}
            assignableAgents={filtersMeta?.assignable_agents ?? []}
            assignableRoles={filtersMeta?.assignable_roles ?? []}
            onCreated={(detail) => {
              setLinkedTickets((prev) => [
                {
                  id: detail.ticket.id,
                  reference_code: detail.ticket.reference_code,
                  subject: detail.ticket.subject,
                  status: detail.ticket.status,
                  priority: detail.ticket.priority,
                  sla_overall_state: detail.ticket.sla_summary_state,
                  created_at: detail.ticket.created_at,
                },
                ...prev.filter((x) => x.id !== detail.ticket.id),
              ]);
              onTicketLinked?.();
            }}
          />
        </div>
      )}

      {/* Customer Summary Card */}
      <div className="rounded-xl border border-line bg-canvas p-3.5 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Customer CRM
          </span>
          <Link
            href={`/app/customers/${conversation.customer.id}`}
            className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
          >
            <span>Profile</span>
            <ExternalLink className="h-3 w-3" />
          </Link>
        </div>
        <div className="text-xs space-y-1">
          <p className="font-semibold text-ink">{conversation.customer.display_name}</p>
          {conversation.customer.email && (
            <p className="text-ink-secondary truncate">{conversation.customer.email}</p>
          )}
          {conversation.customer.company_name && (
            <p className="text-ink-muted">{conversation.customer.company_name}</p>
          )}
        </div>
      </div>

      {/* Assignment History */}
      {assignmentHistory.length > 0 && (
        <details className="rounded-xl border border-line bg-canvas p-3 text-xs">
          <summary className="flex cursor-pointer items-center justify-between font-semibold text-ink-secondary">
            <span className="inline-flex items-center gap-1.5">
              <History className="h-3.5 w-3.5" />
              Assignment History ({assignmentHistory.length})
            </span>
            <ChevronRight className="h-3.5 w-3.5" />
          </summary>
          <ul className="mt-2.5 space-y-2 border-t border-line pt-2">
            {assignmentHistory.map((h) => (
              <li key={h.id} className="text-[11px] text-ink-secondary">
                <span className="font-semibold capitalize">{h.action}</span>
                {h.new_assigned_user ? ` -> ${h.new_assigned_user.full_name}` : ""}
                {h.reason ? ` (${h.reason})` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}
    </aside>
  );
}
