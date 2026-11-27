"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Download,
  Filter,
  Plus,
  RefreshCw,
  Search,
  Ticket as TicketIcon,
  Timer,
} from "lucide-react";
import { ActionButton } from "@/components/ui/button";
import { CreateTicketDialog } from "@/components/tickets/create-ticket-dialog";
import {
  formatRelativeDue,
  SlaStateBadge,
  TicketPriorityBadge,
  TicketStatusBadge,
} from "@/components/tickets/ticket-badges";
import { apiClient, ApiClientError } from "@/lib/api-client";
import { hasAnyOrgPermission, hasOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type {
  TicketFiltersMetadataResponse,
  TicketQueueCount,
  TicketQueueKey,
  TicketSummary,
} from "@/types/tickets";

const VALID_QUEUES = new Set<TicketQueueKey>([
  "all",
  "my_tickets",
  "unassigned",
  "open",
  "pending",
  "high_priority",
  "sla_at_risk",
  "sla_breached",
]);

export function TicketsWorkspace() {
  const { user } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();

  const canRead = hasAnyOrgPermission(user, ["tickets.read", "tickets.read_all", "tickets.read_assigned"]);
  const canCreate = hasOrgPermission(user, "tickets.create");
  const canExport = hasOrgPermission(user, "tickets.export");
  const canManageSla = hasAnyOrgPermission(user, ["sla.read", "sla.manage", "escalations.read"]);

  const initialQueueParam = searchParams.get("queue") as TicketQueueKey | null;
  const [queue, setQueue] = useState<TicketQueueKey>(
    initialQueueParam && VALID_QUEUES.has(initialQueueParam) ? initialQueueParam : "all",
  );
  const [statusFilter, setStatusFilter] = useState(searchParams.get("status") ?? "");
  const [priorityFilter, setPriorityFilter] = useState(searchParams.get("priority") ?? "");
  const [slaStateFilter, setSlaStateFilter] = useState(searchParams.get("sla_state") ?? "");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [assigneeFilter, setAssigneeFilter] = useState("");
  const [searchText, setSearchText] = useState("");
  const [sortBy, setSortBy] = useState("updated_desc");
  const [offset, setOffset] = useState(0);
  const limit = 20;

  const [queues, setQueues] = useState<TicketQueueCount[]>([]);
  const [filtersMeta, setFiltersMeta] = useState<TicketFiltersMetadataResponse | null>(null);
  const [tickets, setTickets] = useState<TicketSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);

  const loadWorkspace = useCallback(
    async (signal?: AbortSignal) => {
      if (!canRead) return;
      setLoading(true);
      setError(null);
      try {
        const [qRes, fRes, listRes] = await Promise.all([
          apiClient.fetchTicketQueues(signal),
          apiClient.fetchTicketFilters(signal),
          apiClient.fetchTickets(
            {
              queue,
              status: statusFilter || undefined,
              priority: priorityFilter || undefined,
              sla_state: slaStateFilter || undefined,
              category: categoryFilter || undefined,
              assigned_to: assigneeFilter || undefined,
              search: searchText.trim() || undefined,
              sort: sortBy,
              limit,
              offset,
            },
            signal,
          ),
        ]);
        setQueues(qRes.queues);
        setFiltersMeta(fRes);
        setTickets(listRes.items);
        setTotal(listRes.total);
        setHasMore(listRes.has_more);
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return;
        setError(
          err instanceof ApiClientError
            ? err.message
            : "Could not load support tickets.",
        );
      } finally {
        setLoading(false);
      }
    },
    [
      canRead,
      queue,
      statusFilter,
      priorityFilter,
      slaStateFilter,
      categoryFilter,
      assigneeFilter,
      searchText,
      sortBy,
      offset,
    ],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace(ctrl.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [loadWorkspace]);

  if (!canRead) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-8 text-center">
        <TicketIcon className="mx-auto h-8 w-8 text-ink-muted" />
        <h1 className="mt-3 text-base font-semibold text-ink">Ticket Access Restricted</h1>
        <p className="mt-1 text-xs text-ink-secondary">
          Your role does not include ticket viewing permissions in this organization.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-surface p-4 shadow-sg-xs">
        <div>
          <h1 className="text-lg font-semibold text-ink flex items-center gap-2">
            <TicketIcon className="h-5 w-5 text-accent" />
            <span>Support Tickets</span>
          </h1>
          <p className="text-xs text-ink-muted mt-0.5">
            Track escalations, SLA countdowns, lifecycle ownership, and multi-conversation resolutions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {canManageSla && (
            <Link
              href="/app/settings/sla"
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-canvas px-3 py-1.5 text-xs font-medium text-ink-secondary hover:text-ink hover:bg-elevated"
            >
              <Timer className="h-3.5 w-3.5" />
              <span>SLA Policies</span>
            </Link>
          )}
          {canExport && (
            <a
              href={apiClient.getTicketsExportUrl({
                queue,
                status: statusFilter || undefined,
                priority: priorityFilter || undefined,
                sla_state: slaStateFilter || undefined,
              })}
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-canvas px-3 py-1.5 text-xs font-medium text-ink-secondary hover:text-ink hover:bg-elevated"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Export CSV</span>
            </a>
          )}
          <ActionButton
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadWorkspace()}
            disabled={loading}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          </ActionButton>
          {canCreate && (
            <ActionButton
              type="button"
              size="sm"
              className="gap-1.5"
              onClick={() => setCreateOpen(true)}
            >
              <Plus className="h-3.5 w-3.5" />
              <span>Create Ticket</span>
            </ActionButton>
          )}
        </div>
      </div>

      {/* Main Split Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Queues Rail */}
        <aside
          aria-label="Ticket queues"
          className="lg:col-span-3 rounded-2xl border border-line bg-surface p-3.5 shadow-sg-xs h-fit"
        >
          <p className="px-2 pb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            Operational Queues
          </p>
          <nav className="space-y-1">
            {queues.map((q) => {
              const active = queue === q.key;
              return (
                <button
                  key={q.key}
                  type="button"
                  onClick={() => {
                    setQueue(q.key);
                    setOffset(0);
                  }}
                  className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-xs font-medium transition ${
                    active
                      ? "bg-accent text-white shadow-sg-xs"
                      : "text-ink-secondary hover:bg-elevated hover:text-ink"
                  }`}
                >
                  <span>{q.label}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-mono ${
                      active ? "bg-white/20 text-white" : "bg-canvas text-ink-muted"
                    }`}
                  >
                    {q.count}
                  </span>
                </button>
              );
            })}
          </nav>
        </aside>

        {/* Filters + List */}
        <section className="lg:col-span-9 space-y-3">
          <div className="rounded-2xl border border-line bg-surface p-3.5 shadow-sg-xs space-y-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-ink-muted" />
                <input
                  type="search"
                  aria-label="Search tickets"
                  value={searchText}
                  onChange={(e) => {
                    setSearchText(e.target.value);
                    setOffset(0);
                  }}
                  placeholder="Search TKT-000001, subject, or customer..."
                  className="w-full rounded-lg border border-line bg-canvas pl-8 pr-3 py-1.5 text-xs text-ink"
                />
              </div>

              <div className="flex items-center gap-1 text-xs text-ink-muted">
                <Filter className="h-3.5 w-3.5" />
              </div>

              <select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setOffset(0);
                }}
                className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink"
              >
                <option value="">All Statuses</option>
                {(filtersMeta?.statuses ?? []).map((st) => (
                  <option key={st} value={st}>
                    {st.replace("_", " ")}
                  </option>
                ))}
              </select>

              <select
                aria-label="Filter by priority"
                value={priorityFilter}
                onChange={(e) => {
                  setPriorityFilter(e.target.value);
                  setOffset(0);
                }}
                className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink"
              >
                <option value="">All Priorities</option>
                {(filtersMeta?.priorities ?? []).map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>

              <select
                aria-label="Filter by SLA state"
                value={slaStateFilter}
                onChange={(e) => {
                  setSlaStateFilter(e.target.value);
                  setOffset(0);
                }}
                className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink"
              >
                <option value="">All SLA States</option>
                {(filtersMeta?.sla_states ?? []).map((s) => (
                  <option key={s} value={s}>
                    SLA: {s}
                  </option>
                ))}
              </select>

              {filtersMeta && filtersMeta.categories.length > 0 && (
                <select
                  aria-label="Filter by category"
                  value={categoryFilter}
                  onChange={(e) => {
                    setCategoryFilter(e.target.value);
                    setOffset(0);
                  }}
                  className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink"
                >
                  <option value="">All Categories</option>
                  {filtersMeta.categories.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              )}

              <select
                aria-label="Filter by assignee"
                value={assigneeFilter}
                onChange={(e) => {
                  setAssigneeFilter(e.target.value);
                  setOffset(0);
                }}
                className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink"
              >
                <option value="">Anyone</option>
                <option value="unassigned">Unassigned</option>
                {(filtersMeta?.assignable_agents ?? []).map((ag) => (
                  <option key={ag.id} value={ag.id}>
                    {ag.full_name}
                  </option>
                ))}
              </select>

              <select
                aria-label="Sort tickets"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink"
              >
                <option value="updated_desc">Recently Updated</option>
                <option value="created_desc">Newest First</option>
                <option value="created_asc">Oldest First</option>
              </select>
            </div>
          </div>

          {error && (
            <div role="alert" className="rounded-xl border border-danger/30 bg-danger-soft p-3 text-xs text-danger">
              {error}
            </div>
          )}

          <div className="rounded-2xl border border-line bg-surface shadow-sg-xs overflow-hidden">
            {loading && tickets.length === 0 ? (
              <div className="p-8 text-center text-xs text-ink-muted">Loading support tickets...</div>
            ) : tickets.length === 0 ? (
              <div className="p-8 text-center space-y-2">
                <p className="text-sm font-medium text-ink">No matching tickets</p>
                <p className="text-xs text-ink-muted">
                  Adjust queue or search filters, or create a new tracked ticket.
                </p>
              </div>
            ) : (
              <div className="divide-y divide-line">
                {tickets.map((t) => (
                  <Link
                    key={t.id}
                    href={`/app/tickets/${t.id}`}
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 hover:bg-canvas/70 transition"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-accent">
                          {t.reference_code}
                        </span>
                        <TicketStatusBadge status={t.status} />
                        <TicketPriorityBadge priority={t.priority} />
                        <SlaStateBadge state={t.sla_summary_state} />
                        {t.category && (
                          <span className="rounded bg-elevated px-1.5 py-0.5 text-[10px] text-ink-muted">
                            {t.category}
                          </span>
                        )}
                      </div>
                      <p className="text-sm font-semibold text-ink truncate">{t.subject}</p>
                      <p className="text-xs text-ink-muted">
                        Customer: <span className="text-ink-secondary">{t.customer.display_name}</span>
                        {t.assigned_user ? ` · Assigned: ${t.assigned_user.full_name}` : " · Unassigned"}
                      </p>
                    </div>

                    <div className="shrink-0 text-right space-y-1">
                      <p className="text-xs font-medium text-ink-secondary">
                        {t.next_sla_due_at ? formatRelativeDue(t.next_sla_due_at) : "No active timer"}
                      </p>
                      <p className="text-[11px] font-mono text-ink-muted">
                        Updated {new Date(t.updated_at).toLocaleDateString()}
                      </p>
                    </div>
                  </Link>
                ))}
              </div>
            )}

            {/* Pagination */}
            {total > limit && (
              <div className="flex items-center justify-between border-t border-line bg-canvas px-4 py-2.5 text-xs">
                <span className="text-ink-muted">
                  Showing {offset + 1}–{Math.min(offset + tickets.length, total)} of {total}
                </span>
                <div className="flex items-center gap-2">
                  <ActionButton
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - limit))}
                  >
                    Previous
                  </ActionButton>
                  <ActionButton
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={!hasMore}
                    onClick={() => setOffset(offset + limit)}
                  >
                    Next
                  </ActionButton>
                </div>
              </div>
            )}
          </div>
        </section>
      </div>

      <CreateTicketDialog
        key={createOpen ? "create-open" : "create-closed"}
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        assignableAgents={filtersMeta?.assignable_agents ?? []}
        assignableRoles={filtersMeta?.assignable_roles ?? []}
        onCreated={(detail) => {
          router.push(`/app/tickets/${detail.ticket.id}`);
        }}
      />
    </div>
  );
}
