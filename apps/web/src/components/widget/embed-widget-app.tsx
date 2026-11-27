"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  Clock3,
  Headphones,
  Loader2,
  MessageSquarePlus,
  RotateCcw,
  Send,
  Sparkles,
  Ticket,
  UserCheck,
  X,
} from "lucide-react";

import {
  ApiClientError,
  bootstrapPublicWidget,
  buildWidgetEventsUrl,
  closeWidgetConversation,
  createWidgetTicket,
  fetchWidgetConversation,
  fetchWidgetConversations,
  initWidgetSession,
  requestWidgetHandoff,
  sendWidgetMessage,
  startWidgetConversation,
} from "@/lib/api-client";
import type {
  WidgetConversationItem,
  WidgetMessageItem,
  WidgetPublicBootstrap,
} from "@/types/widget";

interface EmbedWidgetAppProps {
  widgetId: string;
  hostOrigin?: string | null;
  previewConfig?: WidgetPublicBootstrap | null;
  onClose?: () => void;
}

function getStorageKey(widgetId: string): string {
  return `supportgpt_widget_session:${widgetId}`;
}

function readStoredSessionToken(widgetId: string): string | null {
  if (typeof window === "undefined" || !widgetId) return null;
  try {
    return window.localStorage.getItem(getStorageKey(widgetId));
  } catch {
    return null;
  }
}

function writeStoredSessionToken(widgetId: string, token: string | null): void {
  if (typeof window === "undefined" || !widgetId) return;
  try {
    if (token) {
      window.localStorage.setItem(getStorageKey(widgetId), token);
    } else {
      window.localStorage.removeItem(getStorageKey(widgetId));
    }
  } catch {
    // Ignore storage access errors in strict privacy browsers
  }
}

function formatMessageTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

