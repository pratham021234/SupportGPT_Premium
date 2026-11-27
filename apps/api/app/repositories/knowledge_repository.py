"""Tenant-scoped SQLAlchemy repository for enterprise knowledge collections, docs, chunks & RAG."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import asc, desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import (
    KnowledgeChunk,
    KnowledgeCollection,
    KnowledgeDocument,
    KnowledgeIngestionJob,
    KnowledgeRetrievalLog,
    KnowledgeSource,
)
from app.models.organization_membership import OrganizationMembership
from app.models.user_role_assignment import UserRoleAssignment


class KnowledgeRepository:
    """Strict tenant-scoped persistence operations for Knowledge & RAG models."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_actor_role_ids(self, organization_id: UUID, actor_user_id: UUID) -> set[UUID]:
        """Return active role IDs assigned to a user in a specific organization."""
        stmt = (
            select(UserRoleAssignment.role_id)
            .join(
                OrganizationMembership,
                OrganizationMembership.id == UserRoleAssignment.membership_id,
            )
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.user_id == actor_user_id,
                OrganizationMembership.status == "active",
            )
        )
        return set((await self.session.scalars(stmt)).all())

    # ------------------------------------------------------------------
    # Collections
    # ------------------------------------------------------------------

    async def list_collections(
        self,
        organization_id: UUID,
        *,
        include_archived: bool = False,
    ) -> list[KnowledgeCollection]:
        stmt = select(KnowledgeCollection).where(
            KnowledgeCollection.organization_id == organization_id
        )
        if not include_archived:
            stmt = stmt.where(KnowledgeCollection.is_archived.is_(False))
        stmt = stmt.order_by(asc(KnowledgeCollection.name), asc(KnowledgeCollection.created_at))
        return list((await self.session.scalars(stmt)).all())

    async def get_collection_stats(
        self,
        organization_id: UUID,
    ) -> dict[UUID, tuple[int, int]]:
        """Return map of collection_id -> (active_source_count, current_document_count)."""
        src_stmt = (
            select(KnowledgeSource.collection_id, func.count(KnowledgeSource.id))
            .where(
                KnowledgeSource.organization_id == organization_id,
                KnowledgeSource.collection_id.is_not(None),
                KnowledgeSource.archived_at.is_(None),
            )
            .group_by(KnowledgeSource.collection_id)
        )
        doc_stmt = (
            select(KnowledgeDocument.collection_id, func.count(KnowledgeDocument.id))
            .where(
                KnowledgeDocument.organization_id == organization_id,
                KnowledgeDocument.collection_id.is_not(None),
                KnowledgeDocument.is_current.is_(True),
                KnowledgeDocument.deleted_at.is_(None),
            )
            .group_by(KnowledgeDocument.collection_id)
        )
        src_map = {cid: cnt or 0 for cid, cnt in (await self.session.execute(src_stmt)).all()}
        doc_map = {cid: cnt or 0 for cid, cnt in (await self.session.execute(doc_stmt)).all()}
        stats: dict[UUID, tuple[int, int]] = {}
        for cid in set(src_map) | set(doc_map):
            if cid is not None:
                stats[cid] = (src_map.get(cid, 0), doc_map.get(cid, 0))
        return stats

    async def get_collection(
        self,
        organization_id: UUID,
        collection_id: UUID,
    ) -> KnowledgeCollection | None:
        stmt = select(KnowledgeCollection).where(
            KnowledgeCollection.organization_id == organization_id,
            KnowledgeCollection.id == collection_id,
        )
        return await self.session.scalar(stmt)

    async def get_collection_by_slug(
        self,
        organization_id: UUID,
        slug: str,
    ) -> KnowledgeCollection | None:
        stmt = select(KnowledgeCollection).where(
            KnowledgeCollection.organization_id == organization_id,
            KnowledgeCollection.slug == slug,
        )
        return await self.session.scalar(stmt)

    async def delete_collection(self, collection: KnowledgeCollection) -> None:
        await self.session.delete(collection)

    # ------------------------------------------------------------------
    # Sources
    # ------------------------------------------------------------------

    async def list_sources(
        self,
        organization_id: UUID,
        *,
        collection_id: UUID | None = None,
        source_type: str | None = None,
        status: str | None = None,
        search: str | None = None,
        include_archived: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeSource], int]:
        filters: list[Any] = [KnowledgeSource.organization_id == organization_id]
        if not include_archived:
            filters.append(KnowledgeSource.archived_at.is_(None))
        if collection_id is not None:
            filters.append(KnowledgeSource.collection_id == collection_id)
        if source_type is not None:
            filters.append(KnowledgeSource.source_type == source_type)
        if status is not None:
            filters.append(KnowledgeSource.status == status)
        if search and search.strip():
            term = f"%{search.strip()}%"
            filters.append(
                or_(
                    KnowledgeSource.name.ilike(term),
                    KnowledgeSource.description.ilike(term),
                    KnowledgeSource.original_filename.ilike(term),
                    KnowledgeSource.source_url.ilike(term),
                )
            )

        total = (
            await self.session.scalar(select(func.count(KnowledgeSource.id)).where(*filters))
        ) or 0
        stmt = (
            select(KnowledgeSource)
            .where(*filters)
            .order_by(desc(KnowledgeSource.updated_at), desc(KnowledgeSource.created_at))
            .offset(offset)
            .limit(limit)
        )
        return (list((await self.session.scalars(stmt)).all()), total)

    async def get_source(
        self,
        organization_id: UUID,
        source_id: UUID,
    ) -> KnowledgeSource | None:
        stmt = select(KnowledgeSource).where(
            KnowledgeSource.organization_id == organization_id,
            KnowledgeSource.id == source_id,
        )
        return await self.session.scalar(stmt)

    async def find_active_source_by_hash(
        self,
        organization_id: UUID,
        content_hash: str,
    ) -> KnowledgeSource | None:
        stmt = (
            select(KnowledgeSource)
            .where(
                KnowledgeSource.organization_id == organization_id,
                KnowledgeSource.content_hash == content_hash,
                KnowledgeSource.archived_at.is_(None),
                KnowledgeSource.status != "disabled",
            )
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def delete_source(self, source: KnowledgeSource) -> None:
        await self.session.delete(source)

    # ------------------------------------------------------------------
    # Documents & Versions
    # ------------------------------------------------------------------

    async def list_documents(
        self,
        organization_id: UUID,
        *,
        source_id: UUID | None = None,
        collection_id: UUID | None = None,
        processing_state: str | None = None,
        indexing_state: str | None = None,
        search: str | None = None,
        current_only: bool = True,
        include_deleted: bool = False,
        allowed_collection_ids: set[UUID] | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeDocument], int]:
        filters: list[Any] = [KnowledgeDocument.organization_id == organization_id]
        if not include_deleted:
            filters.append(KnowledgeDocument.deleted_at.is_(None))
            filters.append(KnowledgeDocument.archived_at.is_(None))
        if current_only:
            filters.append(KnowledgeDocument.is_current.is_(True))
        if source_id is not None:
            filters.append(KnowledgeDocument.source_id == source_id)
        if collection_id is not None:
            filters.append(KnowledgeDocument.collection_id == collection_id)
        if allowed_collection_ids is not None:
            filters.append(
                or_(
                    KnowledgeDocument.collection_id.is_(None),
                    KnowledgeDocument.collection_id.in_(list(allowed_collection_ids)),
                )
            )
        if processing_state is not None:
            filters.append(KnowledgeDocument.processing_state == processing_state)
        if indexing_state is not None:
            filters.append(KnowledgeDocument.indexing_state == indexing_state)
        if search and search.strip():
            term = f"%{search.strip()}%"
            filters.append(
                or_(
                    KnowledgeDocument.title.ilike(term),
                    KnowledgeDocument.content_text.ilike(term),
                )
            )

        total = (
            await self.session.scalar(select(func.count(KnowledgeDocument.id)).where(*filters))
        ) or 0
        stmt = (
            select(KnowledgeDocument)
            .where(*filters)
            .order_by(desc(KnowledgeDocument.updated_at), desc(KnowledgeDocument.document_version))
            .offset(offset)
            .limit(limit)
        )
        return (list((await self.session.scalars(stmt)).all()), total)

    async def get_document(
        self,
        organization_id: UUID,
        document_id: UUID,
        *,
        include_deleted: bool = False,
    ) -> KnowledgeDocument | None:
        filters: list[Any] = [
            KnowledgeDocument.organization_id == organization_id,
            KnowledgeDocument.id == document_id,
        ]
        if not include_deleted:
            filters.append(KnowledgeDocument.deleted_at.is_(None))
        return await self.session.scalar(select(KnowledgeDocument).where(*filters))

    async def get_current_document_for_source(
        self,
        organization_id: UUID,
        source_id: UUID,
    ) -> KnowledgeDocument | None:
        stmt = (
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.organization_id == organization_id,
                KnowledgeDocument.source_id == source_id,
                KnowledgeDocument.is_current.is_(True),
                KnowledgeDocument.deleted_at.is_(None),
            )
            .order_by(desc(KnowledgeDocument.document_version), desc(KnowledgeDocument.updated_at))
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def get_max_document_version(
        self,
        organization_id: UUID,
        source_id: UUID,
    ) -> int:
        stmt = select(func.coalesce(func.max(KnowledgeDocument.document_version), 0)).where(
            KnowledgeDocument.organization_id == organization_id,
            KnowledgeDocument.source_id == source_id,
        )
        return (await self.session.scalar(stmt)) or 0

    async def list_document_versions(
        self,
        organization_id: UUID,
        source_id: UUID,
    ) -> list[KnowledgeDocument]:
        stmt = (
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.organization_id == organization_id,
                KnowledgeDocument.source_id == source_id,
            )
            .order_by(desc(KnowledgeDocument.document_version), desc(KnowledgeDocument.created_at))
        )
        return list((await self.session.scalars(stmt)).all())

    async def activate_document_version(
        self,
        organization_id: UUID,
        source_id: UUID,
        active_document_id: UUID,
    ) -> None:
        """Promote one verified document version to is_current and retire older versions."""
        await self.session.execute(
            update(KnowledgeDocument)
            .where(
                KnowledgeDocument.organization_id == organization_id,
                KnowledgeDocument.source_id == source_id,
                KnowledgeDocument.id != active_document_id,
            )
            .values(is_current=False)
        )
        await self.session.execute(
            update(KnowledgeChunk)
            .where(
                KnowledgeChunk.organization_id == organization_id,
                KnowledgeChunk.source_id == source_id,
                KnowledgeChunk.document_id != active_document_id,
            )
            .values(is_active=False)
        )
        await self.session.execute(
            update(KnowledgeDocument)
            .where(
                KnowledgeDocument.organization_id == organization_id,
                KnowledgeDocument.id == active_document_id,
            )
            .values(is_current=True)
        )

    async def deactivate_chunks_for_document(
        self,
        organization_id: UUID,
        document_id: UUID,
    ) -> None:
        await self.session.execute(
            update(KnowledgeChunk)
            .where(
                KnowledgeChunk.organization_id == organization_id,
                KnowledgeChunk.document_id == document_id,
            )
            .values(is_active=False, indexing_state="stale")
        )

    async def sync_collection_for_source(
        self,
        organization_id: UUID,
        source_id: UUID,
        collection_id: UUID | None,
    ) -> None:
        await self.session.execute(
            update(KnowledgeDocument)
            .where(
                KnowledgeDocument.organization_id == organization_id,
                KnowledgeDocument.source_id == source_id,
            )
            .values(collection_id=collection_id)
        )
        await self.session.execute(
            update(KnowledgeChunk)
            .where(
                KnowledgeChunk.organization_id == organization_id,
                KnowledgeChunk.source_id == source_id,
            )
            .values(collection_id=collection_id)
        )

    # ------------------------------------------------------------------
    # Chunks
    # ------------------------------------------------------------------

    async def get_chunks_for_document(
        self,
        organization_id: UUID,
        document_id: UUID,
        *,
        active_only: bool = True,
    ) -> list[KnowledgeChunk]:
        filters: list[Any] = [
            KnowledgeChunk.organization_id == organization_id,
            KnowledgeChunk.document_id == document_id,
        ]
        if active_only:
            filters.append(KnowledgeChunk.is_active.is_(True))
        stmt = (
            select(KnowledgeChunk)
            .where(*filters)
            .order_by(asc(KnowledgeChunk.chunk_index))
        )
        return list((await self.session.scalars(stmt)).all())

    async def list_chunks(
        self,
        organization_id: UUID,
        *,
        document_id: UUID | None = None,
        source_id: UUID | None = None,
        collection_id: UUID | None = None,
        indexing_state: str | None = None,
        active_only: bool = True,
        search: str | None = None,
        allowed_collection_ids: set[UUID] | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[tuple[KnowledgeChunk, KnowledgeDocument, KnowledgeSource]], int]:
        filters: list[Any] = [
            KnowledgeChunk.organization_id == organization_id,
            KnowledgeDocument.organization_id == organization_id,
            KnowledgeSource.organization_id == organization_id,
            KnowledgeDocument.deleted_at.is_(None),
        ]
        if active_only:
            filters.append(KnowledgeChunk.is_active.is_(True))
            filters.append(KnowledgeDocument.is_current.is_(True))
        if document_id is not None:
            filters.append(KnowledgeChunk.document_id == document_id)
        if source_id is not None:
            filters.append(KnowledgeChunk.source_id == source_id)
        if collection_id is not None:
            filters.append(KnowledgeChunk.collection_id == collection_id)
        if allowed_collection_ids is not None:
            filters.append(
                or_(
                    KnowledgeChunk.collection_id.is_(None),
                    KnowledgeChunk.collection_id.in_(list(allowed_collection_ids)),
                )
            )
        if indexing_state is not None:
            filters.append(KnowledgeChunk.indexing_state == indexing_state)
        if search and search.strip():
            term = f"%{search.strip()}%"
            filters.append(
                or_(
                    KnowledgeChunk.content_text.ilike(term),
                    KnowledgeChunk.section_heading.ilike(term),
                    KnowledgeDocument.title.ilike(term),
                )
            )

        count_stmt = (
            select(func.count(KnowledgeChunk.id))
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
            .join(KnowledgeSource, KnowledgeSource.id == KnowledgeChunk.source_id)
            .where(*filters)
        )
        total = (await self.session.scalar(count_stmt)) or 0

        stmt = (
            select(KnowledgeChunk, KnowledgeDocument, KnowledgeSource)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
            .join(KnowledgeSource, KnowledgeSource.id == KnowledgeChunk.source_id)
            .where(*filters)
            .order_by(desc(KnowledgeChunk.updated_at), asc(KnowledgeChunk.chunk_index))
            .offset(offset)
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return ([(row[0], row[1], row[2]) for row in rows], total)

    async def get_chunk_with_provenance(
        self,
        organization_id: UUID,
        chunk_id: UUID,
    ) -> tuple[KnowledgeChunk, KnowledgeDocument, KnowledgeSource] | None:
        stmt = (
            select(KnowledgeChunk, KnowledgeDocument, KnowledgeSource)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
            .join(KnowledgeSource, KnowledgeSource.id == KnowledgeChunk.source_id)
            .where(
                KnowledgeChunk.organization_id == organization_id,
                KnowledgeChunk.id == chunk_id,
            )
            .limit(1)
        )
        row = (await self.session.execute(stmt)).first()
        if row is None:
            return None
        return (row[0], row[1], row[2])

    async def get_chunks_with_provenance_by_ids(
        self,
        organization_id: UUID,
        *,
        chunk_ids: Sequence[UUID] = (),
        stable_chunk_ids: Sequence[str] = (),
    ) -> list[
        tuple[KnowledgeChunk, KnowledgeDocument, KnowledgeSource, KnowledgeCollection | None]
    ]:
        if not chunk_ids and not stable_chunk_ids:
            return []
        conds = []
        if chunk_ids:
            conds.append(KnowledgeChunk.id.in_(list(chunk_ids)))
        if stable_chunk_ids:
            conds.append(KnowledgeChunk.stable_chunk_id.in_(list(stable_chunk_ids)))
        stmt = (
            select(KnowledgeChunk, KnowledgeDocument, KnowledgeSource, KnowledgeCollection)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
            .join(KnowledgeSource, KnowledgeSource.id == KnowledgeChunk.source_id)
            .outerjoin(
                KnowledgeCollection,
                KnowledgeCollection.id == KnowledgeChunk.collection_id,
            )
            .where(KnowledgeChunk.organization_id == organization_id, or_(*conds))
        )
        rows = (await self.session.execute(stmt)).all()
        return [(r[0], r[1], r[2], r[3]) for r in rows]

    # ------------------------------------------------------------------
    # Jobs & Concurrency Safety
    # ------------------------------------------------------------------

    async def get_running_job_for_source(
        self,
        organization_id: UUID,
        source_id: UUID,
        *,
        exclude_job_id: UUID | None = None,
    ) -> KnowledgeIngestionJob | None:
        cutoff = datetime.now(UTC) - timedelta(minutes=10)
        filters: list[Any] = [
            KnowledgeIngestionJob.organization_id == organization_id,
            KnowledgeIngestionJob.source_id == source_id,
            KnowledgeIngestionJob.status == "running",
            or_(
                KnowledgeIngestionJob.started_at.is_(None),
                KnowledgeIngestionJob.started_at >= cutoff,
            ),
        ]
        if exclude_job_id is not None:
            filters.append(KnowledgeIngestionJob.id != exclude_job_id)
        stmt = (
            select(KnowledgeIngestionJob)
            .where(*filters)
            .order_by(desc(KnowledgeIngestionJob.created_at))
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def get_ingestion_job(
        self,
        organization_id: UUID,
        job_id: UUID,
    ) -> KnowledgeIngestionJob | None:
        stmt = select(KnowledgeIngestionJob).where(
            KnowledgeIngestionJob.organization_id == organization_id,
            KnowledgeIngestionJob.id == job_id,
        )
        return await self.session.scalar(stmt)

    async def next_attempt_number(self, organization_id: UUID, source_id: UUID) -> int:
        stmt = select(func.coalesce(func.max(KnowledgeIngestionJob.attempt_number), 0)).where(
            KnowledgeIngestionJob.organization_id == organization_id,
            KnowledgeIngestionJob.source_id == source_id,
        )
        return ((await self.session.scalar(stmt)) or 0) + 1

    async def list_ingestion_jobs(
        self,
        organization_id: UUID,
        *,
        source_id: UUID | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeIngestionJob], int]:
        filters: list[Any] = [KnowledgeIngestionJob.organization_id == organization_id]
        if source_id is not None:
            filters.append(KnowledgeIngestionJob.source_id == source_id)
        if status is not None:
            filters.append(KnowledgeIngestionJob.status == status)

        total = (
            await self.session.scalar(select(func.count(KnowledgeIngestionJob.id)).where(*filters))
        ) or 0
        stmt = (
            select(KnowledgeIngestionJob)
            .where(*filters)
            .order_by(desc(KnowledgeIngestionJob.created_at))
            .offset(offset)
            .limit(limit)
        )
        return (list((await self.session.scalars(stmt)).all()), total)

    # ------------------------------------------------------------------
    # Retrieval Logs, Overview & Gaps
    # ------------------------------------------------------------------

    async def list_retrieval_logs(
        self,
        organization_id: UUID,
        *,
        insufficient_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeRetrievalLog], int]:
        filters: list[Any] = [KnowledgeRetrievalLog.organization_id == organization_id]
        if insufficient_only:
            filters.append(KnowledgeRetrievalLog.insufficient_evidence.is_(True))
        total = (
            await self.session.scalar(select(func.count(KnowledgeRetrievalLog.id)).where(*filters))
        ) or 0
        stmt = (
            select(KnowledgeRetrievalLog)
            .where(*filters)
            .order_by(desc(KnowledgeRetrievalLog.created_at))
            .offset(offset)
            .limit(limit)
        )
        return (list((await self.session.scalars(stmt)).all()), total)

    async def get_insufficient_query_clusters(
        self,
        organization_id: UUID,
        *,
        limit: int = 25,
    ) -> list[tuple[str, int, float | None, datetime]]:
        """Aggregate real insufficient-evidence retrieval logs without fabricating gaps."""
        stmt = (
            select(
                KnowledgeRetrievalLog.query_text,
                func.count(KnowledgeRetrievalLog.id).label("cnt"),
                func.max(KnowledgeRetrievalLog.top_score),
                func.max(KnowledgeRetrievalLog.created_at),
            )
            .where(
                KnowledgeRetrievalLog.organization_id == organization_id,
                KnowledgeRetrievalLog.insufficient_evidence.is_(True),
            )
            .group_by(KnowledgeRetrievalLog.query_text)
            .order_by(desc("cnt"), desc(func.max(KnowledgeRetrievalLog.created_at)))
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return [(r[0], r[1] or 0, r[2], r[3]) for r in rows]

    async def get_overview_counts(self, organization_id: UUID) -> dict[str, int]:
        """Compute accurate SQL counts for Knowledge Workspace overview."""
        total_collections = (
            await self.session.scalar(
                select(func.count(KnowledgeCollection.id)).where(
                    KnowledgeCollection.organization_id == organization_id,
                    KnowledgeCollection.is_archived.is_(False),
                )
            )
        ) or 0

        src_rows = (
            await self.session.execute(
                select(KnowledgeSource.status, func.count(KnowledgeSource.id))
                .where(
                    KnowledgeSource.organization_id == organization_id,
                    KnowledgeSource.archived_at.is_(None),
                )
                .group_by(KnowledgeSource.status)
            )
        ).all()
        src_by_status = {st: cnt or 0 for st, cnt in src_rows}

        doc_rows = (
            await self.session.execute(
                select(KnowledgeDocument.indexing_state, func.count(KnowledgeDocument.id))
                .where(
                    KnowledgeDocument.organization_id == organization_id,
                    KnowledgeDocument.is_current.is_(True),
                    KnowledgeDocument.deleted_at.is_(None),
                    KnowledgeDocument.archived_at.is_(None),
                )
                .group_by(KnowledgeDocument.indexing_state)
            )
        ).all()
        doc_by_idx = {st: cnt or 0 for st, cnt in doc_rows}

        active_chunks = (
            await self.session.scalar(
                select(func.count(KnowledgeChunk.id)).where(
                    KnowledgeChunk.organization_id == organization_id,
                    KnowledgeChunk.is_active.is_(True),
                    KnowledgeChunk.indexing_state == "indexed",
                )
            )
        ) or 0
        total_chunks_active_docs = (
            await self.session.scalar(
                select(func.count(KnowledgeChunk.id)).where(
                    KnowledgeChunk.organization_id == organization_id,
                    KnowledgeChunk.is_active.is_(True),
                )
            )
        ) or 0
        insufficient_queries = (
            await self.session.scalar(
                select(func.count(KnowledgeRetrievalLog.id)).where(
                    KnowledgeRetrievalLog.organization_id == organization_id,
                    KnowledgeRetrievalLog.insufficient_evidence.is_(True),
                )
            )
        ) or 0

        return {
            "total_collections": total_collections,
            "total_sources": sum(src_by_status.values()),
            "indexed_sources": src_by_status.get("indexed", 0),
            "processing_sources": src_by_status.get("processing", 0),
            "pending_sources": src_by_status.get("pending", 0),
            "failed_sources": src_by_status.get("failed", 0),
            "disabled_sources": src_by_status.get("disabled", 0),
            "total_documents": sum(doc_by_idx.values()),
            "indexed_documents": doc_by_idx.get("indexed", 0),
            "processing_documents": doc_by_idx.get("processing", 0) + doc_by_idx.get("pending", 0),
            "blocked_documents": doc_by_idx.get("blocked_unconfigured", 0),
            "failed_documents": doc_by_idx.get("failed", 0) + doc_by_idx.get("stale", 0),
            "indexed_chunks": active_chunks,
            "total_chunks": total_chunks_active_docs,
            "insufficient_evidence_queries": insufficient_queries,
        }
