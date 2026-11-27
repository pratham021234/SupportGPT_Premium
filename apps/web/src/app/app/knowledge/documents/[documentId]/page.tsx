import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { KnowledgeDocumentDetailView } from "@/components/knowledge/knowledge-document-detail-view";

export const metadata: Metadata = {
  title: "Document Detail | SupportGPT",
  description: "Inspect extracted normalized document text, chunks, and version history.",
};

export default async function KnowledgeDocumentDetailPage({
  params,
}: {
  params: Promise<{ documentId: string }>;
}) {
  const { documentId } = await params;
  return (
    <AppShell>
      <KnowledgeDocumentDetailView documentId={documentId} />
    </AppShell>
  );
}