export function EmbedWidgetApp({
  widgetId,
  hostOrigin = null,
  previewConfig = null,
  onClose,
}: EmbedWidgetAppProps) {
  const isPreview = Boolean(previewConfig);

  const [bootstrap, setBootstrap] = useState<WidgetPublicBootstrap | null>(previewConfig);
  const [bootLoading, setBootLoading] = useState(!previewConfig);
  const [bootError, setBootError] = useState<string | null>(null);

  const [sessionToken, setSessionToken] = useState<string | null>(null);
  const [conversations, setConversations] = useState<WidgetConversationItem[]>([]);
  const [activeConv, setActiveConv] = useState<WidgetConversationItem | null>(null);

  // Visitor pre-chat fields & composer local state
  const [visitorName, setVisitorName] = useState("");
  const [visitorEmail, setVisitorEmail] = useState("");
  const [draftText, setDraftText] = useState("");
  const [sending, setSending] = useState(false);
  const [handoffBusy, setHandoffBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [retryPayload, setRetryPayload] = useState<string | null>(null);

  // Ticket creation form inside widget
  const [showTicketForm, setShowTicketForm] = useState(false);
  const [ticketSubject, setTicketSubject] = useState("");
  const [ticketDescription, setTicketDescription] = useState("");
  const [ticketSubmitting, setTicketSubmitting] = useState(false);

  // Preview-mode local interactive state
  const [previewMessages, setPreviewMessages] = useState<WidgetMessageItem[]>([]);
  const [previewEscalated, setPreviewEscalated] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  // Keep bootstrap in sync when admin edits settings live preview
  const effectiveConfig = previewConfig ?? bootstrap;

  // Initialize live widget bootstrap & visitor session when NOT in preview mode
  useEffect(() => {
    if (isPreview) {
      return;
    }
    if (!widgetId) {
      return;
    }
    let cancelled = false;
    const ac = new AbortController();

    async function loadRuntime() {
      try {
        const cfg = await bootstrapPublicWidget(widgetId, hostOrigin, ac.signal);
        if (cancelled) return;
        setBootstrap(cfg);
        setBootError(null);

        if (!cfg.enabled) {
          setBootLoading(false);
          return;
        }

        const stored = readStoredSessionToken(widgetId);
        const sess = await initWidgetSession({
          widget_id: widgetId,
          session_token: stored,
          host_origin: hostOrigin,
        });
        if (cancelled) return;
        setSessionToken(sess.session_token);
        writeStoredSessionToken(widgetId, sess.session_token);
        if (sess.visitor.name) setVisitorName(sess.visitor.name);
        if (sess.visitor.email) setVisitorEmail(sess.visitor.email);

        const listResp = await fetchWidgetConversations(sess.session_token, hostOrigin, ac.signal);
        if (cancelled) return;
        setConversations(listResp.items);

        const targetConvId = sess.active_conversation_id ?? listResp.items[0]?.id ?? null;
        if (targetConvId) {
          try {
            const detail = await fetchWidgetConversation(
              sess.session_token,
              targetConvId,
              hostOrigin,
              ac.signal,
            );
            if (!cancelled) {
              setActiveConv(detail);
            }
          } catch {
            // Keep welcome screen cleanly if stored conversation is no longer active
          }
        }
      } catch (err) {
        if (!cancelled && !ac.signal.aborted) {
          setBootError(
            err instanceof ApiClientError
              ? err.message
              : "Support chat could not be loaded right now.",
          );
        }
      } finally {
        if (!cancelled) {
          setBootLoading(false);
        }
      }
    }

    void loadRuntime();
    return () => {
      cancelled = true;
      ac.abort();
    };
  }, [hostOrigin, isPreview, widgetId]);

  // Real-time SSE listener + polling fallback while an active live conversation is open
  const activeConvId = activeConv?.id ?? null;
  const activeConvStatus = activeConv?.status ?? null;

  useEffect(() => {
    if (isPreview || !sessionToken || !activeConvId || activeConvStatus === "closed") {
      return;
    }
    let closed = false;
    let pollTimer: number | null = null;
    let eventSource: EventSource | null = null;

    const refreshConversation = async () => {
      if (closed || !sessionToken || !activeConvId) return;
      try {
        const updated = await fetchWidgetConversation(sessionToken, activeConvId, hostOrigin);
        if (!closed) {
          setActiveConv(updated);
        }
      } catch {
        // Non-fatal refresh failure; next poll or reconnect retries cleanly
      }
    };

    const startPolling = () => {
      if (pollTimer !== null || closed) return;
      pollTimer = window.setInterval(() => {
        void refreshConversation();
      }, 5000);
    };

    if (typeof EventSource !== "undefined") {
      try {
        const url = buildWidgetEventsUrl(activeConvId, sessionToken, hostOrigin);
        eventSource = new EventSource(url);
        eventSource.addEventListener("message.created", () => {
          void refreshConversation();
        });
        eventSource.addEventListener("conversation.escalated", () => {
          void refreshConversation();
        });
        eventSource.addEventListener("conversation.ticket_created", () => {
          void refreshConversation();
        });
        eventSource.addEventListener("conversation.status_changed", () => {
          void refreshConversation();
        });
        eventSource.onerror = () => {
          startPolling();
        };
      } catch {
        startPolling();
      }
    } else {
      startPolling();
    }

    return () => {
      closed = true;
      if (eventSource) {
        eventSource.close();
      }
      if (pollTimer !== null) {
        window.clearInterval(pollTimer);
      }
    };
  }, [activeConvId, activeConvStatus, hostOrigin, isPreview, sessionToken]);

  const displayedMessages = useMemo(
    () => (isPreview ? previewMessages : (activeConv?.messages ?? [])),
    [activeConv?.messages, isPreview, previewMessages],
  );

  useEffect(() => {
    if (messagesEndRef.current && typeof messagesEndRef.current.scrollIntoView === "function") {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [displayedMessages.length, sending]);

  const notifyClose = useCallback(() => {
    if (onClose) {
      onClose();
      return;
    }
    if (
      typeof window !== "undefined" &&
      window.parent &&
      window.parent !== window &&
      hostOrigin &&
      /^https?:\/\//i.test(hostOrigin)
    ) {
      window.parent.postMessage({ type: "supportgpt:close" }, hostOrigin);
    }
  }, [hostOrigin, onClose]);

  const handleSend = useCallback(
    async (overrideText?: string) => {
      const text = (overrideText ?? draftText).trim();
      if (!text || !effectiveConfig) return;
      setActionError(null);

      if (isPreview) {
        const nowIso = new Date().toISOString();
        const custItem: WidgetMessageItem = {
          id: `preview-cust-${Date.now()}`,
          conversation_id: "preview",
          message_sequence: previewMessages.length + 1,
          sender_type: "customer",
          sender_label: visitorName.trim() || "You",
          body: text,
          created_at: nowIso,
          citations: [],
          ai_status: null,
          can_request_human: false,
        };
        const followUp: WidgetMessageItem[] = [custItem];
        if (effectiveConfig.ai_enabled && !previewEscalated) {
          followUp.push({
            id: `preview-ai-${Date.now() + 1}`,
            conversation_id: "preview",
            message_sequence: previewMessages.length + 2,
            sender_type: "ai",
            sender_label: effectiveConfig.display_name,
            body: `Preview response from ${effectiveConfig.display_name}: live visitors receive grounded answers from your selected knowledge collections with source citations.`,
            created_at: nowIso,
            citations: [
              {
                rank: 1,
                title: "Knowledge Base Preview Source",
                source_name: "Help Center Docs",
                section_heading: "Getting Started",
                page_number: 1,
                excerpt: "Grounded documentation excerpt verified against your public collection.",
              },
            ],
            ai_status: "grounded",
            can_request_human: effectiveConfig.human_handoff_enabled,
          });
        }
        setPreviewMessages((prev) => [...prev, ...followUp]);
        setDraftText("");
        return;
      }

      if (!sessionToken) {
        setActionError("Visitor session is still initializing. Please try again.");
        return;
      }

      if (
        !activeConv &&
        effectiveConfig.require_visitor_email &&
        !visitorEmail.trim()
      ) {
        setActionError("Please enter your email address before starting this conversation.");
        return;
      }

      setSending(true);
      setRetryPayload(null);
      try {
        if (!activeConv) {
          const resp = await startWidgetConversation(sessionToken, {
            message: text,
            visitor_name: visitorName.trim() || undefined,
            visitor_email: visitorEmail.trim() || undefined,
            host_origin: hostOrigin,
          });
          setActiveConv(resp.conversation);
          setConversations((prev) => [
            resp.conversation,
            ...prev.filter((c) => c.id !== resp.conversation.id),
          ]);
        } else {
          const clientMsgId = `wmsg_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
          const resp = await sendWidgetMessage(sessionToken, activeConv.id, {
            body: text,
            client_message_id: clientMsgId,
            host_origin: hostOrigin,
          });
          setActiveConv(resp.conversation);
        }
        setDraftText("");
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 401) {
          writeStoredSessionToken(widgetId, null);
          setSessionToken(null);
        }
        setRetryPayload(text);
        setActionError(
          err instanceof ApiClientError
            ? err.message
            : "Failed to send message. Please retry.",
        );
      } finally {
        setSending(false);
      }
    },
    [
      activeConv,
      draftText,
      effectiveConfig,
      hostOrigin,
      isPreview,
      previewEscalated,
      previewMessages.length,
      sessionToken,
      visitorEmail,
      visitorName,
      widgetId,
    ],
  );

  const handleRequestHuman = async () => {
    if (!effectiveConfig?.human_handoff_enabled) return;
    setActionError(null);
    if (isPreview) {
      setPreviewEscalated(true);
      setPreviewMessages((prev) => [
        ...prev,
        {
          id: `preview-sys-${Date.now()}`,
          conversation_id: "preview",
          message_sequence: prev.length + 1,
          sender_type: "system",
          sender_label: "Support Desk",
          body: effectiveConfig.is_online
            ? "Your request has been transferred to a human support specialist."
            : effectiveConfig.offline_message,
          created_at: new Date().toISOString(),
          citations: [],
          ai_status: null,
          can_request_human: false,
        },
      ]);
      return;
    }
    if (!sessionToken || !activeConv) return;
    setHandoffBusy(true);
    try {
      const updated = await requestWidgetHandoff(sessionToken, activeConv.id, {
        visitor_name: visitorName.trim() || undefined,
        visitor_email: visitorEmail.trim() || undefined,
        host_origin: hostOrigin,
      });
      setActiveConv(updated);
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : "Could not request human support right now.",
      );
    } finally {
      setHandoffBusy(false);
    }
  };

  const handleCreateTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sessionToken || !activeConv || !ticketSubject.trim()) return;
    setTicketSubmitting(true);
    setActionError(null);
    try {
      await createWidgetTicket(sessionToken, activeConv.id, {
        subject: ticketSubject.trim(),
        description: ticketDescription.trim() || undefined,
        visitor_name: visitorName.trim() || undefined,
        visitor_email: visitorEmail.trim() || undefined,
        host_origin: hostOrigin,
      });
      const updated = await fetchWidgetConversation(sessionToken, activeConv.id, hostOrigin);
      setActiveConv(updated);
      setShowTicketForm(false);
      setTicketSubject("");
      setTicketDescription("");
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to create support ticket.",
      );
    } finally {
      setTicketSubmitting(false);
    }
  };

  const handleCloseConversation = async () => {
    if (isPreview) {
      setPreviewMessages([]);
      setPreviewEscalated(false);
      return;
    }
    if (!sessionToken || !activeConv) return;
    try {
      const updated = await closeWidgetConversation(sessionToken, activeConv.id, hostOrigin);
      setActiveConv(updated);
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : "Unable to end conversation right now.",
      );
    }
  };

  const handleStartNewConversation = () => {
    setActionError(null);
    setRetryPayload(null);
    setShowTicketForm(false);
    if (isPreview) {
      setPreviewMessages([]);
      setPreviewEscalated(false);
      return;
    }
    setActiveConv(null);
  };

  const handleSelectExistingConversation = async (convId: string) => {
    if (!sessionToken) return;
    setActionError(null);
    try {
      const detail = await fetchWidgetConversation(sessionToken, convId, hostOrigin);
      setActiveConv(detail);
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : "Could not open conversation.",
      );
    }
  };

  if (bootLoading || (!widgetId && !isPreview)) {
    return (
      <div className="flex h-full min-h-[420px] items-center justify-center bg-canvas p-6 text-sm text-ink-secondary">
        <Loader2 className="mr-2 h-4 w-4 animate-spin text-accent" aria-hidden="true" />
        <span>
          {widgetId || isPreview ? "Loading support chat..." : "Missing widget identifier."}
        </span>
      </div>
    );
  }

  if (bootError || !effectiveConfig) {
    return (
      <div className="flex h-full min-h-[420px] flex-col items-center justify-center bg-canvas p-6 text-center">
        <AlertCircle className="h-8 w-8 text-danger" aria-hidden="true" />
        <p className="mt-3 text-sm font-semibold text-ink">Support Chat Unavailable</p>
        <p className="mt-1 text-xs text-ink-secondary">
          {bootError ?? "This widget could not be loaded on this domain."}
        </p>
      </div>
    );
  }

  if (!effectiveConfig.enabled && !isPreview) {
    return (
      <div className="flex h-full min-h-[420px] flex-col items-center justify-center bg-canvas p-6 text-center">
        <Clock3 className="h-8 w-8 text-ink-muted" aria-hidden="true" />
        <p className="mt-3 text-sm font-semibold text-ink">Support Widget Paused</p>
        <p className="mt-1 text-xs text-ink-secondary">{effectiveConfig.offline_message}</p>
      </div>
    );
  }

  const isDark = effectiveConfig.appearance === "dark";
  const shellBg = isDark ? "bg-slate-950 text-slate-100" : "bg-white text-slate-900";
  const panelBg = isDark
    ? "bg-slate-900 border-slate-800 text-slate-100"
    : "bg-slate-50 border-slate-200 text-slate-900";
  const mutedText = isDark ? "text-slate-400" : "text-slate-500";
  const inConversation = isPreview ? previewMessages.length > 0 : activeConv !== null;
  const isEscalated = isPreview ? previewEscalated : Boolean(activeConv?.is_escalated);
  const isClosed = !isPreview && activeConv?.status === "closed";

  return (
    <div
      className={`flex h-full min-h-[480px] flex-col overflow-hidden ${shellBg}`}
      data-testid="embed-widget-app"
    >
      {/* Branded Widget Header */}
      <header
        className="flex shrink-0 items-center justify-between gap-3 px-4 py-3.5 text-white"
        style={{ backgroundColor: effectiveConfig.primary_color }}
      >
        <div className="flex min-w-0 items-center gap-2.5">
          {effectiveConfig.company_logo_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={effectiveConfig.company_logo_url}
              alt={effectiveConfig.brand_name}
              className="h-9 w-9 shrink-0 rounded-full bg-white/95 object-cover"
            />
          ) : (
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white/20 text-sm font-bold text-white">
              {effectiveConfig.assistant_avatar_initial}
            </div>
          )}
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold leading-tight">
              {effectiveConfig.brand_name}
            </p>
            <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-white/90">
              <span
                className={`inline-block h-2 w-2 rounded-full ${
                  effectiveConfig.is_online ? "bg-emerald-300" : "bg-amber-300"
                }`}
              />
              <span>{effectiveConfig.is_online ? "Online · Ready to help" : "Offline"}</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1">
          {inConversation && (
            <button
              type="button"
              onClick={handleStartNewConversation}
              title="Start new conversation"
              aria-label="Start new conversation"
              className="rounded-lg p-1.5 text-white/85 transition hover:bg-white/15 hover:text-white"
            >
              <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
          <button
            type="button"
            onClick={notifyClose}
            aria-label="Close support widget"
            className="rounded-lg p-1.5 text-white/85 transition hover:bg-white/15 hover:text-white"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </header>

      {/* Offline / Business Hours / Escalation Banners */}
      {!effectiveConfig.is_online && (
        <div
          className={`flex items-start gap-2 border-b px-4 py-2 text-xs ${
            isDark
              ? "border-amber-800/60 bg-amber-950/60 text-amber-200"
              : "border-amber-200 bg-amber-50 text-amber-900"
          }`}
        >
          <Clock3 className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-medium">{effectiveConfig.offline_message}</p>
            {effectiveConfig.business_hours_note && (
              <p className="mt-0.5 text-[11px] opacity-80">
                {effectiveConfig.business_hours_note}
              </p>
            )}
          </div>
        </div>
      )}

      {inConversation && isEscalated && !isClosed && (
        <div
          className={`flex items-center justify-between gap-2 border-b px-4 py-2 text-xs ${
            isDark
              ? "border-emerald-800/60 bg-emerald-950/50 text-emerald-200"
              : "border-emerald-200 bg-emerald-50 text-emerald-900"
          }`}
        >
          <span className="inline-flex items-center gap-1.5 font-medium">
            <UserCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            {activeConv?.human_participated
              ? "Human support agent active"
              : "Waiting for human support agent"}
          </span>
          {activeConv?.ticket_reference_code && (
            <span className="rounded bg-white/80 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-800">
              {activeConv.ticket_reference_code}
            </span>
          )}
        </div>
      )}

      {/* Body Area: Welcome Screen OR Active Message Thread */}
      <div className="flex-1 overflow-y-auto px-4 py-4">
        {!inConversation ? (
          <div className="space-y-4">
            <div className={`rounded-2xl border p-4 ${panelBg}`}>
              <p className="text-sm font-semibold">{effectiveConfig.greeting_message}</p>
              <p className={`mt-1.5 text-xs leading-relaxed ${mutedText}`}>
                {effectiveConfig.welcome_message}
              </p>
            </div>

            {(effectiveConfig.collect_visitor_name || effectiveConfig.collect_visitor_email) && (
              <div className={`space-y-2.5 rounded-2xl border p-3.5 ${panelBg}`}>
                <p className={`text-[11px] font-semibold uppercase tracking-wide ${mutedText}`}>
                  Your Details
                </p>
                {effectiveConfig.collect_visitor_name && (
                  <input
                    type="text"
                    placeholder="Your name (optional)"
                    value={visitorName}
                    onChange={(e) => setVisitorName(e.target.value)}
                    className={`w-full rounded-xl border px-3 py-2 text-xs outline-none ${
                      isDark
                        ? "border-slate-700 bg-slate-950 text-slate-100"
                        : "border-slate-200 bg-white text-slate-900"
                    }`}
                  />
                )}
                {effectiveConfig.collect_visitor_email && (
                  <input
                    type="email"
                    placeholder={
                      effectiveConfig.require_visitor_email
                        ? "Email address (required)"
                        : "Email address (optional for follow-up)"
                    }
                    value={visitorEmail}
                    onChange={(e) => setVisitorEmail(e.target.value)}
                    className={`w-full rounded-xl border px-3 py-2 text-xs outline-none ${
                      isDark
                        ? "border-slate-700 bg-slate-950 text-slate-100"
                        : "border-slate-200 bg-white text-slate-900"
                    }`}
                  />
                )}
              </div>
            )}

            {effectiveConfig.welcome_suggestions.length > 0 && (
              <div className="space-y-2">
                <p className={`text-[11px] font-semibold uppercase tracking-wide ${mutedText}`}>
                  Quick Questions
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {effectiveConfig.welcome_suggestions.map((suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      onClick={() => void handleSend(suggestion)}
                      className={`rounded-xl border px-3 py-1.5 text-left text-xs transition ${
                        isDark
                          ? "border-slate-700 bg-slate-900 text-slate-200 hover:border-slate-500"
                          : "border-slate-200 bg-white text-slate-800 hover:bg-slate-50"
                      }`}
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {!isPreview && conversations.length > 0 && (
              <div className="space-y-2 pt-1">
                <p className={`text-[11px] font-semibold uppercase tracking-wide ${mutedText}`}>
                  Previous Conversations
                </p>
                <div className="space-y-1.5">
                  {conversations.slice(0, 3).map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => void handleSelectExistingConversation(item.id)}
                      className={`flex w-full items-center justify-between rounded-xl border px-3 py-2 text-left text-xs transition ${panelBg}`}
                    >
                      <span className="truncate font-medium">
                        {item.subject || item.reference_code}
                      </span>
                      <span className={`ml-2 shrink-0 text-[10px] uppercase ${mutedText}`}>
                        {item.status}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-3">
            {displayedMessages.map((msg) => {
              if (msg.sender_type === "system") {
                return (
                  <div
                    key={msg.id}
                    className={`rounded-xl border px-3 py-2 text-center text-[11px] ${panelBg}`}
                  >
                    <p>{msg.body}</p>
                  </div>
                );
              }
              const isCustomer = msg.sender_type === "customer";
              return (
                <div
                  key={msg.id}
                  className={`flex flex-col ${isCustomer ? "items-end" : "items-start"}`}
                >
                  <div className="mb-1 flex items-center gap-1.5 px-1 text-[10px] font-medium">
                    <span className={mutedText}>{msg.sender_label}</span>
                    {msg.sender_type === "ai" && (
                      <span className="inline-flex items-center gap-0.5 rounded bg-emerald-500/15 px-1.5 py-0.5 text-[9px] font-semibold text-emerald-700 dark:text-emerald-300">
                        <Sparkles className="h-2.5 w-2.5" aria-hidden="true" />
                        AI
                      </span>
                    )}
                    {msg.sender_type === "agent" && (
                      <span className="rounded bg-blue-500/15 px-1.5 py-0.5 text-[9px] font-semibold text-blue-700 dark:text-blue-300">
                        Agent
                      </span>
                    )}
                    <span className={mutedText}>{formatMessageTime(msg.created_at)}</span>
                  </div>

                  <div
                    className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed whitespace-pre-wrap ${
                      isCustomer
                        ? "rounded-tr-sm text-white"
                        : isDark
                          ? "rounded-tl-sm border border-slate-800 bg-slate-900 text-slate-100"
                          : "rounded-tl-sm border border-slate-200 bg-slate-50 text-slate-900"
                    }`}
                    style={
                      isCustomer ? { backgroundColor: effectiveConfig.primary_color } : undefined
                    }
                  >
                    <p>{msg.body}</p>

                    {msg.citations && msg.citations.length > 0 && (
                      <div
                        className={`mt-2.5 space-y-1.5 border-t pt-2 ${
                          isDark ? "border-slate-800" : "border-slate-200"
                        }`}
                      >
                        <p className={`flex items-center gap-1 text-[10px] font-semibold ${mutedText}`}>
                          <BookOpen className="h-3 w-3" aria-hidden="true" />
                          Sources
                        </p>
                        {msg.citations.map((cit) => (
                          <div
                            key={`${msg.id}-cit-${cit.rank}`}
                            className={`rounded-lg px-2 py-1 text-[10px] ${
                              isDark ? "bg-slate-950/80" : "bg-white"
                            }`}
                          >
                            <p className="font-semibold">
                              [{cit.rank}] {cit.title}
                              {cit.section_heading ? ` · ${cit.section_heading}` : ""}
                              {cit.page_number ? ` (p.${cit.page_number})` : ""}
                            </p>
                            {cit.excerpt && (
                              <p className={`mt-0.5 line-clamp-2 ${mutedText}`}>{cit.excerpt}</p>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}

            {sending && (
              <div className="flex items-center gap-2 text-xs text-ink-secondary">
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                <span>{effectiveConfig.display_name} is typing...</span>
              </div>
            )}

            {showTicketForm && !isPreview && !isClosed && (
              <form
                onSubmit={(e) => void handleCreateTicket(e)}
                className={`space-y-2 rounded-2xl border p-3 ${panelBg}`}
              >
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold">Create Support Ticket</p>
                  <button
                    type="button"
                    onClick={() => setShowTicketForm(false)}
                    className={`text-[11px] ${mutedText}`}
                  >
                    Cancel
                  </button>
                </div>
                <input
                  type="text"
                  required
                  minLength={3}
                  maxLength={160}
                  placeholder="Short issue summary"
                  value={ticketSubject}
                  onChange={(e) => setTicketSubject(e.target.value)}
                  className={`w-full rounded-lg border px-2.5 py-1.5 text-xs ${
                    isDark
                      ? "border-slate-700 bg-slate-950 text-slate-100"
                      : "border-slate-200 bg-white text-slate-900"
                  }`}
                />
                <textarea
                  rows={2}
                  maxLength={2000}
                  placeholder="Additional details for our team (optional)"
                  value={ticketDescription}
                  onChange={(e) => setTicketDescription(e.target.value)}
                  className={`w-full rounded-lg border px-2.5 py-1.5 text-xs ${
                    isDark
                      ? "border-slate-700 bg-slate-950 text-slate-100"
                      : "border-slate-200 bg-white text-slate-900"
                  }`}
                />
                <button
                  type="submit"
                  disabled={ticketSubmitting}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-60"
                  style={{ backgroundColor: effectiveConfig.primary_color }}
                >
                  {ticketSubmitting && <Loader2 className="h-3 w-3 animate-spin" />}
                  <span>Submit Support Ticket</span>
                </button>
              </form>
            )}

            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* Inline Action Error & Retry Bar */}
      {actionError && (
        <div
          role="alert"
          className="flex items-center justify-between gap-2 border-t border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700"
        >
          <span className="flex items-center gap-1.5">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{actionError}</span>
          </span>
          {retryPayload && (
            <button
              type="button"
              onClick={() => void handleSend(retryPayload)}
              className="inline-flex shrink-0 items-center gap-1 font-semibold underline"
            >
              <RotateCcw className="h-3 w-3" />
              Retry
            </button>
          )}
        </div>
      )}

      {/* Quick Actions Bar (Handoff, Ticket, End Chat) */}
      {inConversation && !isClosed && (
        <div
          className={`flex flex-wrap items-center justify-between gap-2 border-t px-3.5 py-2 ${
            isDark ? "border-slate-800 bg-slate-950" : "border-slate-200 bg-slate-50/70"
          }`}
        >
          <div className="flex items-center gap-2">
            {effectiveConfig.human_handoff_enabled && !isEscalated && (
              <button
                type="button"
                disabled={handoffBusy}
                onClick={() => void handleRequestHuman()}
                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                  isDark
                    ? "border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800"
                    : "border-slate-300 bg-white text-slate-800 hover:bg-slate-100"
                }`}
              >
                <Headphones className="h-3 w-3" aria-hidden="true" />
                <span>Talk to a human</span>
              </button>
            )}
            {effectiveConfig.ticket_escalation_enabled &&
              !isPreview &&
              !activeConv?.ticket_reference_code && (
                <button
                  type="button"
                  onClick={() => setShowTicketForm((prev) => !prev)}
                  className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                    isDark
                      ? "border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800"
                      : "border-slate-300 bg-white text-slate-800 hover:bg-slate-100"
                  }`}
                >
                  <Ticket className="h-3 w-3" aria-hidden="true" />
                  <span>Create ticket</span>
                </button>
              )}
          </div>
          <button
            type="button"
            onClick={() => void handleCloseConversation()}
            className={`text-[11px] font-medium hover:underline ${mutedText}`}
          >
            End chat
          </button>
        </div>
      )}

      {/* Composer OR Closed State Bar */}
      {isClosed ? (
        <div
          className={`flex items-center justify-between border-t px-4 py-3 text-xs ${
            isDark ? "border-slate-800 bg-slate-900" : "border-slate-200 bg-slate-50"
          }`}
        >
          <span className="inline-flex items-center gap-1.5 font-medium">
            <CheckCircle2 className="h-4 w-4 text-emerald-500" aria-hidden="true" />
            Conversation ended
          </span>
          <button
            type="button"
            onClick={handleStartNewConversation}
            className="rounded-lg px-3 py-1.5 text-xs font-semibold text-white"
            style={{ backgroundColor: effectiveConfig.primary_color }}
          >
            Start new chat
          </button>
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleSend();
          }}
          className={`flex shrink-0 items-end gap-2 border-t px-3.5 py-3 ${
            isDark ? "border-slate-800 bg-slate-950" : "border-slate-200 bg-white"
          }`}
        >
          <textarea
            rows={1}
            maxLength={2000}
            aria-label="Write your message"
            placeholder="Ask a question..."
            value={draftText}
            onChange={(e) => setDraftText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void handleSend();
              }
            }}
            className={`max-h-24 flex-1 resize-none rounded-xl border px-3 py-2 text-xs outline-none ${
              isDark
                ? "border-slate-700 bg-slate-900 text-slate-100 placeholder:text-slate-500"
                : "border-slate-200 bg-slate-50 text-slate-900 placeholder:text-slate-400"
            }`}
          />
          <button
            type="submit"
            disabled={sending || !draftText.trim()}
            aria-label="Send message"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-white transition disabled:opacity-45"
            style={{ backgroundColor: effectiveConfig.primary_color }}
          >
            {sending ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Send className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </form>
      )}
    </div>
  );
}
