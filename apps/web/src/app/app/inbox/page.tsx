import { Suspense } from "react";
import type { Metadata } from "next";
import { InboxWorkspace } from "@/components/inbox/inbox-workspace";
import { AppShell } from "@/components/shell/app-shell";

export const metadata: Metadata = {
  title: "Support Inbox | SupportGPT",
  description:
    "Multi-tenant customer support inbox with conversation queues, internal notes, and real-time updates.",
};

export default function InboxPage() {
  return (
    <AppShell>
      <Suspense
        fallback={
          <div className="rounded-2xl border border-line bg-surface p-8 text-center text-xs text-ink-muted">
            Initializing Support Inbox...
          </div>
        }
      >
        <InboxWorkspace />
      </Suspense>
    </AppShell>
  );
}
