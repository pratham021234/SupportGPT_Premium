"""Embedding provider abstraction and Gemini implementation for Knowledge RAG."""

from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from google import genai

from app.core.config import Settings

_PLACEHOLDER_PATTERNS = ("change-me", "placeholder", "example", "replace-me", "your-")
_MAX_BATCH_SIZE = 32
_MAX_RETRIES = 3


class EmbeddingUnavailableError(RuntimeError):
    """Raised when no real embedding provider/credential is configured."""

    def __init__(self, message: str, *, error_code: str = "embedding_unconfigured") -> None:
        super().__init__(message)
        self.error_code = error_code


class EmbeddingExecutionError(RuntimeError):
    """Raised when the configured embedding provider fails during inference."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "embedding_execution_failed",
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.retryable = retryable


@dataclass(frozen=True)
class EmbeddingReadiness:
    """Honest provider configuration and availability readiness summary."""

    configured: bool
    provider: str
    model: str
    dimensions: int
    status: Literal["ready", "unconfigured", "unsupported"]
    message: str


@dataclass(frozen=True)
class EmbeddingBatchResult:
    """Batch embedding vectors alongside verified provider metadata."""

    vectors: list[list[float]]
    provider: str
    model: str
    dimensions: int
    total_inputs: int


class KnowledgeEmbeddingProvider(Protocol):
    """Contract implemented by embedding providers for indexing and query retrieval."""

    provider_name: str
    model_name: str
    dimensions: int

    async def embed_documents(self, texts: list[str]) -> EmbeddingBatchResult: ...

    async def embed_query(self, text: str) -> list[float]: ...


def _extract_valid_gemini_key(settings: Settings) -> str | None:
    if settings.GEMINI_API_KEY is None:
        return None
    val = settings.GEMINI_API_KEY.get_secret_value().strip()
    if not val:
        return None
    lower = val.lower()
    if any(pat in lower for pat in _PLACEHOLDER_PATTERNS):
        return None
    return val


def inspect_embedding_readiness(settings: Settings) -> EmbeddingReadiness:
    """Inspect real embedding provider configuration without returning fake readiness."""
    provider = settings.EMBEDDING_PROVIDER.strip().lower()
    model = settings.EMBEDDING_MODEL.strip()
    dims = settings.EMBEDDING_DIMENSIONS

    if provider != "gemini":
        return EmbeddingReadiness(
            configured=False,
            provider=provider,
            model=model,
            dimensions=dims,
            status="unsupported",
            message=(
                f"Configured embedding provider '{provider}' has no active adapter; "
                "set EMBEDDING_PROVIDER=gemini with GEMINI_API_KEY."
            ),
        )

    api_key = _extract_valid_gemini_key(settings)
    if api_key is None:
        return EmbeddingReadiness(
            configured=False,
            provider=provider,
            model=model,
            dimensions=dims,
            status="unconfigured",
            message=(
                "GEMINI_API_KEY is not configured; embeddings and semantic vector indexing "
                "cannot run without a real provider credential."
            ),
        )

    return EmbeddingReadiness(
        configured=True,
        provider=provider,
        model=model,
        dimensions=dims,
        status="ready",
        message=f"Gemini embedding provider configured ({model}, {dims}d).",
    )


def _is_retryable_exception(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    retry_signals = (
        "timeout",
        "timed out",
        "429",
        "rate limit",
        "resource exhausted",
        "503",
        "502",
        "500",
        "unavailable",
        "connection",
        "temporarily",
    )
    return any(sig in name or sig in msg for sig in retry_signals)


def _validate_vector(values: Any, expected_dims: int) -> list[float]:
    if not isinstance(values, list) or len(values) != expected_dims:
        actual = len(values) if isinstance(values, list) else type(values).__name__
        raise EmbeddingExecutionError(
            f"Embedding dimension mismatch: expected {expected_dims}, received {actual}.",
            error_code="embedding_dimension_mismatch",
            retryable=False,
        )
    cleaned: list[float] = []
    for item in values:
        num = float(item)
        if not math.isfinite(num):
            raise EmbeddingExecutionError(
                "Embedding vector contains non-finite values.",
                error_code="invalid_embedding_vector",
                retryable=False,
            )
        cleaned.append(num)
    return cleaned


class GeminiEmbeddingProvider:
    """Real Google Gemini embedding provider with batching, retries, and strict validation."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gemini-embedding-001",
        dimensions: int = 768,
        batch_size: int = _MAX_BATCH_SIZE,
        timeout_seconds: float = 20.0,
        client: Any | None = None,
    ) -> None:
        self.model_name = model_name
        self.dimensions = dimensions
        self._batch_size = max(1, min(batch_size, 100))
        self._timeout_seconds = max(2.0, timeout_seconds)
        self._client = client if client is not None else genai.Client(api_key=api_key)

    async def _embed_batch(self, texts: list[str], *, task_type: str) -> list[list[float]]:
        cfg = genai.types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=self.dimensions,
        )

        def _invoke_sync() -> Any:
            return self._client.models.embed_content(
                model=self.model_name,
                contents=texts,
                config=cfg,
            )

        last_exc: Exception | None = None
        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(_invoke_sync),
                    timeout=self._timeout_seconds,
                )
                raw_embeddings = getattr(response, "embeddings", None) or []
                if len(raw_embeddings) != len(texts):
                    raise EmbeddingExecutionError(
                        f"Expected {len(texts)} embeddings from Gemini, got {len(raw_embeddings)}.",
                        error_code="embedding_count_mismatch",
                        retryable=False,
                    )
                return [
                    _validate_vector(getattr(item, "values", None), self.dimensions)
                    for item in raw_embeddings
                ]
            except EmbeddingExecutionError:
                raise
            except TimeoutError as exc:
                last_exc = exc
                retryable = True
            except Exception as exc:
                last_exc = exc
                retryable = _is_retryable_exception(exc)

            if not retryable or attempt >= _MAX_RETRIES:
                msg = (
                    f"Gemini embedding request failed ({type(last_exc).__name__})."
                    if last_exc is not None
                    else "Gemini embedding request failed."
                )
                raise EmbeddingExecutionError(
                    msg,
                    error_code="embedding_rate_limited"
                    if retryable
                    else "embedding_execution_failed",
                    retryable=retryable,
                ) from last_exc
            await asyncio.sleep(0.5 * (2 ** (attempt - 1)))

        raise EmbeddingExecutionError("Gemini embedding retries exhausted.", retryable=True)

    async def embed_documents(self, texts: list[str]) -> EmbeddingBatchResult:
        if not texts:
            return EmbeddingBatchResult(
                vectors=[],
                provider=self.provider_name,
                model=self.model_name,
                dimensions=self.dimensions,
                total_inputs=0,
            )
        vectors: list[list[float]] = []
        for idx in range(0, len(texts), self._batch_size):
            batch = texts[idx : idx + self._batch_size]
            vectors.extend(await self._embed_batch(batch, task_type="RETRIEVAL_DOCUMENT"))
        return EmbeddingBatchResult(
            vectors=vectors,
            provider=self.provider_name,
            model=self.model_name,
            dimensions=self.dimensions,
            total_inputs=len(texts),
        )

    async def embed_query(self, text: str) -> list[float]:
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Cannot embed an empty retrieval query.")
        vectors = await self._embed_batch([cleaned], task_type="RETRIEVAL_QUERY")
        return vectors[0]


def get_embedding_provider(settings: Settings) -> KnowledgeEmbeddingProvider:
    """Resolve real configured embedding provider or raise honest unavailability error."""
    readiness = inspect_embedding_readiness(settings)
    if not readiness.configured:
        raise EmbeddingUnavailableError(readiness.message)

    api_key = _extract_valid_gemini_key(settings)
    assert api_key is not None
    return GeminiEmbeddingProvider(
        api_key=api_key,
        model_name=settings.EMBEDDING_MODEL,
        dimensions=settings.EMBEDDING_DIMENSIONS,
    )
