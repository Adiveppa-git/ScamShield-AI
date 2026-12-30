"""Clean, validated service wrapper around `GeminiProvider` (M1 foundation).

Keeps provider-specific SDK details isolated from FastAPI routes and the
existing `assistant_service.py` guided-local RAG pipeline.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings
from app.services.llm.base_provider import (
    BaseLLMProvider,
    LLMConfigurationError,
    LLMGenerationRequest,
    LLMGenerationResult,
    LLMValidationError,
)
from app.services.llm.gemini_provider import GeminiProvider

MAX_PROMPT_CHARS = 8000
MAX_SYSTEM_CHARS = 4000
HARD_MAX_OUTPUT_TOKENS = 8192


@dataclass(frozen=True)
class GeminiServiceStatus:
    """Honest configuration status without ever exposing secrets."""

    provider: str
    enabled: bool
    configured: bool
    model: str | None
    fallback_mode: str
    timeout_seconds: float
    max_output_tokens: int
    notice: str


class GeminiService:
    """Validates inputs, enforces configured limits, and normalizes Gemini outputs."""

    def __init__(
        self,
        *,
        provider: BaseLLMProvider,
        enabled: bool = False,
        fallback_mode: str = "guided_local",
        max_output_tokens: int = 2048,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._provider = provider
        self.enabled = bool(enabled)
        self.fallback_mode = (fallback_mode or "guided_local").strip() or "guided_local"
        self.max_output_tokens = max(1, min(int(max_output_tokens), HARD_MAX_OUTPUT_TOKENS))
        self.timeout_seconds = float(timeout_seconds)

    def get_status(self) -> GeminiServiceStatus:
        configured = self._provider.is_configured()
        model = getattr(self._provider, "model", None) or None
        if not self.enabled:
            notice = (
                f"Gemini integration is disabled (GEMINI_ENABLED=false). "
                f"Fallback mode: {self.fallback_mode}."
            )
        elif not configured:
            notice = (
                f"Gemini integration is enabled but incomplete (requires GEMINI_API_KEY and GEMINI_MODEL). "
                f"Fallback mode: {self.fallback_mode}."
            )
        else:
            notice = f"Gemini provider is configured and ready (model={model})."

        return GeminiServiceStatus(
            provider=self._provider.provider_name,
            enabled=self.enabled,
            configured=configured,
            model=model,
            fallback_mode=self.fallback_mode,
            timeout_seconds=self.timeout_seconds,
            max_output_tokens=self.max_output_tokens,
            notice=notice,
        )

    def _validate_and_normalize_request(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        max_output_tokens: int | None = None,
        temperature: float = 0.2,
    ) -> LLMGenerationRequest:
        if not self.enabled:
            raise LLMConfigurationError(
                f"Gemini integration is disabled. Use fallback mode '{self.fallback_mode}'.",
                provider=self._provider.provider_name,
            )
        if not self._provider.is_configured():
            raise LLMConfigurationError(
                f"Gemini provider is not fully configured (missing GEMINI_API_KEY or GEMINI_MODEL). "
                f"Fallback mode: '{self.fallback_mode}'.",
                provider=self._provider.provider_name,
            )

        cleaned_prompt = (prompt or "").strip()
        if not cleaned_prompt:
            raise LLMValidationError("Prompt must not be empty.", provider=self._provider.provider_name)
        if len(cleaned_prompt) > MAX_PROMPT_CHARS:
            raise LLMValidationError(
                f"Prompt exceeds maximum allowed length ({MAX_PROMPT_CHARS} characters).",
                provider=self._provider.provider_name,
            )

        cleaned_system = (system_instruction or "").strip() or None
        if cleaned_system and len(cleaned_system) > MAX_SYSTEM_CHARS:
            raise LLMValidationError(
                f"System instruction exceeds maximum allowed length ({MAX_SYSTEM_CHARS} characters).",
                provider=self._provider.provider_name,
            )

        bounded_tokens = self.max_output_tokens
        if max_output_tokens is not None:
            requested = int(max_output_tokens)
            if requested < 1:
                raise LLMValidationError(
                    "max_output_tokens must be a positive integer.",
                    provider=self._provider.provider_name,
                )
            bounded_tokens = min(requested, self.max_output_tokens, HARD_MAX_OUTPUT_TOKENS)

        if not (0.0 <= float(temperature) <= 2.0):
            raise LLMValidationError(
                "temperature must be between 0.0 and 2.0.",
                provider=self._provider.provider_name,
            )

        return LLMGenerationRequest(
            prompt=cleaned_prompt,
            system_instruction=cleaned_system,
            max_output_tokens=bounded_tokens,
            temperature=float(temperature),
            timeout_seconds=self.timeout_seconds,
        )

    def generate(
        self,
        prompt: str,
        *,
        system_instruction: str | None = None,
        max_output_tokens: int | None = None,
        temperature: float = 0.2,
    ) -> LLMGenerationResult:
        """Synchronously validate and run a text-generation request."""
        req = self._validate_and_normalize_request(
            prompt=prompt,
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
        )
        result = self._provider.generate_text(req)
        return LLMGenerationResult(
            text=result.text.strip(),
            provider=result.provider,
            model=result.model,
            latency_ms=result.latency_ms,
            finish_reason=result.finish_reason,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            total_tokens=result.total_tokens,
            fallback_mode=self.fallback_mode,
            metadata=dict(result.metadata),
        )

    async def generate_async(
        self,
        prompt: str,
        *,
        system_instruction: str | None = None,
        max_output_tokens: int | None = None,
        temperature: float = 0.2,
    ) -> LLMGenerationResult:
        """Run Gemini text generation off the FastAPI event loop."""
        return await asyncio.to_thread(
            self.generate,
            prompt,
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
        )

    def check_connectivity(
        self,
        prompt: str = "Reply with the single word: OK",
    ) -> dict[str, Any]:
        """Run one minimal harmless connectivity check without exposing secrets."""
        status = self.get_status()
        if not status.enabled or not status.configured:
            return {
                "ok": False,
                "status": status.provider,
                "enabled": status.enabled,
                "configured": status.configured,
                "model": status.model,
                "fallback_mode": status.fallback_mode,
                "error_code": "disabled" if not status.enabled else "configuration_error",
                "message": status.notice,
            }
        try:
            result = self.generate(prompt, max_output_tokens=64, temperature=0.0)
            return {
                "ok": True,
                "status": result.provider,
                "enabled": True,
                "configured": True,
                "model": result.model,
                "latency_ms": result.latency_ms,
                "response_preview": result.text[:120],
                "fallback_mode": self.fallback_mode,
            }
        except Exception as exc:
            error_code = getattr(exc, "code", "provider_error")
            return {
                "ok": False,
                "status": self._provider.provider_name,
                "enabled": True,
                "configured": True,
                "model": status.model,
                "fallback_mode": self.fallback_mode,
                "error_code": error_code,
                "message": str(exc),
            }


def build_gemini_service(settings: Settings) -> GeminiService:
    """Construct an isolated `GeminiService` from application `Settings`."""
    provider = GeminiProvider(
        api_key=settings.GEMINI_API_KEY,
        model=settings.GEMINI_MODEL,
        timeout_seconds=settings.GEMINI_TIMEOUT_SECONDS,
        default_max_output_tokens=settings.GEMINI_MAX_OUTPUT_TOKENS,
    )
    return GeminiService(
        provider=provider,
        enabled=settings.GEMINI_ENABLED,
        fallback_mode=settings.ASSISTANT_LLM_FALLBACK,
        max_output_tokens=settings.GEMINI_MAX_OUTPUT_TOKENS,
        timeout_seconds=settings.GEMINI_TIMEOUT_SECONDS,
    )
