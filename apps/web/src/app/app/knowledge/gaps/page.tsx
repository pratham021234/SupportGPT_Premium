import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { KnowledgeGapsView } from "@/components/knowledge/knowledge-gaps-view";

export const metadata: Metadata = {
  title: "Knowledge Gaps | SupportGPT",
  description: "Review insufficient-evidence queries, failed sources, and unindexed documents.",
};

export default function KnowledgeGapsPage() {
  return (
    <AppShell>
      <KnowledgeGapsView />
    </AppShell>
  );
}
