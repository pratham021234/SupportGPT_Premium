"""Celery asynchronous task executing staged enterprise knowledge ingestion."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_session_factory
from app.services.knowledge_pipeline import KnowledgeIngestionPipeline
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


async def _execute_ingestion(
    *,
    source_id: UUID,
    organization_id: UUID,
    force_reprocess: bool,
    job_id: UUID | None,
    task_id: str | None,
) -> dict[str, Any]:
    settings = get_settings()
    factory = get_session_factory()
    async with factory() as session:
        pipeline = KnowledgeIngestionPipeline(session, settings)
        result = await pipeline.ingest_source(
            organization_id=organization_id,
            source_id=source_id,
            force_reprocess=force_reprocess,
            job_id=job_id,
            worker_task_id=task_id,
        )
        return {
            "status": result.status,
            "stage": result.stage,
            "source_id": str(result.source_id),
            "document_id": str(result.document_id) if result.document_id else None,
            "job_id": str(result.job_id),
            "document_version": result.document_version,
            "chunk_count": result.chunk_count,
            "error_code": result.error_code,
            "error_message": result.error_message,
            "retryable": result.retryable,
        }


@celery_app.task(
    name="knowledge.ingest_source",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
)
def ingest_knowledge_source(
    self: Any,
    source_id: str,
    organization_id: str,
    force_reprocess: bool = False,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Execute staged document extraction, chunking, embedding, and Qdrant indexing."""
    task_id = getattr(getattr(self, "request", None), "id", None)
    retries = int(getattr(getattr(self, "request", None), "retries", 0) or 0)
    parsed_source_id = UUID(source_id)
    parsed_org_id = UUID(organization_id)
    parsed_job_id = UUID(job_id) if job_id else None

    result = asyncio.run(
        _execute_ingestion(
            source_id=parsed_source_id,
            organization_id=parsed_org_id,
            force_reprocess=force_reprocess,
            job_id=parsed_job_id,
            task_id=str(task_id) if task_id else None,
        )
    )

    if result.get("retryable") and retries < int(getattr(self, "max_retries", 3)):
        countdown = min(300, 30 * (2**retries))
        logger.warning(
            "knowledge.ingest_source scheduling retry",
            extra={
                "source_id": source_id,
                "organization_id": organization_id,
                "retry": retries + 1,
                "countdown_seconds": countdown,
                "error_code": result.get("error_code"),
                "next_retry_at": (datetime.now(UTC) + timedelta(seconds=countdown)).isoformat(),
            },
        )
        raise self.retry(
            exc=RuntimeError(result.get("error_message") or "Retryable ingestion error"),
            countdown=countdown,
        )

    return result
