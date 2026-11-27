"""Pydantic schemas for Enterprise Knowledge Management, Ingestion & RAG Retrieval APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

VisibilityMode = Literal["workspace", "restricted"]


class KnowledgeCollectionCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    slug: str | None = Field(default=None, min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    color: str = Field(default="#2563eb", max_length=32)
    icon: str = Field(default="folder", max_length=40)
    visibility: VisibilityMode = "workspace"
    allowed_role_ids: list[str] = Field(default_factory=list)


class KnowledgeCollectionUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    color: str | None = Field(default=None, max_length=32)
    icon: str | None = Field(default=None, max_length=40)
    visibility: VisibilityMode | None = None
    allowed_role_ids: list[str] | None = None
    is_archived: bool | None = None


class KnowledgeCollectionItem(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    slug: str
    description: str
    color: str
    icon: str
    visibility: str
    allowed_role_ids: list[str]
    is_archived: bool
    archived_at: datetime | None
    source_count: int
    document_count: int
    version: int
    created_at: datetime
    updated_at: datetime


class KnowledgeCollectionListResponse(BaseModel):
    items: list[KnowledgeCollectionItem]
    total: int


class KnowledgeUrlSourceCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=240)
    url: str = Field(..., min_length=8, max_length=1000)
    description: str = Field(default="", max_length=1000)
    collection_id: UUID | None = None
    process_now: bool = True


class KnowledgeManualSourceCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=240)
    content: str = Field(..., min_length=10, max_length=250_000)
    source_type: Literal["manual", "faq"] = "manual"
    description: str = Field(default="", max_length=1000)
    collection_id: UUID | None = None
    process_now: bool = True


class KnowledgeSourceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=240)
    description: str | None = Field(default=None, max_length=1000)
    collection_id: UUID | None = None
    clear_collection: bool = False
    status: Literal["disabled", "pending"] | None = None


class KnowledgeSourceItem(BaseModel):
    id: UUID
    organization_id: UUID
    collection_id: UUID | None
    source_type: str
    name: str
    description: str
    status: str
    source_url: str | None
    original_filename: str | None
    mime_type: str | None
    file_size_bytes: int | None
    content_hash: str
    chunk_count: int
    error_message: str | None
    last_error_code: str | None
    last_synced_at: datetime | None
    last_attempted_at: datetime | None
    version: int
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class KnowledgeSourceListResponse(BaseModel):
    items: list[KnowledgeSourceItem]
    total: int


class KnowledgeDocumentSummaryItem(BaseModel):
    id: UUID
    organization_id: UUID
    source_id: UUID
    collection_id: UUID | None
    title: str
    content_type: str
    excerpt: str
    content_hash: str
    char_count: int
    token_estimate: int
    chunk_count: int
    processing_state: str
    indexing_state: str
    embedding_model: str | None
    embedding_dimensions: int | None
    document_version: int
    is_current: bool
    error_code: str | None
    error_message: str | None
    last_indexed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentListResponse(BaseModel):
    items: list[KnowledgeDocumentSummaryItem]
    total: int


class KnowledgeChunkItem(BaseModel):
    id: UUID
    organization_id: UUID
    document_id: UUID
    source_id: UUID
    collection_id: UUID | None
    document_title: str | None = None
    source_name: str | None = None
    source_type: str | None = None
    stable_chunk_id: str
    chunk_index: int
    document_version: int
    is_active: bool
    content_text: str
    content_checksum: str
    char_count: int
    token_count: int
    page_number: int | None
    section_heading: str | None
    location_metadata: dict[str, Any]
    embedding_model: str | None
    embedding_version: str | None
    indexing_state: str
    created_at: datetime
    updated_at: datetime


class KnowledgeChunkListResponse(BaseModel):
    items: list[KnowledgeChunkItem]
    total: int


class KnowledgeDocumentDetailResponse(BaseModel):
    document: KnowledgeDocumentSummaryItem
    source: KnowledgeSourceItem
    full_text: str
    chunks: list[KnowledgeChunkItem]
    versions: list[KnowledgeDocumentSummaryItem]


class KnowledgeIngestionJobItem(BaseModel):
    id: UUID
    organization_id: UUID
    source_id: UUID
    document_id: UUID | None
    attempt_number: int
    stage: str
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    duration_ms: int | None
    error_code: str | None
    safe_error_message: str | None
    retry_count: int
    max_retries: int
    next_retry_at: datetime | None
    worker_task_id: str | None
    created_at: datetime
    updated_at: datetime


class KnowledgeIngestionJobListResponse(BaseModel):
    items: list[KnowledgeIngestionJobItem]
    total: int


class KnowledgeActionResponse(BaseModel):
    source: KnowledgeSourceItem
    job: KnowledgeIngestionJobItem | None = None
    message: str


class KnowledgeDeleteResponse(BaseModel):
    deleted: bool
    id: UUID
    message: str


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1500)
    top_k: int = Field(default=5, ge=1, le=20)
    similarity_threshold: float = Field(default=0.35, ge=0.0, le=1.0)
    collection_id: UUID | None = None
    source_id: UUID | None = None
    document_id: UUID | None = None


class CitationResultItem(BaseModel):
    verified: bool
    rejection_reason: str | None
    chunk_id: UUID | None
    stable_chunk_id: str | None
    document_id: UUID | None
    document_title: str | None
    document_version: int | None
    source_id: UUID | None
    source_name: str | None
    source_type: str | None
    source_url: str | None
    collection_id: UUID | None
    collection_name: str | None
    page_number: int | None
    section_heading: str | None
    excerpt: str | None
    similarity_score: float | None


class KnowledgeSearchResponse(BaseModel):
    query: str
    status: str
    insufficient_evidence: bool
    message: str
    top_k: int
    similarity_threshold: float
    total_hits: int
    latency_ms: int
    embedding_model: str | None
    results: list[CitationResultItem]
    retrieval_log_id: UUID | None


class CitationCandidateInput(BaseModel):
    chunk_id: UUID | None = None
    stable_chunk_id: str | None = None
    score: float | None = None


class CitationVerifyRequest(BaseModel):
    citations: list[CitationCandidateInput] = Field(..., min_length=1, max_length=25)


class CitationVerifyResponse(BaseModel):
    total_checked: int
    verified_count: int
    rejected_count: int
    items: list[CitationResultItem]


class KnowledgeReadinessResponse(BaseModel):
    embedding_configured: bool
    embedding_provider: str
    embedding_model: str
    embedding_dimensions: int
    embedding_status: str
    embedding_message: str
    redis_status: str
    qdrant_status: str
    async_worker_available: bool
    vector_index_available: bool
    indexed_vector_count: int | None
    dependency_message: str
    pipeline_ready: bool


class KnowledgeOverviewResponse(BaseModel):
    organization_id: UUID
    generated_at: datetime
    total_collections: int
    total_sources: int
    indexed_sources: int
    processing_sources: int
    pending_sources: int
    failed_sources: int
    disabled_sources: int
    total_documents: int
    indexed_documents: int
    processing_documents: int
    blocked_documents: int
    failed_documents: int
    indexed_chunks: int
    total_chunks: int
    insufficient_evidence_queries: int
    readiness: KnowledgeReadinessResponse
    recent_sources: list[KnowledgeSourceItem]
    recent_jobs: list[KnowledgeIngestionJobItem]


class InsufficientQueryGapItem(BaseModel):
    query_text: str
    occurrence_count: int
    best_score: float | None
    last_seen_at: datetime


class KnowledgeGapsResponse(BaseModel):
    insufficient_queries: list[InsufficientQueryGapItem]
    failed_sources: list[KnowledgeSourceItem]
    blocked_documents: list[KnowledgeDocumentSummaryItem]
