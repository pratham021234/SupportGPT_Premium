"""Enterprise Knowledge Management & RAG application service."""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    AppError,
    AuthorizationError,
    ConflictError,
    DependencyUnavailableError,
    NotFoundError,
)
from app.core.logging import get_logger
from app.core.security import TenantContext
from app.integrations.ai.embeddings import (
    KnowledgeEmbeddingProvider,
    inspect_embedding_readiness,
)
from app.integrations.vector.qdrant_store import (
    QdrantVectorStore,
    VectorStoreUnavailableError,
)
from app.models.knowledge import (
    KnowledgeChunk,
    KnowledgeCollection,
    KnowledgeDocument,
    KnowledgeIngestionJob,
    KnowledgeSource,
)
from app.repositories.knowledge_repository import KnowledgeRepository
from app.services.authorization_service import AuthorizationService
from app.services.citation_verifier import (
    CitationCandidate,
    CitationVerifier,
    VerifiedCitation,
)
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.knowledge_extractors import (
    UrlFetchBlockedError,
    detect_upload_source_type,
    infer_content_type,
)
from app.services.knowledge_ingestion import (
    inspect_ingestion_dependencies,
    sanitize_filename,
    save_uploaded_bytes,
    sha256_bytes,
    sha256_text,
)
from app.services.knowledge_pipeline import KnowledgeIngestionPipeline
from app.services.retrieval_service import (
    KnowledgeAccessController,
    RetrievalResponseData,
    RetrievalService,
)
from app.services.url_security import validate_public_website_url
from app.workers.celery_app import celery_app

logger = get_logger(__name__)
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(value: str) -> str:
    slug = _SLUG_RE.sub("-", value.strip().lower()).strip("-")
    return slug[:110] or "collection"


def _delete_file_quietly(settings: Settings, storage_path: str | None) -> None:
    if not storage_path:
        return
    try:
        root = Path(settings.KNOWLEDGE_STORAGE_DIR).resolve()
        candidate = Path(storage_path).resolve()
        if (root in candidate.parents or candidate == root) and candidate.is_file():
            candidate.unlink()
    except OSError:
        return


def _read_extracted_text_if_present(settings: Settings, extracted_path: str) -> str | None:
    try:
        p = Path(extracted_path).resolve()
        root = Path(settings.KNOWLEDGE_STORAGE_DIR).resolve()
        if (root in p.parents or p == root) and p.is_file():
            return p.read_text(encoding="utf-8")
    except OSError:
        return None
    return None


