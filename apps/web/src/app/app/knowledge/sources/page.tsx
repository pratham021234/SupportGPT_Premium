import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { KnowledgeSourcesView } from "@/components/knowledge/knowledge-sources-view";

export const metadata: Metadata = {
  title: "Knowledge Sources & Documents | SupportGPT",
  description:
    "Upload files, register SSRF-validated public URLs, manage articles, and reprocess documents.",
};

export default function KnowledgeSourcesPage() {
  return (
    <AppShell>
      <KnowledgeSourcesView />
    </AppShell>
  );
}
