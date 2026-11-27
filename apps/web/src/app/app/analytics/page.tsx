import type { Metadata } from "next";
import { Suspense } from "react";
import { AnalyticsView } from "@/components/analytics/analytics-view";
import { AppShell } from "@/components/shell/app-shell";

export const metadata: Metadata = {
  title: "Enterprise Analytics & Reporting | SupportGPT",
  description:
    "Operational intelligence across conversations, response speeds, SLAs, agent productivity, tickets, AI, and knowledge retrieval.",
};

export default function AnalyticsPage() {
  return (
    <AppShell>
      <Suspense fallback={<div className="p-6 text-xs text-slate-500">Loading analytics...</div>}>
        <AnalyticsView />
      </Suspense>
    </AppShell>
  );
}
