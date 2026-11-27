"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BookOpen,
  Database,
  FileSearch,
  FileText,
  FolderKanban,
  HelpCircle,
} from "lucide-react";
import { hasAnyOrgPermission } from "@/lib/rbac";
import { useAuth } from "@/providers/auth-provider";

interface KnowledgeTab {
  href: string;
  label: string;
  icon: typeof BookOpen;
  exact?: boolean;
  permissions: string[];
}

const TABS: KnowledgeTab[] = [
  {
    href: "/app/knowledge",
    label: "Overview",
    icon: BookOpen,
    exact: true,
    permissions: ["knowledge.read"],
  },
  {
    href: "/app/knowledge/sources",
    label: "Sources & Documents",
    icon: Database,
    permissions: ["knowledge.read", "knowledge.upload", "knowledge.manage_sources"],
  },
  {
    href: "/app/knowledge/collections",
    label: "Collections",
    icon: FolderKanban,
    permissions: ["knowledge.read", "knowledge.manage_collections"],
  },
  {
    href: "/app/knowledge/chunks",
    label: "Chunks Explorer",
    icon: FileText,
    permissions: ["knowledge.inspect_chunks"],
  },
  {
    href: "/app/knowledge/playground",
    label: "Search Playground",
    icon: FileSearch,
    permissions: ["knowledge.search"],
  },
  {
    href: "/app/knowledge/gaps",
    label: "Knowledge Gaps",
    icon: HelpCircle,
    permissions: ["knowledge.read", "ai.investigations.read"],
  },
];

export function KnowledgeSubnav() {
  const pathname = usePathname();
  const { user } = useAuth();
  const visibleTabs = TABS.filter((tab) => hasAnyOrgPermission(user, tab.permissions));

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
      <div>
        <h1 className="text-xl font-bold text-ink">Knowledge Base &amp; RAG Retrieval</h1>
        <p className="mt-0.5 text-xs text-ink-muted">
          Enterprise document lifecycle, deterministic chunking, vector indexing &amp; grounded
          citation retrieval.
        </p>
      </div>
      <nav aria-label="Knowledge navigation" className="flex flex-wrap gap-1.5">
        {visibleTabs.map((tab) => {
          const Icon = tab.icon;
          const active = tab.exact
            ? pathname === tab.href
            : pathname === tab.href || pathname.startsWith(`${tab.href}/`);
          return (
            <Link
              key={tab.href}
              href={tab.href}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? "bg-accent text-white shadow-sg-xs"
                  : "border border-line bg-surface text-ink-secondary hover:bg-elevated hover:text-ink"
              }`}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{tab.label}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
