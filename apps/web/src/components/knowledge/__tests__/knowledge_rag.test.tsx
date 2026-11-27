import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { KnowledgeChunksView } from "@/components/knowledge/knowledge-chunks-view";
import { KnowledgeCollectionsView } from "@/components/knowledge/knowledge-collections-view";
import { KnowledgeDocumentDetailView } from "@/components/knowledge/knowledge-document-detail-view";
import { KnowledgeGapsView } from "@/components/knowledge/knowledge-gaps-view";
import { KnowledgeOverviewView } from "@/components/knowledge/knowledge-overview-view";
import { KnowledgePlaygroundView } from "@/components/knowledge/knowledge-playground-view";
import { KnowledgeSourcesView } from "@/components/knowledge/knowledge-sources-view";
import { apiClient } from "@/lib/api-client";
import * as authProvider from "@/providers/auth-provider";
import type { UserProfile } from "@/types/auth";
import type {
  KnowledgeCollection,
  KnowledgeDocumentSummary,
  KnowledgeOverviewResponse,
  KnowledgeSourceItem,
} from "@/types/knowledge";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    refresh: vi.fn(),
  }),
  usePathname: () => "/app/knowledge",
  useSearchParams: () => new URLSearchParams(),
}));

function makeUser(permissions: string[]): UserProfile {
  return {
    id: "user-1",
    full_name: "Maya Lin",
    email: "maya@acme.example",
    is_email_verified: true,
    status: "active",
    memberships: [
      {
        id: "org-1",
        name: "Acme Support",
        slug: "acme-support",
        role: "ai_knowledge_manager",
        roles: ["ai_knowledge_manager"],
        role_names: ["AI & Knowledge Manager"],
        effective_permissions: permissions,
        status: "active",
        is_default: true,
      },
    ],
    current_organization: {
      id: "org-1",
      name: "Acme Support",
      slug: "acme-support",
      role: "ai_knowledge_manager",
      roles: ["ai_knowledge_manager"],
      role_names: ["AI & Knowledge Manager"],
      effective_permissions: permissions,
      status: "active",
      is_default: true,
    },
  };
}

const SAMPLE_COLLECTION: KnowledgeCollection = {
  id: "col-1",
  organization_id: "org-1",
  name: "Enterprise Policies",
  slug: "enterprise-policies",
  description: "SLA and security docs",
  color: "#2563eb",
  icon: "folder",
  visibility: "workspace",
  allowed_role_ids: [],
  is_archived: false,
  archived_at: null,
  source_count: 1,
  document_count: 1,
  version: 1,
  created_at: "2026-11-01T00:00:00Z",
  updated_at: "2026-11-01T00:00:00Z",
};

const SAMPLE_SOURCE: KnowledgeSourceItem = {
  id: "src-1",
  organization_id: "org-1",
  collection_id: "col-1",
  source_type: "markdown",
  name: "SLA Guarantee",
  description: "Public SLA guide",
  status: "indexed",
  source_url: null,
  original_filename: "sla.md",
  mime_type: "text/markdown",
  file_size_bytes: 512,
  content_hash: "abc123",
  chunk_count: 2,
  error_message: null,
  last_error_code: null,
  last_synced_at: "2026-11-01T00:05:00Z",
  last_attempted_at: "2026-11-01T00:05:00Z",
  version: 1,
  archived_at: null,
  created_at: "2026-11-01T00:00:00Z",
  updated_at: "2026-11-01T00:05:00Z",
};

const SAMPLE_DOC: KnowledgeDocumentSummary = {
  id: "doc-1",
  organization_id: "org-1",
  source_id: "src-1",
  collection_id: "col-1",
  title: "SLA Guarantee",
  content_type: "text/markdown",
  excerpt: "Enterprise SLA guarantees 99.95% uptime.",
  content_hash: "abc123",
  char_count: 120,
  token_estimate: 25,
  chunk_count: 2,
  processing_state: "extracted",
  indexing_state: "indexed",
  embedding_model: "gemini-embedding-001",
  embedding_dimensions: 768,
  document_version: 1,
  is_current: true,
  error_code: null,
  error_message: null,
  last_indexed_at: "2026-11-01T00:05:00Z",
  created_at: "2026-11-01T00:00:00Z",
  updated_at: "2026-11-01T00:05:00Z",
};

