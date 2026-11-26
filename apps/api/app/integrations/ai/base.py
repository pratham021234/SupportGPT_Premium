"""Vendor-neutral AI, orchestration, evaluation, and verification protocols.

No outbound LLM or embedding calls are made during initial setup. Concrete
provider adapters (Gemini via google-genai, LangGraph workflows, etc.) plug
into these interfaces in subsequent feature phases.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

AIRole = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True, slots=True)
class AIMessage:
    """Normalized chat message passed across provider boundaries."""

    role: AIRole
    content: str


@dataclass(frozen=True, slots=True)
class ProviderConfig:
    """Non-secret runtime descriptor for a configured AI provider."""

    name: str
    configured: bool
    timeout_seconds: float
    default_model: str | None = None


@dataclass(frozen=True, slots=True)
class FallbackPolicy:
    """Ordered provider fallback and retry strategy."""

    primary_provider: str
    fallback_providers: tuple[str, ...] = ()
    max_retries_per_provider: int = 1


@dataclass(frozen=True, slots=True)
class AIResponse:
    """Normalized completion payload with traceability metadata."""

    content: str
    provider: str
    model: str
    finish_reason: str | None = None
    usage: dict[str, int] = field(default_factory=dict)
    trace_metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class LLMProvider(Protocol):
    """Contract for chat/completion model providers."""

    provider_name: str

    async def generate(
        self,
        messages: Sequence[AIMessage],
        *,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> AIResponse: ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Contract for dense text embedding generation."""

    provider_name: str

    async def embed_texts(
        self, texts: Sequence[str], *, model: str | None = None
    ) -> list[list[float]]: ...


@runtime_checkable
class RerankerProvider(Protocol):
    """Contract for cross-encoder or LLM-based retrieval reranking."""

    async def rerank(
        self,
        query: str,
        candidates: Sequence[str],
        *,
        top_n: int = 5,
    ) -> list[tuple[int, float]]: ...


@runtime_checkable
class ResponseVerifier(Protocol):
    """Contract for grounding and policy verification prior to response release."""

    async def verify(
        self,
        *,
        query: str,
        response: str,
        evidence_chunks: Sequence[str],
    ) -> dict[str, Any]: ...


@runtime_checkable
class QualityEvaluator(Protocol):
    """Contract for offline/online AI response evaluation."""

    async def evaluate(
        self,
        *,
        query: str,
        response: str,
        reference: str | None = None,
    ) -> dict[str, float]: ...
