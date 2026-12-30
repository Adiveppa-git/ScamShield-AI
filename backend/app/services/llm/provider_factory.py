"""Provider factory respecting environment flags with safe instance caching (M2).

Guarantees:
    - Respects `GEMINI_ENABLED`, `ASSISTANT_LLM_PROVIDER`, and `ASSISTANT_LLM_FALLBACK`.
    - Never instantiates duplicate `GeminiProvider` clients for the same config.
    - Returns a clear unavailable `ProviderSelection` when disabled, missing
      credentials/model, or unsupported — never throws raw secrets or stack traces.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Callable

from app.core.config import Settings
from app.services.llm.base_provider import BaseLLMProvider, LLMErrorCode
from app.services.llm.gemini_provider import GeminiProvider


@dataclass(frozen=True)
class ProviderSelection:
    """Honest outcome of resolving the active LLM provider from `Settings`."""

    provider_name: str
    provider: BaseLLMProvider | None
    available: bool
    enabled: bool
    configured: bool
    model: str | None
    fallback_mode: str
    error_code: LLMErrorCode | None
    reason: str


def _key_fingerprint(api_key: str) -> str:
    """Stable non-reversible cache key segment (never stores raw API key in dict keys)."""
    if not api_key:
        return "empty"
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


class ProviderFactory:
    """Selects and caches provider instances safely without duplicate SDK clients."""

    def __init__(
        self,
        *,
        gemini_factory: Callable[[Settings], BaseLLMProvider] | None = None,
    ) -> None:
        self._gemini_factory = gemini_factory
        self._cache: dict[tuple[str, str, str, float, int], BaseLLMProvider] = {}

    def clear_cache(self) -> None:
        self._cache.clear()

    def _get_or_create_gemini(self, settings: Settings) -> BaseLLMProvider:
        cache_key = (
            "gemini",
            _key_fingerprint(settings.GEMINI_API_KEY),
            settings.GEMINI_MODEL,
            float(settings.GEMINI_TIMEOUT_SECONDS),
            int(settings.GEMINI_MAX_OUTPUT_TOKENS),
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        if self._gemini_factory is not None:
            provider = self._gemini_factory(settings)
        else:
            provider = GeminiProvider(
                api_key=settings.GEMINI_API_KEY,
                model=settings.GEMINI_MODEL,
                timeout_seconds=settings.GEMINI_TIMEOUT_SECONDS,
                default_max_output_tokens=settings.GEMINI_MAX_OUTPUT_TOKENS,
            )
        self._cache[cache_key] = provider
        return provider

    def select_provider(self, settings: Settings) -> ProviderSelection:
        """Return the resolved `ProviderSelection` without raising on disabled/incomplete config."""
        requested = (settings.ASSISTANT_LLM_PROVIDER or "none").strip().lower()
        fallback = (settings.ASSISTANT_LLM_FALLBACK or "guided_local").strip() or "guided_local"

        if requested == "none":
            return ProviderSelection(
                provider_name="none",
                provider=None,
                available=False,
                enabled=False,
                configured=False,
                model=None,
                fallback_mode=fallback,
                error_code="disabled",
                reason=f"ASSISTANT_LLM_PROVIDER is 'none'. Using '{fallback}' fallback.",
            )

        if requested == "gemini":
            if not settings.GEMINI_ENABLED:
                return ProviderSelection(
                    provider_name="gemini",
                    provider=None,
                    available=False,
                    enabled=False,
                    configured=bool(settings.GEMINI_API_KEY and settings.GEMINI_MODEL),
                    model=settings.GEMINI_MODEL or None,
                    fallback_mode=fallback,
                    error_code="disabled",
                    reason=f"Gemini integration is disabled (GEMINI_ENABLED=false). Using '{fallback}' fallback.",
                )

            if not settings.GEMINI_API_KEY or not settings.GEMINI_MODEL:
                missing = []
                if not settings.GEMINI_API_KEY:
                    missing.append("GEMINI_API_KEY")
                if not settings.GEMINI_MODEL:
                    missing.append("GEMINI_MODEL")
                return ProviderSelection(
                    provider_name="gemini",
                    provider=None,
                    available=False,
                    enabled=True,
                    configured=False,
                    model=settings.GEMINI_MODEL or None,
                    fallback_mode=fallback,
                    error_code="configuration_error",
                    reason=(
                        f"Gemini is enabled but missing {', '.join(missing)}. "
                        f"Using '{fallback}' fallback."
                    ),
                )

            provider = self._get_or_create_gemini(settings)
            return ProviderSelection(
                provider_name="gemini",
                provider=provider,
                available=True,
                enabled=True,
                configured=True,
                model=settings.GEMINI_MODEL,
                fallback_mode=fallback,
                error_code=None,
                reason=f"Gemini provider ready (model={settings.GEMINI_MODEL}).",
            )

        # Other providers (e.g. legacy openai_compatible / anthropic) are not wired into M2's orchestrator
        return ProviderSelection(
            provider_name=requested,
            provider=None,
            available=False,
            enabled=False,
            configured=False,
            model=settings.ASSISTANT_LLM_MODEL or None,
            fallback_mode=fallback,
            error_code="configuration_error",
            reason=(
                f"Provider '{requested}' is not supported by the M2 LLM orchestrator. "
                f"Using '{fallback}' fallback."
            ),
        )


_DEFAULT_FACTORY = ProviderFactory()


def get_default_provider_factory() -> ProviderFactory:
    """Return the process-wide cached `ProviderFactory`."""
    return _DEFAULT_FACTORY
