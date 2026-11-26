"""Endpoint rate-limiting utility with Redis primary store and explicit safety policy."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque

from app.core.exceptions import DependencyUnavailableError, RateLimitExceededError
from app.core.logging import get_logger
from app.db.redis import get_redis

logger = get_logger(__name__)


class SlidingWindowRateLimiter:
    """Rate limiter backed by Redis with controlled non-production memory fallback."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._local_buckets: dict[str, deque[float]] = defaultdict(deque)

    async def reset_local(self) -> None:
        """Reset in-memory counters (for isolated unit tests)."""
        async with self._lock:
            self._local_buckets.clear()

    async def enforce(
        self,
        *,
        key: str,
        max_requests: int,
        window_seconds: int,
        allow_memory_fallback: bool = True,
    ) -> None:
        """Raise RateLimitExceededError when caller exceeds allowed request budget."""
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
                    "rate_limiter_redis_unavailable",
                    error_type=type(exc).__name__,
                    allow_memory_fallback=allow_memory_fallback,
                )
                if not allow_memory_fallback:
                    raise DependencyUnavailableError(
                        "Security rate-limiting service is temporarily unavailable."
                    ) from exc
        elif not allow_memory_fallback:
            raise DependencyUnavailableError("Security rate-limiting service is not configured.")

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

    async def check_and_increment_failure(
        self,
        *,
        key: str,
        max_attempts: int,
        window_seconds: int,
        allow_memory_fallback: bool = True,
    ) -> None:
        """Record a failed auth attempt and raise 429 once threshold is exceeded."""
        await self.enforce(
            key=key,
            max_requests=max_attempts,
            window_seconds=window_seconds,
            allow_memory_fallback=allow_memory_fallback,
        )

    async def is_blocked(
        self,
        *,
        key: str,
        max_attempts: int,
        window_seconds: int,
        allow_memory_fallback: bool = True,
    ) -> None:
        """Raise RateLimitExceededError if key has already reached the failure limit."""
        redis_client = get_redis()
        if redis_client is not None:
            try:
                redis_key = f"rate_limit:{key}"
                raw = await redis_client.get(redis_key)
                if raw is not None and int(raw) >= max_attempts:
                    ttl = await redis_client.ttl(redis_key)
                    retry_after = ttl if isinstance(ttl, int) and ttl > 0 else window_seconds
                    raise RateLimitExceededError(retry_after_seconds=retry_after)
                return
            except RateLimitExceededError:
                raise
            except Exception as exc:
                if not allow_memory_fallback:
                    raise DependencyUnavailableError(
                        "Security rate-limiting service is temporarily unavailable."
                    ) from exc
        elif not allow_memory_fallback:
            raise DependencyUnavailableError("Security rate-limiting service is not configured.")

        now = time.monotonic()
        cutoff = now - window_seconds
        async with self._lock:
            bucket = self._local_buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_attempts:
                retry_after = max(1, int(window_seconds - (now - bucket[0])))
                raise RateLimitExceededError(retry_after_seconds=retry_after)

    async def clear(self, *, key: str) -> None:
        """Clear a failure counter after successful authentication."""
        redis_client = get_redis()
        if redis_client is not None:
            try:
                await redis_client.delete(f"rate_limit:{key}")
            except Exception as exc:
                logger.warning("rate_limiter_clear_failed", error_type=type(exc).__name__)
        async with self._lock:
            self._local_buckets.pop(key, None)


rate_limiter = SlidingWindowRateLimiter()
# Preserve backwards-compatible symbol used by contact endpoint and tests
contact_rate_limiter = rate_limiter
