"""Provider-independent LLM orchestration architecture (M2).

Clean integration boundary for M3:
    - Does NOT import `assistant_service.py` (zero circular dependencies!).
    - Accepts an optional `fallback_handler` or `fallback_text` so M3 can supply
      ScamShield AI's existing RAG/guided-local response seamlessly while keeping
      all platform-isolation and safety rules authoritative.
    - Not activated inside production `POST /api/v1/assistant/chat` during M2.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings
from app.services.llm.base_provider import (
    LLMError,
    LLMErrorCode,
    LLMGenerationRequest,
    redact_secret_value,
)
from app.services.llm.grounding_validator import GroundingValidator
from app.services.llm.output_validator import OutputValidator
from app.services.llm.prompt_builder import PromptBuilder
from app.services.llm.provider_factory import ProviderFactory, get_default_provider_factory

logger = logging.getLogger("scamshield_ai.assistant.llm.orchestrator")


class LLMConversationMessage(BaseModel):
    """Single bounded conversation turn supplied to the orchestrator."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class LLMOrchestrationRequest(BaseModel):
    """Normalized request contract for the M2 orchestrator (M3-ready)."""

    model_config = ConfigDict(extra="forbid")

    user_message: str = Field(..., min_length=1, max_length=2000)
    conversation_context: list[LLMConversationMessage] = Field(
        default_factory=list,
        max_length=8,
    )
    # Placeholder for M3 Hybrid RAG evidence strings (unused for retrieval in M2)
    retrieved_evidence: list[str] = Field(default_factory=list, max_length=8)
    system_context_note: str | None = Field(default=None, max_length=600)
    max_output_tokens: int | None = Field(default=None, ge=1, le=8192)
    timeout_seconds: float | None = Field(default=None, ge=1.0, le=120.0)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    fallback_text: str | None = None
    allowed_platforms: list[str] | None = None
    enforce_platform_isolation: bool = False
    region_code: str | None = None
    conversation_summary: str | None = Field(default=None, max_length=1200)
    memory_metadata: dict[str, Any] | None = None
    allowed_sources: list[dict[str, str]] | None = None
    question_mode: str | None = None


class LLMUsageMetadata(BaseModel):
    """Optional normalized token/latency usage metadata."""

    model_config = ConfigDict(extra="forbid")

    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: float | None = None
    finish_reason: str | None = None


class LLMOrchestrationResponse(BaseModel):
    """Provider-independent normalized response returned by `LLMOrchestrator`."""

    model_config = ConfigDict(extra="forbid")

    text: str
    provider: str
    model: str | None = None
    success: bool
    used_fallback: bool
    fallback_mode: str = "guided_local"
    error_category: LLMErrorCode | None = None
    error_message: str | None = None
    usage: LLMUsageMetadata = Field(default_factory=LLMUsageMetadata)
    validation_issues: list[str] = Field(default_factory=list)
    validated_sources: list[dict[str, str]] = Field(default_factory=list)
    included_history_turns: int = 0
    included_evidence_count: int = 0
    prompt_injection_detected: bool = False


FallbackHandler = Callable[
    [LLMOrchestrationRequest],
    str | Awaitable[str],
]


