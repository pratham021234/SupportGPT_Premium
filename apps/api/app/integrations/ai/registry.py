"""Configuration-driven registry for AI provider readiness and fallback policy."""

from __future__ import annotations

from app.core.config import Settings
from app.integrations.ai.base import FallbackPolicy, ProviderConfig


class AIProviderRegistry:
    """Inspects configured AI provider boundaries without making live network calls."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def list_providers(self) -> list[ProviderConfig]:
        """Return configuration readiness status for supported provider slots."""
        return [
            ProviderConfig(
                name="gemini",
                configured=bool(
                    self._settings.GEMINI_API_KEY
                    and self._settings.GEMINI_API_KEY.get_secret_value().strip()
                ),
                timeout_seconds=self._settings.AI_REQUEST_TIMEOUT_SECONDS,
            ),
            ProviderConfig(
                name="openai",
                configured=bool(
                    self._settings.OPENAI_API_KEY
                    and self._settings.OPENAI_API_KEY.get_secret_value().strip()
                ),
                timeout_seconds=self._settings.AI_REQUEST_TIMEOUT_SECONDS,
            ),
            ProviderConfig(
                name="anthropic",
                configured=bool(
                    self._settings.ANTHROPIC_API_KEY
                    and self._settings.ANTHROPIC_API_KEY.get_secret_value().strip()
                ),
                timeout_seconds=self._settings.AI_REQUEST_TIMEOUT_SECONDS,
            ),
        ]

    def get_fallback_policy(self) -> FallbackPolicy:
        """Build ordered fallback policy from validated settings."""
        fallbacks = tuple(
            provider
            for provider in self._settings.AI_FALLBACK_PROVIDERS
            if provider != self._settings.AI_DEFAULT_PROVIDER
        )
        return FallbackPolicy(
            primary_provider=self._settings.AI_DEFAULT_PROVIDER,
            fallback_providers=fallbacks,
        )
