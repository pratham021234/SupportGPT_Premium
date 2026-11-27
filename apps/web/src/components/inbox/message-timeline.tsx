"use client";

import React from "react";
import { Bot, Lock, ShieldAlert, User, UserCheck } from "lucide-react";
import { ActionButton } from "@/components/ui/button";
import type { ConversationMessageItem } from "@/types/inbox";

interface MessageTimelineProps {
  messages: ConversationMessageItem[];
  hasMore: boolean;
  onLoadOlder?: () => void;
  loadingOlder?: boolean;
}

function formatTimestamp(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function MessageTimeline({
  messages,
  hasMore,
  onLoadOlder,
  loadingOlder = false,
}: MessageTimelineProps) {
  if (messages.length === 0) {
    return (
      <div className="flex-1 flex items-center justify-center p-8 text-xs text-ink-muted">
        No messages in this conversation yet.
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4">
      {hasMore && onLoadOlder && (
        <div className="flex justify-center">
          <ActionButton type="button" variant="outline" size="sm" onClick={onLoadOlder} disabled={loadingOlder}>
            {loadingOlder ? "Loading history..." : "Load older messages"}
          </ActionButton>
        </div>
      )}

      {messages.map((msg) => {
        if (msg.sender_type === "system") {
          return (
            <div key={msg.id} className="flex items-center justify-center gap-2 py-1">
              <div className="h-px flex-1 bg-line" />
              <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3 py-1 text-[11px] text-ink-muted">
                <ShieldAlert className="h-3 w-3" />
                <span>{msg.body}</span>
                <span className="font-mono text-[10px]">
                  · {formatTimestamp(msg.created_at)}
                </span>
              </span>
              <div className="h-px flex-1 bg-line" />
            </div>
          );
        }

        const isInternal = msg.visibility === "internal";
        const isCustomer = msg.sender_type === "customer";
        const isAi = msg.sender_type === "ai";

        const senderLabel = isCustomer
          ? msg.sender_customer_name || "Customer"
          : isAi
            ? "AI Support Assistant"
            : msg.sender_user?.full_name || "Support Agent";

        const wrapperAlign = isCustomer ? "items-start" : "items-end";
        const cardStyle = isInternal
          ? "border-warn/40 bg-warn-soft/75 text-ink"
          : isCustomer
            ? "border-line bg-surface text-ink"
            : isAi
              ? "border-accent/30 bg-accent-soft/45 text-ink"
              : "border-accent/30 bg-accent-soft text-ink";

        return (
          <div key={msg.id} className={`flex flex-col ${wrapperAlign}`}>
            <div className={`max-w-[90%] sm:max-w-[78%] rounded-2xl border p-3.5 shadow-sg-xs ${cardStyle}`}>
              <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <span className="inline-flex items-center gap-1.5 font-semibold text-ink">
                  {isInternal ? (
                    <Lock className="h-3 w-3 text-warn" />
                  ) : isCustomer ? (
                    <User className="h-3 w-3 text-ink-muted" />
                  ) : isAi ? (
                    <Bot className="h-3 w-3 text-accent" />
                  ) : (
                    <UserCheck className="h-3 w-3 text-accent" />
                  )}
                  <span>{senderLabel}</span>
                  {isInternal && (
                    <span className="rounded-full bg-warn/15 px-2 py-0.5 text-[10px] font-semibold text-warn">
                      Internal Note · Team Only
                    </span>
                  )}
                </span>
                <span className="font-mono text-[10px] text-ink-muted">
                  #{msg.message_sequence} · {formatTimestamp(msg.created_at)}
                </span>
              </div>

              <div className="whitespace-pre-wrap text-sm leading-relaxed text-ink">{msg.body}</div>

              {!isInternal && !isCustomer && (
                <div className="mt-2 flex items-center justify-end gap-2 text-[10px] text-ink-muted">
                  <span>Delivery: {msg.delivery_status}</span>
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
