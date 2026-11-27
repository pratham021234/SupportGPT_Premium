"""Celery application configured from environment settings."""

from __future__ import annotations

from celery import Celery
from kombu.entity import Queue

from app.core.config import get_settings


def create_celery_app() -> Celery:
    """Create and configure the Celery worker instance."""
    settings = get_settings()
    app = Celery(
        "supportgpt",
        broker=settings.CELERY_BROKER_URL,
        backend=settings.CELERY_RESULT_BACKEND,
        include=[
            "app.workers.tasks.system",
            "app.workers.tasks.knowledge",
            "app.workers.tasks.sla",
        ],
    )
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_default_queue="default",
        task_queues=(
            Queue("default"),
            Queue("rag"),
            Queue("evals"),
        ),
        task_routes={
            "knowledge.*": {"queue": "rag"},
            "evals.*": {"queue": "evals"},
            "sla.*": {"queue": "default"},
        },
        beat_schedule={
            "sla-periodic-evaluation": {
                "task": "sla.evaluate_tickets_and_escalations",
                "schedule": 60.0,
            }
        },
        broker_connection_retry_on_startup=True,
    )
    return app


celery_app = create_celery_app()
