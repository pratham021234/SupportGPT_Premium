import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { KnowledgeChunksView } from "@/components/knowledge/knowledge-chunks-view";

export const metadata: Metadata = {
  title: "Chunks Explorer | SupportGPT",
  description: "Inspect normalized document chunks, headings, provenance, and vector status.",
};

export default function KnowledgeChunksPage() {
  return (
    <AppShell>
      <KnowledgeChunksView />
    </AppShell>
  );
}
