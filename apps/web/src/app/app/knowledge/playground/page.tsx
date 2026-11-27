import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { KnowledgePlaygroundView } from "@/components/knowledge/knowledge-playground-view";

export const metadata: Metadata = {
  title: "RAG Search Playground | SupportGPT",
  description: "Test semantic vector retrieval, similarity thresholds, and verified citations.",
};

export default function KnowledgePlaygroundPage() {
  return (
    <AppShell>
      <KnowledgePlaygroundView />
    </AppShell>
  );
}