class KnowledgeService:
    """Authoritative backend coordinator for collections, sources, docs, chunks & RAG."""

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
        self.authz = AuthorizationService(session)
        self.access = KnowledgeAccessController(session)
        self.verifier = CitationVerifier(self.repo)
        self._embedding_provider = embedding_provider
        self._vector_store = vector_store or QdrantVectorStore(settings)
        self._url_transport = url_transport
        self._resolve_url_dns = resolve_url_dns

    # ------------------------------------------------------------------
    # Authorization helpers
    # ------------------------------------------------------------------

    def _require_perm(self, tenant: TenantContext, permission: str) -> None:
        if not self.authz.has_permission(tenant.permissions, permission):
            raise AuthorizationError(f"Missing required permission {permission}.")

    async def _require_collection_access(
        self,
        tenant: TenantContext,
        collection_id: UUID | None,
    ) -> None:
        if collection_id is None:
            return
        allowed = await self.access.get_accessible_collection_ids(tenant=tenant)
        if collection_id not in allowed:
            raise AuthorizationError("Collection does not exist or access is restricted.")

    # ------------------------------------------------------------------
    # Collections
    # ------------------------------------------------------------------

    async def list_collections(
        self,
        *,
        tenant: TenantContext,
        include_archived: bool = False,
    ) -> tuple[list[KnowledgeCollection], dict[UUID, tuple[int, int]]]:
        self._require_perm(tenant, "knowledge.read")
        all_cols = await self.repo.list_collections(
            tenant.organization_id,
            include_archived=include_archived,
        )
        can_manage = self.authz.has_permission(tenant.permissions, "knowledge.manage_collections")
        if can_manage:
            visible = all_cols
        else:
            allowed = await self.access.get_accessible_collection_ids(
                tenant=tenant, collections=all_cols
            )
            visible = [c for c in all_cols if c.id in allowed]
        stats = await self.repo.get_collection_stats(tenant.organization_id)
        return (visible, stats)

    async def create_collection(
        self,
        *,
        tenant: TenantContext,
        name: str,
        slug: str | None,
        description: str,
        color: str,
        icon: str,
        visibility: str,
        allowed_role_ids: list[str],
    ) -> tuple[KnowledgeCollection, int, int]:
        self._require_perm(tenant, "knowledge.manage_collections")
        resolved_slug = _slugify(slug or name)
        if await self.repo.get_collection_by_slug(tenant.organization_id, resolved_slug):
            raise ConflictError(
                f"A knowledge collection with slug '{resolved_slug}' already exists."
            )

        col = KnowledgeCollection(
            organization_id=tenant.organization_id,
            name=name.strip(),
            slug=resolved_slug,
            description=description.strip(),
            color=color.strip() or "#2563eb",
            icon=icon.strip() or "folder",
            visibility=visibility,
            allowed_role_ids=list(allowed_role_ids),
            created_by_user_id=tenant.actor_id,
        )
        self.session.add(col)
        await self.session.commit()
        await self.session.refresh(col)
        await invalidate_org_dashboard_cache(tenant.organization_id, self.settings)
        return (col, 0, 0)

    async def update_collection(
        self,
        *,
        tenant: TenantContext,
        collection_id: UUID,
        name: str | None,
        description: str | None,
        color: str | None,
        icon: str | None,
        visibility: str | None,
        allowed_role_ids: list[str] | None,
        is_archived: bool | None,
    ) -> tuple[KnowledgeCollection, int, int]:
        self._require_perm(tenant, "knowledge.manage_collections")
        col = await self.repo.get_collection(tenant.organization_id, collection_id)
        if col is None:
            raise NotFoundError("Knowledge collection not found.")

        if name is not None:
            col.name = name.strip()
        if description is not None:
            col.description = description.strip()
        if color is not None:
            col.color = color.strip() or col.color
        if icon is not None:
            col.icon = icon.strip() or col.icon
        if visibility is not None:
            col.visibility = visibility
        if allowed_role_ids is not None:
            col.allowed_role_ids = list(allowed_role_ids)
        if is_archived is not None:
            col.is_archived = is_archived
            col.archived_at = datetime.now(UTC) if is_archived else None
        col.version += 1

        await self.session.commit()
        await self.session.refresh(col)
        stats = await self.repo.get_collection_stats(tenant.organization_id)
        src_cnt, doc_cnt = stats.get(col.id, (0, 0))
        await invalidate_org_dashboard_cache(tenant.organization_id, self.settings)
        return (col, src_cnt, doc_cnt)

    async def delete_collection(
        self,
        *,
        tenant: TenantContext,
        collection_id: UUID,
    ) -> None:
        self._require_perm(tenant, "knowledge.manage_collections")
        col = await self.repo.get_collection(tenant.organization_id, collection_id)
        if col is None:
            raise NotFoundError("Knowledge collection not found.")
        await self.repo.delete_collection(col)
        await self.session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self.settings)

    # ------------------------------------------------------------------
    # Sources & Ingestion Dispatch
    # ------------------------------------------------------------------

    async def _validate_collection_target(
        self,
        organization_id: UUID,
        collection_id: UUID | None,
    ) -> None:
        if collection_id is None:
            return
        col = await self.repo.get_collection(organization_id, collection_id)
        if col is None or col.is_archived:
            raise NotFoundError("Target knowledge collection does not exist or is archived.")

    async def _dispatch_or_run_pipeline(
        self,
        *,
        organization_id: UUID,
        source: KnowledgeSource,
        process_now: bool,
        force_reprocess: bool = False,
    ) -> tuple[KnowledgeIngestionJob | None, str]:
        attempt = await self.repo.next_attempt_number(organization_id, source.id)
        job = KnowledgeIngestionJob(
            organization_id=organization_id,
            source_id=source.id,
            attempt_number=attempt,
            stage="queued",
            status="queued",
        )
        self.session.add(job)
        await self.session.flush()

        deps = await inspect_ingestion_dependencies(self.settings)
        use_inline = process_now and (
            self.settings.ENVIRONMENT == "test"
            or not deps.async_worker_available
            or not deps.vector_index_available
            or self._embedding_provider is not None
            or self._url_transport is not None
        )
        if use_inline:
            await self.session.commit()
            pipeline = KnowledgeIngestionPipeline(
                self.session,
                self.settings,
                embedding_provider=self._embedding_provider,
                vector_store=self._vector_store,
                url_transport=self._url_transport,
                resolve_url_dns=self._resolve_url_dns,
            )
            res = await pipeline.ingest_source(
                organization_id=organization_id,
                source_id=source.id,
                force_reprocess=force_reprocess,
                job_id=job.id,
            )
            await self.session.refresh(source)
            refreshed_job = await self.repo.get_ingestion_job(organization_id, res.job_id)
            return (
                refreshed_job,
                res.error_message or f"Ingestion finished with status '{res.status}'.",
            )

        if deps.async_worker_available:
            try:
                task = celery_app.send_task(
                    "knowledge.ingest_source",
                    args=[str(source.id), str(organization_id), force_reprocess, str(job.id)],
                    queue="rag",
                )
                job.worker_task_id = str(getattr(task, "id", "")) or None
                await self.session.commit()
                await self.session.refresh(source)
                await self.session.refresh(job)
                return (job, "Ingestion job queued for asynchronous background worker.")
            except Exception as exc:
                logger.warning("celery_knowledge_dispatch_failed", exc_info=exc)

        job.status = "queued"
        job.stage = "queued"
        job.safe_error_message = deps.message
        await self.session.commit()
        await self.session.refresh(source)
        await self.session.refresh(job)
        return (job, deps.message)

    async def list_sources(
        self,
        *,
        tenant: TenantContext,
        collection_id: UUID | None = None,
        source_type: str | None = None,
        status_filter: str | None = None,
        search: str | None = None,
        include_archived: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeSource], int]:
        self._require_perm(tenant, "knowledge.read")
        await self._require_collection_access(tenant, collection_id)
        items, total = await self.repo.list_sources(
            tenant.organization_id,
            collection_id=collection_id,
            source_type=source_type,
            status=status_filter,
            search=search,
            include_archived=include_archived,
            limit=limit,
            offset=offset,
        )
        can_manage = self.authz.has_permission(tenant.permissions, "knowledge.manage_collections")
        if not can_manage:
            allowed_cols = await self.access.get_accessible_collection_ids(tenant=tenant)
            items = [
                src
                for src in items
                if src.collection_id is None or src.collection_id in allowed_cols
            ]
        return (items, total)

    async def upload_file_source(
        self,
        *,
        tenant: TenantContext,
        filename: str,
        raw_bytes: bytes,
        content_type: str | None,
        name: str | None = None,
        description: str = "",
        collection_id: UUID | None = None,
        process_now: bool = True,
    ) -> tuple[KnowledgeSource, KnowledgeIngestionJob | None, str]:
        self._require_perm(tenant, "knowledge.upload")
        await self._validate_collection_target(tenant.organization_id, collection_id)
        await self._require_collection_access(tenant, collection_id)

        if not raw_bytes:
            raise AppError(
                "Uploaded file is empty.",
                code="empty_file",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        if len(raw_bytes) > self.settings.KNOWLEDGE_MAX_FILE_SIZE_BYTES:
            raise AppError(
                f"File exceeds {self.settings.KNOWLEDGE_MAX_FILE_SIZE_BYTES} byte limit.",
                code="file_too_large",
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            )

        safe_name = sanitize_filename(filename or "document.txt")
        try:
            source_type = detect_upload_source_type(safe_name)
        except Exception as exc:
            raise AppError(
                str(exc),
                code="unsupported_format",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            ) from exc

        file_hash = sha256_bytes(raw_bytes)
        if await self.repo.find_active_source_by_hash(tenant.organization_id, file_hash):
            raise ConflictError("An active knowledge source with identical content already exists.")

        storage_path = await asyncio.to_thread(
            save_uploaded_bytes,
            settings=self.settings,
            organization_id=tenant.organization_id,
            extension=Path(safe_name).suffix.lower() or ".txt",
            raw_bytes=raw_bytes,
        )
        source = KnowledgeSource(
            organization_id=tenant.organization_id,
            collection_id=collection_id,
            source_type=source_type,
            name=(name or Path(safe_name).stem or safe_name).strip()[:240],
            description=description.strip(),
            status="pending",
            original_filename=safe_name,
            mime_type=infer_content_type(source_type, content_type),
            file_size_bytes=len(raw_bytes),
            storage_path=storage_path,
            content_hash=file_hash,
            chunk_count=0,
            created_by_user_id=tenant.actor_id,
            source_metadata={"uploaded_via": "knowledge_console"},
        )
        self.session.add(source)
        await self.session.flush()

        job, msg = await self._dispatch_or_run_pipeline(
            organization_id=tenant.organization_id,
            source=source,
            process_now=process_now,
        )
        await invalidate_org_dashboard_cache(tenant.organization_id, self.settings)
        return (source, job, msg)

    async def create_url_source(
        self,
        *,
        tenant: TenantContext,
        name: str,
        raw_url: str,
        description: str = "",
        collection_id: UUID | None = None,
        process_now: bool = True,
    ) -> tuple[KnowledgeSource, KnowledgeIngestionJob | None, str]:
        self._require_perm(tenant, "knowledge.upload")
        await self._validate_collection_target(tenant.organization_id, collection_id)
        await self._require_collection_access(tenant, collection_id)

        try:
            validated_url = validate_public_website_url(
                raw_url,
                resolve_dns=self._resolve_url_dns,
            )
        except (ValueError, AppError) as exc:
            raise AppError(
                str(exc),
                code="ssrf_blocked",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            ) from exc

        url_hash = sha256_text(f"url:{validated_url}")
        if await self.repo.find_active_source_by_hash(tenant.organization_id, url_hash):
            raise ConflictError("This public URL is already registered as an active source.")

        source = KnowledgeSource(
            organization_id=tenant.organization_id,
            collection_id=collection_id,
            source_type="url",
            name=name.strip(),
            description=description.strip(),
            status="pending",
            source_url=validated_url,
            mime_type="text/html; charset=utf-8",
            content_hash=url_hash,
            chunk_count=0,
            created_by_user_id=tenant.actor_id,
            source_metadata={"submitted_via": "knowledge_console"},
        )
        self.session.add(source)
        await self.session.flush()

        try:
            job, msg = await self._dispatch_or_run_pipeline(
                organization_id=tenant.organization_id,
                source=source,
                process_now=process_now,
            )
        except UrlFetchBlockedError as exc:
            raise AppError(
                str(exc),
                code=exc.error_code,
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            ) from exc

        await invalidate_org_dashboard_cache(tenant.organization_id, self.settings)
        return (source, job, msg)

    async def create_manual_source(
        self,
        *,
        tenant: TenantContext,
        name: str,
        content: str,
        source_type: str = "manual",
        description: str = "",
        collection_id: UUID | None = None,
        process_now: bool = True,
    ) -> tuple[KnowledgeSource, KnowledgeIngestionJob | None, str]:
        self._require_perm(tenant, "knowledge.upload")
        await self._validate_collection_target(tenant.organization_id, collection_id)
        await self._require_collection_access(tenant, collection_id)

        cleaned = content.strip()
        if len(cleaned) < 10:
            raise AppError(
                "Manual knowledge content must contain at least 10 characters.",
                code="content_too_short",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        content_hash = sha256_text(cleaned)
        if await self.repo.find_active_source_by_hash(tenant.organization_id, content_hash):
            raise ConflictError("An active knowledge source with identical text already exists.")

        source = KnowledgeSource(
            organization_id=tenant.organization_id,
            collection_id=collection_id,
            source_type=source_type,
            name=name.strip(),
            description=description.strip(),
            status="pending",
            mime_type="text/plain; charset=utf-8",
            file_size_bytes=len(cleaned.encode("utf-8")),
            content_hash=content_hash,
            chunk_count=0,
            created_by_user_id=tenant.actor_id,
            source_metadata={"raw_text": cleaned, "submitted_via": "knowledge_console"},
        )
        self.session.add(source)
        await self.session.flush()

        job, msg = await self._dispatch_or_run_pipeline(
            organization_id=tenant.organization_id,
            source=source,
            process_now=process_now,
        )
        await invalidate_org_dashboard_cache(tenant.organization_id, self.settings)
        return (source, job, msg)

    async def update_source(
        self,
        *,
        tenant: TenantContext,
        source_id: UUID,
        name: str | None,
        description: str | None,
        collection_id: UUID | None,
        clear_collection: bool,
        new_status: str | None,
    ) -> KnowledgeSource:
        self._require_perm(tenant, "knowledge.manage_sources")
        source = await self.repo.get_source(tenant.organization_id, source_id)
        if source is None:
            raise NotFoundError("Knowledge source not found.")
        await self._require_collection_access(tenant, source.collection_id)

        if name is not None:
            source.name = name.strip()
        if description is not None:
            source.description = description.strip()
        if clear_collection:
            source.collection_id = None
            await self.repo.sync_collection_for_source(tenant.organization_id, source.id, None)
        elif collection_id is not None:
            await self._validate_collection_target(tenant.organization_id, collection_id)
            await self._require_collection_access(tenant, collection_id)
            source.collection_id = collection_id
            await self.repo.sync_collection_for_source(
                tenant.organization_id, source.id, collection_id
            )
        if new_status is not None:
            source.status = new_status

        await self.session.commit()
        await self.session.refresh(source)
        await invalidate_org_dashboard_cache(tenant.organization_id, self.settings)
        return source

    async def reprocess_source(
        self,
        *,
        tenant: TenantContext,
        source_id: UUID,
        force_reprocess: bool = True,
    ) -> tuple[KnowledgeSource, KnowledgeIngestionJob | None, str]:
        self._require_perm(tenant, "knowledge.reprocess")
        source = await self.repo.get_source(tenant.organization_id, source_id)
        if source is None:
            raise NotFoundError("Knowledge source not found.")
        await self._require_collection_access(tenant, source.collection_id)

        active_job = await self.repo.get_running_job_for_source(tenant.organization_id, source_id)
        if active_job is not None:
            raise ConflictError("An ingestion job is already running for this knowledge source.")

        if source.status == "disabled":
            source.status = "pending"

        job, msg = await self._dispatch_or_run_pipeline(
            organization_id=tenant.organization_id,
            source=source,
            process_now=True,
            force_reprocess=force_reprocess,
        )
        await invalidate_org_dashboard_cache(tenant.organization_id, self.settings)
        return (source, job, msg)

    async def delete_source(
        self,
        *,
        tenant: TenantContext,
        source_id: UUID,
    ) -> None:
        self._require_perm(tenant, "knowledge.manage_sources")
        source = await self.repo.get_source(tenant.organization_id, source_id)
        if source is None:
            raise NotFoundError("Knowledge source not found.")
        await self._require_collection_access(tenant, source.collection_id)

        if source.status == "indexed" or source.chunk_count > 0:
            try:
                await self._vector_store.delete_by_source(tenant.organization_id, source.id)
            except VectorStoreUnavailableError as exc:
                raise DependencyUnavailableError(
                    f"Cannot delete indexed source because Qdrant cleanup failed: {exc}"
                ) from exc

        _delete_file_quietly(self.settings, source.storage_path)
        await self.repo.delete_source(source)
        await self.session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self.settings)

    # ------------------------------------------------------------------
    # Documents & Chunks
    # ------------------------------------------------------------------

    async def list_documents(
        self,
        *,
        tenant: TenantContext,
        source_id: UUID | None = None,
        collection_id: UUID | None = None,
        processing_state: str | None = None,
        indexing_state: str | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeDocument], int]:
        self._require_perm(tenant, "knowledge.read")
        await self._require_collection_access(tenant, collection_id)
        can_manage = self.authz.has_permission(tenant.permissions, "knowledge.manage_collections")
        allowed_cols = (
            None if can_manage else await self.access.get_accessible_collection_ids(tenant=tenant)
        )
        return await self.repo.list_documents(
            tenant.organization_id,
            source_id=source_id,
            collection_id=collection_id,
            processing_state=processing_state,
            indexing_state=indexing_state,
            search=search,
            allowed_collection_ids=allowed_cols,
            limit=limit,
            offset=offset,
        )

    async def get_document_detail(
        self,
        *,
        tenant: TenantContext,
        document_id: UUID,
    ) -> tuple[
        KnowledgeDocument,
        KnowledgeSource,
        str,
        list[KnowledgeChunk],
        list[KnowledgeDocument],
    ]:
        self._require_perm(tenant, "knowledge.read")
        doc = await self.repo.get_document(tenant.organization_id, document_id)
        if doc is None:
            raise NotFoundError("Knowledge document not found.")
        await self._require_collection_access(tenant, doc.collection_id)

        source = await self.repo.get_source(tenant.organization_id, doc.source_id)
        if source is None:
            raise NotFoundError("Parent knowledge source not found.")

        chunks = await self.repo.get_chunks_for_document(
            tenant.organization_id, doc.id, active_only=False
        )
        full_text = doc.content_text
        if doc.extracted_text_path:
            loaded = await asyncio.to_thread(
                _read_extracted_text_if_present,
                self.settings,
                doc.extracted_text_path,
            )
            if loaded is not None:
                full_text = loaded
        elif chunks:
            full_text = "\n\n".join(c.content_text for c in chunks)

        versions = await self.repo.list_document_versions(tenant.organization_id, doc.source_id)
        return (doc, source, full_text, chunks, versions)

    async def reprocess_document(
        self,
        *,
        tenant: TenantContext,
        document_id: UUID,
    ) -> tuple[KnowledgeSource, KnowledgeIngestionJob | None, str]:
        self._require_perm(tenant, "knowledge.reprocess")
        doc = await self.repo.get_document(tenant.organization_id, document_id)
        if doc is None:
            raise NotFoundError("Knowledge document not found.")
        return await self.reprocess_source(
            tenant=tenant,
            source_id=doc.source_id,
            force_reprocess=True,
        )

    async def delete_document(
        self,
        *,
        tenant: TenantContext,
        document_id: UUID,
    ) -> None:
        self._require_perm(tenant, "knowledge.manage_index")
        doc = await self.repo.get_document(tenant.organization_id, document_id)
        if doc is None:
            raise NotFoundError("Knowledge document not found.")
        await self._require_collection_access(tenant, doc.collection_id)

        if doc.indexing_state == "indexed":
            try:
                await self._vector_store.delete_by_document(tenant.organization_id, doc.id)
            except VectorStoreUnavailableError as exc:
                raise DependencyUnavailableError(
                    f"Cannot delete indexed document because Qdrant vector removal failed: {exc}"
                ) from exc

        doc.deleted_at = datetime.now(UTC)
        doc.is_current = False
        doc.indexing_state = "stale"
        await self.repo.deactivate_chunks_for_document(tenant.organization_id, doc.id)
        await self.session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self.settings)

    async def list_chunks(
        self,
        *,
        tenant: TenantContext,
        document_id: UUID | None = None,
        source_id: UUID | None = None,
        collection_id: UUID | None = None,
        indexing_state: str | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[tuple[KnowledgeChunk, KnowledgeDocument, KnowledgeSource]], int]:
        self._require_perm(tenant, "knowledge.inspect_chunks")
        await self._require_collection_access(tenant, collection_id)
        can_manage = self.authz.has_permission(tenant.permissions, "knowledge.manage_collections")
        allowed_cols = (
            None if can_manage else await self.access.get_accessible_collection_ids(tenant=tenant)
        )
        return await self.repo.list_chunks(
            tenant.organization_id,
            document_id=document_id,
            source_id=source_id,
            collection_id=collection_id,
            indexing_state=indexing_state,
            search=search,
            allowed_collection_ids=allowed_cols,
            limit=limit,
            offset=offset,
        )

    async def get_chunk_detail(
        self,
        *,
        tenant: TenantContext,
        chunk_id: UUID,
    ) -> tuple[KnowledgeChunk, KnowledgeDocument, KnowledgeSource]:
        self._require_perm(tenant, "knowledge.inspect_chunks")
        row = await self.repo.get_chunk_with_provenance(tenant.organization_id, chunk_id)
        if row is None:
            raise NotFoundError("Knowledge chunk not found.")
        chunk, doc, _src = row
        await self._require_collection_access(tenant, doc.collection_id)
        return row

    # ------------------------------------------------------------------
    # Retrieval, Citations, Readiness, Jobs & Gaps
    # ------------------------------------------------------------------

    async def search_knowledge(
        self,
        *,
        tenant: TenantContext,
        query: str,
        top_k: int = 5,
        similarity_threshold: float = 0.35,
        collection_id: UUID | None = None,
        source_id: UUID | None = None,
        document_id: UUID | None = None,
    ) -> RetrievalResponseData:
        service = RetrievalService(
            self.session,
            self.settings,
            embedding_provider=self._embedding_provider,
            vector_store=self._vector_store,
        )
        return await service.retrieve(
            tenant=tenant,
            query=query,
            top_k=top_k,
            similarity_threshold=similarity_threshold,
            collection_id=collection_id,
            source_id=source_id,
            document_id=document_id,
            record_log=True,
        )

    async def verify_citations(
        self,
        *,
        tenant: TenantContext,
        candidates: list[CitationCandidate],
    ) -> list[VerifiedCitation]:
        self._require_perm(tenant, "knowledge.search")
        allowed_cols = await self.access.get_accessible_collection_ids(tenant=tenant)
        return await self.verifier.verify_candidates(
            organization_id=tenant.organization_id,
            candidates=candidates,
            allowed_collection_ids=allowed_cols,
        )

    async def get_readiness(self, *, tenant: TenantContext) -> dict[str, Any]:
        self._require_perm(tenant, "knowledge.read")
        embed = inspect_embedding_readiness(self.settings)
        deps = await inspect_ingestion_dependencies(self.settings)
        indexed_vectors: int | None = None
        if deps.vector_index_available:
            try:
                indexed_vectors = await self._vector_store.count_organization_points(
                    tenant.organization_id
                )
            except VectorStoreUnavailableError:
                indexed_vectors = None

        return {
            "embedding_configured": embed.configured,
            "embedding_provider": embed.provider,
            "embedding_model": embed.model,
            "embedding_dimensions": embed.dimensions,
            "embedding_status": embed.status,
            "embedding_message": embed.message,
            "redis_status": deps.redis_status,
            "qdrant_status": deps.qdrant_status,
            "async_worker_available": deps.async_worker_available,
            "vector_index_available": deps.vector_index_available,
            "indexed_vector_count": indexed_vectors,
            "dependency_message": deps.message,
            "pipeline_ready": embed.configured and deps.vector_index_available,
        }

    async def get_overview(self, *, tenant: TenantContext) -> dict[str, Any]:
        self._require_perm(tenant, "knowledge.read")
        counts = await self.repo.get_overview_counts(tenant.organization_id)
        readiness = await self.get_readiness(tenant=tenant)
        recent_sources, _ = await self.repo.list_sources(tenant.organization_id, limit=6)
        recent_jobs, _ = await self.repo.list_ingestion_jobs(tenant.organization_id, limit=8)
        return {
            "organization_id": tenant.organization_id,
            "generated_at": datetime.now(UTC),
            **counts,
            "readiness": readiness,
            "recent_sources": recent_sources,
            "recent_jobs": recent_jobs,
        }

    async def list_jobs(
        self,
        *,
        tenant: TenantContext,
        source_id: UUID | None = None,
        status_filter: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeIngestionJob], int]:
        self._require_perm(tenant, "knowledge.read")
        return await self.repo.list_ingestion_jobs(
            tenant.organization_id,
            source_id=source_id,
            status=status_filter,
            limit=limit,
            offset=offset,
        )

    async def get_gaps(self, *, tenant: TenantContext) -> dict[str, Any]:
        self._require_perm(tenant, "knowledge.read")
        clusters = await self.repo.get_insufficient_query_clusters(tenant.organization_id)
        failed_sources, _ = await self.repo.list_sources(
            tenant.organization_id, status="failed", limit=15
        )
        blocked_docs, _ = await self.repo.list_documents(
            tenant.organization_id, indexing_state="blocked_unconfigured", limit=15
        )
        return {
            "insufficient_queries": clusters,
            "failed_sources": failed_sources,
            "blocked_documents": blocked_docs,
        }
