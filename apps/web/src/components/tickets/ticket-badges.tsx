"use client";

import type { SlaClockState, TicketPriority, TicketStatus } from "@/types/tickets";

const STATUS_STYLE: Record<TicketStatus, string> = {
  new: "bg-accent/10 text-accent border-accent/25",
  open: "bg-sky-500/10 text-sky-600 dark:text-sky-400 border-sky-500/25",
  pending: "bg-warn-soft text-warn border-warn/30",
  on_hold: "bg-slate-500/10 text-ink-secondary border-line",
  resolved: "bg-ok-soft text-ok border-ok/30",
  closed: "bg-elevated text-ink-muted border-line",
};

const PRIORITY_STYLE: Record<TicketPriority, string> = {
  low: "bg-elevated text-ink-muted border-line",
  medium: "bg-sky-500/10 text-sky-600 dark:text-sky-400 border-sky-500/25",
  high: "bg-warn-soft text-warn border-warn/30",
  urgent: "bg-danger-soft text-danger border-danger/30",
};

const SLA_STYLE: Record<string, string> = {
  active: "bg-sky-500/10 text-sky-600 dark:text-sky-400 border-sky-500/25",
  paused: "bg-elevated text-ink-secondary border-line",
  warning: "bg-warn-soft text-warn border-warn/30",
  breached: "bg-danger-soft text-danger border-danger/30",
  met: "bg-ok-soft text-ok border-ok/30",
  cancelled: "bg-elevated text-ink-muted border-line",
  no_policy: "bg-elevated text-ink-muted border-line",
};

export function TicketStatusBadge({ status }: { status: TicketStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize ${STATUS_STYLE[status]}`}
    >
      {status.replace("_", " ")}
    </span>
  );
}

export function TicketPriorityBadge({ priority }: { priority: TicketPriority }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize ${PRIORITY_STYLE[priority]}`}
    >
      {priority}
    </span>
  );
}

export function SlaStateBadge({ state }: { state: SlaClockState | string }) {
  const cls = SLA_STYLE[state] ?? SLA_STYLE.no_policy;
  const label = state === "no_policy" ? "No SLA" : `SLA: ${state}`;
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize ${cls}`}>
      {label}
    </span>
  );
}

export function formatRelativeDue(dueIso: string | null): string {
  if (!dueIso) return "—";
  const target = new Date(dueIso).getTime();
  const diffMs = target - Date.now();
  const absMins = Math.round(Math.abs(diffMs) / 60000);
  const hrs = Math.floor(absMins / 60);
  const mins = absMins % 60;
  const span = hrs > 0 ? `${hrs}h ${mins}m` : `${mins}m`;
  return diffMs >= 0 ? `Due in ${span}` : `Overdue by ${span}`;
}
