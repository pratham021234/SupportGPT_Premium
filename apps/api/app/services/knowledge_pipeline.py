"""Staged, idempotent, version-safe knowledge ingestion and RAG indexing pipeline."""

from __future__ import annotations

import contextlib
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import delete as sql_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.integrations.ai.embeddings import (
    EmbeddingExecutionError,
    EmbeddingUnavailableError,
    KnowledgeEmbeddingProvider,
    get_embedding_provider,
)
from app.integrations.vector.qdrant_store import (
    QdrantVectorStore,
    VectorChunkRecord,
    VectorStoreUnavailableError,
)
from app.models.knowledge import (
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeIngestionJob,
    KnowledgeSource,
)
from app.repositories.knowledge_repository import KnowledgeRepository
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.knowledge_chunker import ChunkingConfig, chunk_sections, sha256_text
from app.services.knowledge_extractors import (
    ExtractionError,
    ExtractionOutput,
    extract_knowledge_content,
    fetch_public_url_safely,
    save_extracted_text_artifact,
)


@dataclass(frozen=True)
class KnowledgePipelineResult:
    """Outcome summary emitted by a single pipeline ingestion execution."""

    source_id: UUID
    document_id: UUID | None
    job_id: UUID
    status: str
    stage: str
    document_version: int | None
    chunk_count: int
    error_code: str | None = None
    error_message: str | None = None
    retryable: bool = False


def _sanitize_error_message(raw: str) -> str:
    msg = " ".join(raw.split())
    return msg[:480]


def _resolve_safe_storage_file(settings: Settings, raw_path: str) -> Path:
    root = Path(settings.KNOWLEDGE_STORAGE_DIR).resolve()
    candidate = Path(raw_path).resolve()
    if root not in candidate.parents and candidate != root:
        raise ExtractionError(
            "Stored knowledge file path is outside allowed storage root.",
            error_code="invalid_storage_path",
        )
    if not candidate.is_file():
        raise ExtractionError(
            "Stored knowledge source file could not be found.",
            error_code="missing_source_file",
        )
    return candidate


