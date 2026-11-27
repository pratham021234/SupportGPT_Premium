"""Gemini & extensible LLM provider adapters satisfying the LLMProvider protocol."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

from google import genai
from google.genai import types

from app.core.config import Settings
from app.integrations.ai.base import AIMessage, AIResponse, LLMProvider


class LLMUnavailableError(RuntimeError):
    """Raised when no configured/supported LLM runtime is available."""


class LLMExecutionError(RuntimeError):
    """Raised when a configured LLM execution fails or returns empty content."""


DEFAULT_GEMINI_CHAT_MODEL = "gemini-2.5-flash"


class GeminiLLMProvider:
    """Async Gemini text generation adapter built on the official google-genai SDK."""

    provider_name: str = "gemini"

    def __init__(
        self,
        settings: Settings,
        *,
        default_model: str = DEFAULT_GEMINI_CHAT_MODEL,
    ) -> None:
        self._settings = settings
        self._default_model = default_model

    def _get_api_key(self) -> str:
        secret = self._settings.GEMINI_API_KEY
        value = secret.get_secret_value().strip() if secret else ""
        if not value:
            raise LLMUnavailableError(
                "GEMINI_API_KEY is not configured in the backend environment."
            )
        return value

    async def generate(
        self,
        messages: Sequence[AIMessage],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int | None = None,
    ) -> AIResponse:
        api_key = self._get_api_key()
        target_model = (model or self._default_model or DEFAULT_GEMINI_CHAT_MODEL).strip()
        if not target_model.startswith("gemini"):
            target_model = DEFAULT_GEMINI_CHAT_MODEL

        system_parts: list[str] = []
        prompt_parts: list[str] = []
        for msg in messages:
            if msg.role == "system":
                system_parts.append(msg.content.strip())
            elif msg.role == "assistant":
                prompt_parts.append(f"Assistant:\n{msg.content.strip()}")
            else:
                prompt_parts.append(msg.content.strip())

        contents = "\n\n".join(part for part in prompt_parts if part)
        if not contents:
            raise LLMExecutionError("Cannot generate response with an empty prompt.")

        config = types.GenerateContentConfig(
            system_instruction="\n\n".join(system_parts) if system_parts else None,
            temperature=temperature,
            max_output_tokens=max_tokens or 650,
        )

        try:
            client = genai.Client(api_key=api_key)
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=target_model,
                    contents=contents,
                    config=config,
                ),
                timeout=self._settings.AI_REQUEST_TIMEOUT_SECONDS,
            )
        except TimeoutError as exc:
            raise LLMExecutionError("AI reply generation timed out.") from exc
        except Exception as exc:
            raise LLMExecutionError(
                f"Gemini reply generation failed ({type(exc).__name__})."
            ) from exc

        text = (response.text or "").strip()
        if not text:
            raise LLMExecutionError("Gemini returned an empty reply suggestion.")

        return AIResponse(
            content=text,
            provider=self.provider_name,
            model=target_model,
            finish_reason="stop",
        )


def get_llm_provider(
    settings: Settings,
    *,
    provider_name: str | None = None,
) -> LLMProvider:
    """Resolve an operational LLMProvider or fail honestly if unconfigured/unsupported."""
    selected = (provider_name or settings.AI_DEFAULT_PROVIDER or "gemini").strip().lower()
    if selected == "gemini":
        secret = settings.GEMINI_API_KEY
        if not secret or not secret.get_secret_value().strip():
            raise LLMUnavailableError(
                "Gemini API credentials are not configured; AI draft generation is unavailable."
            )
        return GeminiLLMProvider(settings)

    raise LLMUnavailableError(
        f"Live chat completion adapter for provider '{selected}' is not available in this runtime."
    )
