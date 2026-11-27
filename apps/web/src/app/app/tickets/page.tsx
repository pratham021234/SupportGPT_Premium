import { Suspense } from "react";
import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { TicketsWorkspace } from "@/components/tickets/tickets-workspace";

export const metadata: Metadata = {
  title: "Support Tickets | SupportGPT",
  description:
    "Enterprise ticket queues, SLA countdowns, ownership routing, internal notes, and lifecycle tracking.",
};

export default function TicketsPage() {
  return (
    <AppShell>
      <Suspense
        fallback={
          <div className="rounded-2xl border border-line bg-surface p-8 text-center text-xs text-ink-muted">
            Loading Support Tickets...
          </div>
        }
      >
        <TicketsWorkspace />
      </Suspense>
    </AppShell>
  );
}
