import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { KnowledgeOverviewView } from "@/components/knowledge/knowledge-overview-view";

export const metadata: Metadata = {
  title: "Knowledge Overview | SupportGPT",
  description:
    "Knowledge ingestion readiness, indexed documents, active chunks, and retrieval diagnostics.",
};

export default function KnowledgeOverviewPage() {
  return (
    <AppShell>
      <KnowledgeOverviewView />
    </AppShell>
  );
}
