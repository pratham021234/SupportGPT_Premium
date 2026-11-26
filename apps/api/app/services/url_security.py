"""Strict URL normalization and SSRF mitigation helpers for public website knowledge sources."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse, urlunparse

from fastapi import status

from app.core.exceptions import AppError

_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
        "169.254.169.254",
    }
)
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa", ".lan")


def _is_disallowed_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str.split("%", 1)[0])
    except ValueError:
        return True
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def normalize_optional_website_url(raw_url: str | None) -> str | None:
    """Normalize optional organization website URL, validating scheme/host cleanly."""
    if raw_url is None:
        return None
    cleaned = raw_url.strip()
    if not cleaned:
        return None
    return validate_public_website_url(cleaned, resolve_dns=False)


def validate_public_website_url(raw_url: str, *, resolve_dns: bool = True) -> str:
    """Validate an external HTTP(S) URL and reject private/loopback/internal SSRF targets."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise AppError(
            "Website URL cannot be empty.",
            code="invalid_website_url",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise AppError(
            "Only http:// and https:// website URLs are permitted.",
            code="unsafe_url_scheme",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if parsed.username or parsed.password:
        raise AppError(
            "Embedded credentials in website URLs are not permitted.",
            code="unsafe_url_credentials",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise AppError(
            "Website URL must include a valid public hostname.",
            code="invalid_website_url",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(_BLOCKED_SUFFIXES):
        raise AppError(
            "Local, loopback, and internal network hosts are forbidden.",
            code="ssrf_blocked_host",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    # Catch literal IPv4/IPv6 or integer IP tricks (e.g. 127.0.0.1, 2130706433, [::1])
    if hostname.isdigit():
        raise AppError(
            "Numeric IP hostnames are not permitted.",
            code="ssrf_blocked_host",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    try:
        ipaddress.ip_address(hostname)
        if _is_disallowed_ip(hostname):
            raise AppError(
                "Private or reserved IP destinations are not permitted.",
                code="ssrf_blocked_host",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
    except ValueError:
        if "." not in hostname:
            raise AppError(
                "Website URL must use a fully qualified public domain name.",
                code="invalid_website_url",
                status_code=status.HTTP_400_BAD_REQUEST,
            ) from None

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(hostname, parsed.port or (443 if scheme == "https" else 80))
            for info in infos:
                sockaddr = info[4]
                if sockaddr and isinstance(sockaddr[0], str) and _is_disallowed_ip(sockaddr[0]):
                    raise AppError(
                        "Resolved destination belongs to a private or reserved network range.",
                        code="ssrf_blocked_host",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )
        except socket.gaierror:
            # Skip DNS failure when offline; fetcher re-verifies resolved IP prior to connect.
            pass

    normalized_netloc = hostname if parsed.port is None else f"{hostname}:{parsed.port}"
    return urlunparse((scheme, normalized_netloc, parsed.path or "/", "", parsed.query, ""))
