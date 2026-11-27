"use client";

import React from "react";
import { AlertTriangle, Plus, Search, User } from "lucide-react";
import { ActionButton } from "@/components/ui/button";
import type { ConversationSummary } from "@/types/inbox";

interface InboxConversationListProps {
  conversations: ConversationSummary[];
  total: number;
  hasMore: boolean;
  loading: boolean;
  selectedId: string | null;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  sortBy: string;
  onSortChange: (s: string) => void;
  canCreate: boolean;
  onSelectConversation: (conversationId: string) => void;
  onOpenCreate: () => void;
  onLoadMore: () => void;
}

const PRIORITY_STYLE: Record<string, string> = {
  urgent: "bg-danger-soft text-danger border-danger/25",
  high: "bg-warn-soft text-warn border-warn/25",
  medium: "bg-accent-soft text-accent border-accent/25",
  low: "bg-elevated text-ink-muted border-line",
};

const STATUS_STYLE: Record<string, string> = {
  open: "bg-ok-soft text-ok",
  pending: "bg-warn-soft text-warn",
  resolved: "bg-elevated text-ink-muted",
  closed: "bg-elevated text-ink-secondary border border-line",
};

function formatShortTime(iso: string | null): string {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "";
  return dt.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function InboxConversationList({
  conversations,
  total,
  hasMore,
  loading,
  selectedId,
  searchQuery,
  onSearchChange,
  sortBy,
  onSortChange,
  canCreate,
  onSelectConversation,
  onOpenCreate,
  onLoadMore,
}: InboxConversationListProps) {
  return (
    <section
      aria-label="Conversation thread list"
      className="flex flex-col border-b lg:border-b-0 lg:border-r border-line bg-canvas lg:w-[360px] xl:w-[400px] shrink-0"
    >
      {/* Header + Search */}
      <div className="flex flex-col gap-2.5 border-b border-line bg-surface p-3.5">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h1 className="text-sm font-semibold text-ink">Support Inbox</h1>
            <p className="text-[11px] text-ink-muted">
              {total} {total === 1 ? "conversation" : "conversations"} in view
            </p>
          </div>
          {canCreate && (
            <ActionButton type="button" size="sm" onClick={onOpenCreate} className="gap-1.5">
              <Plus className="h-3.5 w-3.5" />
              <span>New</span>
            </ActionButton>
          )}
        </div>

        <div className="flex items-center gap-2">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted" />
            <input
              type="search"
              aria-label="Search conversations"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search CONV-0001, subject, customer..."
              className="w-full rounded-lg border border-line bg-canvas py-1.5 pl-8 pr-2.5 text-xs text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
            />
          </div>

          <select
            aria-label="Sort conversations"
            value={sortBy}
            onChange={(e) => onSortChange(e.target.value)}
            className="rounded-lg border border-line bg-canvas px-2 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
          >
            <option value="last_activity_desc">Latest activity</option>
            <option value="last_activity_asc">Oldest activity</option>
            <option value="priority_desc">Highest priority</option>
            <option value="created_desc">Newest created</option>
          </select>
        </div>
      </div>

      {/* Thread Rows */}
      <div className="flex-1 overflow-y-auto divide-y divide-line">
        {loading && conversations.length === 0 ? (
          <div className="p-6 text-center text-xs text-ink-muted">Loading conversations...</div>
        ) : conversations.length === 0 ? (
          <div className="p-8 text-center">
            <p className="text-sm font-medium text-ink">No conversations match this view</p>
            <p className="mt-1 text-xs text-ink-muted">
              Switch queue filters or create a workspace conversation to get started.
            </p>
          </div>
        ) : (
          conversations.map((conv) => {
            const isSelected = conv.id === selectedId;
            const unreadCount = conv.unread_count ?? 0;
            return (
              <button
                key={conv.id}
                type="button"
                onClick={() => onSelectConversation(conv.id)}
                className={`w-full p-3.5 text-left transition ${
                  isSelected
                    ? "bg-accent-soft/60 border-l-2 border-l-accent"
                    : "hover:bg-surface border-l-2 border-l-transparent"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className="font-mono text-[11px] font-semibold text-ink-secondary">
                      {conv.reference_code}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize ${
                        STATUS_STYLE[conv.status] ?? "bg-elevated text-ink-muted"
                      }`}
                    >
                      {conv.status}
                    </span>
                    {conv.is_escalated && (
                      <span
                        title="Escalated"
                        className="inline-flex items-center gap-0.5 rounded-full bg-danger-soft px-1.5 py-0.5 text-[10px] font-semibold text-danger"
                      >
                        <AlertTriangle className="h-2.5 w-2.5" />
                        Esc
                      </span>
                    )}
                    {unreadCount > 0 && (
                      <span
                        aria-label={`${unreadCount} unread`}
                        className="inline-flex items-center justify-center rounded-full bg-accent px-1.5 py-0.5 font-mono text-[10px] font-semibold text-white"
                      >
                        {unreadCount} unread
                      </span>
                    )}
                  </div>
                  <span className="shrink-0 text-[10px] text-ink-muted">
                    {formatShortTime(conv.last_message_at || conv.created_at)}
                  </span>
                </div>

                <div className="mt-1.5 flex items-center justify-between gap-2">
                  <span className="truncate text-xs font-semibold text-ink">
                    {conv.subject || `Thread with ${conv.customer.display_name}`}
                  </span>
                  <span
                    className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-medium capitalize ${
                      PRIORITY_STYLE[conv.priority] ?? ""
                    }`}
                  >
                    {conv.priority}
                  </span>
                </div>

                <p className="mt-1 line-clamp-2 text-xs text-ink-secondary">
                  {conv.last_message_preview || "No messages yet."}
                </p>

                <div className="mt-2 flex flex-wrap items-center justify-between gap-1.5 text-[11px] text-ink-muted">
                  <span className="inline-flex items-center gap-1 truncate max-w-[175px]">
                    <User className="h-3 w-3 shrink-0" />
                    <span className="truncate">{conv.customer.display_name}</span>
                  </span>
                  <span className="truncate font-medium text-ink-secondary">
                    {conv.assigned_user
                      ? conv.assigned_user.full_name
                      : conv.assigned_role
                        ? `Team: ${conv.assigned_role.name}`
                        : "Unassigned"}
                  </span>
                </div>

                {conv.tags.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {conv.tags.slice(0, 3).map((tag) => (
                      <span
                        key={tag.id}
                        className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium bg-surface border border-line text-ink-secondary"
                      >
                        <span
                          className="h-1.5 w-1.5 rounded-full"
                          style={{ backgroundColor: tag.color }}
                        />
                        {tag.name}
                      </span>
                    ))}
                  </div>
                )}
              </button>
            );
          })
        )}

        {hasMore && (
          <div className="p-3 text-center">
            <ActionButton type="button" variant="outline" size="sm" onClick={onLoadMore} disabled={loading}>
              Load more conversations
            </ActionButton>
          </div>
        )}
      </div>
    </section>
  );
}
