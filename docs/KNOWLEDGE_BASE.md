# SupportGPT Enterprise Knowledge Management, Ingestion & RAG Retrieval

Prompt 8 builds the complete multi-tenant Knowledge Platform on top of SupportGPT's tenant isolation, RBAC, asynchronous Celery worker pipeline, Google Gemini embeddings, and Qdrant vector store.

## 1. Architecture Overview

Knowledge flows strictly through isolated stages across PostgreSQL, local/object storage, Google Gemini Embeddings, and Qdrant:

```
Upload / URL / Manual
        │
        ▼ (SSRF validation, size & MIME check, SHA-256 raw fingerprint)
knowledge_sources + knowledge_ingestion_jobs (attempt ledger)
        │
        ▼ Celery queue ("rag": knowledge.ingest_source) / inline sync trigger
  [1] Acquisition   ──► File bytes from tenant root OR SSRF-hardened HTTPS redirect loop
  [2] Extraction    ──► Format extractors (PDF page provenance, DOCX headings+tables, MD, HTML, CSV, TXT)
  [3] Deduplication ──► Canonical SHA-256 check against active indexed version
  [4] Versioning    ──► Creates candidate KnowledgeDocument (keeps working prior version active on failure)
  [5] Chunking      ──► Deterministic heading/paragraph chunker + UUIDv5 stable_chunk_id
  [6] Embedding     ──► GeminiEmbeddingProvider (batch 32, retries, blocked_unconfigured if no API key)
  [7] Vector Upsert ──► QdrantVectorStore with payload indexes + strict organization_id filtering
  [8] Activation    ──► Promotes new version current, retires old chunks, sweeps prior vectors
```

## 2. Database Schema & Lifecycle States

Six core tables persist tenant knowledge state (`alembic/versions/0008_create_enterprise_knowledge_rag.py`):

- **`knowledge_collections`**: Organizational folders with `visibility` (`workspace` | `restricted`), `allowed_role_ids`, slug uniqueness per tenant, and soft archive (`is_archived`, `archived_at`).
- **`knowledge_sources`**: Uploaded files, SSRF-validated public URLs, and manual/FAQ entries with `collection_id`, `status` (`pending` | `processing` | `indexed` | `failed` | `disabled`), `last_error_code`, `last_attempted_at`, `version`, and `archived_at`.
- **`knowledge_documents`**: Versioned extracted documents (`document_version`, `is_current`), normalized excerpt + `extracted_text_path`, `processing_state` (`pending` | `processing` | `extracted` | `failed`), `indexing_state` (`pending` | `indexed` | `blocked_unconfigured` | `failed` | `stale`), `embedding_model`, `embedding_dimensions`, and `deleted_at`.
- **`knowledge_chunks`**: Canonical ordered chunks (`chunk_index`, `stable_chunk_id` UUIDv5, `content_text`, `content_checksum`, `token_count`, `char_count`, `page_number`, `section_heading`, `location_metadata`, `is_active`, `indexing_state`).
- **`knowledge_ingestion_jobs`**: Independent per-attempt execution ledger (`attempt_number`, `stage`, `status`, `started_at`, `completed_at`, `duration_ms`, `error_code`, `safe_error_message`, `retry_count`, `worker_task_id`) plus running-job concurrency conflict protection.
- **`knowledge_retrieval_logs`**: Playground/search telemetry recording `query_text`, filters, `result_count`, `top_score`, and `insufficient_evidence` to identify real unanswered knowledge gaps without inventing analytics.

## 3. Deterministic Chunking (`app/services/knowledge_chunker.py`)

- `ChunkingConfig` defaults: `KNOWLEDGE_CHUNK_SIZE=900`, `KNOWLEDGE_CHUNK_OVERLAP=120`, `min_chunk_chars=40`.
- Preserves section hierarchy (`heading_path`, `section_title`) and PDF page numbers (`page_number`) without merging unrelated sections.
- Splits oversized paragraphs on sentence boundaries and whitespace words without cutting mid-word, safely slicing unbreakable long tokens with strictly monotonic offsets.
- Assigns each chunk a deterministic UUIDv5 `stable_chunk_id` derived from `(organization_id, document_id, document_version, chunk_index, content_hash)` used cleanly as both PostgreSQL unique key and Qdrant point UUID.

## 4. Document Extractors & SSRF Security (`app/services/knowledge_extractors.py`)

- **PDF** (`pypdf`): Extracts per-page text with `page_number` provenance; explicitly rejects encrypted/password-protected PDFs (`encrypted_document`), corrupted streams (`corrupted_document`), and image-only empty PDFs (`empty_content`).
- **DOCX** (`python-docx`): Traverses document body order combining `Heading 1–6` stacks and tables cleanly.
- **Markdown**: Strips closed YAML frontmatter, respects fenced code blocks, builds hierarchical `heading_path`.
- **HTML**: Uses stdlib `HTMLParser` removing `<script>`, `<style>`, `<iframe>`, `<nav>`, `<footer>`, `<aside>`, and `<svg>` tags before chunking.
- **CSV / TXT / FAQ**: Rejects null-byte binary files (`corrupted_document`) and formats CSV records clearly with column headers.
- **URL Acquisition (`fetch_public_url_safely`)**: Blocks embedded URL credentials, non-HTTP(S) schemes, private/loopback/link-local/reserved IPs, DNS resolution to internal networks, HTTP open redirects targeting internal origins (validating every redirect hop up to 5 hops with `follow_redirects=False`), non-text content-types, and payloads over `KNOWLEDGE_URL_MAX_BYTES`.

## 5. Embedding Providers & Qdrant Vector Indexing

- **No Fake Vectors Policy**: `GeminiEmbeddingProvider` (`app/integrations/ai/embeddings.py`) calls Google `google-genai` (`gemini-embedding-001`, default 768 dimensions) in batches of 32 with exponential retry on transient 429/503/timeout failures. When `GEMINI_API_KEY` is absent or placeholder, `inspect_embedding_readiness` returns `status="unconfigured"`, and ingestion stops cleanly in `blocked_unconfigured` — never substituting fake or zero vectors.
- **Tenant Isolation in Qdrant (`app/integrations/vector/qdrant_store.py`)**: Every point stores `organization_id`, `collection_id`, `source_id`, `document_id`, `chunk_id`, `document_version`, `chunk_index`, and `is_active`. Every `search`, `count`, and `delete` injects `models.Filter(must=[organization_id == str(org_id), is_active == True])` plus payload index enforcement and post-filter tenant check.

## 6. Semantic Retrieval, Citation Verification & RBAC

- `RetrievalService` (`app/services/retrieval_service.py`) evaluates `knowledge.search` RBAC, restricted collection `allowed_role_ids`, and `ResourceAccessPolicy` rules before embedding and searching Qdrant.
- `CitationVerifier` (`app/services/citation_verifier.py`) cross-checks every Qdrant hit against PostgreSQL to reject soft-deleted, archived, disabled, unindexed, restricted, or superseded document versions even if stale vector points remain temporarily in Qdrant.
- Queries yielding zero verified hits above `similarity_threshold` return `status="no_evidence"`, set `insufficient_evidence=True`, and record `KnowledgeRetrievalLog` entries surfaced in `/app/knowledge/gaps`.
- **Granular RBAC Permissions**:
  - `knowledge.read`, `knowledge.upload`, `knowledge.manage_sources`, `knowledge.reprocess`, `knowledge.manage_collections`, `knowledge.inspect_chunks`, `knowledge.search`, `knowledge.manage_index` (+ legacy Prompt 4 compatibility keys).
