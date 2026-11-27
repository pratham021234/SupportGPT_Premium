"""Tenant-isolated, permission-aware RAG semantic retrieval service."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AuthorizationError
from app.core.security import TenantContext
from app.integrations.ai.embeddings import (
    EmbeddingExecutionError,
    EmbeddingUnavailableError,
    KnowledgeEmbeddingProvider,
    get_embedding_provider,
)
from app.integrations.vector.qdrant_store import QdrantVectorStore, VectorStoreUnavailableError
from app.models.knowledge import KnowledgeCollection, KnowledgeRetrievalLog
from app.repositories.knowledge_repository import KnowledgeRepository
from app.repositories.rbac_repository import RbacRepository
from app.services.authorization_service import AuthorizationService, ResourceContext
from app.services.citation_verifier import (
    CitationCandidate,
    CitationVerifier,
    VerifiedCitation,
)


@dataclass(frozen=True)
class RetrievalResponseData:
    """Canonical result from semantic retrieval playground / internal retrieval service."""

    query: str
    status: str
    insufficient_evidence: bool
    message: str
    top_k: int
    similarity_threshold: float
    total_hits: int
    latency_ms: int
    embedding_model: str | None
    results: list[VerifiedCitation]
    retrieval_log_id: UUID | None


class KnowledgeAccessController:
    """Evaluates RBAC + restricted collection visibility + ResourceAccessPolicy rules."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = KnowledgeRepository(session)
        self.rbac_repo = RbacRepository(session)
        self.authz = AuthorizationService(session)

    async def get_accessible_collection_ids(
        self,
        *,
        tenant: TenantContext,
        collections: list[KnowledgeCollection] | None = None,
    ) -> set[UUID]:
        cols = (
            collections
            if collections is not None
            else await self.repo.list_collections(tenant.organization_id)
        )
        can_manage_all = self.authz.has_permission(
            tenant.permissions, "knowledge.manage_collections"
        )
        actor_role_ids = await self.repo.get_actor_role_ids(
            tenant.organization_id, tenant.actor_id
        )
        membership = await self.rbac_repo.get_membership_for_user_in_organization(
            tenant.actor_id, tenant.organization_id
        )

        allowed_ids: set[UUID] = set()
        for col in cols:
            if col.visibility == "restricted" and not can_manage_all:
                col_roles = set(col.allowed_role_ids or [])
                if not ({str(rid) for rid in actor_role_ids} & col_roles):
                    continue
            decision = await self.authz.evaluate_resource_access(
                actor_user_id=tenant.actor_id,
                actor_membership=membership,
                tenant=tenant,
                resource=ResourceContext(
                    organization_id=tenant.organization_id,
                    resource_type="knowledge",
                    action="read",
                    resource_id=col.id,
                    owner_user_id=col.created_by_user_id,
                ),
            )
            if decision.allowed:
                allowed_ids.add(col.id)
        return allowed_ids


