"""Organization-scoped knowledge source onboarding service with safe validation and storage."""

from __future__ import annotations

import asyncio
import contextlib
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, AuthorizationError, ConflictError
from app.core.security import TenantContext
from app.models.knowledge import KnowledgeDocument, KnowledgeSource
from app.repositories.onboarding_repository import OnboardingRepository
from app.schemas.onboarding import (
    IngestionDependencyResponse,
    KnowledgeFaqCreateRequest,
    KnowledgeSourceResponse,
    KnowledgeSourcesListResponse,
    KnowledgeWebsiteCreateRequest,
)
from app.services.authorization_service import AuthorizationService
from app.services.dashboard_cache import invalidate_org_dashboard_cache
from app.services.knowledge_ingestion import (
    ParsedChunk,
    chunk_text,
    detect_file_source_type,
    extract_text_from_file,
    inspect_ingestion_dependencies,
    save_uploaded_bytes,
    sha256_bytes,
    sha256_text,
)
from app.services.url_security import validate_public_website_url
from app.workers.celery_app import celery_app


def _unlink_staged_file(storage_path: str) -> None:
    with contextlib.suppress(OSError):
        Path(storage_path).unlink(missing_ok=True)


def _to_source_response(src: KnowledgeSource) -> KnowledgeSourceResponse:
    return KnowledgeSourceResponse(
        id=src.id,
        organization_id=src.organization_id,
        workspace_id=src.workspace_id,
        source_type=src.source_type,
        name=src.name,
        status=src.status,  # type: ignore[arg-type]
        source_url=src.source_url,
        original_filename=src.original_filename,
        mime_type=src.mime_type,
        file_size_bytes=src.file_size_bytes,
        chunk_count=src.chunk_count,
        error_message=src.error_message,
        source_metadata=dict(src.source_metadata),
        last_synced_at=src.last_synced_at,
        created_at=src.created_at,
        updated_at=src.updated_at,
    )


