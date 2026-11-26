"""Async Redis connection management and health checks."""

from __future__ import annotations

import asyncio
import time

from redis.asyncio import Redis

from app.core.config import Settings

_redis_client: Redis | None = None


def init_redis(settings: Settings) -> Redis | None:
    """Create the shared async Redis client if REDIS_URL is configured."""
    global _redis_client
    if not settings.REDIS_URL:
        return None
    if _redis_client is None:
        _redis_client = Redis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=settings.HEALTHCHECK_TIMEOUT_SECONDS,
            socket_timeout=settings.HEALTHCHECK_TIMEOUT_SECONDS,
        )
    return _redis_client


async def close_redis() -> None:
    """Close the shared async Redis client cleanly on shutdown."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


def get_redis() -> Redis | None:
    """Return the active Redis client, if initialized."""
    return _redis_client


async def check_redis_health(settings: Settings) -> tuple[str, float | None, str | None]:
    """Verify Redis connectivity via `PING` within configured timeout."""
    if not settings.REDIS_URL:
        return ("not_configured", None, "REDIS_URL is not configured")

    client = init_redis(settings)
    if client is None:
        return ("not_configured", None, "REDIS_URL is not configured")

    started = time.perf_counter()
    try:
        async with asyncio.timeout(settings.HEALTHCHECK_TIMEOUT_SECONDS):
            pong = await client.ping()
        if not pong:
            return ("unavailable", None, "redis_ping_failed")
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return ("healthy", latency_ms, None)
    except TimeoutError:
        return ("unavailable", None, "redis_timeout")
    except Exception as exc:
        return ("unavailable", None, f"redis_error:{type(exc).__name__}")
