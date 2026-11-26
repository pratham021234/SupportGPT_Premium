"""Tenant-isolated vector store contracts."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable
from uuid import UUID


@dataclass(frozen=True, slots=True)
class VectorDocument:
    """Tenant-scoped chunk stored in or retrieved from a vector store."""

    id: str
    organization_id: UUID
    content: str
    vector: list[float] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class VectorSearchResult:
    """Scored search hit scoped to a single organization."""

    id: str
    organization_id: UUID
    score: float
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class VectorStore(Protocol):
    """Multi-tenant vector retrieval contract requiring explicit organization_id."""

    async def upsert(
        self,
        *,
        organization_id: UUID,
        documents: Sequence[VectorDocument],
    ) -> None: ...

    async def search(
        self,
        *,
        organization_id: UUID,
        query_vector: Sequence[float],
        limit: int = 5,
    ) -> list[VectorSearchResult]: ...

    async def delete_by_organization(self, *, organization_id: UUID) -> None: ...