class KnowledgeIngestionPipeline:
    """Executes staged, version-preserving knowledge ingestion into SQL and Qdrant."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        embedding_provider: KnowledgeEmbeddingProvider | None = None,
        vector_store: QdrantVectorStore | None = None,
        url_transport: httpx.AsyncBaseTransport | None = None,
        resolve_url_dns: bool = True,
    ) -> None:
        self.session = session
        self.settings = settings
        self.repo = KnowledgeRepository(session)
        self._embedding_provider = embedding_provider
        self._vector_store = vector_store or QdrantVectorStore(settings)
        self._url_transport = url_transport
        self._resolve_url_dns = resolve_url_dns

    async def _get_or_create_job(
        self,
        *,
        organization_id: UUID,
        source_id: UUID,
        job_id: UUID | None,
        worker_task_id: str | None,
    ) -> KnowledgeIngestionJob:
        if job_id is not None:
            existing = await self.repo.get_ingestion_job(organization_id, job_id)
            if existing is not None and existing.source_id == source_id:
                existing.worker_task_id = worker_task_id or existing.worker_task_id
                return existing

        attempt = await self.repo.next_attempt_number(organization_id, source_id)
        job = KnowledgeIngestionJob(
            organization_id=organization_id,
            source_id=source_id,
            attempt_number=attempt,
            stage="validating_source",
            status="running",
            started_at=datetime.now(UTC),
            worker_task_id=worker_task_id,
        )
        self.session.add(job)
        await self.session.flush()
        return job

    async def _acquire_raw_payload(
        self,
        source: KnowledgeSource,
        prior_current: KnowledgeDocument | None,
    ) -> tuple[bytes, str | None, dict[str, Any]]:
        src_type = source.source_type.lower()
        meta_updates: dict[str, Any] = {}

        if src_type in {"url", "website"}:
            if not source.source_url:
                raise ExtractionError("Website source is missing source_url.", error_code="no_url")
            fetched = await fetch_public_url_safely(
                source.source_url,
                timeout_seconds=self.settings.KNOWLEDGE_URL_FETCH_TIMEOUT_SECONDS,
                max_bytes=self.settings.KNOWLEDGE_URL_MAX_BYTES,
                resolve_dns=self._resolve_url_dns,
                transport=self._url_transport,
            )
            meta_updates.update(
                {
                    "final_url": fetched.final_url,
                    "fetched_at": fetched.fetched_at.isoformat(),
                    "redirect_count": fetched.redirect_count,
                    "http_status": fetched.status_code,
                    "fetched_content_type": fetched.content_type,
                }
            )
            return (fetched.raw_bytes, fetched.content_type, meta_updates)

        if source.storage_path:
            file_path = _resolve_safe_storage_file(self.settings, source.storage_path)
            raw_bytes = file_path.read_bytes()
            return (raw_bytes, source.mime_type, meta_updates)

        raw_text = str(source.source_metadata.get("raw_text") or "").strip()
        if not raw_text and prior_current is not None and prior_current.content_text.strip():
            raw_text = prior_current.content_text.strip()
        if not raw_text:
            raise ExtractionError(
                "Source contains neither uploaded file nor text payload.",
                error_code="empty_content",
            )
        return (raw_text.encode("utf-8"), source.mime_type or "text/plain; charset=utf-8", {})

    async def _fail_with_preservation(
        self,
        *,
        job: KnowledgeIngestionJob,
        source: KnowledgeSource,
        candidate_doc: KnowledgeDocument | None,
        has_working_prior: bool,
        stage: str,
        doc_processing_state: str,
        doc_indexing_state: str,
        job_status: str,
        error_code: str,
        error_message: str,
        started_mono: float,
        retryable: bool = False,
    ) -> KnowledgePipelineResult:
        now = datetime.now(UTC)
        safe_msg = _sanitize_error_message(error_message)

        if candidate_doc is not None:
            candidate_doc.processing_state = doc_processing_state
            candidate_doc.indexing_state = doc_indexing_state
            candidate_doc.error_code = error_code
            candidate_doc.error_message = safe_msg
            candidate_doc.is_current = not has_working_prior

        source.last_attempted_at = now
        source.last_error_code = error_code
        source.error_message = safe_msg
        if not has_working_prior:
            source.status = "failed"
        else:
            # Working prior version remains current and indexed while diagnostic stays visible.
            source.status = "indexed"

        job.status = job_status
        job.stage = stage
        job.completed_at = now
        job.duration_ms = max(1, int((time.monotonic() - started_mono) * 1000))
        job.error_code = error_code
        job.safe_error_message = safe_msg
        if retryable:
            job.retry_count += 1
        job.document_id = candidate_doc.id if candidate_doc is not None else job.document_id

        await self.session.commit()
        await invalidate_org_dashboard_cache(source.organization_id, self.settings)

        return KnowledgePipelineResult(
            source_id=source.id,
            document_id=candidate_doc.id if candidate_doc is not None else None,
            job_id=job.id,
            status=job_status,
            stage=stage,
            document_version=candidate_doc.document_version if candidate_doc is not None else None,
            chunk_count=candidate_doc.chunk_count if candidate_doc is not None else 0,
            error_code=error_code,
            error_message=safe_msg,
            retryable=retryable,
        )

    async def ingest_source(
        self,
        *,
        organization_id: UUID,
        source_id: UUID,
        force_reprocess: bool = False,
        job_id: UUID | None = None,
        worker_task_id: str | None = None,
    ) -> KnowledgePipelineResult:
        """Run end-to-end staged extraction, chunking, embedding, indexing & verification."""
        started_mono = time.monotonic()
        now = datetime.now(UTC)

        source = await self.repo.get_source(organization_id, source_id)
        if source is None:
            raise ValueError("Knowledge source does not exist for tenant organization.")

        active_other = await self.repo.get_running_job_for_source(
            organization_id,
            source_id,
            exclude_job_id=job_id,
        )
        if active_other is not None:
            return KnowledgePipelineResult(
                source_id=source_id,
                document_id=active_other.document_id,
                job_id=active_other.id,
                status="conflict_in_progress",
                stage=active_other.stage,
                document_version=None,
                chunk_count=0,
                error_code="ingestion_already_running",
                error_message="Another ingestion job is already running for this source.",
            )

        job = await self._get_or_create_job(
            organization_id=organization_id,
            source_id=source_id,
            job_id=job_id,
            worker_task_id=worker_task_id,
        )
        job.status = "running"
        job.stage = "validating_source"
        job.started_at = now
        source.last_attempted_at = now

        if source.archived_at is not None or source.status == "disabled":
            return await self._fail_with_preservation(
                job=job,
                source=source,
                candidate_doc=None,
                has_working_prior=False,
                stage="validating_source",
                doc_processing_state="failed",
                doc_indexing_state="failed",
                job_status="failed",
                error_code="source_disabled",
                error_message="Disabled or archived knowledge sources cannot be ingested.",
                started_mono=started_mono,
            )

        prior_current = await self.repo.get_current_document_for_source(organization_id, source_id)
        has_working_prior = (
            prior_current is not None
            and prior_current.indexing_state == "indexed"
            and prior_current.deleted_at is None
        )
        if not has_working_prior:
            source.status = "processing"
        await self.session.flush()

        # Stage 1 & 2: Acquire & extract
        try:
            job.stage = "acquiring_content"
            raw_bytes, detected_ct, acquire_meta = await self._acquire_raw_payload(
                source, prior_current
            )
            if acquire_meta:
                source.source_metadata = {**source.source_metadata, **acquire_meta}
                if acquire_meta.get("fetched_content_type") and not source.mime_type:
                    source.mime_type = str(acquire_meta["fetched_content_type"])

            job.stage = "extracting_text"
            extraction: ExtractionOutput = extract_knowledge_content(
                source_type=source.source_type,
                raw_bytes=raw_bytes,
                title=source.name,
                content_type=detected_ct,
            )
        except ExtractionError as exc:
            return await self._fail_with_preservation(
                job=job,
                source=source,
                candidate_doc=None,
                has_working_prior=has_working_prior,
                stage=job.stage,
                doc_processing_state="failed",
                doc_indexing_state="failed",
                job_status="failed",
                error_code=exc.error_code,
                error_message=str(exc),
                started_mono=started_mono,
            )

        normalized_hash = sha256_text(extraction.normalized_text)
        source.source_metadata = {
            **source.source_metadata,
            "normalized_content_hash": normalized_hash,
        }

        # Stage 3: Deduplication / unchanged check
        job.stage = "deduplicating"
        if (
            not force_reprocess
            and has_working_prior
            and prior_current is not None
            and prior_current.content_hash == normalized_hash
            and prior_current.embedding_model == self.settings.EMBEDDING_MODEL
            and prior_current.embedding_dimensions == self.settings.EMBEDDING_DIMENSIONS
        ):
            prior_current.collection_id = source.collection_id
            source.status = "indexed"
            source.chunk_count = prior_current.chunk_count
            source.error_message = None
            source.last_error_code = None
            source.last_synced_at = datetime.now(UTC)

            job.status = "completed"
            job.stage = "completed"
            job.document_id = prior_current.id
            job.completed_at = datetime.now(UTC)
            job.duration_ms = max(1, int((time.monotonic() - started_mono) * 1000))
            job.job_metadata = {**job.job_metadata, "skipped_unchanged": True}
            await self.session.commit()
            await invalidate_org_dashboard_cache(organization_id, self.settings)
            return KnowledgePipelineResult(
                source_id=source.id,
                document_id=prior_current.id,
                job_id=job.id,
                status="skipped_unchanged",
                stage="completed",
                document_version=prior_current.document_version,
                chunk_count=prior_current.chunk_count,
            )

        # Stage 4: Create or reuse candidate version cleanly
        reuse_staged = (
            prior_current is not None
            and not has_working_prior
            and prior_current.document_version == 1
        )
        if reuse_staged and prior_current is not None:
            candidate_doc = prior_current
            await self.session.execute(
                sql_delete(KnowledgeChunk).where(KnowledgeChunk.document_id == candidate_doc.id)
            )
            doc_version = candidate_doc.document_version
        else:
            doc_version = (await self.repo.get_max_document_version(organization_id, source_id)) + 1
            candidate_doc = KnowledgeDocument(
                organization_id=organization_id,
                source_id=source_id,
                collection_id=source.collection_id,
                title=extraction.title or source.name,
                content_type=extraction.content_type,
                chunk_index=0,
                content_text=extraction.excerpt,
                content_hash=normalized_hash,
                processing_state="processing",
                indexing_state="pending",
                document_version=doc_version,
                is_current=not has_working_prior,
            )
            self.session.add(candidate_doc)
            await self.session.flush()

        extracted_path = save_extracted_text_artifact(
            self.settings,
            organization_id=organization_id,
            document_id=candidate_doc.id,
            document_version=doc_version,
            normalized_text=extraction.normalized_text,
        )

        # Stage 5: Deterministic chunking
        job.stage = "chunking"
        embedding_version = f"{self.settings.EMBEDDING_MODEL}:v1"
        chunk_cfg = ChunkingConfig(
            chunk_size=self.settings.KNOWLEDGE_CHUNK_SIZE,
            chunk_overlap=self.settings.KNOWLEDGE_CHUNK_OVERLAP,
            embedding_version=embedding_version,
        )
        generated_chunks = chunk_sections(
            extraction.sections,
            organization_id=organization_id,
            document_id=candidate_doc.id,
            document_version=doc_version,
            config=chunk_cfg,
        )
        if not generated_chunks:
            return await self._fail_with_preservation(
                job=job,
                source=source,
                candidate_doc=candidate_doc,
                has_working_prior=has_working_prior,
                stage="chunking",
                doc_processing_state="failed",
                doc_indexing_state="failed",
                job_status="failed",
                error_code="empty_chunks",
                error_message="No valid chunks produced after normalization.",
                started_mono=started_mono,
            )

        candidate_doc.title = extraction.title or source.name
        candidate_doc.collection_id = source.collection_id
        candidate_doc.content_type = extraction.content_type
        candidate_doc.content_text = extraction.excerpt
        candidate_doc.extracted_text_path = extracted_path
        candidate_doc.content_hash = normalized_hash
        candidate_doc.char_count = extraction.char_count
        candidate_doc.token_estimate = sum(c.token_count for c in generated_chunks)
        candidate_doc.chunk_count = len(generated_chunks)
        candidate_doc.processing_state = "extracted"
        candidate_doc.doc_metadata = {
            **candidate_doc.doc_metadata,
            **extraction.metadata,
            "staged": False,
        }
        job.document_id = candidate_doc.id

        chunk_rows: list[KnowledgeChunk] = []
        for gen in generated_chunks:
            row = KnowledgeChunk(
                organization_id=organization_id,
                document_id=candidate_doc.id,
                source_id=source_id,
                collection_id=source.collection_id,
                stable_chunk_id=gen.stable_chunk_id,
                chunk_index=gen.chunk_index,
                document_version=doc_version,
                is_active=False,
                content_text=gen.chunk_text,
                content_checksum=gen.content_hash,
                char_count=gen.char_count,
                token_count=gen.token_count,
                page_number=gen.page_number,
                section_heading=gen.heading_path,
                location_metadata={
                    "start_char": gen.start_char,
                    "end_char": gen.end_char,
                    "section_title": gen.section_title,
                    "heading_path": gen.heading_path,
                    "page_number": gen.page_number,
                },
                embedding_model=self.settings.EMBEDDING_MODEL,
                embedding_version=embedding_version,
                indexing_state="pending",
            )
            self.session.add(row)
            chunk_rows.append(row)
        await self.session.flush()

        # Stage 6: Embedding resolution & inference (NEVER fake vectors)
        job.stage = "embedding"
        try:
            provider = self._embedding_provider or get_embedding_provider(self.settings)
            embed_res = await provider.embed_documents([c.content_text for c in chunk_rows])
        except EmbeddingUnavailableError as exc:
            for row in chunk_rows:
                row.indexing_state = "blocked_unconfigured"
            return await self._fail_with_preservation(
                job=job,
                source=source,
                candidate_doc=candidate_doc,
                has_working_prior=has_working_prior,
                stage="embedding",
                doc_processing_state="extracted",
                doc_indexing_state="blocked_unconfigured",
                job_status="blocked_unconfigured",
                error_code=exc.error_code,
                error_message=str(exc),
                started_mono=started_mono,
                retryable=False,
            )
        except EmbeddingExecutionError as exc:
            for row in chunk_rows:
                row.indexing_state = "failed"
            return await self._fail_with_preservation(
                job=job,
                source=source,
                candidate_doc=candidate_doc,
                has_working_prior=has_working_prior,
                stage="embedding",
                doc_processing_state="extracted",
                doc_indexing_state="failed",
                job_status="failed",
                error_code=exc.error_code,
                error_message=str(exc),
                started_mono=started_mono,
                retryable=exc.retryable,
            )

        # Stage 7: Vector indexing in Qdrant
        job.stage = "indexing_vectors"
        vector_records = [
            VectorChunkRecord(
                stable_chunk_id=row.stable_chunk_id,
                chunk_id=row.id,
                document_id=candidate_doc.id,
                source_id=source.id,
                collection_id=source.collection_id,
                document_version=doc_version,
                chunk_index=row.chunk_index,
                source_type=source.source_type,
                vector=embed_res.vectors[idx],
                content=row.content_text,
                metadata={
                    "title": candidate_doc.title,
                    "heading_path": row.section_heading or "",
                    "page_number": row.page_number,
                },
            )
            for idx, row in enumerate(chunk_rows)
        ]

        try:
            upserted_count = await self._vector_store.upsert_chunks(
                organization_id,
                vector_records,
            )
            if upserted_count != len(vector_records):
                raise VectorStoreUnavailableError(
                    "Vector upsert verification mismatch: "
                    f"{upserted_count} != {len(vector_records)}"
                )
        except VectorStoreUnavailableError as exc:
            for row in chunk_rows:
                row.indexing_state = "failed"
            return await self._fail_with_preservation(
                job=job,
                source=source,
                candidate_doc=candidate_doc,
                has_working_prior=has_working_prior,
                stage="indexing_vectors",
                doc_processing_state="extracted",
                doc_indexing_state="failed",
                job_status="failed",
                error_code=exc.error_code,
                error_message=str(exc),
                started_mono=started_mono,
                retryable=True,
            )

        # Stage 8: Atomic activation & cleanup of superseded vectors/versions
        job.stage = "verifying_index"
        completed_at = datetime.now(UTC)

        candidate_doc.embedding_model = embed_res.model
        candidate_doc.embedding_dimensions = embed_res.dimensions
        candidate_doc.embedding_version = embedding_version
        candidate_doc.indexing_state = "indexed"
        candidate_doc.error_code = None
        candidate_doc.error_message = None
        candidate_doc.last_indexed_at = completed_at

        for row in chunk_rows:
            row.is_active = True
            row.indexing_state = "indexed"
            row.embedding_model = embed_res.model
            row.embedding_version = embedding_version

        await self.repo.activate_document_version(organization_id, source.id, candidate_doc.id)
        if prior_current is not None and prior_current.id != candidate_doc.id:
            with contextlib.suppress(VectorStoreUnavailableError):
                # Best-effort old point sweep; is_current=False prevents citation verifier leaks.
                await self._vector_store.delete_by_document(organization_id, prior_current.id)

        source.status = "indexed"
        source.chunk_count = len(chunk_rows)
        source.version = doc_version
        source.error_message = None
        source.last_error_code = None
        source.last_synced_at = completed_at

        job.status = "completed"
        job.stage = "completed"
        job.completed_at = completed_at
        job.duration_ms = max(1, int((time.monotonic() - started_mono) * 1000))
        job.error_code = None
        job.safe_error_message = None

        await self.session.commit()
        await invalidate_org_dashboard_cache(organization_id, self.settings)

        return KnowledgePipelineResult(
            source_id=source.id,
            document_id=candidate_doc.id,
            job_id=job.id,
            status="completed",
            stage="completed",
            document_version=doc_version,
            chunk_count=len(chunk_rows),
        )
