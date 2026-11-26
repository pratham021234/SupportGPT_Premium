"""Origin validation and double-submit CSRF verification dependencies."""

from __future__ import annotations

import hmac
from urllib.parse import urlparse

from fastapi import Depends, Request, status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.tokens import verify_csrf_token


def _normalize_origin(url: str) -> str:
    parsed = urlparse(url.strip())
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def _allowed_origins(settings: Settings) -> set[str]:
    origins = {_normalize_origin(o) for o in settings.TRUSTED_ORIGINS if o != "*"}
    origins.update({_normalize_origin(o) for o in settings.CORS_ORIGINS if o != "*"})
    frontend = _normalize_origin(settings.FRONTEND_PUBLIC_URL)
    if frontend:
        origins.add(frontend)
    origins.discard("")
    return origins


def enforce_trusted_origin(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """Reject requests arriving from untrusted Origin or Referer headers."""
    allowed = _allowed_origins(settings)
    origin_header = request.headers.get("Origin")
    if origin_header is not None:
        normalized = _normalize_origin(origin_header)
        if not normalized or normalized not in allowed:
            raise AppError(
                "Request origin is not permitted.",
                code="invalid_origin",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return

    referer_header = request.headers.get("Referer")
    if referer_header:
        normalized_ref = _normalize_origin(referer_header)
        if not normalized_ref or normalized_ref not in allowed:
            raise AppError(
                "Request referer origin is not permitted.",
                code="invalid_origin",
                status_code=status.HTTP_403_FORBIDDEN,
            )


def enforce_csrf_protection(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """Validate trusted origin and signed double-submit CSRF cookie + header."""
    enforce_trusted_origin(request, settings)

    csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME, "").strip()
    csrf_header = request.headers.get(settings.CSRF_HEADER_NAME, "").strip()

    if not csrf_cookie or not csrf_header:
        raise AppError(
            "Missing CSRF verification token.",
            code="csrf_validation_failed",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if not hmac.compare_digest(csrf_cookie, csrf_header) or not verify_csrf_token(
        csrf_cookie, settings
    ):
        raise AppError(
            "Invalid CSRF verification token.",
            code="csrf_validation_failed",
            status_code=status.HTTP_403_FORBIDDEN,
        )
