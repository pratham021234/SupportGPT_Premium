"""Tenant-isolated Qdrant vector store adapter for Knowledge RAG."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from qdrant_client import QdrantClient, models

from app.core.config import Settings
from app.integrations.vector.base import VectorDocument, VectorSearchResult, VectorStore


class VectorStoreUnavailableError(RuntimeError):
    """Raised when Qdrant cannot be reached or rejects indexing/search operations."""

    def __init__(self, message: str, *, error_code: str = "vector_store_unavailable") -> None:
        super().__init__(message)
        self.error_code = error_code


@dataclass(frozen=True)
class VectorChunkRecord:
    """Typed chunk vector payload persisted in Qdrant with tenant isolation fields."""

    stable_chunk_id: str
    chunk_id: UUID
    document_id: UUID
    source_id: UUID
    collection_id: UUID | None
    document_version: int
    chunk_index: int
    source_type: str
    vector: list[float]
    content: str
    metadata: dict[str, Any]


class QdrantVectorStore(VectorStore):
    """Production Qdrant client implementing strict per-tenant metadata filtering."""

    def __init__(
        self,
        settings: Settings,
        *,
        collection_suffix: str = "knowledge_chunks",
        client: Any | None = None,
        batch_size: int = 64,
    ) -> None:
        self._settings = settings
        self.collection_name = f"{settings.QDRANT_COLLECTION_PREFIX}_{collection_suffix}"
        self._batch_size = max(1, min(batch_size, 256))
        self._client = client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        api_key = (
            self._settings.QDRANT_API_KEY.get_secret_value()
            if self._settings.QDRANT_API_KEY is not None
            else None
        )
        self._client = QdrantClient(
            url=self._settings.QDRANT_URL,
            api_key=api_key or None,
            timeout=10,
        )
        return self._client

    def _ensure_collection_sync(self, dimensions: int) -> None:
        client = self._get_client()
        if not client.collection_exists(self.collection_name):
            client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=dimensions,
                    distance=models.Distance.COSINE,
                ),
            )
        keyword_fields = (
            "organization_id",
            "collection_id",
            "source_id",
            "document_id",
            "chunk_id",
        )
        for field_name in keyword_fields:
            client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field_name,
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
        client.create_payload_index(
            collection_name=self.collection_name,
            field_name="is_active",
            field_schema=models.PayloadSchemaType.BOOL,
        )

    async def ensure_collection(self, dimensions: int) -> None:
        """Idempotently ensure target Qdrant collection and tenant payload indexes exist."""
        try:
            await asyncio.to_thread(self._ensure_collection_sync, dimensions)
        except Exception as exc:
            raise VectorStoreUnavailableError(
                f"Qdrant collection initialization failed: {type(exc).__name__}."
            ) from exc

    async def upsert(
        self,
        *,
        organization_id: UUID,
        documents: Sequence[VectorDocument],
    ) -> None:
        if not documents:
            return
        await self.ensure_collection(len(documents[0].vector))
        client = self._get_client()
        points = [
            models.PointStruct(
                id=doc.id,
                vector=list(doc.vector),
                payload={
                    **doc.metadata,
                    "organization_id": str(organization_id),
                    "is_active": True,
                    "content": doc.content,
                },
            )
            for doc in documents
        ]
        try:
            for idx in range(0, len(points), self._batch_size):
                batch = points[idx : idx + self._batch_size]
                await asyncio.to_thread(
                    client.upsert,
                    collection_name=self.collection_name,
                    points=batch,
                    wait=True,
                )
        except Exception as exc:
            raise VectorStoreUnavailableError(
                f"Qdrant upsert failed: {type(exc).__name__}."
            ) from exc

    async def upsert_chunks(
        self,
        organization_id: UUID,
        records: list[VectorChunkRecord],
    ) -> int:
        """Upsert typed chunk records enforcing canonical tenant & provenance metadata."""
        if not records:
            return 0
        vector_docs = [
            VectorDocument(
                id=rec.stable_chunk_id,
                organization_id=organization_id,
                content=rec.content,
                vector=rec.vector,
                metadata={
                    **rec.metadata,
                    "organization_id": str(organization_id),
                    "collection_id": str(rec.collection_id) if rec.collection_id else "",
                    "source_id": str(rec.source_id),
                    "document_id": str(rec.document_id),
                    "chunk_id": str(rec.chunk_id),
                    "stable_chunk_id": rec.stable_chunk_id,
                    "document_version": rec.document_version,
                    "chunk_index": rec.chunk_index,
                    "source_type": rec.source_type,
                    "is_active": True,
                },
            )
            for rec in records
        ]
        await self.upsert(organization_id=organization_id, documents=vector_docs)
        return len(vector_docs)

    @staticmethod
    def _build_search_filter(
        *,
        organization_id: UUID,
        collection_ids: list[UUID] | None = None,
        source_ids: list[UUID] | None = None,
        document_ids: list[UUID] | None = None,
    ) -> models.Filter:
        conditions: list[Any] = [
            models.FieldCondition(
                key="organization_id",
                match=models.MatchValue(value=str(organization_id)),
            ),
            models.FieldCondition(
                key="is_active",
                match=models.MatchValue(value=True),
            ),
        ]
        if collection_ids is not None:
            conditions.append(
                models.FieldCondition(
                    key="collection_id",
                    match=models.MatchAny(any=[str(cid) for cid in collection_ids]),
                )
            )
        if source_ids is not None:
            conditions.append(
                models.FieldCondition(
                    key="source_id",
                    match=models.MatchAny(any=[str(sid) for sid in source_ids]),
                )
            )
        if document_ids is not None:
            conditions.append(
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchAny(any=[str(did) for did in document_ids]),
                )
            )
        return models.Filter(must=conditions)

    async def search(
        self,
        *,
        organization_id: UUID,
        query_vector: Sequence[float],
        limit: int = 5,
        score_threshold: float | None = None,
        collection_ids: list[UUID] | None = None,
        source_ids: list[UUID] | None = None,
        document_ids: list[UUID] | None = None,
    ) -> list[VectorSearchResult]:
        """Search vector points strictly filtered to the caller organization & active chunks."""
        if (
            (collection_ids is not None and len(collection_ids) == 0)
            or (source_ids is not None and len(source_ids) == 0)
            or (document_ids is not None and len(document_ids) == 0)
        ):
            return []

        client = self._get_client()
        query_filter = self._build_search_filter(
            organization_id=organization_id,
            collection_ids=collection_ids,
            source_ids=source_ids,
            document_ids=document_ids,
        )
        try:
            exists = await asyncio.to_thread(client.collection_exists, self.collection_name)
            if not exists:
                return []
            response = await asyncio.to_thread(
                client.query_points,
                collection_name=self.collection_name,
                query=list(query_vector),
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
                score_threshold=score_threshold,
            )
        except Exception as exc:
            raise VectorStoreUnavailableError(
                f"Qdrant semantic search failed: {type(exc).__name__}."
            ) from exc

        results: list[VectorSearchResult] = []
        for point in getattr(response, "points", []) or []:
            payload = dict(getattr(point, "payload", {}) or {})
            if payload.get("organization_id") != str(organization_id):
                continue
            results.append(
                VectorSearchResult(
                    id=str(point.id),
                    organization_id=organization_id,
                    score=float(point.score),
                    content=str(payload.get("content", "")),
                    metadata=payload,
                )
            )
        return results

    async def _delete_by_filter(self, flt: models.Filter) -> None:
        client = self._get_client()
        try:
            exists = await asyncio.to_thread(client.collection_exists, self.collection_name)
            if not exists:
                return
            await asyncio.to_thread(
                client.delete,
                collection_name=self.collection_name,
                points_selector=models.FilterSelector(filter=flt),
                wait=True,
            )
        except Exception as exc:
            raise VectorStoreUnavailableError(
                f"Qdrant vector delete failed: {type(exc).__name__}."
            ) from exc

    async def delete_by_document(self, organization_id: UUID, document_id: UUID) -> None:
        """Delete all vectors belonging to a specific tenant document."""
        flt = models.Filter(
            must=[
                models.FieldCondition(
                    key="organization_id",
                    match=models.MatchValue(value=str(organization_id)),
                ),
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchValue(value=str(document_id)),
                ),
            ]
        )
        await self._delete_by_filter(flt)

    async def delete_by_source(self, organization_id: UUID, source_id: UUID) -> None:
        """Delete all vectors belonging to a specific tenant source."""
        flt = models.Filter(
            must=[
                models.FieldCondition(
                    key="organization_id",
                    match=models.MatchValue(value=str(organization_id)),
                ),
                models.FieldCondition(
                    key="source_id",
                    match=models.MatchValue(value=str(source_id)),
                ),
            ]
        )
        await self._delete_by_filter(flt)

    async def delete_by_organization(self, *, organization_id: UUID) -> None:
        """Delete all vectors belonging to a tenant organization."""
        flt = models.Filter(
            must=[
                models.FieldCondition(
                    key="organization_id",
                    match=models.MatchValue(value=str(organization_id)),
                )
            ]
        )
        await self._delete_by_filter(flt)

    async def count_organization_points(self, organization_id: UUID) -> int:
        """Count indexed vectors scoped strictly to a single organization."""
        client = self._get_client()
        flt = models.Filter(
            must=[
                models.FieldCondition(
                    key="organization_id",
                    match=models.MatchValue(value=str(organization_id)),
                ),
                models.FieldCondition(
                    key="is_active",
                    match=models.MatchValue(value=True),
                ),
            ]
        )
        try:
            exists = await asyncio.to_thread(client.collection_exists, self.collection_name)
            if not exists:
                return 0
            res = await asyncio.to_thread(
                client.count,
                collection_name=self.collection_name,
                count_filter=flt,
                exact=True,
            )
            return int(getattr(res, "count", 0) or 0)
        except Exception as exc:
            raise VectorStoreUnavailableError(
                f"Qdrant count failed: {type(exc).__name__}."
            ) from exc
