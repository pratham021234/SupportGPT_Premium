"""Endpoint rate-limiting utility with Redis primary store and in-memory fallback."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque

from app.core.exceptions import RateLimitExceededError
from app.core.logging import get_logger
from app.db.redis import get_redis

logger = get_logger(__name__)


class ContactRateLimiter:
    """Sliding/fixed window rate limiter backed by Redis with safe local fallback."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._local_buckets: dict[str, deque[float]] = defaultdict(deque)

    async def reset_local(self) -> None:
        """Reset in-memory rate-limit counters (intended for isolated unit tests)."""
        async with self._lock:
            self._local_buckets.clear()

    async def enforce(self, *, key: str, max_requests: int, window_seconds: int) -> None:
        """Raise RateLimitExceededError if caller exceeds allowed requests in window."""
        redis_client = get_redis()
        if redis_client is not None:
            try:
                redis_key = f"rate_limit:{key}"
                current = await redis_client.incr(redis_key)
                if current == 1:
                    await redis_client.expire(redis_key, window_seconds)
                if current > max_requests:
                    ttl = await redis_client.ttl(redis_key)
                    retry_after = ttl if isinstance(ttl, int) and ttl > 0 else window_seconds
                    raise RateLimitExceededError(retry_after_seconds=retry_after)
                return
            except RateLimitExceededError:
                raise
            except Exception as exc:
                logger.warning(
                    "rate_limiter_redis_fallback",
                    error_type=type(exc).__name__,
                )

        now = time.monotonic()
        cutoff = now - window_seconds
        async with self._lock:
            bucket = self._local_buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - bucket[0])))
                raise RateLimitExceededError(retry_after_seconds=retry_after)
            bucket.append(now)


contact_rate_limiter = ContactRateLimiter()
