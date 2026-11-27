"""Periodic Celery tasks for tenant-safe SLA warning/breach detection and escalations."""

from __future__ import annotations

import asyncio
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_session_factory
from app.services.escalation_service import EscalationService
from app.workers.celery_app import celery_app

logger = get_logger("workers.sla")


async def _run_sla_evaluation_async(batch_size: int = 50) -> dict[str, Any]:
    settings = get_settings()
    session_factory = get_session_factory()
    async with session_factory() as session:
        result = await EscalationService(session, settings).evaluate_pending_slas_and_escalations(
            organization_id=None,
            batch_size=batch_size,
        )
        return result.model_dump()


@celery_app.task(
    name="sla.evaluate_tickets_and_escalations",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
)
def evaluate_tickets_and_escalations_task(self: Any, batch_size: int = 50) -> dict[str, Any]:
    """Celery Beat periodic entry point running bounded async SLA evaluation cleanly."""
    try:
        return asyncio.run(_run_sla_evaluation_async(batch_size=batch_size))
    except Exception as exc:
        logger.warning(
            "sla_periodic_evaluation_failed",
            extra={"error": str(exc)[:200], "retries": getattr(self.request, "retries", 0)},
        )
        raise self.retry(exc=exc) from exc
