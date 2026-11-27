"""AI provider readiness inspection, supported model catalog, and grounded test execution."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Literal

from google import genai
from google.genai import types

from app.core.config import Settings
from app.integrations.ai.registry import AIProviderRegistry
from app.models.knowledge import KnowledgeDocument, KnowledgeSource
from app.models.onboarding_configs import AIAgentConfig, HumanSupportConfig

SUPPORTED_PROVIDER_MODELS: dict[str, tuple[str, ...]] = {
    "gemini": ("gemini-2.5-flash", "gemini-2.5-pro"),
    "openai": ("gpt-4o-mini", "gpt-4o"),
    "anthropic": ("claude-3-7-sonnet-latest", "claude-3-5-haiku-latest"),
}

_IMPLEMENTED_LIVE_ADAPTERS: frozenset[str] = frozenset({"gemini"})
ProviderStatus = Literal["ready", "unconfigured", "adapter_unavailable"]


@dataclass(frozen=True, slots=True)
class ProviderCapabilityStatus:
    name: str
    configured: bool
    adapter_available: bool
    supported_models: tuple[str, ...]
    detail: str


@dataclass(frozen=True, slots=True)
class TestAgentEvidenceItem:
    source_id: str
    source_name: str
    source_type: str
    excerpt: str
    chunk_index: int


@dataclass(frozen=True, slots=True)
class TestAgentExecutionResult:
    executed: bool
    provider: str
    model_name: str
    provider_ready: bool
    retrieval_status: str
    answer: str | None
    retrieved_evidence: list[TestAgentEvidenceItem]
    escalated: bool
    refused_due_to_insufficient_evidence: bool
    error: str | None
    latency_ms: int | None = None


def inspect_provider_capabilities(settings: Settings) -> list[ProviderCapabilityStatus]:
    """Return honest credential and adapter readiness without exposing secret keys."""
    registry = AIProviderRegistry(settings)
    items: list[ProviderCapabilityStatus] = []
    for item in registry.list_providers():
        adapter_ok = item.name in _IMPLEMENTED_LIVE_ADAPTERS
        if not adapter_ok:
            detail = f"Live HTTP adapter for '{item.name}' is not installed in this environment."
        elif not item.configured:
            detail = f"API credentials for '{item.name}' are not configured."
        else:
            detail = f"'{item.name}' adapter is available and credentials are configured."
        items.append(
            ProviderCapabilityStatus(
                name=item.name,
                configured=item.configured,
                adapter_available=adapter_ok,
                supported_models=SUPPORTED_PROVIDER_MODELS.get(item.name, ()),
                detail=detail,
            )
        )
    return items


def is_provider_valid(provider: str, model_name: str) -> bool:
    return (
        provider in SUPPORTED_PROVIDER_MODELS and model_name in SUPPORTED_PROVIDER_MODELS[provider]
    )


def _extract_gemini_key(settings: Settings) -> str | None:
    if settings.GEMINI_API_KEY is None:
        return None
    val = settings.GEMINI_API_KEY.get_secret_value().strip()
    return val or None


def _select_matching_evidence(
    *,
    question: str,
    sources_by_id: dict[str, KnowledgeSource],
    documents: list[KnowledgeDocument],
    limit: int = 4,
) -> list[TestAgentEvidenceItem]:
    """Match simple keyword overlap across genuinely indexed/extracted org chunks."""
    terms = [t.lower() for t in question.split() if len(t.strip(".,?!:;")) >= 3]
    scored: list[tuple[int, KnowledgeDocument]] = []
    for doc in documents:
        src = sources_by_id.get(str(doc.source_id))
        if src is None or src.status != "indexed":
            continue
        lower_text = doc.content_text.lower()
        hits = sum(1 for t in terms if t in lower_text)
        if hits > 0:
            scored.append((hits, doc))
    scored.sort(key=lambda pair: pair[0], reverse=True)

    results: list[TestAgentEvidenceItem] = []
    for _, doc in scored[:limit]:
        src = sources_by_id[str(doc.source_id)]
        results.append(
            TestAgentEvidenceItem(
                source_id=str(src.id),
                source_name=src.name,
                source_type=src.source_type,
                excerpt=doc.content_text[:320],
                chunk_index=doc.chunk_index,
            )
        )
    return results


async def execute_onboarding_test_agent(
    *,
    question: str,
    settings: Settings,
    ai_config: AIAgentConfig | None,
    human_config: HumanSupportConfig | None,
    sources: list[KnowledgeSource],
    documents: list[KnowledgeDocument],
) -> TestAgentExecutionResult:
    """Execute a genuine grounded test query or report missing dependencies truthfully."""
    if ai_config is None:
        return TestAgentExecutionResult(
            executed=False,
            provider=settings.AI_DEFAULT_PROVIDER,
            model_name=SUPPORTED_PROVIDER_MODELS.get(settings.AI_DEFAULT_PROVIDER, ("",))[0],
            provider_ready=False,
            retrieval_status="unconfigured",
            answer=None,
            retrieved_evidence=[],
            escalated=False,
            refused_due_to_insufficient_evidence=False,
            error="AI agent configuration has not been saved yet.",
        )

    capabilities = {c.name: c for c in inspect_provider_capabilities(settings)}
    selected_cap = capabilities.get(ai_config.provider)
    if selected_cap is None or not selected_cap.adapter_available:
        return TestAgentExecutionResult(
            executed=False,
            provider=ai_config.provider,
            model_name=ai_config.model_name,
            provider_ready=False,
            retrieval_status="unindexed",
            answer=None,
            retrieved_evidence=[],
            escalated=False,
            refused_due_to_insufficient_evidence=False,
            error=(
                selected_cap.detail
                if selected_cap
                else f"Unsupported AI provider '{ai_config.provider}'."
            ),
        )

    if not selected_cap.configured:
        return TestAgentExecutionResult(
            executed=False,
            provider=ai_config.provider,
            model_name=ai_config.model_name,
            provider_ready=False,
            retrieval_status="unindexed",
            answer=None,
            retrieved_evidence=[],
            escalated=False,
            refused_due_to_insufficient_evidence=False,
            error=(
                f"Provider '{ai_config.provider}' credentials are not configured in the backend "
                "environment (no fake answers generated)."
            ),
        )

    allowed_ids = {str(s) for s in ai_config.selected_source_ids}
    active_sources = {str(s.id): s for s in sources if not allowed_ids or str(s.id) in allowed_ids}
    indexed_count = sum(1 for s in active_sources.values() if s.status == "indexed")
    retrieval_status = "indexed" if indexed_count > 0 else "no_indexed_sources"

    evidence = _select_matching_evidence(
        question=question,
        sources_by_id=active_sources,
        documents=documents,
    )

    if not evidence and ai_config.response_behavior == "strict_grounded":
        escalated = ai_config.insufficient_evidence_behavior == "escalate_to_human" and bool(
            human_config and human_config.human_support_enabled
        )
        return TestAgentExecutionResult(
            executed=True,
            provider=ai_config.provider,
            model_name=ai_config.model_name,
            provider_ready=True,
            retrieval_status=retrieval_status,
            answer=ai_config.fallback_message,
            retrieved_evidence=[],
            escalated=escalated,
            refused_due_to_insufficient_evidence=True,
            error=None,
        )

    api_key = _extract_gemini_key(settings)
    if api_key is None:
        return TestAgentExecutionResult(
            executed=False,
            provider=ai_config.provider,
            model_name=ai_config.model_name,
            provider_ready=False,
            retrieval_status=retrieval_status,
            answer=None,
            retrieved_evidence=evidence,
            escalated=False,
            refused_due_to_insufficient_evidence=False,
            error="GEMINI_API_KEY is missing.",
        )

    evidence_block = "\n\n".join(
        f"[Source: {item.source_name} #{item.chunk_index}]\n{item.excerpt}" for item in evidence
    )
    system_instruction = (
        f"You are {ai_config.agent_name}. {ai_config.agent_description}\n"
        f"Tone: {ai_config.tone}. Language: {ai_config.supported_language}.\n"
        "Respond strictly using the provided verified knowledge evidence. "
        "If evidence does not directly answer the question, state clearly that the workspace "
        "knowledge base does not contain sufficient verified information."
    )
    user_prompt = (
        f"Verified Knowledge Evidence:\n{evidence_block or 'None available.'}\n\n"
        f"Customer Question:\n{question}"
    )

    started = time.perf_counter()
    try:
        client = genai.Client(api_key=api_key)
        response = await client.aio.models.generate_content(
            model=ai_config.model_name,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.1,
                max_output_tokens=600,
            ),
        )
        elapsed_ms = max(1, round((time.perf_counter() - started) * 1000))
        text = (response.text or "").strip()
        if not text:
            text = ai_config.fallback_message
        return TestAgentExecutionResult(
            executed=True,
            provider=ai_config.provider,
            model_name=ai_config.model_name,
            provider_ready=True,
            retrieval_status=retrieval_status,
            answer=text,
            retrieved_evidence=evidence,
            escalated=False,
            refused_due_to_insufficient_evidence=False,
            error=None,
            latency_ms=elapsed_ms,
        )
    except Exception as exc:
        elapsed_ms = max(1, round((time.perf_counter() - started) * 1000))
        return TestAgentExecutionResult(
            executed=False,
            provider=ai_config.provider,
            model_name=ai_config.model_name,
            provider_ready=False,
            retrieval_status=retrieval_status,
            answer=None,
            retrieved_evidence=evidence,
            escalated=False,
            refused_due_to_insufficient_evidence=False,
            error=f"Live AI execution failed ({type(exc).__name__}).",
            latency_ms=elapsed_ms,
        )
