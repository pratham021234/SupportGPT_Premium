"""Short-lived, tenant-isolated Redis cache for dashboard summary payloads."""

from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Any
from uuid import UUID

from app.core.config import Settings
from app.db.redis import get_redis, init_redis

_CACHE_TTL_SECONDS = 45
_ORG_VERSION_TTL_SECONDS = 86400


def _permission_fingerprint(permissions: frozenset[str] | set[str]) -> str:
    joined = ",".join(sorted(permissions))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]


def _org_version_key(organization_id: UUID) -> str:
    return f"dashboard:v1:orgver:{organization_id}"


async def get_org_cache_version(organization_id: UUID, settings: Settings) -> str:
    """Fetch per-organization cache epoch token for O(1) tenant-scoped invalidation."""
    if not settings.REDIS_URL:
        return "0"
    client = get_redis() or init_redis(settings)
    if client is None:
        return "0"
    try:
        async with asyncio.timeout(settings.HEALTHCHECK_TIMEOUT_SECONDS):
            val = await client.get(_org_version_key(organization_id))
        return str(val) if val else "0"
    except Exception:
        return "0"


async def invalidate_org_dashboard_cache(organization_id: UUID, settings: Settings) -> None:
    """Bump organization cache epoch so all cached dashboard keys expire logically."""
    if not settings.REDIS_URL:
        return
    client = get_redis() or init_redis(settings)
    if client is None:
        return
    try:
        async with asyncio.timeout(settings.HEALTHCHECK_TIMEOUT_SECONDS):
            pipe = client.pipeline()
            pipe.incr(_org_version_key(organization_id))
            pipe.expire(_org_version_key(organization_id), _ORG_VERSION_TTL_SECONDS)
            await pipe.execute()
    except Exception:
        # Caching must never block operational writes when Redis is unavailable.
        return


def build_dashboard_cache_key(
    *,
    organization_id: UUID,
    org_version: str,
    endpoint: str,
    period_key: str,
    permissions: frozenset[str] | set[str],
    extra: str = "",
) -> str:
    """Build strictly organization-scoped, permission-scoped Redis cache key."""
    fp = _permission_fingerprint(permissions)
    return f"dashboard:v1:{organization_id}:v{org_version}:{endpoint}:{period_key}:{fp}:{extra}"


async def read_cached_json(key: str, settings: Settings) -> tuple[dict[str, Any] | None, str]:
    """Read JSON payload from Redis when configured and reachable."""
    if not settings.REDIS_URL:
        return (None, "not_configured")
    client = get_redis() or init_redis(settings)
    if client is None:
        return (None, "not_configured")
    try:
        async with asyncio.timeout(settings.HEALTHCHECK_TIMEOUT_SECONDS):
            raw = await client.get(key)
        if not raw:
            return (None, "healthy")
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return (parsed, "healthy")
        return (None, "healthy")
    except Exception:
        return (None, "unavailable")


async def write_cached_json(
    key: str,
    payload: dict[str, Any],
    settings: Settings,
    *,
    ttl_seconds: int = _CACHE_TTL_SECONDS,
) -> str:
    """Store serialized JSON payload cleanly with short TTL."""
    if not settings.REDIS_URL:
        return "not_configured"
    client = get_redis() or init_redis(settings)
    if client is None:
        return "not_configured"
    try:
        encoded = json.dumps(payload, default=str)
        async with asyncio.timeout(settings.HEALTHCHECK_TIMEOUT_SECONDS):
            await client.set(key, encoded, ex=ttl_seconds)
        return "healthy"
    except Exception:
        return "unavailable"
