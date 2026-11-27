"use client";

import { useEffect, useRef, useState } from "react";
import { apiClient, getActiveOrganizationId } from "@/lib/api-client";
import { env } from "@/lib/env";
import type { InboxRealtimeEventPayload, RealtimeStatusResponse } from "@/types/inbox";

export type RealtimeConnectionMode =
  | "connecting"
  | "sse_redis"
  | "sse_in_memory"
  | "polling_fallback";

interface UseInboxRealtimeOptions {
  organizationId?: string | null;
  enabled?: boolean;
  onEvent: (event: InboxRealtimeEventPayload) => void;
  onPollRefresh: () => void;
}

const STREAM_EVENT_TYPES = [
  "conversation.created",
  "message.created",
  "conversation.assigned",
  "conversation.status_changed",
  "conversation.priority_changed",
  "conversation.escalated",
  "conversation.tags_updated",
  "conversation.read",
  "conversation.ticket_linked",
  "conversation.ticket_updated",
  "customer.updated",
] as const;

export function useInboxRealtime({
  organizationId,
  enabled = true,
  onEvent,
  onPollRefresh,
}: UseInboxRealtimeOptions) {
  const [mode, setMode] = useState<RealtimeConnectionMode>("connecting");
  const [statusDetail, setStatusDetail] = useState<string>("Connecting to real-time updates...");

  const onEventRef = useRef(onEvent);
  const onPollRef = useRef(onPollRefresh);

  useEffect(() => {
    onEventRef.current = onEvent;
    onPollRef.current = onPollRefresh;
  }, [onEvent, onPollRefresh]);

  useEffect(() => {
    if (!enabled) return;

    let cancelled = false;
    let source: EventSource | null = null;
    let pollTimer: number | null = null;
    const abortCtrl = new AbortController();

    const startPolling = (reason: string) => {
      if (cancelled) return;
      setMode("polling_fallback");
      setStatusDetail(reason);
      if (pollTimer === null) {
        pollTimer = window.setInterval(() => {
          onPollRef.current();
        }, 15000);
      }
    };

    const connect = async () => {
      await Promise.resolve();
      if (cancelled) return;

      const orgId = organizationId || getActiveOrganizationId();
      if (!orgId) {
        startPolling("Waiting for active workspace; periodic refresh active.");
        return;
      }

      setMode("connecting");
      let statusInfo: RealtimeStatusResponse | null = null;
      try {
        statusInfo = await apiClient.fetchRealtimeStatus(orgId, abortCtrl.signal);
      } catch {
        if (!cancelled) {
          startPolling("Real-time status unavailable; polling every 15s.");
        }
        return;
      }

      if (cancelled) return;
      if (typeof window === "undefined" || typeof window.EventSource === "undefined") {
        startPolling("Browser EventSource unavailable; polling every 15s.");
        return;
      }

      const baseUrl = env.NEXT_PUBLIC_API_BASE_URL.replace(/\/$/, "");
      const streamUrl = `${baseUrl}/api/v1/realtime/inbox/events?organization_id=${encodeURIComponent(orgId)}`;

      try {
        source = new window.EventSource(streamUrl, { withCredentials: true });
      } catch {
        startPolling("SSE stream blocked; polling every 15s.");
        return;
      }

      source.addEventListener("connected", () => {
        if (cancelled) return;
        if (pollTimer !== null) {
          window.clearInterval(pollTimer);
          pollTimer = null;
        }
        const transport = statusInfo?.transport ?? "sse_in_memory";
        if (transport === "sse_redis_pubsub") {
          setMode("sse_redis");
          setStatusDetail("Live SSE (Redis Pub/Sub)");
        } else {
          setMode("sse_in_memory");
          setStatusDetail("Live SSE (Single-node memory)");
        }
      });

      const handleEvent = (raw: MessageEvent) => {
        if (cancelled || !raw.data) return;
        try {
          const parsed = JSON.parse(String(raw.data)) as InboxRealtimeEventPayload;
          onEventRef.current(parsed);
        } catch {
          // Ignore malformed event payloads safely.
        }
      };

      for (const evtName of STREAM_EVENT_TYPES) {
        source.addEventListener(evtName, handleEvent as EventListener);
      }

      source.onerror = () => {
        if (cancelled) return;
        startPolling("SSE reconnecting — polling every 15s fallback active.");
      };
    };

    void connect();

    return () => {
      cancelled = true;
      abortCtrl.abort();
      if (source) {
        source.close();
        source = null;
      }
      if (pollTimer !== null) {
        window.clearInterval(pollTimer);
        pollTimer = null;
      }
    };
  }, [organizationId, enabled]);

  return {
    mode,
    statusDetail,
    isLive: mode === "sse_redis" || mode === "sse_in_memory",
  };
}
