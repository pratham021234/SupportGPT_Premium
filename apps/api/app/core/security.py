"""Foundational security contracts, cookie defaults, and tenant isolation types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.core.config import Settings

SECURITY_RESPONSE_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


@dataclass(frozen=True, slots=True)
class TenantContext:
    """Backend-verified tenant and actor security context.

    Future authentication middleware/dependencies populate this solely from
    cryptographically verified session/token claims and RBAC memberships—never
    from raw client-supplied organization headers or request parameters.
    """

    organization_id: UUID
    actor_id: UUID
    roles: tuple[str, ...]
    permissions: frozenset[str]


def build_session_cookie_options(settings: Settings) -> dict[str, Any]:
    """Return secure-by-default cookie configuration for future auth endpoints."""
    return {
        "key": settings.SESSION_COOKIE_NAME,
        "httponly": settings.SESSION_COOKIE_HTTPONLY,
        "secure": settings.SESSION_COOKIE_SECURE,
        "samesite": settings.SESSION_COOKIE_SAMESITE,
        "path": "/",
    }
