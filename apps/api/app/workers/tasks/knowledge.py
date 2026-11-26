"""Asynchronous Celery tasks for knowledge source ingestion on the RAG queue."""

from __future__ import annotations

from app.workers.celery_app import celery_app


@celery_app.task(name="knowledge.ingest_source")
def ingest_knowledge_source_task(source_id: str, organization_id: str) -> dict[str, str]:
    """Queue task placeholder coordinating future background Qdrant vector indexing."""
    return {
        "source_id": source_id,
        "organization_id": organization_id,
        "status": "dispatched",
    }