class RetrievalService:
    """Real semantic retrieval backed by configured embeddings, Qdrant, & SQL citation check."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        embedding_provider: KnowledgeEmbeddingProvider | None = None,
        vector_store: QdrantVectorStore | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.repo = KnowledgeRepository(session)
        self.authz = AuthorizationService(session)
        self.access = KnowledgeAccessController(session)
        self.verifier = CitationVerifier(self.repo)
        self._embedding_provider = embedding_provider
        self._vector_store = vector_store or QdrantVectorStore(settings)

    async def retrieve(
        self,
        *,
        tenant: TenantContext,
        query: str,
        top_k: int = 5,
        similarity_threshold: float = 0.5,
        collection_id: UUID | None = None,
        source_id: UUID | None = None,
        document_id: UUID | None = None,
        record_log: bool = True,
    ) -> RetrievalResponseData:
        if not self.authz.has_permission(tenant.permissions, "knowledge.search"):
            raise AuthorizationError("Missing required permission knowledge.search.")

        started = time.monotonic()
        cleaned_query = query.strip()
        accessible_cols = await self.access.get_accessible_collection_ids(tenant=tenant)

        if collection_id is not None and collection_id not in accessible_cols:
            raise AuthorizationError("Collection does not exist or access is restricted.")

        filter_collection_ids: list[UUID] | None = None
        if collection_id is not None:
            filter_collection_ids = [collection_id]

        try:
            provider = self._embedding_provider or get_embedding_provider(self.settings)
            query_vector = await provider.embed_query(cleaned_query)
            raw_hits = await self._vector_store.search(
                organization_id=tenant.organization_id,
                query_vector=query_vector,
                limit=min(25, top_k * 2),
                score_threshold=similarity_threshold,
                collection_ids=filter_collection_ids,
                source_ids=[source_id] if source_id is not None else None,
                document_ids=[document_id] if document_id is not None else None,
            )
        except (
            EmbeddingUnavailableError,
            EmbeddingExecutionError,
            VectorStoreUnavailableError,
        ) as exc:
            latency_ms = max(1, int((time.monotonic() - started) * 1000))
            log_id: UUID | None = None
            if record_log:
                log_row = KnowledgeRetrievalLog(
                    organization_id=tenant.organization_id,
                    actor_user_id=tenant.actor_id,
                    query_text=cleaned_query,
                    collection_id=collection_id,
                    source_id=source_id,
                    document_id=document_id,
                    top_k=top_k,
                    similarity_threshold=similarity_threshold,
                    result_count=0,
                    top_score=None,
                    insufficient_evidence=True,
                )
                self.session.add(log_row)
                await self.session.commit()
                log_id = log_row.id

            return RetrievalResponseData(
                query=cleaned_query,
                status="unavailable",
                insufficient_evidence=True,
                message=str(exc),
                top_k=top_k,
                similarity_threshold=similarity_threshold,
                total_hits=0,
                latency_ms=latency_ms,
                embedding_model=self.settings.EMBEDDING_MODEL,
                results=[],
                retrieval_log_id=log_id,
            )

        candidates = [
            CitationCandidate(
                stable_chunk_id=hit.id,
                score=hit.score,
            )
            for hit in raw_hits
        ]
        checked = await self.verifier.verify_candidates(
            organization_id=tenant.organization_id,
            candidates=candidates,
            allowed_collection_ids=accessible_cols,
        )
        verified_hits = [item for item in checked if item.verified][:top_k]

        top_score = max(
            (item.similarity_score for item in verified_hits if item.similarity_score is not None),
            default=None,
        )
        insufficient = len(verified_hits) == 0
        latency_ms = max(1, int((time.monotonic() - started) * 1000))

        retrieval_log_id: UUID | None = None
        if record_log:
            log_row = KnowledgeRetrievalLog(
                organization_id=tenant.organization_id,
                actor_user_id=tenant.actor_id,
                query_text=cleaned_query,
                collection_id=collection_id,
                source_id=source_id,
                document_id=document_id,
                top_k=top_k,
                similarity_threshold=similarity_threshold,
                result_count=len(verified_hits),
                top_score=top_score,
                insufficient_evidence=insufficient,
            )
            self.session.add(log_row)
            await self.session.commit()
            retrieval_log_id = log_row.id

        return RetrievalResponseData(
            query=cleaned_query,
            status="no_evidence" if insufficient else "ok",
            insufficient_evidence=insufficient,
            message=(
                "No verified chunks exceeded the similarity threshold for this query."
                if insufficient
                else f"Retrieved {len(verified_hits)} verified knowledge chunks at "
                f"{datetime.now(UTC).strftime('%H:%M:%S UTC')}."
            ),
            top_k=top_k,
            similarity_threshold=similarity_threshold,
            total_hits=len(verified_hits),
            latency_ms=latency_ms,
            embedding_model=provider.model_name,
            results=verified_hits,
            retrieval_log_id=retrieval_log_id,
        )
