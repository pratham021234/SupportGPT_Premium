"""Deterministic citation verification against persisted SQL provenance records."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.repositories.knowledge_repository import KnowledgeRepository


@dataclass(frozen=True)
class CitationCandidate:
    """Candidate chunk reference supplied either by vector search or API verification."""

    chunk_id: UUID | None = None
    stable_chunk_id: str | None = None
    score: float | None = None


@dataclass(frozen=True)
class VerifiedCitation:
    """Verified or explicitly rejected provenance citation backed by SQL state."""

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


class CitationVerifier:
    """Validates citation provenance against tenant SQL currency, index, & ACL rules."""

    def __init__(self, repo: KnowledgeRepository) -> None:
        self.repo = repo

    async def verify_candidates(
        self,
        *,
        organization_id: UUID,
        candidates: list[CitationCandidate],
        allowed_collection_ids: set[UUID] | None = None,
    ) -> list[VerifiedCitation]:
        if not candidates:
            return []

        chunk_ids = [c.chunk_id for c in candidates if c.chunk_id is not None]
        stable_ids = [c.stable_chunk_id for c in candidates if c.stable_chunk_id]
        rows = await self.repo.get_chunks_with_provenance_by_ids(
            organization_id,
            chunk_ids=chunk_ids,
            stable_chunk_ids=stable_ids,
        )

        by_chunk_id = {chunk.id: (chunk, doc, src, col) for chunk, doc, src, col in rows}
        by_stable_id = {
            chunk.stable_chunk_id: (chunk, doc, src, col) for chunk, doc, src, col in rows
        }

        verified_list: list[VerifiedCitation] = []
        for cand in candidates:
            record = None
            if cand.chunk_id is not None and cand.chunk_id in by_chunk_id:
                record = by_chunk_id[cand.chunk_id]
            elif cand.stable_chunk_id and cand.stable_chunk_id in by_stable_id:
                record = by_stable_id[cand.stable_chunk_id]

            if record is None:
                verified_list.append(
                    VerifiedCitation(
                        verified=False,
                        rejection_reason="Chunk does not exist in tenant knowledge base.",
                        chunk_id=cand.chunk_id,
                        stable_chunk_id=cand.stable_chunk_id,
                        document_id=None,
                        document_title=None,
                        document_version=None,
                        source_id=None,
                        source_name=None,
                        source_type=None,
                        source_url=None,
                        collection_id=None,
                        collection_name=None,
                        page_number=None,
                        section_heading=None,
                        excerpt=None,
                        similarity_score=cand.score,
                    )
                )
                continue

            chunk, doc, src, col = record
            rejection: str | None = None
            if doc.deleted_at is not None or doc.archived_at is not None:
                rejection = "Cited document has been deleted or archived."
            elif not doc.is_current or not chunk.is_active:
                rejection = "Cited chunk belongs to a superseded document version."
            elif doc.indexing_state != "indexed" or chunk.indexing_state != "indexed":
                rejection = "Cited chunk is not currently indexed."
            elif src.archived_at is not None or src.status == "disabled":
                rejection = "Parent knowledge source is disabled or archived."
            elif col is not None and col.is_archived:
                rejection = "Parent collection has been archived."
            elif (
                allowed_collection_ids is not None
                and doc.collection_id is not None
                and doc.collection_id not in allowed_collection_ids
            ):
                rejection = "Caller lacks permission for cited restricted collection."

            verified_list.append(
                VerifiedCitation(
                    verified=rejection is None,
                    rejection_reason=rejection,
                    chunk_id=chunk.id,
                    stable_chunk_id=chunk.stable_chunk_id,
                    document_id=doc.id,
                    document_title=doc.title,
                    document_version=doc.document_version,
                    source_id=src.id,
                    source_name=src.name,
                    source_type=src.source_type,
                    source_url=src.source_url,
                    collection_id=col.id if col is not None else doc.collection_id,
                    collection_name=col.name if col is not None else None,
                    page_number=chunk.page_number,
                    section_heading=chunk.section_heading,
                    excerpt=chunk.content_text[:450],
                    similarity_score=cand.score,
                )
            )
        return verified_list
