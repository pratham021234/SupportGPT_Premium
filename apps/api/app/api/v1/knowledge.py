"""Authenticated Enterprise Knowledge Management, Ingestion & RAG Retrieval API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth
from app.core.config import Settings, get_settings
from app.core.csrf import enforce_csrf_protection
from app.core.exceptions import AuthorizationError
from app.core.security import TenantContext
from app.db.session import get_db
from app.models.knowledge import (
    KnowledgeChunk,
    KnowledgeCollection,
    KnowledgeDocument,
    KnowledgeIngestionJob,
    KnowledgeSource,
)
from app.schemas.knowledge import (
    CitationResultItem,
    CitationVerifyRequest,
    CitationVerifyResponse,
    InsufficientQueryGapItem,
    KnowledgeActionResponse,
    KnowledgeChunkItem,
    KnowledgeChunkListResponse,
    KnowledgeCollectionCreateRequest,
    KnowledgeCollectionItem,
    KnowledgeCollectionListResponse,
    KnowledgeCollectionUpdateRequest,
    KnowledgeDeleteResponse,
    KnowledgeDocumentDetailResponse,
    KnowledgeDocumentListResponse,
    KnowledgeDocumentSummaryItem,
    KnowledgeGapsResponse,
    KnowledgeIngestionJobItem,
    KnowledgeIngestionJobListResponse,
    KnowledgeManualSourceCreateRequest,
    KnowledgeOverviewResponse,
    KnowledgeReadinessResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    KnowledgeSourceItem,
    KnowledgeSourceListResponse,
    KnowledgeSourceUpdateRequest,
    KnowledgeUrlSourceCreateRequest,
)
from app.services.citation_verifier import CitationCandidate, VerifiedCitation
from app.services.knowledge_service import KnowledgeService

router = APIRouter()


def _require_tenant(auth_ctx: AuthenticatedContext) -> TenantContext:
    if auth_ctx.tenant is None:
        raise AuthorizationError("An active organization workspace is required.")
    return auth_ctx.tenant


def _map_collection(
    col: KnowledgeCollection,
    source_count: int = 0,
    document_count: int = 0,
) -> KnowledgeCollectionItem:
    return KnowledgeCollectionItem(
        id=col.id,
        organization_id=col.organization_id,
        name=col.name,
        slug=col.slug,
        description=col.description,
        color=col.color,
        icon=col.icon,
        visibility=col.visibility,
        allowed_role_ids=list(col.allowed_role_ids or []),
        is_archived=col.is_archived,
        archived_at=col.archived_at,
        source_count=source_count,
        document_count=document_count,
        version=col.version,
        created_at=col.created_at,
        updated_at=col.updated_at,
    )


def _map_source(src: KnowledgeSource) -> KnowledgeSourceItem:
    return KnowledgeSourceItem(
        id=src.id,
        organization_id=src.organization_id,
        collection_id=src.collection_id,
        source_type=src.source_type,
        name=src.name,
        description=src.description,
        status=src.status,
        source_url=src.source_url,
        original_filename=src.original_filename,
        mime_type=src.mime_type,
        file_size_bytes=src.file_size_bytes,
        content_hash=src.content_hash,
        chunk_count=src.chunk_count,
        error_message=src.error_message,
        last_error_code=src.last_error_code,
        last_synced_at=src.last_synced_at,
        last_attempted_at=src.last_attempted_at,
        version=src.version,
        archived_at=src.archived_at,
        created_at=src.created_at,
        updated_at=src.updated_at,
    )


def _map_document(doc: KnowledgeDocument) -> KnowledgeDocumentSummaryItem:
    return KnowledgeDocumentSummaryItem(
        id=doc.id,
        organization_id=doc.organization_id,
        source_id=doc.source_id,
        collection_id=doc.collection_id,
        title=doc.title,
        content_type=doc.content_type,
        excerpt=doc.content_text[:600],
        content_hash=doc.content_hash,
        char_count=doc.char_count,
        token_estimate=doc.token_estimate,
        chunk_count=doc.chunk_count,
        processing_state=doc.processing_state,
        indexing_state=doc.indexing_state,
        embedding_model=doc.embedding_model,
        embedding_dimensions=doc.embedding_dimensions,
        document_version=doc.document_version,
        is_current=doc.is_current,
        error_code=doc.error_code,
        error_message=doc.error_message,
        last_indexed_at=doc.last_indexed_at,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _map_chunk(
    chunk: KnowledgeChunk,
    doc: KnowledgeDocument | None = None,
    src: KnowledgeSource | None = None,
) -> KnowledgeChunkItem:
    return KnowledgeChunkItem(
        id=chunk.id,
        organization_id=chunk.organization_id,
        document_id=chunk.document_id,
        source_id=chunk.source_id,
        collection_id=chunk.collection_id,
        document_title=doc.title if doc is not None else None,
        source_name=src.name if src is not None else None,
        source_type=src.source_type if src is not None else None,
        stable_chunk_id=chunk.stable_chunk_id,
        chunk_index=chunk.chunk_index,
        document_version=chunk.document_version,
        is_active=chunk.is_active,
        content_text=chunk.content_text,
        content_checksum=chunk.content_checksum,
        char_count=chunk.char_count,
        token_count=chunk.token_count,
        page_number=chunk.page_number,
        section_heading=chunk.section_heading,
        location_metadata=dict(chunk.location_metadata or {}),
        embedding_model=chunk.embedding_model,
        embedding_version=chunk.embedding_version,
        indexing_state=chunk.indexing_state,
        created_at=chunk.created_at,
        updated_at=chunk.updated_at,
    )


def _map_job(job: KnowledgeIngestionJob) -> KnowledgeIngestionJobItem:
    return KnowledgeIngestionJobItem(
        id=job.id,
        organization_id=job.organization_id,
        source_id=job.source_id,
        document_id=job.document_id,
        attempt_number=job.attempt_number,
        stage=job.stage,
        status=job.status,
        started_at=job.started_at,
        completed_at=job.completed_at,
        duration_ms=job.duration_ms,
        error_code=job.error_code,
        safe_error_message=job.safe_error_message,
        retry_count=job.retry_count,
        max_retries=job.max_retries,
        next_retry_at=job.next_retry_at,
        worker_task_id=job.worker_task_id,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _map_citation(cit: VerifiedCitation) -> CitationResultItem:
    return CitationResultItem(
        verified=cit.verified,
        rejection_reason=cit.rejection_reason,
        chunk_id=cit.chunk_id,
        stable_chunk_id=cit.stable_chunk_id,
        document_id=cit.document_id,
        document_title=cit.document_title,
        document_version=cit.document_version,
        source_id=cit.source_id,
        source_name=cit.source_name,
        source_type=cit.source_type,
        source_url=cit.source_url,
        collection_id=cit.collection_id,
        collection_name=cit.collection_name,
        page_number=cit.page_number,
        section_heading=cit.section_heading,
        excerpt=cit.excerpt,
        similarity_score=cit.similarity_score,
    )


@router.get("/knowledge/overview", response_model=KnowledgeOverviewResponse)
async def get_knowledge_overview(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeOverviewResponse:
    tenant = _require_tenant(auth_ctx)
    data = await KnowledgeService(db, settings).get_overview(tenant=tenant)
    return KnowledgeOverviewResponse(
        organization_id=data["organization_id"],
        generated_at=data["generated_at"],
        total_collections=data["total_collections"],
        total_sources=data["total_sources"],
        indexed_sources=data["indexed_sources"],
        processing_sources=data["processing_sources"],
        pending_sources=data["pending_sources"],
        failed_sources=data["failed_sources"],
        disabled_sources=data["disabled_sources"],
        total_documents=data["total_documents"],
        indexed_documents=data["indexed_documents"],
        processing_documents=data["processing_documents"],
        blocked_documents=data["blocked_documents"],
        failed_documents=data["failed_documents"],
        indexed_chunks=data["indexed_chunks"],
        total_chunks=data["total_chunks"],
        insufficient_evidence_queries=data["insufficient_evidence_queries"],
        readiness=KnowledgeReadinessResponse(**data["readiness"]),
        recent_sources=[_map_source(s) for s in data["recent_sources"]],
        recent_jobs=[_map_job(j) for j in data["recent_jobs"]],
    )


@router.get("/knowledge/readiness", response_model=KnowledgeReadinessResponse)
async def get_knowledge_readiness(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeReadinessResponse:
    tenant = _require_tenant(auth_ctx)
    data = await KnowledgeService(db, settings).get_readiness(tenant=tenant)
    return KnowledgeReadinessResponse(**data)


@router.get("/knowledge/jobs", response_model=KnowledgeIngestionJobListResponse)
async def list_knowledge_jobs(
    source_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeIngestionJobListResponse:
    tenant = _require_tenant(auth_ctx)
    jobs, total = await KnowledgeService(db, settings).list_jobs(
        tenant=tenant,
        source_id=source_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    return KnowledgeIngestionJobListResponse(items=[_map_job(j) for j in jobs], total=total)


@router.get("/knowledge/gaps", response_model=KnowledgeGapsResponse)
async def get_knowledge_gaps(
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeGapsResponse:
    tenant = _require_tenant(auth_ctx)
    data = await KnowledgeService(db, settings).get_gaps(tenant=tenant)
    return KnowledgeGapsResponse(
        insufficient_queries=[
            InsufficientQueryGapItem(
                query_text=q,
                occurrence_count=cnt,
                best_score=score,
                last_seen_at=seen,
            )
            for q, cnt, score, seen in data["insufficient_queries"]
        ],
        failed_sources=[_map_source(s) for s in data["failed_sources"]],
        blocked_documents=[_map_document(d) for d in data["blocked_documents"]],
    )


@router.get("/knowledge/collections", response_model=KnowledgeCollectionListResponse)
async def list_collections(
    include_archived: bool = Query(default=False),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeCollectionListResponse:
    tenant = _require_tenant(auth_ctx)
    cols, stats = await KnowledgeService(db, settings).list_collections(
        tenant=tenant, include_archived=include_archived
    )
    return KnowledgeCollectionListResponse(
        items=[_map_collection(c, *stats.get(c.id, (0, 0))) for c in cols],
        total=len(cols),
    )


@router.post(
    "/knowledge/collections",
    response_model=KnowledgeCollectionItem,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def create_collection(
    payload: KnowledgeCollectionCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeCollectionItem:
    tenant = _require_tenant(auth_ctx)
    col, src_cnt, doc_cnt = await KnowledgeService(db, settings).create_collection(
        tenant=tenant,
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
        color=payload.color,
        icon=payload.icon,
        visibility=payload.visibility,
        allowed_role_ids=payload.allowed_role_ids,
    )
    return _map_collection(col, src_cnt, doc_cnt)


@router.patch(
    "/knowledge/collections/{collection_id}",
    response_model=KnowledgeCollectionItem,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def update_collection(
    collection_id: UUID,
    payload: KnowledgeCollectionUpdateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeCollectionItem:
    tenant = _require_tenant(auth_ctx)
    col, src_cnt, doc_cnt = await KnowledgeService(db, settings).update_collection(
        tenant=tenant,
        collection_id=collection_id,
        name=payload.name,
        description=payload.description,
        color=payload.color,
        icon=payload.icon,
        visibility=payload.visibility,
        allowed_role_ids=payload.allowed_role_ids,
        is_archived=payload.is_archived,
    )
    return _map_collection(col, src_cnt, doc_cnt)


@router.delete(
    "/knowledge/collections/{collection_id}",
    response_model=KnowledgeDeleteResponse,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def delete_collection(
    collection_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDeleteResponse:
    tenant = _require_tenant(auth_ctx)
    await KnowledgeService(db, settings).delete_collection(
        tenant=tenant, collection_id=collection_id
    )
    return KnowledgeDeleteResponse(
        deleted=True,
        id=collection_id,
        message="Knowledge collection deleted.",
    )


@router.get("/knowledge/sources", response_model=KnowledgeSourceListResponse)
async def list_sources(
    collection_id: UUID | None = Query(default=None),
    source_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=160),
    include_archived: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceListResponse:
    tenant = _require_tenant(auth_ctx)
    items, total = await KnowledgeService(db, settings).list_sources(
        tenant=tenant,
        collection_id=collection_id,
        source_type=source_type,
        status_filter=status_filter,
        search=search,
        include_archived=include_archived,
        limit=limit,
        offset=offset,
    )
    return KnowledgeSourceListResponse(items=[_map_source(s) for s in items], total=total)


@router.post(
    "/knowledge/sources/upload",
    response_model=KnowledgeActionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def upload_knowledge_source(
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    description: str = Form(default=""),
    collection_id: UUID | None = Form(default=None),
    process_now: bool = Form(default=True),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeActionResponse:
    tenant = _require_tenant(auth_ctx)
    raw = await file.read()
    src, job, msg = await KnowledgeService(db, settings).upload_file_source(
        tenant=tenant,
        filename=file.filename or "document.txt",
        raw_bytes=raw,
        content_type=file.content_type,
        name=name,
        description=description,
        collection_id=collection_id,
        process_now=process_now,
    )
    return KnowledgeActionResponse(
        source=_map_source(src),
        job=_map_job(job) if job is not None else None,
        message=msg,
    )


@router.post(
    "/knowledge/sources/url",
    response_model=KnowledgeActionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def create_url_source(
    payload: KnowledgeUrlSourceCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeActionResponse:
    tenant = _require_tenant(auth_ctx)
    src, job, msg = await KnowledgeService(db, settings).create_url_source(
        tenant=tenant,
        name=payload.name,
        raw_url=payload.url,
        description=payload.description,
        collection_id=payload.collection_id,
        process_now=payload.process_now,
    )
    return KnowledgeActionResponse(
        source=_map_source(src),
        job=_map_job(job) if job is not None else None,
        message=msg,
    )


@router.post(
    "/knowledge/sources/manual",
    response_model=KnowledgeActionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def create_manual_source(
    payload: KnowledgeManualSourceCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeActionResponse:
    tenant = _require_tenant(auth_ctx)
    src, job, msg = await KnowledgeService(db, settings).create_manual_source(
        tenant=tenant,
        name=payload.name,
        content=payload.content,
        source_type=payload.source_type,
        description=payload.description,
        collection_id=payload.collection_id,
        process_now=payload.process_now,
    )
    return KnowledgeActionResponse(
        source=_map_source(src),
        job=_map_job(job) if job is not None else None,
        message=msg,
    )


@router.patch(
    "/knowledge/sources/{source_id}",
    response_model=KnowledgeSourceItem,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def update_source(
    source_id: UUID,
    payload: KnowledgeSourceUpdateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSourceItem:
    tenant = _require_tenant(auth_ctx)
    src = await KnowledgeService(db, settings).update_source(
        tenant=tenant,
        source_id=source_id,
        name=payload.name,
        description=payload.description,
        collection_id=payload.collection_id,
        clear_collection=payload.clear_collection,
        new_status=payload.status,
    )
    return _map_source(src)


@router.post(
    "/knowledge/sources/{source_id}/reprocess",
    response_model=KnowledgeActionResponse,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def reprocess_source(
    source_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeActionResponse:
    tenant = _require_tenant(auth_ctx)
    src, job, msg = await KnowledgeService(db, settings).reprocess_source(
        tenant=tenant,
        source_id=source_id,
    )
    return KnowledgeActionResponse(
        source=_map_source(src),
        job=_map_job(job) if job is not None else None,
        message=msg,
    )


@router.delete(
    "/knowledge/sources/{source_id}",
    response_model=KnowledgeDeleteResponse,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def delete_source(
    source_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDeleteResponse:
    tenant = _require_tenant(auth_ctx)
    await KnowledgeService(db, settings).delete_source(tenant=tenant, source_id=source_id)
    return KnowledgeDeleteResponse(
        deleted=True,
        id=source_id,
        message="Knowledge source and indexed vectors deleted.",
    )


@router.get("/knowledge/documents", response_model=KnowledgeDocumentListResponse)
async def list_documents(
    source_id: UUID | None = Query(default=None),
    collection_id: UUID | None = Query(default=None),
    processing_state: str | None = Query(default=None),
    indexing_state: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=160),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocumentListResponse:
    tenant = _require_tenant(auth_ctx)
    docs, total = await KnowledgeService(db, settings).list_documents(
        tenant=tenant,
        source_id=source_id,
        collection_id=collection_id,
        processing_state=processing_state,
        indexing_state=indexing_state,
        search=search,
        limit=limit,
        offset=offset,
    )
    return KnowledgeDocumentListResponse(items=[_map_document(d) for d in docs], total=total)


@router.get("/knowledge/documents/{document_id}", response_model=KnowledgeDocumentDetailResponse)
async def get_document_detail(
    document_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocumentDetailResponse:
    tenant = _require_tenant(auth_ctx)
    doc, src, full_text, chunks, versions = await KnowledgeService(
        db, settings
    ).get_document_detail(tenant=tenant, document_id=document_id)
    return KnowledgeDocumentDetailResponse(
        document=_map_document(doc),
        source=_map_source(src),
        full_text=full_text,
        chunks=[_map_chunk(c, doc, src) for c in chunks],
        versions=[_map_document(v) for v in versions],
    )


@router.post(
    "/knowledge/documents/{document_id}/reprocess",
    response_model=KnowledgeActionResponse,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def reprocess_document(
    document_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeActionResponse:
    tenant = _require_tenant(auth_ctx)
    src, job, msg = await KnowledgeService(db, settings).reprocess_document(
        tenant=tenant, document_id=document_id
    )
    return KnowledgeActionResponse(
        source=_map_source(src),
        job=_map_job(job) if job is not None else None,
        message=msg,
    )


@router.delete(
    "/knowledge/documents/{document_id}",
    response_model=KnowledgeDeleteResponse,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def delete_document(
    document_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDeleteResponse:
    tenant = _require_tenant(auth_ctx)
    await KnowledgeService(db, settings).delete_document(
        tenant=tenant, document_id=document_id
    )
    return KnowledgeDeleteResponse(
        deleted=True,
        id=document_id,
        message="Document marked deleted and removed from active index.",
    )


@router.get("/knowledge/chunks", response_model=KnowledgeChunkListResponse)
async def list_chunks(
    document_id: UUID | None = Query(default=None),
    source_id: UUID | None = Query(default=None),
    collection_id: UUID | None = Query(default=None),
    indexing_state: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=160),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeChunkListResponse:
    tenant = _require_tenant(auth_ctx)
    rows, total = await KnowledgeService(db, settings).list_chunks(
        tenant=tenant,
        document_id=document_id,
        source_id=source_id,
        collection_id=collection_id,
        indexing_state=indexing_state,
        search=search,
        limit=limit,
        offset=offset,
    )
    return KnowledgeChunkListResponse(
        items=[_map_chunk(c, d, s) for c, d, s in rows],
        total=total,
    )


@router.get("/knowledge/chunks/{chunk_id}", response_model=KnowledgeChunkItem)
async def get_chunk_detail(
    chunk_id: UUID,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeChunkItem:
    tenant = _require_tenant(auth_ctx)
    chunk, doc, src = await KnowledgeService(db, settings).get_chunk_detail(
        tenant=tenant, chunk_id=chunk_id
    )
    return _map_chunk(chunk, doc, src)


@router.post(
    "/knowledge/search",
    response_model=KnowledgeSearchResponse,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def search_knowledge(
    payload: KnowledgeSearchRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSearchResponse:
    tenant = _require_tenant(auth_ctx)
    res = await KnowledgeService(db, settings).search_knowledge(
        tenant=tenant,
        query=payload.query,
        top_k=payload.top_k,
        similarity_threshold=payload.similarity_threshold,
        collection_id=payload.collection_id,
        source_id=payload.source_id,
        document_id=payload.document_id,
    )
    return KnowledgeSearchResponse(
        query=res.query,
        status=res.status,
        insufficient_evidence=res.insufficient_evidence,
        message=res.message,
        top_k=res.top_k,
        similarity_threshold=res.similarity_threshold,
        total_hits=res.total_hits,
        latency_ms=res.latency_ms,
        embedding_model=res.embedding_model,
        results=[_map_citation(item) for item in res.results],
        retrieval_log_id=res.retrieval_log_id,
    )


@router.post(
    "/knowledge/citations/verify",
    response_model=CitationVerifyResponse,
    dependencies=[Depends(enforce_csrf_protection)],
)
async def verify_citations(
    payload: CitationVerifyRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> CitationVerifyResponse:
    tenant = _require_tenant(auth_ctx)
    checked = await KnowledgeService(db, settings).verify_citations(
        tenant=tenant,
        candidates=[
            CitationCandidate(
                chunk_id=c.chunk_id,
                stable_chunk_id=c.stable_chunk_id,
                score=c.score,
            )
            for c in payload.citations
        ],
    )
    verified_count = sum(1 for item in checked if item.verified)
    return CitationVerifyResponse(
        total_checked=len(checked),
        verified_count=verified_count,
        rejected_count=len(checked) - verified_count,
        items=[_map_citation(item) for item in checked],
    )