class LLMOrchestrator:
    """Coordinates provider selection, prompt building, generation, validation & fallback."""

    def __init__(
        self,
        *,
        settings: Settings,
        provider_factory: ProviderFactory | None = None,
        prompt_builder: PromptBuilder | None = None,
        output_validator: OutputValidator | None = None,
        grounding_validator: GroundingValidator | None = None,
    ) -> None:
        self.settings = settings
        self.provider_factory = provider_factory or get_default_provider_factory()
        self.prompt_builder = prompt_builder or PromptBuilder()
        self.output_validator = output_validator or OutputValidator()
        self.grounding_validator = grounding_validator or GroundingValidator()

    async def _resolve_fallback(
        self,
        request: LLMOrchestrationRequest,
        fallback_handler: FallbackHandler | None,
    ) -> str:
        if request.fallback_text and request.fallback_text.strip():
            return request.fallback_text.strip()
        if fallback_handler is not None:
            res = fallback_handler(request)
            if asyncio.iscoroutine(res) or hasattr(res, "__await__"):
                awaited = await res  # type: ignore[misc]
                return str(awaited or "").strip()
            return str(res or "").strip()
        return ""

    def _fallback_response(
        self,
        *,
        fallback_text: str,
        provider_name: str,
        model: str | None,
        error_category: LLMErrorCode,
        error_message: str,
        fallback_mode: str,
        validation_issues: list[str] | None = None,
        included_history_turns: int = 0,
        included_evidence_count: int = 0,
        injection_detected: bool = False,
    ) -> LLMOrchestrationResponse:
        safe_msg = redact_secret_value(
            error_message,
            known_secrets=(self.settings.GEMINI_API_KEY, self.settings.ASSISTANT_LLM_API_KEY),
        )
        return LLMOrchestrationResponse(
            text=fallback_text,
            provider=provider_name,
            model=model,
            success=False,
            used_fallback=True,
            fallback_mode=fallback_mode,
            error_category=error_category,
            error_message=safe_msg,
            validation_issues=list(validation_issues or []),
            included_history_turns=included_history_turns,
            included_evidence_count=included_evidence_count,
            prompt_injection_detected=injection_detected,
        )

    async def orchestrate(
        self,
        request: LLMOrchestrationRequest,
        *,
        fallback_handler: FallbackHandler | None = None,
    ) -> LLMOrchestrationResponse:
        """Execute controlled LLM orchestration with strict fallback & validation."""
        selection = self.provider_factory.select_provider(self.settings)

        # Build sanitized prompt upfront so injection detection & metadata are consistent
        built = self.prompt_builder.build(
            user_message=request.user_message,
            conversation_context=request.conversation_context,
            retrieved_evidence=request.retrieved_evidence,
            system_context_note=request.system_context_note,
            conversation_summary=request.conversation_summary,
            memory_metadata=request.memory_metadata,
        )

        # Never forward prompt-injection attempts to an external LLM provider
        if built.injection_detected:
            fb_text = await self._resolve_fallback(request, fallback_handler)
            logger.warning("LLM orchestration blocked prompt-injection input.")
            return self._fallback_response(
                fallback_text=fb_text,
                provider_name=selection.provider_name,
                model=selection.model,
                error_category="validation_error",
                error_message="Prompt-injection pattern detected; external LLM call skipped.",
                fallback_mode=selection.fallback_mode,
                included_history_turns=built.included_history_turns,
                included_evidence_count=built.included_evidence_count,
                injection_detected=True,
            )

        # Scenarios B & C: disabled, provider=none, or missing API key/model
        if not selection.available or selection.provider is None:
            fb_text = await self._resolve_fallback(request, fallback_handler)
            return self._fallback_response(
                fallback_text=fb_text,
                provider_name=selection.provider_name,
                model=selection.model,
                error_category=selection.error_code or "disabled",
                error_message=selection.reason,
                fallback_mode=selection.fallback_mode,
                included_history_turns=built.included_history_turns,
                included_evidence_count=built.included_evidence_count,
            )

        max_tokens = min(
            int(request.max_output_tokens or self.settings.GEMINI_MAX_OUTPUT_TOKENS),
            int(self.settings.GEMINI_MAX_OUTPUT_TOKENS),
        )
        timeout = min(
            float(request.timeout_seconds or self.settings.GEMINI_TIMEOUT_SECONDS),
            float(self.settings.GEMINI_TIMEOUT_SECONDS),
        )
        gen_req = LLMGenerationRequest(
            prompt=built.user_prompt,
            system_instruction=built.system_instruction,
            model=selection.model,
            max_output_tokens=max_tokens,
            temperature=request.temperature,
            timeout_seconds=timeout,
        )

        # Scenarios D & E: invoke provider off the event loop with hard asyncio timeout
        try:
            gen_res = await asyncio.wait_for(
                asyncio.to_thread(selection.provider.generate_text, gen_req),
                timeout=timeout,
            )
        except (asyncio.TimeoutError, TimeoutError):
            logger.warning("LLM orchestration timed out provider=%s", selection.provider_name)
            fb_text = await self._resolve_fallback(request, fallback_handler)
            return self._fallback_response(
                fallback_text=fb_text,
                provider_name=selection.provider_name,
                model=selection.model,
                error_category="timeout",
                error_message="LLM request timed out. Falling back to guided local mode.",
                fallback_mode=selection.fallback_mode,
                included_history_turns=built.included_history_turns,
                included_evidence_count=built.included_evidence_count,
            )
        except LLMError as exc:
            logger.warning(
                "LLM orchestration provider error provider=%s code=%s",
                selection.provider_name,
                exc.code,
            )
            fb_text = await self._resolve_fallback(request, fallback_handler)
            return self._fallback_response(
                fallback_text=fb_text,
                provider_name=selection.provider_name,
                model=selection.model,
                error_category=exc.code,
                error_message=str(exc),
                fallback_mode=selection.fallback_mode,
                included_history_turns=built.included_history_turns,
                included_evidence_count=built.included_evidence_count,
            )
        except Exception as exc:
            logger.warning(
                "LLM orchestration unexpected error provider=%s type=%s",
                selection.provider_name,
                type(exc).__name__,
            )
            fb_text = await self._resolve_fallback(request, fallback_handler)
            return self._fallback_response(
                fallback_text=fb_text,
                provider_name=selection.provider_name,
                model=selection.model,
                error_category="provider_error",
                error_message="AI provider failed unexpectedly. Falling back to guided local mode.",
                fallback_mode=selection.fallback_mode,
                included_history_turns=built.included_history_turns,
                included_evidence_count=built.included_evidence_count,
            )

        # Stage 1: Output safety & integrity validation
        validated = self.output_validator.validate(
            gen_res.text,
            known_secrets=(self.settings.GEMINI_API_KEY, self.settings.ASSISTANT_LLM_API_KEY),
            allowed_platforms=request.allowed_platforms,
            enforce_platform_isolation=request.enforce_platform_isolation,
            region_code=request.region_code,
        )
        if not validated.valid:
            logger.warning(
                "LLM orchestration rejected invalid output provider=%s issues=%s",
                selection.provider_name,
                validated.issues,
            )
            fb_text = await self._resolve_fallback(request, fallback_handler)
            return self._fallback_response(
                fallback_text=fb_text,
                provider_name=gen_res.provider,
                model=gen_res.model,
                error_category=validated.error_category or "validation_error",  # type: ignore[arg-type]
                error_message="AI provider returned an invalid or unsafe response. Falling back to guided local mode.",
                fallback_mode=selection.fallback_mode,
                validation_issues=validated.issues,
                included_history_turns=built.included_history_turns,
                included_evidence_count=built.included_evidence_count,
            )

        # Stages 2-5: Grounding -> Security -> Regional -> Platform consistency validation (M6)
        grounded = self.grounding_validator.validate(
            validated.text,
            retrieved_evidence=request.retrieved_evidence,
            allowed_sources=request.allowed_sources,
            allowed_platforms=request.allowed_platforms,
            enforce_platform_isolation=request.enforce_platform_isolation,
            region_code=request.region_code,
            question_mode=request.question_mode,
        )
        if not grounded.valid:
            logger.warning(
                "LLM orchestration rejected response at stage=%s provider=%s issues=%s",
                grounded.stage_failed,
                selection.provider_name,
                grounded.issues,
            )
            fb_text = await self._resolve_fallback(request, fallback_handler)
            return self._fallback_response(
                fallback_text=fb_text,
                provider_name=gen_res.provider,
                model=gen_res.model,
                error_category="validation_error",
                error_message="AI provider response could not be verified safely. Falling back to guided local mode.",
                fallback_mode=selection.fallback_mode,
                validation_issues=list(validated.issues) + list(grounded.issues),
                included_history_turns=built.included_history_turns,
                included_evidence_count=built.included_evidence_count,
            )

        return LLMOrchestrationResponse(
            text=validated.text,
            provider=gen_res.provider,
            model=gen_res.model,
            success=True,
            used_fallback=False,
            fallback_mode=selection.fallback_mode,
            error_category=None,
            error_message=None,
            usage=LLMUsageMetadata(
                input_tokens=gen_res.input_tokens,
                output_tokens=gen_res.output_tokens,
                total_tokens=gen_res.total_tokens,
                latency_ms=gen_res.latency_ms,
                finish_reason=gen_res.finish_reason,
            ),
            validation_issues=list(validated.issues) + list(grounded.warnings),
            validated_sources=grounded.validated_sources,
            included_history_turns=built.included_history_turns,
            included_evidence_count=built.included_evidence_count,
            prompt_injection_detected=False,
        )


def build_llm_orchestrator(
    settings: Settings,
    *,
    provider_factory: ProviderFactory | None = None,
) -> LLMOrchestrator:
    """Factory helper returning a configured `LLMOrchestrator` ready for M3."""
    return LLMOrchestrator(settings=settings, provider_factory=provider_factory)
