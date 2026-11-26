"""Qdrant vector store connectivity boundary and health verification."""

from __future__ import annotations

import asyncio
import time

import httpx

from app.core.config import Settings


class QdrantHealthClient:
    """Read-only Qdrant readiness boundary using HTTP /readyz probe."""

    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.QDRANT_URL.rstrip("/")
        self._api_key = (
            settings.QDRANT_API_KEY.get_secret_value()
            if settings.QDRANT_API_KEY is not None
            else None
        )
        self._timeout = settings.HEALTHCHECK_TIMEOUT_SECONDS
        self._collection_prefix = settings.QDRANT_COLLECTION_PREFIX

    @property
    def collection_prefix(self) -> str:
        return self._collection_prefix

    def collection_name(self, suffix: str) -> str:
        """Build a namespaced collection identifier."""
        return f"{self._collection_prefix}_{suffix}"

    async def check_health(self) -> tuple[str, float | None, str | None]:
        """Verify Qdrant readiness without mutating collections or points."""
        if not self._base_url:
            return ("not_configured", None, "QDRANT_URL is not configured")

        headers: dict[str, str] = {}
        if self._api_key:
            headers["api-key"] = self._api_key

        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._timeout):
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.get(f"{self._base_url}/readyz", headers=headers)
            if response.status_code == 200:
                latency_ms = round((time.perf_counter() - started) * 1000, 2)
                return ("healthy", latency_ms, None)
            return ("unavailable", None, f"qdrant_http_{response.status_code}")
        except TimeoutError:
            return ("unavailable", None, "qdrant_timeout")
        except Exception as exc:
            return ("unavailable", None, f"qdrant_error:{type(exc).__name__}")
