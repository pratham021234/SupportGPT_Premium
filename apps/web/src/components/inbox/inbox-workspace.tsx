"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, ArrowLeft, Inbox } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { ActionButton as Button } from "@/components/ui/button";
import { useInboxRealtime } from "@/hooks/use-inbox-realtime";
import { apiClient, ApiClientError } from "@/lib/api-client";
import { hasAnyOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";
import type {
  ConversationCreatePayload,
  ConversationDetailResponse,
  ConversationFiltersMetadataResponse,
  ConversationPriority,
  ConversationQueueCount,
  ConversationSummary,
  InboxQueueKey,
  InboxRealtimeEventPayload,
  ResolutionType,
} from "@/types/inbox";
import { AiAssistantPanel } from "./ai-assistant-panel";
import { ConversationActionsPanel } from "./conversation-actions-panel";
import { CreateConversationDialog } from "./create-conversation-dialog";
import { InboxConversationList } from "./inbox-conversation-list";
import { InboxQueuesSidebar } from "./inbox-queues-sidebar";
import { MessageComposer, type MessageComposerHandle } from "./message-composer";
import { MessageTimeline } from "./message-timeline";

const VALID_QUEUES = new Set<InboxQueueKey>([
  "all",
  "unassigned",
  "assigned_to_me",
  "open",
  "pending",
  "resolved",
  "closed",
  "high_priority",
  "escalated",
  "ai_handled",
]);

export function InboxWorkspace() {
  const { user } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();

  const initialQueueParam = searchParams.get("queue");
  const initialQueue: InboxQueueKey =
    initialQueueParam && VALID_QUEUES.has(initialQueueParam as InboxQueueKey)
      ? (initialQueueParam as InboxQueueKey)
      : "all";
  const initialConvParam = searchParams.get("conversationId");

  const activeOrg = user?.current_organization ?? user?.memberships?.[0] ?? null;
  const activeOrgId = activeOrg?.id ?? null;
  const canReadInbox = hasAnyOrgPermission(user, [
    "conversations.read",
    "conversations.read_all",
    "conversations.read_assigned",
  ]);
  const canCreateConversation = hasAnyOrgPermission(user, ["conversations.create"]);

  const [queue, setQueue] = useState<InboxQueueKey>(initialQueue);
  const [priorityFilter, setPriorityFilter] = useState("");
  const [channelFilter, setChannelFilter] = useState("");
  const [tagFilter, setTagFilter] = useState("");
  const [assigneeFilter, setAssigneeFilter] = useState("");
  const [dateFromFilter, setDateFromFilter] = useState("");
  const [dateToFilter, setDateToFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [sortBy, setSortBy] = useState("last_activity_desc");
  const composerRef = useRef<MessageComposerHandle | null>(null);

  const [queues, setQueues] = useState<ConversationQueueCount[]>([]);
  const [filtersMeta, setFiltersMeta] = useState<ConversationFiltersMetadataResponse | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [listLoading, setListLoading] = useState(canReadInbox);
  const [listError, setListError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(initialConvParam);
  const [detail, setDetail] = useState<ConversationDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [loadingOlderMessages, setLoadingOlderMessages] = useState(false);

  const activeDetail =
    selectedId && detail?.conversation.id === selectedId ? detail : null;

  const [mobileShowDetail, setMobileShowDetail] = useState(Boolean(initialConvParam));
  const [createDialogOpen, setCreateDialogOpen] = useState(false);

  const loadMetadata = useCallback(async (signal?: AbortSignal) => {
    try {
      const [qRes, fRes] = await Promise.all([
        apiClient.fetchConversationQueues(signal),
        apiClient.fetchConversationFilters(signal),
      ]);
      setQueues(qRes.queues);
      setFiltersMeta(fRes);
    } catch {
      // Metadata failure surfaces on list fetch if API is unreachable.
    }
  }, []);

  const loadConversations = useCallback(
    async (offset = 0, append = false, signal?: AbortSignal) => {
      if (!append) setListLoading(true);
      setListError(null);
      try {
        const res = await apiClient.fetchConversations(
          {
            queue,
            priority: priorityFilter || undefined,
            channel: channelFilter || undefined,
            tag_id: tagFilter || undefined,
            assigned_to: assigneeFilter || undefined,
            date_from: dateFromFilter ? `${dateFromFilter}T00:00:00Z` : undefined,
            date_to: dateToFilter ? `${dateToFilter}T23:59:59Z` : undefined,
            search: searchQuery.trim() || undefined,
            sort: sortBy,
            limit: 25,
            offset,
          },
          signal,
        );
        setConversations((prev) => (append ? [...prev, ...res.items] : res.items));
        setTotal(res.total);
        setHasMore(res.has_more);
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return;
        setListError(err instanceof Error ? err.message : "Unable to load inbox conversations.");
      } finally {
        setListLoading(false);
      }
    },
    [
      queue,
      priorityFilter,
      channelFilter,
      tagFilter,
      assigneeFilter,
      dateFromFilter,
      dateToFilter,
      searchQuery,
      sortBy,
    ],
  );

  const loadConversationDetail = useCallback(async (conversationId: string, signal?: AbortSignal) => {
    setDetailLoading(true);
    setDetailError(null);
    try {
      const res = await apiClient.fetchConversationDetail(conversationId, signal);
      setDetail(res);
      setConversations((prev) =>
        prev.map((item) => (item.id === res.conversation.id ? res.conversation : item)),
      );
    } catch (err) {
      if ((err as Error)?.name === "AbortError") return;
      if (err instanceof ApiClientError && err.status === 404) {
        setDetail(null);
        setDetailError("Conversation is unavailable or outside your access scope.");
      } else {
        setDetailError(err instanceof Error ? err.message : "Failed to load conversation.");
      }
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!canReadInbox) {
      return;
    }
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      void loadMetadata(ctrl.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [canReadInbox, activeOrgId, loadMetadata]);

  useEffect(() => {
    if (!canReadInbox) return;
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      void loadConversations(0, false, ctrl.signal);
    }, 150);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [canReadInbox, activeOrgId, loadConversations]);

  useEffect(() => {
    if (!canReadInbox || !selectedId) {
      return;
    }
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      void loadConversationDetail(selectedId, ctrl.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [canReadInbox, selectedId, activeOrgId, loadConversationDetail]);

  const refreshAll = useCallback(() => {
    void loadMetadata();
    void loadConversations(0, false);
    if (selectedId) {
      void loadConversationDetail(selectedId);
    }
  }, [loadMetadata, loadConversations, loadConversationDetail, selectedId]);

  const handleRealtimeEvent = useCallback(
    (event: InboxRealtimeEventPayload) => {
      void loadMetadata();
      void loadConversations(0, false);
      if (event.conversation_id && event.conversation_id === selectedId) {
        void loadConversationDetail(selectedId);
      }
    },
    [loadMetadata, loadConversations, loadConversationDetail, selectedId],
  );

  const realtime = useInboxRealtime({
    organizationId: activeOrgId,
    enabled: Boolean(canReadInbox && activeOrgId),
    onEvent: handleRealtimeEvent,
    onPollRefresh: refreshAll,
  });

  const handleSelectConversation = (conversationId: string) => {
    setSelectedId(conversationId);
    setMobileShowDetail(true);
    composerRef.current?.resetComposer();
    const params = new URLSearchParams(searchParams.toString());
    params.set("conversationId", conversationId);
    params.set("queue", queue);
    router.replace(`/app/inbox?${params.toString()}`, { scroll: false });
  };

  const applyDetailMutation = async (fn: () => Promise<ConversationDetailResponse>) => {
    const updated = await fn();
    setDetail(updated);
    void loadMetadata();
    void loadConversations(0, false);
  };

  const handleSendMessage = async (payload: {
    mode: "reply" | "internal_note";
    body: string;
    idempotencyKey: string;
    sourceAiDraftId?: string | null;
  }) => {
    if (!selectedId) return;
    if (payload.mode === "internal_note") {
      await apiClient.addConversationInternalNote(selectedId, {
        body: payload.body,
        idempotency_key: payload.idempotencyKey,
      });
    } else {
      await apiClient.sendConversationReply(selectedId, {
        body: payload.body,
        idempotency_key: payload.idempotencyKey,
        source_ai_draft_id: payload.sourceAiDraftId ?? null,
      });
    }
    await loadConversationDetail(selectedId);
    void loadMetadata();
    void loadConversations(0, false);
  };

  const handleLoadOlderMessages = async () => {
    if (!detail || !selectedId || loadingOlderMessages) return;
    setLoadingOlderMessages(true);
    try {
      const older = await apiClient.fetchConversationMessages(selectedId, {
        limit: 50,
        offset: detail.messages.length,
      });
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              messages: [...older.items, ...prev.messages],
              messages_has_more: older.has_more,
            }
          : prev,
      );
    } finally {
      setLoadingOlderMessages(false);
    }
  };

  const handleCreateConversation = async (payload: ConversationCreatePayload) => {
    const created = await apiClient.createConversation(payload);
    setSelectedId(created.conversation.id);
    setDetail(created);
    setMobileShowDetail(true);
    void loadMetadata();
    void loadConversations(0, false);
  };

  if (!canReadInbox) {
    return (
      <div className="rounded-2xl border border-line bg-surface p-8 text-center">
        <Inbox className="mx-auto h-8 w-8 text-ink-muted" />
        <h1 className="mt-3 text-base font-semibold text-ink">Support Inbox Restricted</h1>
        <p className="mt-1 text-xs text-ink-muted">
          Your active role does not grant `conversations.read`, `conversations.read_all`, or
          `conversations.read_assigned`.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col rounded-2xl border border-line bg-surface shadow-sg-sm overflow-hidden min-h-[calc(100vh-11rem)]">
      {listError && (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 border-b border-danger/30 bg-danger-soft px-4 py-2.5 text-xs text-danger"
        >
          <span className="inline-flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{listError}</span>
          </span>
          <Button type="button" variant="outline" size="sm" onClick={refreshAll}>
            Retry
          </Button>
        </div>
      )}

      <div className="flex flex-1 flex-col lg:flex-row min-h-0">
        {/* Column 1: Queues & Filters */}
        <div className={mobileShowDetail ? "hidden lg:flex" : "flex flex-col lg:flex-row"}>
          <InboxQueuesSidebar
            queues={queues}
            selectedQueue={queue}
            onSelectQueue={(q) => {
              setQueue(q);
              setMobileShowDetail(false);
            }}
            filtersMeta={filtersMeta}
            selectedPriority={priorityFilter}
            onSelectPriority={setPriorityFilter}
            selectedChannel={channelFilter}
            onSelectChannel={setChannelFilter}
            selectedTagId={tagFilter}
            onSelectTagId={setTagFilter}
            selectedAssignee={assigneeFilter}
            onSelectAssignee={setAssigneeFilter}
            selectedDateFrom={dateFromFilter}
            onSelectDateFrom={setDateFromFilter}
            selectedDateTo={dateToFilter}
            onSelectDateTo={setDateToFilter}
            onClearFilters={() => {
              setPriorityFilter("");
              setChannelFilter("");
              setTagFilter("");
              setAssigneeFilter("");
              setDateFromFilter("");
              setDateToFilter("");
            }}
            realtimeMode={realtime.mode}
            realtimeDetail={realtime.statusDetail}
            onManualRefresh={refreshAll}
          />
        </div>

        {/* Column 2: Conversation List */}
        <div className={mobileShowDetail ? "hidden lg:flex" : "flex flex-1 lg:flex-initial"}>
          <InboxConversationList
            conversations={conversations}
            total={total}
            hasMore={hasMore}
            loading={listLoading}
            selectedId={selectedId}
            searchQuery={searchQuery}
            onSearchChange={setSearchQuery}
            sortBy={sortBy}
            onSortChange={setSortBy}
            canCreate={canCreateConversation}
            onSelectConversation={handleSelectConversation}
            onOpenCreate={() => setCreateDialogOpen(true)}
            onLoadMore={() => void loadConversations(conversations.length, true)}
          />
        </div>

        {/* Column 3: Active Conversation Workspace + Actions */}
        <main
          aria-label="Active conversation workspace"
          className={`${
            mobileShowDetail ? "flex" : "hidden lg:flex"
          } flex-1 flex-col bg-canvas min-w-0`}
        >
          {!selectedId ? (
            <div className="flex flex-1 flex-col items-center justify-center p-8 text-center">
              <div className="rounded-2xl border border-line bg-surface p-4 shadow-sg-xs">
                <Inbox className="h-8 w-8 text-accent" />
              </div>
              <h2 className="mt-4 text-base font-semibold text-ink">Select a conversation</h2>
              <p className="mt-1 max-w-sm text-xs text-ink-muted">
                Choose a thread from the inbox list to inspect the full timeline, collaborate via
                internal notes, manage assignments, or resolve the request.
              </p>
            </div>
          ) : detailLoading && !activeDetail ? (
            <div className="flex flex-1 items-center justify-center p-8 text-xs text-ink-muted">
              Loading conversation workspace...
            </div>
          ) : detailError && !activeDetail ? (
            <div className="flex flex-1 flex-col items-center justify-center gap-3 p-8 text-center">
              <p className="text-sm font-medium text-danger">{detailError}</p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void loadConversationDetail(selectedId)}
              >
                Retry
              </Button>
            </div>
          ) : activeDetail ? (
            <div className="flex flex-1 flex-col xl:flex-row min-h-0">
              {/* Thread + Composer */}
              <div className="flex flex-1 flex-col min-w-0 min-h-0">
                <header className="flex items-center justify-between gap-3 border-b border-line bg-surface px-4 py-3">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <button
                      type="button"
                      onClick={() => setMobileShowDetail(false)}
                      aria-label="Back to conversation list"
                      className="lg:hidden rounded-lg border border-line p-1.5 text-ink-secondary hover:bg-elevated"
                    >
                      <ArrowLeft className="h-4 w-4" />
                    </button>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-ink-muted">
                          {activeDetail.conversation.reference_code}
                        </span>
                        <span className="rounded bg-elevated px-1.5 py-0.5 text-[10px] font-medium text-ink-secondary">
                          {activeDetail.conversation.channel}
                        </span>
                        {activeDetail.conversation.is_escalated && (
                          <span className="rounded bg-danger-soft px-1.5 py-0.5 text-[10px] font-semibold text-danger">
                            Escalated
                          </span>
                        )}
                      </div>
                      <h2 className="truncate text-sm font-semibold text-ink">
                        {activeDetail.conversation.subject ||
                          `Conversation with ${activeDetail.conversation.customer.display_name}`}
                      </h2>
                    </div>
                  </div>
                </header>

                <MessageTimeline
                  messages={activeDetail.messages}
                  hasMore={activeDetail.messages_has_more}
                  onLoadOlder={() => void handleLoadOlderMessages()}
                  loadingOlder={loadingOlderMessages}
                />

                <AiAssistantPanel
                  conversationId={activeDetail.conversation.id}
                  canSuggest={Boolean(activeDetail.permissions.can_ai_suggest)}
                  canViewCitations={Boolean(activeDetail.permissions.can_view_ai_citations)}
                  canReply={activeDetail.permissions.can_reply}
                  isThreadClosedOrResolved={
                    activeDetail.conversation.status === "resolved" ||
                    activeDetail.conversation.status === "closed"
                  }
                  onInsertIntoComposer={(text, draftId) => {
                    composerRef.current?.insertAiDraft(text, draftId);
                  }}
                />

                <MessageComposer
                  key={`${activeDetail.conversation.id}-${activeDetail.permissions.can_reply ? "r" : "ro"}`}
                  ref={composerRef}
                  canReply={activeDetail.permissions.can_reply}
                  canInternalNote={activeDetail.permissions.can_internal_note}
                  isResolved={
                    activeDetail.conversation.status === "resolved" ||
                    activeDetail.conversation.status === "closed"
                  }
                  onSendMessage={handleSendMessage}
                />
              </div>

              {/* Right Details / Lifecycle Rail */}
              <ConversationActionsPanel
                conversation={activeDetail.conversation}
                permissions={activeDetail.permissions}
                assignmentHistory={activeDetail.assignment_history}
                filtersMeta={filtersMeta}
                onUpdateStatusOrPriority={(patch: {
                  status?: "open" | "pending";
                  priority?: ConversationPriority;
                }) =>
                  applyDetailMutation(() =>
                    apiClient.updateConversation(activeDetail.conversation.id, {
                      ...patch,
                      expected_version: activeDetail.conversation.version,
                    }),
                  )
                }
                onResolve={(resolutionType: ResolutionType, note?: string) =>
                  applyDetailMutation(() =>
                    apiClient.resolveConversation(activeDetail.conversation.id, {
                      resolution_type: resolutionType,
                      resolution_note: note ?? null,
                      expected_version: activeDetail.conversation.version,
                    }),
                  )
                }
                onCloseConversation={(reason?: string) =>
                  applyDetailMutation(() =>
                    apiClient.closeConversation(activeDetail.conversation.id, {
                      reason: reason ?? null,
                      expected_version: activeDetail.conversation.version,
                    }),
                  )
                }
                onReopen={(reason?: string) =>
                  applyDetailMutation(() =>
                    apiClient.reopenConversation(activeDetail.conversation.id, {
                      reason: reason ?? null,
                      expected_version: activeDetail.conversation.version,
                    }),
                  )
                }
                onTicketLinked={() => {
                  if (selectedId) {
                    void loadConversationDetail(selectedId);
                  }
                }}
                onAssign={(payload) =>
                  applyDetailMutation(() =>
                    apiClient.assignConversation(activeDetail.conversation.id, {
                      ...payload,
                      expected_version: activeDetail.conversation.version,
                    }),
                  )
                }
                onUnassign={() =>
                  applyDetailMutation(() =>
                    apiClient.unassignConversation(activeDetail.conversation.id, {
                      unassign_user: true,
                      unassign_team: false,
                      expected_version: activeDetail.conversation.version,
                    }),
                  )
                }
                onEscalate={(payload) =>
                  applyDetailMutation(() =>
                    apiClient.escalateConversation(activeDetail.conversation.id, {
                      ...payload,
                      expected_version: activeDetail.conversation.version,
                    }),
                  )
                }
                onApplyTag={(tagId) =>
                  applyDetailMutation(() =>
                    apiClient.applyConversationTags(activeDetail.conversation.id, [tagId]),
                  )
                }
                onRemoveTag={(tagId) =>
                  applyDetailMutation(() =>
                    apiClient.removeConversationTag(activeDetail.conversation.id, tagId),
                  )
                }
                onCreateTag={async (tagPayload) => {
                  const createdTag = await apiClient.createConversationTag(tagPayload);
                  await applyDetailMutation(() =>
                    apiClient.applyConversationTags(activeDetail.conversation.id, [createdTag.id]),
                  );
                }}
              />
            </div>
          ) : null}
        </main>
      </div>

      <CreateConversationDialog
        open={createDialogOpen}
        filtersMeta={filtersMeta}
        onClose={() => setCreateDialogOpen(false)}
        onCreate={handleCreateConversation}
      />
    </div>
  );
}
