export type KnowledgeVisibility = "workspace" | "restricted";

export interface KnowledgeCollection {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description: string;
  color: string;
  icon: string;
  visibility: KnowledgeVisibility | string;
  allowed_role_ids: string[];
  is_archived: boolean;
  archived_at: string | null;
  source_count: number;
  document_count: number;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeCollectionListResponse {
  items: KnowledgeCollection[];
  total: number;
}

export interface KnowledgeSourceItem {
  id: string;
  organization_id: string;
  collection_id: string | null;
  source_type: string;
  name: string;
  description: string;
  status: string;
  source_url: string | null;
  original_filename: string | null;
  mime_type: string | null;
  file_size_bytes: number | null;
  content_hash: string;
  chunk_count: number;
  error_message: string | null;
  last_error_code: string | null;
  last_synced_at: string | null;
  last_attempted_at: string | null;
  version: number;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeSourceListResponse {
  items: KnowledgeSourceItem[];
  total: number;
}

export interface KnowledgeDocumentSummary {
  id: string;
  organization_id: string;
  source_id: string;
  collection_id: string | null;
  title: string;
  content_type: string;
  excerpt: string;
  content_hash: string;
  char_count: number;
  token_estimate: number;
  chunk_count: number;
  processing_state: string;
  indexing_state: string;
  embedding_model: string | null;
  embedding_dimensions: number | null;
  document_version: number;
  is_current: boolean;
  error_code: string | null;
  error_message: string | null;
  last_indexed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeDocumentListResponse {
  items: KnowledgeDocumentSummary[];
  total: number;
}

export interface KnowledgeChunkItem {
  id: string;
  organization_id: string;
  document_id: string;
  source_id: string;
  collection_id: string | null;
  document_title: string | null;
  source_name: string | null;
  source_type: string | null;
  stable_chunk_id: string;
  chunk_index: number;
  document_version: number;
  is_active: boolean;
  content_text: string;
  content_checksum: string;
  char_count: number;
  token_count: number;
  page_number: number | null;
  section_heading: string | null;
  location_metadata: Record<string, unknown>;
  embedding_model: string | null;
  embedding_version: string | null;
  indexing_state: string;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeChunkListResponse {
  items: KnowledgeChunkItem[];
  total: number;
}

export interface KnowledgeDocumentDetailResponse {
  document: KnowledgeDocumentSummary;
  source: KnowledgeSourceItem;
  full_text: string;
  chunks: KnowledgeChunkItem[];
  versions: KnowledgeDocumentSummary[];
}

export interface KnowledgeIngestionJob {
  id: string;
  organization_id: string;
  source_id: string;
  document_id: string | null;
  attempt_number: number;
  stage: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  error_code: string | null;
  safe_error_message: string | null;
  retry_count: number;
  max_retries: number;
  next_retry_at: string | null;
  worker_task_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeIngestionJobListResponse {
  items: KnowledgeIngestionJob[];
  total: number;
}

export interface KnowledgeActionResponse {
  source: KnowledgeSourceItem;
  job: KnowledgeIngestionJob | null;
  message: string;
}

export interface KnowledgeDeleteResponse {
  deleted: boolean;
  id: string;
  message: string;
}

export interface KnowledgeCitationResult {
  verified: boolean;
  rejection_reason: string | null;
  chunk_id: string | null;
  stable_chunk_id: string | null;
  document_id: string | null;
  document_title: string | null;
  document_version: number | null;
  source_id: string | null;
  source_name: string | null;
  source_type: string | null;
  source_url: string | null;
  collection_id: string | null;
  collection_name: string | null;
  page_number: number | null;
  section_heading: string | null;
  excerpt: string | null;
  similarity_score: number | null;
}

export interface KnowledgeSearchResponse {
  query: string;
  status: string;
  insufficient_evidence: boolean;
  message: string;
  top_k: number;
  similarity_threshold: number;
  total_hits: number;
  latency_ms: number;
  embedding_model: string | null;
  results: KnowledgeCitationResult[];
  retrieval_log_id: string | null;
}

export interface CitationVerifyResponse {
  total_checked: number;
  verified_count: number;
  rejected_count: number;
  items: KnowledgeCitationResult[];
}

export interface KnowledgeReadinessResponse {
  embedding_configured: boolean;
  embedding_provider: string;
  embedding_model: string;
  embedding_dimensions: number;
  embedding_status: string;
  embedding_message: string;
  redis_status: string;
  qdrant_status: string;
  async_worker_available: boolean;
  vector_index_available: boolean;
  indexed_vector_count: number | null;
  dependency_message: string;
  pipeline_ready: boolean;
}

export interface KnowledgeOverviewResponse {
  organization_id: string;
  generated_at: string;
  total_collections: number;
  total_sources: number;
  indexed_sources: number;
  processing_sources: number;
  pending_sources: number;
  failed_sources: number;
  disabled_sources: number;
  total_documents: number;
  indexed_documents: number;
  processing_documents: number;
  blocked_documents: number;
  failed_documents: number;
  indexed_chunks: number;
  total_chunks: number;
  insufficient_evidence_queries: number;
  readiness: KnowledgeReadinessResponse;
  recent_sources: KnowledgeSourceItem[];
  recent_jobs: KnowledgeIngestionJob[];
}

export interface InsufficientQueryGapItem {
  query_text: string;
  occurrence_count: number;
  best_score: number | null;
  last_seen_at: string;
}

export interface KnowledgeGapsResponse {
  insufficient_queries: InsufficientQueryGapItem[];
  failed_sources: KnowledgeSourceItem[];
  blocked_documents: KnowledgeDocumentSummary[];
}
