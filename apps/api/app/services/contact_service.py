"""Application service for public contact submissions."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    AppError,
    ConflictError,
    DependencyUnavailableError,
)
from app.core.logging import get_logger
from app.models.contact_message import ContactMessage
from app.repositories.contact_repository import ContactRepository
from app.schemas.contact import (
    ContactSubmissionCreate,
    ContactSubmissionResponse,
    DeliveryStatus,
)

logger = get_logger(__name__)


def compute_submission_fingerprint(payload: ContactSubmissionCreate) -> str:
    """Build deterministic SHA-256 fingerprint for duplicate-submission protection."""
    normalized = "|".join(
        [
            payload.work_email.lower(),
            payload.enquiry_type,
            " ".join(payload.subject.lower().split()),
            " ".join(payload.message.lower().split()),
        ]
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def hash_client_ip(client_ip: str | None) -> str | None:
    """Hash caller IP address for abuse tracking without storing raw IP addresses."""
    if not client_ip:
        return None
    return hashlib.sha256(client_ip.encode("utf-8")).hexdigest()


class ContactService:
    """Validates, deduplicates, and persists public contact enquiries."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._repository = ContactRepository(session)
        self._settings = settings

    async def submit_enquiry(
        self,
        payload: ContactSubmissionCreate,
        *,
        client_ip: str | None,
    ) -> ContactSubmissionResponse:
        """Persist a validated contact enquiry and report truthful delivery state."""
        if payload.website.strip():
            raise AppError(
                "Automated submission blocked by spam validation.",
                code="spam_detected",
                status_code=400,
            )

        fingerprint = compute_submission_fingerprint(payload)
        dedup_since = datetime.now(UTC) - timedelta(
            seconds=self._settings.CONTACT_DUPLICATE_WINDOW_SECONDS
        )

        try:
            existing = await self._repository.find_recent_by_fingerprint(
                fingerprint=fingerprint,
                since=dedup_since,
            )
            if existing is not None:
                raise ConflictError(
                    "An identical enquiry was already received recently. "
                    "Please wait before submitting the same message again.",
                    code="duplicate_submission",
                )

            email_configured = self._settings.is_contact_email_configured
            delivery_status: DeliveryStatus = (
                "persisted_email_queued" if email_configured else "persisted_email_unconfigured"
            )

            record = ContactMessage(
                full_name=payload.full_name,
                work_email=payload.work_email,
                company=payload.company,
                enquiry_type=payload.enquiry_type,
                subject=payload.subject,
                message=payload.message,
                submission_fingerprint=fingerprint,
                delivery_status=delivery_status,
                client_ip_hash=hash_client_ip(client_ip),
            )
            saved = await self._repository.create(record)
        except AppError:
            raise
        except SQLAlchemyError as exc:
            await self._session.rollback()
            logger.error(
                "contact_persistence_failed",
                error_type=type(exc).__name__,
            )
            raise DependencyUnavailableError(
                "Unable to store your enquiry right now because the database service is "
                "unavailable. Please try again once persistence is running.",
            ) from exc

        logger.info(
            "contact_enquiry_persisted",
            enquiry_id=str(saved.id),
            enquiry_type=saved.enquiry_type,
            delivery_status=delivery_status,
        )

        confirmation_message = (
            "Your enquiry has been saved and queued for notification delivery."
            if email_configured
            else "Your enquiry has been saved to our database. Outbound email delivery is not "
            "configured in this environment, so no automated email was sent."
        )

        return ContactSubmissionResponse(
            id=saved.id,
            status="recorded",
            delivery_status=delivery_status,
            email_delivery_configured=email_configured,
            message=confirmation_message,
            created_at=saved.created_at,
        )
