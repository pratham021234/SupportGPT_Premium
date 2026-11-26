"""System-level diagnostic tasks for worker verification."""

from __future__ import annotations

from datetime import UTC, datetime

from app.workers.celery_app import celery_app


@celery_app.task(name="system.ping")
def ping_worker() -> dict[str, str]:
    """Verify worker task execution and JSON serialization."""
    return {
        "status": "ok",
        "timestamp": datetime.now(UTC).isoformat(),
    }