class KnowledgeOnboardingService:
    """Manages knowledge source onboarding without falsifying vector indexing completion."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repo = OnboardingRepository(session)
        self._authz = AuthorizationService(session)

    async def list_sources(self, *, tenant: TenantContext) -> KnowledgeSourcesListResponse:
        if not self._authz.has_permission(tenant.permissions, "knowledge.read"):
            raise AuthorizationError("Missing required permission knowledge.read.")
        sources = await self._repo.list_knowledge_sources(tenant.organization_id)
        deps = await inspect_ingestion_dependencies(self._settings)
        return KnowledgeSourcesListResponse(
            sources=[_to_source_response(s) for s in sources],
            dependencies=IngestionDependencyResponse(
                redis_status=deps.redis_status,
                qdrant_status=deps.qdrant_status,
                async_worker_available=deps.async_worker_available,
                vector_index_available=deps.vector_index_available,
                message=deps.message,
            ),
            total=len(sources),
        )

    def _stage_documents(
        self,
        *,
        organization_id: UUID,
        source_id: UUID,
        chunks: list[ParsedChunk],
    ) -> None:
        for ch in chunks:
            self._session.add(
                KnowledgeDocument(
                    organization_id=organization_id,
                    source_id=source_id,
                    title=ch.title,
                    chunk_index=ch.chunk_index,
                    content_text=ch.content_text,
                    content_hash=ch.content_hash,
                    token_estimate=ch.token_estimate,
                    doc_metadata={"staged": True},
                )
            )

    async def _try_dispatch_async_ingestion(
        self,
        *,
        source: KnowledgeSource,
        tenant: TenantContext,
        mark_failed_when_unavailable: bool = False,
    ) -> None:
        deps = await inspect_ingestion_dependencies(self._settings)
        metadata = dict(source.source_metadata)
        metadata["redis_status"] = deps.redis_status
        metadata["qdrant_status"] = deps.qdrant_status

        if deps.async_worker_available and deps.vector_index_available:
            try:
                task = celery_app.send_task(
                    "knowledge.ingest_source",
                    args=[str(source.id), str(tenant.organization_id)],
                    queue="rag",
                )
                source.status = "processing"
                source.error_message = None
                metadata["celery_task_id"] = str(task.id)
                metadata["dependency_note"] = "Dispatched to RAG ingestion queue."
            except Exception as exc:
                source.status = "failed" if mark_failed_when_unavailable else "pending"
                source.error_message = f"Worker dispatch failed ({type(exc).__name__})."
                metadata["dependency_note"] = source.error_message
        else:
            metadata["dependency_note"] = deps.message
            if mark_failed_when_unavailable:
                source.status = "failed"
                source.error_message = deps.message
            else:
                source.status = "pending"
                source.error_message = None

        source.source_metadata = metadata

    async def _mark_knowledge_step_progress(self, tenant: TenantContext) -> None:
        onboarding = await self._repo.get_or_create_onboarding(
            organization_id=tenant.organization_id, actor_user_id=tenant.actor_id
        )
        if onboarding.status == "not_started":
            onboarding.status = "in_progress"
        completed = list(onboarding.completed_steps)
        if "knowledge_sources" not in completed:
            completed.append("knowledge_sources")
            onboarding.completed_steps = completed
        self._repo.assert_and_bump_version(
            onboarding, expected_version=None, actor_user_id=tenant.actor_id
        )

    async def upload_file_source(
        self,
        *,
        tenant: TenantContext,
        filename: str,
        content_type: str | None,
        raw_bytes: bytes,
        display_name: str | None,
        request_id: str | None = None,
    ) -> KnowledgeSourceResponse:
        if not self._authz.has_permission(tenant.permissions, "knowledge.create"):
            raise AuthorizationError("Missing required permission knowledge.create.")

        if len(raw_bytes) > self._settings.KNOWLEDGE_MAX_FILE_SIZE_BYTES:
            max_mb = self._settings.KNOWLEDGE_MAX_FILE_SIZE_BYTES // (1024 * 1024)
            raise AppError(
                f"Uploaded file exceeds the {max_mb} MB limit.",
                code="file_too_large",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        source_type, safe_filename = detect_file_source_type(filename, content_type)
        content_hash = sha256_bytes(raw_bytes)
        duplicate = await self._repo.find_active_knowledge_source_by_hash(
            tenant.organization_id, content_hash
        )
        if duplicate is not None:
            raise ConflictError(
                f"Identical content already exists in source '{duplicate.name}'.",
                code="duplicate_knowledge_source",
            )

        resolved_name = (display_name or safe_filename).strip()[:240]
        chunks, parse_meta = extract_text_from_file(
            source_type=source_type,
            raw_bytes=raw_bytes,
            title=resolved_name,
        )

        storage_path = save_uploaded_bytes(
            settings=self._settings,
            organization_id=tenant.organization_id,
            extension=Path(safe_filename).suffix,
            raw_bytes=raw_bytes,
        )
        workspace = await self._repo.get_default_workspace(tenant.organization_id)

        source = KnowledgeSource(
            organization_id=tenant.organization_id,
            workspace_id=workspace.id if workspace else None,
            source_type=source_type,
            name=resolved_name,
            status="pending",
            original_filename=safe_filename,
            mime_type=content_type,
            file_size_bytes=len(raw_bytes),
            storage_path=storage_path,
            content_hash=content_hash,
            chunk_count=len(chunks),
            source_metadata=parse_meta,
            created_by_user_id=tenant.actor_id,
        )
        self._session.add(source)
        await self._session.flush()

        self._stage_documents(
            organization_id=tenant.organization_id,
            source_id=source.id,
            chunks=chunks,
        )
        await self._try_dispatch_async_ingestion(source=source, tenant=tenant)

        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="knowledge.source.created",
            target_type="knowledge_source",
            target_id=source.id,
            request_id=request_id,
            event_metadata={
                "source_type": source_type,
                "name": source.name,
                "status": source.status,
            },
        )
        self._repo.add_operational_event(
            organization_id=tenant.organization_id,
            workspace_id=source.workspace_id,
            event_type="knowledge.source.added",
            category="knowledge",
            outcome="info",
            actor_user_id=tenant.actor_id,
            subject_type="knowledge_source",
            subject_id=source.id,
            summary=(
                f"Staged {source_type.upper()} knowledge source '{source.name}' ({source.status})."
            ),
            event_metadata={"source_type": source_type, "status": source.status},
        )
        await self._mark_knowledge_step_progress(tenant)
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        return _to_source_response(source)

    async def create_website_source(
        self,
        *,
        tenant: TenantContext,
        payload: KnowledgeWebsiteCreateRequest,
        request_id: str | None = None,
    ) -> KnowledgeSourceResponse:
        if not self._authz.has_permission(tenant.permissions, "knowledge.create"):
            raise AuthorizationError("Missing required permission knowledge.create.")

        normalized_url = validate_public_website_url(payload.source_url, resolve_dns=True)
        content_hash = sha256_text(f"website:{normalized_url}")
        duplicate = await self._repo.find_active_knowledge_source_by_hash(
            tenant.organization_id, content_hash
        )
        if duplicate is not None:
            raise ConflictError(
                f"Website URL is already registered under source '{duplicate.name}'.",
                code="duplicate_knowledge_source",
            )

        workspace = await self._repo.get_default_workspace(tenant.organization_id)
        source = KnowledgeSource(
            organization_id=tenant.organization_id,
            workspace_id=workspace.id if workspace else None,
            source_type="website",
            name=payload.name,
            status="pending",
            source_url=normalized_url,
            content_hash=content_hash,
            chunk_count=0,
            source_metadata={"crawl_status": "awaiting_worker"},
            created_by_user_id=tenant.actor_id,
        )
        self._session.add(source)
        await self._session.flush()

        await self._try_dispatch_async_ingestion(source=source, tenant=tenant)
        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="knowledge.source.created",
            target_type="knowledge_source",
            target_id=source.id,
            request_id=request_id,
            event_metadata={
                "source_type": "website",
                "url": normalized_url,
                "status": source.status,
            },
        )
        self._repo.add_operational_event(
            organization_id=tenant.organization_id,
            workspace_id=source.workspace_id,
            event_type="knowledge.source.added",
            category="knowledge",
            outcome="info",
            actor_user_id=tenant.actor_id,
            subject_type="knowledge_source",
            subject_id=source.id,
            summary=f"Registered website knowledge source '{source.name}' ({source.status}).",
            event_metadata={"source_type": "website", "status": source.status},
        )
        await self._mark_knowledge_step_progress(tenant)
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        return _to_source_response(source)

    async def create_faq_source(
        self,
        *,
        tenant: TenantContext,
        payload: KnowledgeFaqCreateRequest,
        request_id: str | None = None,
    ) -> KnowledgeSourceResponse:
        if not self._authz.has_permission(tenant.permissions, "knowledge.create"):
            raise AuthorizationError("Missing required permission knowledge.create.")

        formatted_body = f"Question: {payload.question}\n\nAnswer: {payload.answer}"
        content_hash = sha256_text(f"faq:{formatted_body.lower()}")
        duplicate = await self._repo.find_active_knowledge_source_by_hash(
            tenant.organization_id, content_hash
        )
        if duplicate is not None:
            raise ConflictError(
                f"Identical FAQ entry already exists under '{duplicate.name}'.",
                code="duplicate_knowledge_source",
            )

        chunks = chunk_text(payload.name, formatted_body)
        workspace = await self._repo.get_default_workspace(tenant.organization_id)
        source = KnowledgeSource(
            organization_id=tenant.organization_id,
            workspace_id=workspace.id if workspace else None,
            source_type="faq",
            name=payload.name,
            status="pending",
            content_hash=content_hash,
            chunk_count=len(chunks),
            source_metadata={"question": payload.question, "extracted_chunk_count": len(chunks)},
            created_by_user_id=tenant.actor_id,
        )
        self._session.add(source)
        await self._session.flush()

        self._stage_documents(
            organization_id=tenant.organization_id,
            source_id=source.id,
            chunks=chunks,
        )
        await self._try_dispatch_async_ingestion(source=source, tenant=tenant)

        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="knowledge.source.created",
            target_type="knowledge_source",
            target_id=source.id,
            request_id=request_id,
            event_metadata={"source_type": "faq", "name": source.name, "status": source.status},
        )
        self._repo.add_operational_event(
            organization_id=tenant.organization_id,
            workspace_id=source.workspace_id,
            event_type="knowledge.source.added",
            category="knowledge",
            outcome="info",
            actor_user_id=tenant.actor_id,
            subject_type="knowledge_source",
            subject_id=source.id,
            summary=f"Added FAQ knowledge entry '{source.name}' ({source.status}).",
            event_metadata={"source_type": "faq", "status": source.status},
        )
        await self._mark_knowledge_step_progress(tenant)
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        return _to_source_response(source)

    async def update_source_status(
        self,
        *,
        tenant: TenantContext,
        source_id: UUID,
        action: str,
        request_id: str | None = None,
    ) -> KnowledgeSourceResponse:
        if not self._authz.has_permission(tenant.permissions, "knowledge.update"):
            raise AuthorizationError("Missing required permission knowledge.update.")

        source = await self._repo.get_knowledge_source(source_id, tenant.organization_id)
        if source is None:
            raise AppError("Knowledge source not found.", code="not_found", status_code=404)

        if action == "retry":
            await self._try_dispatch_async_ingestion(
                source=source,
                tenant=tenant,
                mark_failed_when_unavailable=True,
            )
            audit_action = "knowledge.source.retried"
        elif action == "disable":
            source.status = "disabled"
            audit_action = "knowledge.source.disabled"
        else:
            source.status = "pending"
            source.error_message = None
            audit_action = "knowledge.source.enabled"

        source.last_synced_at = datetime.now(UTC) if source.status == "indexed" else None
        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action=audit_action,
            target_type="knowledge_source",
            target_id=source.id,
            request_id=request_id,
            event_metadata={"status": source.status},
        )
        self._repo.add_operational_event(
            organization_id=tenant.organization_id,
            workspace_id=source.workspace_id,
            event_type=audit_action,
            category="knowledge",
            outcome="warning" if source.status == "failed" else "info",
            actor_user_id=tenant.actor_id,
            subject_type="knowledge_source",
            subject_id=source.id,
            summary=f"Knowledge source '{source.name}' status set to '{source.status}'.",
            event_metadata={"status": source.status},
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
        return _to_source_response(source)

    async def delete_source(
        self,
        *,
        tenant: TenantContext,
        source_id: UUID,
        request_id: str | None = None,
    ) -> None:
        if not self._authz.has_permission(tenant.permissions, "knowledge.delete"):
            raise AuthorizationError("Missing required permission knowledge.delete.")

        source = await self._repo.get_knowledge_source(source_id, tenant.organization_id)
        if source is None:
            raise AppError("Knowledge source not found.", code="not_found", status_code=404)

        snapshot = {"name": source.name, "source_type": source.source_type}
        deleted_id = source.id
        if source.storage_path:
            await asyncio.to_thread(_unlink_staged_file, source.storage_path)

        await self._repo.delete_documents_for_source(source.id, tenant.organization_id)
        await self._session.delete(source)
        self._repo.add_audit_event(
            organization_id=tenant.organization_id,
            actor_user_id=tenant.actor_id,
            action="knowledge.source.deleted",
            target_type="knowledge_source",
            target_id=deleted_id,
            request_id=request_id,
            event_metadata=snapshot,
        )
        self._repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="knowledge.source.deleted",
            category="knowledge",
            outcome="info",
            actor_user_id=tenant.actor_id,
            subject_type="knowledge_source",
            subject_id=deleted_id,
            summary=f"Deleted knowledge source '{snapshot['name']}'.",
            event_metadata=snapshot,
        )
        await self._session.commit()
        await invalidate_org_dashboard_cache(tenant.organization_id, self._settings)
