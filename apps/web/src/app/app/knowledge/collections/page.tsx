import type { Metadata } from "next";
import { AppShell } from "@/components/shell/app-shell";
import { KnowledgeCollectionsView } from "@/components/knowledge/knowledge-collections-view";

export const metadata: Metadata = {
  title: "Knowledge Collections | SupportGPT",
  description: "Organize tenant knowledge collections with workspace or role-restricted access.",
};

export default function KnowledgeCollectionsPage() {
  return (
    <AppShell>
      <KnowledgeCollectionsView />
    </AppShell>
  );
}
