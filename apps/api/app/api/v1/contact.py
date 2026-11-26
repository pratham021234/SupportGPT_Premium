"""Public contact enquiry API endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.rate_limit import contact_rate_limiter
from app.db.session import get_db
from app.schemas.contact import ContactSubmissionCreate, ContactSubmissionResponse
from app.services.contact_service import ContactService, hash_client_ip

router = APIRouter()


def _extract_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@router.post(
    "/contact",
    response_model=ContactSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a public contact enquiry",
)
async def create_contact_enquiry(
    payload: ContactSubmissionCreate,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> ContactSubmissionResponse:
    """Validate, rate-limit, deduplicate, and persist a public contact message."""
    client_ip = _extract_client_ip(request)
    rate_key = f"contact:{hash_client_ip(client_ip) or 'anonymous'}"
    await contact_rate_limiter.enforce(
        key=rate_key,
        max_requests=settings.CONTACT_RATE_LIMIT_MAX_REQUESTS,
        window_seconds=settings.CONTACT_RATE_LIMIT_WINDOW_SECONDS,
        allow_memory_fallback=settings.allow_rate_limit_memory_fallback,
    )

    service = ContactService(session=db, settings=settings)
    return await service.submit_enquiry(payload, client_ip=client_ip)
