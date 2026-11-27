"""Enterprise RAG-grounded AI Reply Assistant for Inbox Conversations.

CRITICAL SAFETY CONTRACT:
- AI suggestions NEVER automatically send customer-facing messages or mutate conversation status.
- AI context NEVER reads or leaks internal team notes (`visibility == "internal"`).
- All citations are verified against PostgreSQL provenance, tenant isolation, and restricted
  knowledge collection ACLs prior to drafting and persisted alongside immutable execution logs.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, AuthorizationError, NotFoundError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import TenantContext
from app.integrations.ai.base import AIMessage, LLMProvider
from app.integrations.ai.llm import (
    DEFAULT_GEMINI_CHAT_MODEL,
    LLMExecutionError,
    LLMUnavailableError,
    get_llm_provider,
)
from app.models.dashboard_events import AIExecutionEvent
from app.models.inbox import ConversationAIDraft, ConversationMessage
from app.repositories.inbox_repository import InboxRepository
from app.repositories.onboarding_repository import OnboardingRepository
from app.schemas.inbox import (
    ConversationAICitationItem,
    ConversationAIDraftFeedbackRequest,
    ConversationAIDraftItem,
    ConversationAIDraftsListResponse,
    ConversationAIDraftUpdateRequest,
    ConversationAISuggestRequest,
)
from app.services.citation_verifier import VerifiedCitation
from app.services.conversation_service import ConversationService
from app.services.retrieval_service import RetrievalService

_PROMPT_VERSION = "inbox_rag_v1"
_SUGGEST_RATE_LIMIT_MAX = 20
_SUGGEST_RATE_LIMIT_WINDOW_SECONDS = 60

ai_suggest_rate_limiter = SlidingWindowRateLimiter()


def _serialize_citations(hits: list[VerifiedCitation]) -> list[dict[str, Any]]:
    serialized: list[dict[str, Any]] = []
    for idx, hit in enumerate(hits, start=1):
        if not hit.chunk_id or not hit.document_id or not hit.document_title:
            continue
        serialized.append(
            {
                "rank": idx,
                "chunk_id": str(hit.chunk_id),
                "document_id": str(hit.document_id),
                "document_title": hit.document_title,
                "source_name": hit.source_name,
                "collection_id": str(hit.collection_id) if hit.collection_id else None,
                "section_heading": hit.section_heading,
                "page_number": hit.page_number,
                "similarity_score": round(float(hit.similarity_score or 0.0), 4),
                "excerpt": hit.excerpt or "",
                "verification_status": "verified" if hit.verified else "rejected",
            }
        )
    return serialized


def _hydrate_draft(
    draft: ConversationAIDraft,
    *,
    show_citations: bool,
) -> ConversationAIDraftItem:
    citations: list[ConversationAICitationItem] = []
    if show_citations:
        for raw in draft.citations_json or []:
            try:
                citations.append(ConversationAICitationItem.model_validate(raw))
            except Exception:
                continue

    return ConversationAIDraftItem(
        id=draft.id,
        organization_id=draft.organization_id,
        conversation_id=draft.conversation_id,
        source_customer_message_id=draft.source_customer_message_id,
        requested_by_user_id=draft.requested_by_user_id,
        style=draft.style,  # type: ignore[arg-type]
        status=draft.status,  # type: ignore[arg-type]
        suggested_reply=draft.suggested_reply,
        edited_reply=draft.edited_reply,
        provider=draft.provider,
        model_name=draft.model_name,
        prompt_version=draft.prompt_version,
        retrieval_log_id=draft.retrieval_log_id,
        citations=citations,
        citations_visible=show_citations,
        latency_ms=draft.latency_ms,
        error_code=draft.error_code,
        error_message=draft.error_message,
        feedback=draft.feedback,  # type: ignore[arg-type]
        feedback_note=draft.feedback_note,
        feedback_at=draft.feedback_at,
        inserted_at=draft.inserted_at,
        sent_message_id=draft.sent_message_id,
        sent_at=draft.sent_at,
        edited_before_send=draft.edited_before_send,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )


def _build_retrieval_query(
    *,
    subject: str | None,
    public_messages: list[ConversationMessage],
    guidance: str | None,
) -> tuple[str, ConversationMessage | None]:
    customer_msgs = [m for m in public_messages if m.sender_type == "customer"]
    latest_customer_msg = customer_msgs[-1] if customer_msgs else None
    recent_customer_snippets = [m.body.strip() for m in customer_msgs[-2:] if m.body.strip()]

    parts: list[str] = []
    if recent_customer_snippets:
        parts.append("\n".join(recent_customer_snippets))
    elif public_messages:
        latest_pub = public_messages[-1].body.strip()
        if latest_pub:
            parts.append(latest_pub)
    if subject and subject.strip():
        parts.append(f"Topic: {subject.strip()}")
    if guidance:
        parts.append(f"Focus: {guidance.strip()}")

    combined = "\n".join(parts).strip()
    return combined[:1800], latest_customer_msg


def _build_llm_messages(
    *,
    agent_name: str,
    agent_description: str,
    tone: str,
    language: str,
    style: str,
    subject: str | None,
    customer_name: str,
    public_messages: list[ConversationMessage],
    citations: list[dict[str, Any]],
    guidance: str | None,
) -> list[AIMessage]:
    style_instruction = (
        "Write a concise, clear reply (2-4 short sentences or up to 3 compact bullet points) "
        "ready for the support agent to review and send."
        if style == "concise"
        else "Write a thorough, well-structured, empathetic reply with clear next steps "
        "using headings or bullet points where appropriate."
    )
    system_prompt = (
        f"You are drafting an agent-reviewed customer support reply as {agent_name}. "
        f"{agent_description}\n"
        f"Tone: {tone}. Language: {language}.\n"
        f"Style requirement: {style_instruction}\n"
        "STRICT GROUNDING RULES:\n"
        "1. Rely ONLY on the verified knowledge citations and public conversation turns supplied.\n"
        "2. Do NOT fabricate policies, pricing, SLAs, links, URLs, product behaviors, or promises "
        "not explicitly supported by the citations.\n"
        "3. Never mention internal notes, system logs, vector databases, or confidence scores.\n"
        "4. Return ONLY the ready-to-edit customer reply body without preamble or markdown fences."
    )

    turns: list[str] = []
    for msg in public_messages[-8:]:
        speaker = customer_name if msg.sender_type == "customer" else "Support Agent"
        turns.append(f"{speaker}: {msg.body.strip()}")

    evidence_blocks: list[str] = []
    for item in citations:
        header = f"[Citation {item['rank']}: {item['document_title']}"
        if item.get("section_heading"):
            header += f" — {item['section_heading']}"
        header += "]"
        evidence_blocks.append(f"{header}\n{item['excerpt']}")

    user_parts = [
        f"Customer: {customer_name}",
        f"Conversation Subject: {subject or 'General inquiry'}",
        "Recent Public Conversation History:\n" + ("\n".join(turns) if turns else "(None)"),
        "Verified Knowledge Evidence:\n" + "\n\n".join(evidence_blocks),
    ]
    if guidance:
        user_parts.append(f"Agent Guidance for this Draft:\n{guidance}")

    return [
        AIMessage(role="system", content=system_prompt),
        AIMessage(role="user", content="\n\n".join(user_parts)),
    ]


class ConversationAIService:
    """Tenant-isolated, RAG-verified AI reply suggestion service for Inbox conversations."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        retrieval_service: RetrievalService | None = None,
        llm_provider: LLMProvider | None = None,
        rate_limiter: SlidingWindowRateLimiter | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._repo = InboxRepository(session)
        self._onb_repo = OnboardingRepository(session)
        self._conv_service = ConversationService(session, settings)
        self._retrieval = retrieval_service or RetrievalService(session, settings)
        self._llm_provider = llm_provider
        self._rate_limiter = rate_limiter or ai_suggest_rate_limiter

    def _can_view_citations(self, tenant: TenantContext) -> bool:
        return (
            "conversations.ai_citations" in tenant.permissions
            or "conversations.ai_suggest" in tenant.permissions
        )

    async def list_drafts(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
    ) -> ConversationAIDraftsListResponse:
        conv = await self._conv_service._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="ai_citations"
        )
        rows = await self._repo.list_ai_drafts_for_conversation(
            tenant.organization_id, conv.id, limit=25
        )
        show_citations = self._can_view_citations(tenant)
        return ConversationAIDraftsListResponse(
            conversation_id=conv.id,
            items=[_hydrate_draft(row, show_citations=show_citations) for row in rows],
        )

    async def generate_suggestion(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        payload: ConversationAISuggestRequest,
    ) -> ConversationAIDraftItem:
        conv = await self._conv_service._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="ai_suggest"
        )
        if "knowledge.search" not in tenant.permissions:
            raise AuthorizationError(
                "Missing required permission knowledge.search to retrieve grounded evidence."
            )

        await self._rate_limiter.enforce(
            key=f"conv_ai_suggest:{tenant.organization_id}:{tenant.actor_id}",
            max_requests=_SUGGEST_RATE_LIMIT_MAX,
            window_seconds=_SUGGEST_RATE_LIMIT_WINDOW_SECONDS,
            allow_memory_fallback=True,
        )

        # Public messages ONLY — NEVER expose internal team notes to AI context
        public_messages = await self._repo.list_public_messages_for_ai(
            tenant.organization_id, conv.id, limit=12
        )
        query_text, latest_customer_msg = _build_retrieval_query(
            subject=conv.subject,
            public_messages=public_messages,
            guidance=payload.guidance,
        )
        if not query_text:
            raise AppError(
                "Conversation has no public customer message or subject for AI drafting.",
                code="ai_missing_context",
                status_code=400,
            )

        ai_cfg = await self._onb_repo.get_ai_config(tenant.organization_id)
        configured_provider = (
            ai_cfg.provider if ai_cfg is not None else self._settings.AI_DEFAULT_PROVIDER
        ) or "gemini"
        configured_model = (
            ai_cfg.model_name if ai_cfg is not None else DEFAULT_GEMINI_CHAT_MODEL
        ) or DEFAULT_GEMINI_CHAT_MODEL
        agent_name = ai_cfg.agent_name if ai_cfg is not None else "SupportGPT Assistant"
        agent_desc = (
            ai_cfg.agent_description
            if ai_cfg is not None
            else "Helpful, accurate enterprise customer support specialist."
        )
        tone = ai_cfg.tone if ai_cfg is not None else "professional"
        language = ai_cfg.supported_language if ai_cfg is not None else "en"

        show_citations = payload.include_citations and self._can_view_citations(tenant)
        started = time.monotonic()

        retrieval = await self._retrieval.retrieve(
            tenant=tenant,
            query=query_text,
            top_k=5,
            similarity_threshold=0.35,
            record_log=True,
        )

        if retrieval.status == "unavailable":
            latency_ms = max(1, round((time.monotonic() - started) * 1000))
            draft = await self._persist_outcome_draft(
                tenant=tenant,
                conversation_id=conv.id,
                source_customer_message_id=latest_customer_msg.id if latest_customer_msg else None,
                style=payload.style,
                status="provider_unavailable",
                suggested_reply=None,
                provider=configured_provider,
                model_name=configured_model,
                retrieval_log_id=retrieval.retrieval_log_id,
                citations=[],
                chunk_ids=[],
                latency_ms=latency_ms,
                error_code="retrieval_unavailable",
                error_message=retrieval.message[:480],
                retrieval_status="unavailable",
                insufficient_evidence=False,
                regenerate_from=payload.regenerate_from_draft_id,
            )
            return _hydrate_draft(draft, show_citations=show_citations)

        verified_hits = [item for item in retrieval.results if item.verified]
        serialized_citations = _serialize_citations(verified_hits)
        chunk_ids = [item["chunk_id"] for item in serialized_citations]

        if retrieval.insufficient_evidence or not serialized_citations:
            latency_ms = max(1, round((time.monotonic() - started) * 1000))
            draft = await self._persist_outcome_draft(
                tenant=tenant,
                conversation_id=conv.id,
                source_customer_message_id=latest_customer_msg.id if latest_customer_msg else None,
                style=payload.style,
                status="insufficient_evidence",
                suggested_reply=None,
                provider=configured_provider,
                model_name=configured_model,
                retrieval_log_id=retrieval.retrieval_log_id,
                citations=[],
                chunk_ids=[],
                latency_ms=latency_ms,
                error_code="insufficient_evidence",
                error_message=(
                    "No verified knowledge base evidence matched this conversation strongly enough "
                    "to generate a grounded reply."
                ),
                retrieval_status="no_evidence",
                insufficient_evidence=True,
                regenerate_from=payload.regenerate_from_draft_id,
            )
            return _hydrate_draft(draft, show_citations=show_citations)

        try:
            provider = self._llm_provider or get_llm_provider(
                self._settings, provider_name=configured_provider
            )
        except LLMUnavailableError as exc:
            latency_ms = max(1, round((time.monotonic() - started) * 1000))
            draft = await self._persist_outcome_draft(
                tenant=tenant,
                conversation_id=conv.id,
                source_customer_message_id=latest_customer_msg.id if latest_customer_msg else None,
                style=payload.style,
                status="provider_unavailable",
                suggested_reply=None,
                provider=configured_provider,
                model_name=configured_model,
                retrieval_log_id=retrieval.retrieval_log_id,
                citations=serialized_citations,
                chunk_ids=chunk_ids,
                latency_ms=latency_ms,
                error_code="provider_unconfigured",
                error_message=str(exc)[:480],
                retrieval_status="ok",
                insufficient_evidence=False,
                regenerate_from=payload.regenerate_from_draft_id,
            )
            return _hydrate_draft(draft, show_citations=show_citations)

        llm_messages = _build_llm_messages(
            agent_name=agent_name,
            agent_description=agent_desc,
            tone=tone,
            language=language,
            style=payload.style,
            subject=conv.subject,
            customer_name=conv.customer.display_name,
            public_messages=public_messages,
            citations=serialized_citations,
            guidance=payload.guidance,
        )

        try:
            llm_response = await provider.generate(
                llm_messages,
                model=configured_model,
                temperature=0.15 if payload.regenerate_from_draft_id else 0.1,
                max_tokens=700 if payload.style == "detailed" else 350,
            )
        except LLMExecutionError as exc:
            latency_ms = max(1, round((time.monotonic() - started) * 1000))
            draft = await self._persist_outcome_draft(
                tenant=tenant,
                conversation_id=conv.id,
                source_customer_message_id=latest_customer_msg.id if latest_customer_msg else None,
                style=payload.style,
                status="failed",
                suggested_reply=None,
                provider=provider.provider_name,
                model_name=configured_model,
                retrieval_log_id=retrieval.retrieval_log_id,
                citations=serialized_citations,
                chunk_ids=chunk_ids,
                latency_ms=latency_ms,
                error_code="llm_execution_failed",
                error_message=str(exc)[:480],
                retrieval_status="ok",
                insufficient_evidence=False,
                regenerate_from=payload.regenerate_from_draft_id,
            )
            return _hydrate_draft(draft, show_citations=show_citations)

        latency_ms = max(1, round((time.monotonic() - started) * 1000))
        draft = await self._persist_outcome_draft(
            tenant=tenant,
            conversation_id=conv.id,
            source_customer_message_id=latest_customer_msg.id if latest_customer_msg else None,
            style=payload.style,
            status="generated",
            suggested_reply=llm_response.content.strip(),
            provider=llm_response.provider,
            model_name=llm_response.model,
            retrieval_log_id=retrieval.retrieval_log_id,
            citations=serialized_citations,
            chunk_ids=chunk_ids,
            latency_ms=latency_ms,
            error_code=None,
            error_message=None,
            retrieval_status="ok",
            insufficient_evidence=False,
            regenerate_from=payload.regenerate_from_draft_id,
        )
        return _hydrate_draft(draft, show_citations=show_citations)

    async def _persist_outcome_draft(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        source_customer_message_id: UUID | None,
        style: str,
        status: str,
        suggested_reply: str | None,
        provider: str,
        model_name: str,
        retrieval_log_id: UUID | None,
        citations: list[dict[str, Any]],
        chunk_ids: list[str],
        latency_ms: int,
        error_code: str | None,
        error_message: str | None,
        retrieval_status: str,
        insufficient_evidence: bool,
        regenerate_from: UUID | None,
    ) -> ConversationAIDraft:
        draft = ConversationAIDraft(
            organization_id=tenant.organization_id,
            conversation_id=conversation_id,
            source_customer_message_id=source_customer_message_id,
            requested_by_user_id=tenant.actor_id,
            style=style,
            status=status,
            suggested_reply=suggested_reply,
            provider=provider,
            model_name=model_name,
            prompt_version=_PROMPT_VERSION,
            retrieval_log_id=retrieval_log_id,
            citations_json=citations,
            retrieved_chunk_ids=chunk_ids,
            latency_ms=latency_ms,
            error_code=error_code,
            error_message=error_message,
            draft_metadata=(
                {"regenerated_from_draft_id": str(regenerate_from)} if regenerate_from else {}
            ),
        )
        self._session.add(draft)

        exec_status = "success" if status == "generated" else status
        self._session.add(
            AIExecutionEvent(
                organization_id=tenant.organization_id,
                conversation_id=conversation_id,
                actor_user_id=tenant.actor_id,
                source_context="inbox_ai_suggest",
                provider=provider,
                model_name=model_name,
                status=exec_status,
                retrieval_status=retrieval_status,
                retrieved_chunks_count=len(chunk_ids),
                latency_ms=latency_ms,
                escalated=False,
                refused_due_to_insufficient_evidence=insufficient_evidence,
                error_code=error_code,
                error_message=error_message,
            )
        )
        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.ai_draft_generated",
            category="ai",
            outcome="success" if status == "generated" else "warning",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conversation_id,
            summary=f"AI reply assistant finished with status '{status}'.",
            event_metadata={
                "status": status,
                "style": style,
                "citations_count": len(citations),
                "latency_ms": latency_ms,
            },
        )
        await self._session.commit()
        await self._session.refresh(draft)
        return draft

    async def update_draft(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        draft_id: UUID,
        payload: ConversationAIDraftUpdateRequest,
    ) -> ConversationAIDraftItem:
        conv = await self._conv_service._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="ai_suggest"
        )
        draft = await self._repo.get_ai_draft_for_org(tenant.organization_id, conv.id, draft_id)
        if draft is None:
            raise NotFoundError("AI reply draft not found.", code="ai_draft_not_found")

        now = datetime.now(UTC)
        if payload.edited_reply is not None:
            draft.edited_reply = payload.edited_reply
        if payload.mark_inserted and draft.inserted_at is None:
            draft.inserted_at = now
            self._onb_repo.add_operational_event(
                organization_id=tenant.organization_id,
                event_type="conversation.ai_draft_inserted",
                category="ai",
                outcome="success",
                actor_user_id=tenant.actor_id,
                subject_type="conversation",
                subject_id=conv.id,
                summary=f"Agent inserted AI draft into reply composer for {conv.reference_code}.",
                event_metadata={"draft_id": str(draft.id)},
            )

        await self._session.commit()
        await self._session.refresh(draft)
        return _hydrate_draft(draft, show_citations=self._can_view_citations(tenant))

    async def submit_feedback(
        self,
        *,
        tenant: TenantContext,
        conversation_id: UUID,
        draft_id: UUID,
        payload: ConversationAIDraftFeedbackRequest,
    ) -> ConversationAIDraftItem:
        conv = await self._conv_service._require_conversation_access(
            tenant=tenant, conversation_id=conversation_id, action="ai_suggest"
        )
        draft = await self._repo.get_ai_draft_for_org(tenant.organization_id, conv.id, draft_id)
        if draft is None:
            raise NotFoundError("AI reply draft not found.", code="ai_draft_not_found")

        draft.feedback = payload.feedback
        draft.feedback_note = payload.note
        draft.feedback_by_user_id = tenant.actor_id
        draft.feedback_at = datetime.now(UTC)

        self._onb_repo.add_operational_event(
            organization_id=tenant.organization_id,
            event_type="conversation.ai_feedback_submitted",
            category="ai",
            outcome="success",
            actor_user_id=tenant.actor_id,
            subject_type="conversation",
            subject_id=conv.id,
            summary=f"Agent rated AI draft as {payload.feedback}.",
            event_metadata={"draft_id": str(draft.id), "feedback": payload.feedback},
        )
        await self._session.commit()
        await self._session.refresh(draft)
        return _hydrate_draft(draft, show_citations=self._can_view_citations(tenant))
