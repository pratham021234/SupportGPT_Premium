"""Foundational security contracts, cookie management, and privacy helpers."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi import Response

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

    Authentication dependencies populate this solely from verified session and
    membership records—never from raw client-supplied organization headers.
    """

    organization_id: UUID
    actor_id: UUID
    roles: tuple[str, ...]
    permissions: frozenset[str]


def build_session_cookie_options(settings: Settings) -> dict[str, Any]:
    """Return secure-by-default cookie configuration."""
    return {
        "key": settings.SESSION_COOKIE_NAME,
        "httponly": settings.SESSION_COOKIE_HTTPONLY,
        "secure": settings.SESSION_COOKIE_SECURE,
        "samesite": settings.SESSION_COOKIE_SAMESITE,
        "path": "/",
    }


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
    remember_me: bool,
    settings: Settings,
) -> None:
    """Attach HttpOnly access/refresh cookies and readable double-submit CSRF cookie."""
    refresh_days = (
        settings.REMEMBER_ME_EXPIRE_DAYS if remember_me else settings.REFRESH_SESSION_EXPIRE_DAYS
    )
    refresh_max_age = refresh_days * 86400
    access_max_age = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    refresh_path = f"{settings.API_V1_PREFIX}/auth"

    response.set_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite=settings.SESSION_COOKIE_SAMESITE,
        path="/",
        max_age=access_max_age,
    )
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite=settings.SESSION_COOKIE_SAMESITE,
        path=refresh_path,
        max_age=refresh_max_age,
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite=settings.SESSION_COOKIE_SAMESITE,
        path="/",
        max_age=refresh_max_age,
    )


def set_csrf_cookie(response: Response, *, csrf_token: str, settings: Settings) -> None:
    """Set only the readable CSRF token cookie."""
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite=settings.SESSION_COOKIE_SAMESITE,
        path="/",
        max_age=settings.REFRESH_SESSION_EXPIRE_DAYS * 86400,
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    """Expire authentication cookies cleanly across matching paths."""
    refresh_path = f"{settings.API_V1_PREFIX}/auth"
    response.delete_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite=settings.SESSION_COOKIE_SAMESITE,
    )
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=refresh_path,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite=settings.SESSION_COOKIE_SAMESITE,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        path="/",
        httponly=False,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite=settings.SESSION_COOKIE_SAMESITE,
    )


def mask_ip_address(raw_ip: str | None) -> str | None:
    """Truncate IPv4 (/24) or IPv6 (/48) addresses for privacy-conscious session display."""
    if not raw_ip:
        return None
    try:
        addr = ipaddress.ip_address(raw_ip.strip())
        if isinstance(addr, ipaddress.IPv4Address):
            network = ipaddress.IPv4Network(f"{addr}/24", strict=False)
            return str(network)
        network6 = ipaddress.IPv6Network(f"{addr}/48", strict=False)
        return str(network6)
    except ValueError:
        return None


def parse_device_label(user_agent: str | None) -> str | None:
    """Derive a concise browser/OS label from User-Agent without fabricating details."""
    if not user_agent or not user_agent.strip():
        return None
    ua = user_agent.lower()

    browser = "Browser"
    if "edg/" in ua:
        browser = "Edge"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "chrome/" in ua and "chromium" not in ua:
        browser = "Chrome"
    elif "safari/" in ua and "chrome/" not in ua:
        browser = "Safari"
    elif "curl/" in ua:
        browser = "cURL"
    elif "httpx" in ua or "python-urllib" in ua:
        browser = "HTTP Client"

    os_name = ""
    if "windows" in ua:
        os_name = "Windows"
    elif "mac os x" in ua or "macintosh" in ua:
        os_name = "macOS"
    elif "iphone" in ua or "ipad" in ua:
        os_name = "iOS"
    elif "android" in ua:
        os_name = "Android"
    elif "linux" in ua:
        os_name = "Linux"

    return f"{browser} on {os_name}" if os_name else browser