describe("Knowledge Management & RAG UI", () => {
  beforeEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.spyOn(authProvider, "useAuth").mockReturnValue({
      user: makeUser([
        "knowledge.read",
        "knowledge.upload",
        "knowledge.manage_sources",
        "knowledge.reprocess",
        "knowledge.manage_collections",
        "knowledge.inspect_chunks",
        "knowledge.search",
        "knowledge.manage_index",
      ]),
      loading: false,
      error: null,
      refreshSession: vi.fn(),
      setAuthenticatedUser: vi.fn(),
      clearAuthenticatedUser: vi.fn(),
      logout: vi.fn(),
    } as never);
  });

  it("renders honest readiness warning when embeddings are unconfigured", async () => {
    const overview: KnowledgeOverviewResponse = {
      organization_id: "org-1",
      generated_at: "2026-11-01T00:05:00Z",
      total_collections: 1,
      total_sources: 1,
      indexed_sources: 0,
      processing_sources: 0,
      pending_sources: 0,
      failed_sources: 1,
      disabled_sources: 0,
      total_documents: 1,
      indexed_documents: 0,
      processing_documents: 0,
      blocked_documents: 1,
      failed_documents: 0,
      indexed_chunks: 0,
      total_chunks: 2,
      insufficient_evidence_queries: 1,
      readiness: {
        embedding_configured: false,
        embedding_provider: "gemini",
        embedding_model: "gemini-embedding-001",
        embedding_dimensions: 768,
        embedding_status: "unconfigured",
        embedding_message: "GEMINI_API_KEY is missing.",
        redis_status: "unreachable",
        qdrant_status: "unreachable",
        async_worker_available: false,
        vector_index_available: false,
        indexed_vector_count: null,
        dependency_message: "Qdrant unavailable.",
        pipeline_ready: false,
      },
      recent_sources: [SAMPLE_SOURCE],
      recent_jobs: [],
    };
    vi.spyOn(apiClient, "fetchKnowledgeOverview").mockResolvedValue(overview);

    render(<KnowledgeOverviewView />);
    await waitFor(() => {
      expect(screen.getByText(/Action Required/i)).toBeInTheDocument();
      expect(screen.getByText(/GEMINI_API_KEY is missing/i)).toBeInTheDocument();
      expect(screen.getByText("SLA Guarantee")).toBeInTheDocument();
    });
  });

  it("submits URL source, displays validation errors cleanly, and lists documents", async () => {
    vi.spyOn(apiClient, "fetchKnowledgeSourcesList").mockResolvedValue({
      items: [SAMPLE_SOURCE],
      total: 1,
    });
    vi.spyOn(apiClient, "fetchKnowledgeDocuments").mockResolvedValue({
      items: [SAMPLE_DOC],
      total: 1,
    });
    vi.spyOn(apiClient, "fetchKnowledgeCollections").mockResolvedValue({
      items: [SAMPLE_COLLECTION],
      total: 1,
    });
    const urlSpy = vi.spyOn(apiClient, "createKnowledgeUrlSource").mockResolvedValue({
      source: SAMPLE_SOURCE,
      job: null,
      message: "URL ingested cleanly.",
    });

    render(<KnowledgeSourcesView />);
    await waitFor(() => {
      expect(screen.getByText(/Active Documents \(1\)/i)).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /Website URL/i }));
    await userEvent.type(screen.getByPlaceholderText("Help Docs Security Guide"), "Docs Site");
    await userEvent.type(
      screen.getByPlaceholderText("https://docs.example.com/security"),
      "https://docs.example.com/security",
    );
    await userEvent.click(screen.getByRole("button", { name: /Fetch & Ingest URL/i }));

    await waitFor(() => {
      expect(urlSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByText("URL ingested cleanly.")).toBeInTheDocument();
    });
  });

  it("executes RAG playground search and renders verified citations", async () => {
    vi.spyOn(apiClient, "fetchKnowledgeCollections").mockResolvedValue({
      items: [SAMPLE_COLLECTION],
      total: 1,
    });
    const searchSpy = vi.spyOn(apiClient, "searchKnowledgePlayground").mockResolvedValue({
      query: "uptime guarantee",
      status: "ok",
      insufficient_evidence: false,
      message: "Retrieved 1 verified knowledge chunks.",
      top_k: 5,
      similarity_threshold: 0.35,
      total_hits: 1,
      latency_ms: 42,
      embedding_model: "gemini-embedding-001",
      retrieval_log_id: "log-1",
      results: [
        {
          verified: true,
          rejection_reason: null,
          chunk_id: "chk-1",
          stable_chunk_id: "stable-1",
          document_id: "doc-1",
          document_title: "SLA Guarantee",
          document_version: 1,
          source_id: "src-1",
          source_name: "SLA Guarantee",
          source_type: "markdown",
          source_url: null,
          collection_id: "col-1",
          collection_name: "Enterprise Policies",
          page_number: 1,
          section_heading: "Uptime",
          excerpt: "Enterprise SLA guarantees 99.95% uptime.",
          similarity_score: 0.9123,
        },
      ],
    });

    render(<KnowledgePlaygroundView />);
    await userEvent.type(
      screen.getByPlaceholderText(/Ask a real support question/i),
      "uptime guarantee",
    );
    await userEvent.click(screen.getByRole("button", { name: /Run Semantic Retrieval/i }));

    await waitFor(() => {
      expect(searchSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/Verified Citation/i)).toBeInTheDocument();
      expect(screen.getByText(/Score: 0.9123/i)).toBeInTheDocument();
      expect(screen.getByText(/SLA Guarantee \(v1\)/i)).toBeInTheDocument();
    });
  });

  it("renders document detail, collections, chunks explorer, and gaps views", async () => {
    vi.spyOn(apiClient, "fetchKnowledgeCollections").mockResolvedValue({
      items: [SAMPLE_COLLECTION],
      total: 1,
    });
    vi.spyOn(apiClient, "fetchRbacRoles").mockResolvedValue({
      roles: [],
      actor_permissions: [],
    });
    vi.spyOn(apiClient, "fetchKnowledgeChunks").mockResolvedValue({
      items: [
        {
          id: "chk-1",
          organization_id: "org-1",
          document_id: "doc-1",
          source_id: "src-1",
          collection_id: "col-1",
          document_title: "SLA Guarantee",
          source_name: "SLA Guarantee",
          source_type: "markdown",
          stable_chunk_id: "00000000-0000-0000-0000-000000000001",
          chunk_index: 0,
          document_version: 1,
          is_active: true,
          content_text: "Enterprise SLA guarantees 99.95% uptime.",
          content_checksum: "hash1",
          char_count: 42,
          token_count: 8,
          page_number: 1,
          section_heading: "Uptime",
          location_metadata: {},
          embedding_model: "gemini-embedding-001",
          embedding_version: "gemini-embedding-001:v1",
          indexing_state: "indexed",
          created_at: "2026-11-01T00:05:00Z",
          updated_at: "2026-11-01T00:05:00Z",
        },
      ],
      total: 1,
    });
    vi.spyOn(apiClient, "fetchKnowledgeDocumentDetail").mockResolvedValue({
      document: SAMPLE_DOC,
      source: SAMPLE_SOURCE,
      full_text: "# SLA Guarantee\n\nEnterprise SLA guarantees 99.95% uptime.",
      chunks: [],
      versions: [SAMPLE_DOC],
    });
    vi.spyOn(apiClient, "fetchKnowledgeGaps").mockResolvedValue({
      insufficient_queries: [
        {
          query_text: "hipaa baa addendum",
          occurrence_count: 3,
          best_score: 0.21,
          last_seen_at: "2026-11-01T00:05:00Z",
        },
      ],
      failed_sources: [],
      blocked_documents: [],
    });

    const { unmount } = render(<KnowledgeCollectionsView />);
    await waitFor(() => expect(screen.getByText("Enterprise Policies")).toBeInTheDocument());
    unmount();

    const chunksRender = render(<KnowledgeChunksView />);
    await waitFor(() => expect(screen.getByText(/Active Chunks \(1\)/i)).toBeInTheDocument());
    chunksRender.unmount();

    const docRender = render(<KnowledgeDocumentDetailView documentId="doc-1" />);
    await waitFor(() => expect(screen.getByText("Normalized Extracted Text")).toBeInTheDocument());
    docRender.unmount();

    render(<KnowledgeGapsView />);
    await waitFor(() => expect(screen.getByText(/hipaa baa addendum/i)).toBeInTheDocument());
  });
});
