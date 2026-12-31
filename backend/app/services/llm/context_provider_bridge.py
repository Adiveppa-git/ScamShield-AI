"""Bridge connecting Task 10.11 `ContextPackage` to any `BaseLLMProvider` (Task 10.12).

Design invariants:
    - Consumes Task 10.11 `ContextPackage` directly — NEVER rebuilds context assembly
      or mutates retrieved evidence chunks unnecessarily.
    - Reuses the existing `ProviderFactory` (`provider_factory.py`) and
      `BaseLLMProvider` (`base_provider.py`) — zero duplicate factories.
    - Reuses `DEFAULT_SYSTEM_INSTRUCTION` & `_clean_data_block` from `prompt_builder.py`
      and secret scrubbing from `base_provider.py`.
    - Does NOT implement user-facing assistant flows or claim factual accuracy merely
      because the LLM returned text.
    - Keeps heuristic context-assembly token estimates separate from provider-specific
      token counts (`count_tokens()`) and actual API `usage_metadata`.
    - For OOD-rejected or empty/failed context packages, follows honest policy:
      returns `skipped_ood` / `skipped_empty` without pretending evidence was retrieved.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings
from app.services.context_assembly import ContextPackage, SourceReferenceSummary
from app.services.llm.base_provider import (
    BaseLLMProvider,
    LLMError,
    LLMGenerationRequest,
    LLMValidationError,
    redact_secret_value,
)
from app.services.llm.prompt_builder import DEFAULT_SYSTEM_INSTRUCTION, _clean_data_block
from app.services.llm.provider_factory import ProviderFactory, ProviderSelection

logger = logging.getLogger("scamshield_ai.llm.context_bridge")

DEFAULT_MODEL_CONTEXT_LIMIT = 32768
DEFAULT_GROUNDING_DISCLAIMER = (
    "Provider generation completed; verify factual claims and citations against "
    "the supplied retrieved evidence before displaying to end users (Task 10.13)."
)

BridgeStatus = Literal["success", "skipped_ood", "skipped_empty", "error"]
TokenCountSource = Literal["provider_count_tokens", "heuristic_estimate", "unavailable"]


# ---------------------------------------------------------------------------
# Strict Pydantic Schemas
# ---------------------------------------------------------------------------

class ProviderGenerationConfig(BaseModel):
    """Provider-agnostic generation settings passed alongside a `ContextPackage`."""

    model_config = ConfigDict(extra="forbid")

    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_output_tokens: int = Field(default=1024, ge=16, le=8192)
    model_context_limit: int = Field(default=DEFAULT_MODEL_CONTEXT_LIMIT, ge=256, le=2_000_000)
    reserve_output_tokens: bool = True
    timeout_seconds: float | None = Field(default=None, ge=1.0, le=120.0)
    skip_llm_on_ood: bool = True
    skip_llm_on_empty: bool = True


class ProviderTokenUsage(BaseModel):
    """Separates Task 10.11 heuristic estimates from provider-exact token accounting."""

    model_config = ConfigDict(extra="forbid")

    context_estimated_tokens: int
    context_token_counter: str
    provider_counted_input_tokens: int | None = None
    actual_input_tokens: int | None = None
    actual_output_tokens: int | None = None
    actual_total_tokens: int | None = None
    token_count_source: TokenCountSource = "heuristic_estimate"
    reserved_output_tokens: int
    model_context_limit: int


class ContextProviderRequest(BaseModel):
    """Validated provider-ready payload constructed from a Task 10.11 `ContextPackage`."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    context_id: str
    original_query: str
    retrieval_mode: str
    retrieval_status: str
    ood_rejected: bool
    degraded_mode: bool
    fallback_reason: str | None = None
    source_references: list[SourceReferenceSummary] = Field(default_factory=list)
    trusted_system_instruction: str
    user_prompt: str
    generation_config: ProviderGenerationConfig
    token_usage: ProviderTokenUsage


class ContextProviderResponse(BaseModel):
    """Normalized outcome returned after passing a `ContextPackage` to an LLM provider."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    context_id: str
    provider_name: str
    model_name: str | None = None
    status: BridgeStatus
    text: str | None = None
    finish_reason: str | None = None
    latency_ms: float = 0.0
    token_usage: ProviderTokenUsage
    retrieval_mode: str
    retrieval_status: str
    degraded_mode: bool = False
    fallback_reason: str | None = None
    source_references: list[SourceReferenceSummary] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    provider_request_id: str | None = None
    grounding_disclaimer: str = DEFAULT_GROUNDING_DISCLAIMER


# ---------------------------------------------------------------------------
# Reusable Bridge Service
# ---------------------------------------------------------------------------

class ContextLLMBridge:
    """Connects validated Task 10.11 `ContextPackage` objects to any `BaseLLMProvider`."""

    def __init__(
        self,
        *,
        provider: BaseLLMProvider | None = None,
        provider_factory: ProviderFactory | None = None,
        settings: Settings | None = None,
        default_config: ProviderGenerationConfig | None = None,
    ) -> None:
        self._explicit_provider = provider
        self._provider_factory = provider_factory or ProviderFactory()
        self._settings = settings
        self.default_config = default_config or ProviderGenerationConfig()

    def _resolve_provider(self) -> tuple[BaseLLMProvider | None, ProviderSelection | None]:
        if self._explicit_provider is not None:
            return self._explicit_provider, None
        if self._settings is None:
            return None, None
        sel = self._provider_factory.select_provider(self._settings)
        return sel.provider, sel

    def _build_system_instruction(self, pkg: ContextPackage) -> str:
        """Assemble trusted system rules separately from untrusted retrieved content."""
        parts = [
            DEFAULT_SYSTEM_INSTRUCTION.strip(),
            pkg.trusted_instruction_boundary_note.strip(),
            (
                f"Context metadata: retrieval_mode={pkg.retrieval_mode}, "
                f"retrieval_status={pkg.retrieval_status}, "
                f"selected_chunks={pkg.selected_chunk_count}, "
                f"degraded_mode={pkg.diagnostics.degraded_mode}."
            ),
        ]
        if pkg.diagnostics.degraded_mode:
            parts.append(
                "Note: Dense semantic retrieval was unavailable; supplied evidence came from "
                "lexical-only fallback. Communicate limits cautiously if coverage is partial."
            )
        return "\n".join(parts)

    def _build_user_prompt(self, pkg: ContextPackage) -> str:
        """Format separated `<retrieved_evidence>` and `<untrusted_user_message>` blocks."""
        safe_query, _ = _clean_data_block(pkg.original_query or "", max_length=2000)
        # Preserve Task 10.11's already-sanitized, token-budgeted `<retrieved_evidence>` block
        evidence_block = (pkg.formatted_context_block or "").strip()
        if not evidence_block.startswith("<retrieved_evidence>"):
            evidence_block = f"<retrieved_evidence>\n{evidence_block}\n</retrieved_evidence>"

        return (
            f"{evidence_block}\n\n"
            f"<untrusted_user_message>\n{safe_query}\n</untrusted_user_message>"
        )

    def build_request(
        self,
        context_package: ContextPackage,
        *,
        generation_config: ProviderGenerationConfig | None = None,
        request_id: str | None = None,
    ) -> ContextProviderRequest:
        """Validate a `ContextPackage` and convert it into a `ContextProviderRequest`."""
        if not isinstance(context_package, ContextPackage):
            raise LLMValidationError(
                f"Expected ContextPackage, received {type(context_package).__name__}.",
                provider="context_bridge",
            )
        if not context_package.original_query or not context_package.original_query.strip():
            raise LLMValidationError(
                "ContextPackage.original_query must not be empty.",
                provider="context_bridge",
            )

        cfg = generation_config or self.default_config
        req_id = (request_id or f"req_{uuid.uuid4().hex[:16]}").strip()
        system_inst = self._build_system_instruction(context_package)
        user_prompt = self._build_user_prompt(context_package)

        token_usage = ProviderTokenUsage(
            context_estimated_tokens=context_package.estimated_token_usage,
            context_token_counter=context_package.token_counter_name,
            reserved_output_tokens=cfg.max_output_tokens if cfg.reserve_output_tokens else 0,
            model_context_limit=cfg.model_context_limit,
            token_count_source="heuristic_estimate",
        )

        return ContextProviderRequest(
            request_id=req_id,
            context_id=context_package.context_id,
            original_query=context_package.original_query,
            retrieval_mode=str(context_package.retrieval_mode),
            retrieval_status=context_package.retrieval_status,
            ood_rejected=context_package.ood_rejected,
            degraded_mode=context_package.diagnostics.degraded_mode,
            fallback_reason=context_package.diagnostics.fallback_reason,
            source_references=list(context_package.source_references),
            trusted_system_instruction=system_inst,
            user_prompt=user_prompt,
            generation_config=cfg,
            token_usage=token_usage,
        )

    def _count_provider_tokens(
        self,
        provider: BaseLLMProvider,
        req: ContextProviderRequest,
    ) -> tuple[int | None, TokenCountSource]:
        count_fn = getattr(provider, "count_tokens", None)
        if not callable(count_fn):
            return None, "heuristic_estimate"
        try:
            counted = count_fn(
                req.user_prompt,
                system_instruction=req.trusted_system_instruction,
            )
            if isinstance(counted, int) and counted >= 0:
                return counted, "provider_count_tokens"
        except Exception as exc:
            logger.warning(
                "Provider token counting failed provider=%s err=%s; using context heuristic estimate.",
                provider.provider_name,
                type(exc).__name__,
            )
        return None, "heuristic_estimate"

    def invoke(
        self,
        context_package: ContextPackage,
        *,
        generation_config: ProviderGenerationConfig | None = None,
        request_id: str | None = None,
    ) -> ContextProviderResponse:
        """Validate, budget-check, and pass a Task 10.11 `ContextPackage` to the LLM provider."""
        req = self.build_request(
            context_package,
            generation_config=generation_config,
            request_id=request_id,
        )
        cfg = req.generation_config

        # Policy 1: Do not invoke LLM as if evidence existed when OOD-rejected
        if req.ood_rejected and cfg.skip_llm_on_ood:
            return ContextProviderResponse(
                request_id=req.request_id,
                context_id=req.context_id,
                provider_name="none",
                status="skipped_ood",
                text=None,
                token_usage=req.token_usage,
                retrieval_mode=req.retrieval_mode,
                retrieval_status=req.retrieval_status,
                degraded_mode=req.degraded_mode,
                fallback_reason=req.fallback_reason,
                source_references=[],
                error_code=None,
                error_message="Query was rejected as out-of-domain; LLM generation skipped.",
            )

        # Policy 2: Do not pretend evidence exists for empty or failed retrieval
        if req.retrieval_status in {"empty", "retrieval_failed"} and cfg.skip_llm_on_empty:
            return ContextProviderResponse(
                request_id=req.request_id,
                context_id=req.context_id,
                provider_name="none",
                status="skipped_empty",
                text=None,
                token_usage=req.token_usage,
                retrieval_mode=req.retrieval_mode,
                retrieval_status=req.retrieval_status,
                degraded_mode=req.degraded_mode,
                fallback_reason=req.fallback_reason,
                source_references=[],
                error_code=None,
                error_message="No supporting cybersecurity context was retrieved; LLM generation skipped.",
            )

        provider, selection = self._resolve_provider()
        if provider is None:
            err_code = selection.error_code if selection else "configuration_error"
            err_msg = (
                selection.reason
                if selection
                else "No LLM provider is configured or available."
            )
            p_name = selection.provider_name if selection else "none"
            p_model = selection.model if selection else None
            return ContextProviderResponse(
                request_id=req.request_id,
                context_id=req.context_id,
                provider_name=p_name,
                model_name=p_model,
                status="error",
                token_usage=req.token_usage,
                retrieval_mode=req.retrieval_mode,
                retrieval_status=req.retrieval_status,
                degraded_mode=req.degraded_mode,
                fallback_reason=req.fallback_reason,
                source_references=req.source_references,
                error_code=err_code,
                error_message=redact_secret_value(err_msg),
            )

        if not provider.is_configured():
            return ContextProviderResponse(
                request_id=req.request_id,
                context_id=req.context_id,
                provider_name=provider.provider_name,
                model_name=getattr(provider, "model", None) or None,
                status="error",
                token_usage=req.token_usage,
                retrieval_mode=req.retrieval_mode,
                retrieval_status=req.retrieval_status,
                degraded_mode=req.degraded_mode,
                fallback_reason=req.fallback_reason,
                source_references=req.source_references,
                error_code="configuration_error",
                error_message=f"Provider '{provider.provider_name}' is not fully configured.",
            )

        # Provider-specific token counting & context limit check (reserving output tokens)
        counted_input, count_source = self._count_provider_tokens(provider, req)
        effective_input_tokens = (
            counted_input if counted_input is not None else req.token_usage.context_estimated_tokens
        )
        reserved_out = cfg.max_output_tokens if cfg.reserve_output_tokens else 0
        updated_usage = req.token_usage.model_copy(
            update={
                "provider_counted_input_tokens": counted_input,
                "token_count_source": count_source,
                "reserved_output_tokens": reserved_out,
            }
        )

        if effective_input_tokens + reserved_out > cfg.model_context_limit:
            return ContextProviderResponse(
                request_id=req.request_id,
                context_id=req.context_id,
                provider_name=provider.provider_name,
                model_name=getattr(provider, "model", None) or None,
                status="error",
                token_usage=updated_usage,
                retrieval_mode=req.retrieval_mode,
                retrieval_status=req.retrieval_status,
                degraded_mode=req.degraded_mode,
                fallback_reason=req.fallback_reason,
                source_references=req.source_references,
                error_code="token_limit_exceeded",
                error_message=(
                    f"Input tokens ({effective_input_tokens}) + reserved output tokens "
                    f"({reserved_out}) exceed model_context_limit ({cfg.model_context_limit})."
                ),
            )

        t0 = time.perf_counter()
        gen_req = LLMGenerationRequest(
            prompt=req.user_prompt,
            system_instruction=req.trusted_system_instruction,
            max_output_tokens=cfg.max_output_tokens,
            temperature=cfg.temperature,
            timeout_seconds=cfg.timeout_seconds,
        )
        try:
            result = provider.generate_text(gen_req)
        except LLMError as exc:
            return ContextProviderResponse(
                request_id=req.request_id,
                context_id=req.context_id,
                provider_name=provider.provider_name,
                model_name=getattr(provider, "model", None) or None,
                status="error",
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                token_usage=updated_usage,
                retrieval_mode=req.retrieval_mode,
                retrieval_status=req.retrieval_status,
                degraded_mode=req.degraded_mode,
                fallback_reason=req.fallback_reason,
                source_references=req.source_references,
                error_code=exc.code,
                error_message=redact_secret_value(str(exc)),
            )
        except Exception as exc:
            return ContextProviderResponse(
                request_id=req.request_id,
                context_id=req.context_id,
                provider_name=provider.provider_name,
                model_name=getattr(provider, "model", None) or None,
                status="error",
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                token_usage=updated_usage,
                retrieval_mode=req.retrieval_mode,
                retrieval_status=req.retrieval_status,
                degraded_mode=req.degraded_mode,
                fallback_reason=req.fallback_reason,
                source_references=req.source_references,
                error_code="provider_error",
                error_message=redact_secret_value(f"Provider call failed ({type(exc).__name__})."),
            )

        final_usage = updated_usage.model_copy(
            update={
                "actual_input_tokens": result.input_tokens,
                "actual_output_tokens": result.output_tokens,
                "actual_total_tokens": result.total_tokens,
            }
        )
        prov_req_id = (result.metadata or {}).get("provider_request_id")
        return ContextProviderResponse(
            request_id=req.request_id,
            context_id=req.context_id,
            provider_name=result.provider,
            model_name=result.model,
            status="success",
            text=result.text,
            finish_reason=result.finish_reason,
            latency_ms=result.latency_ms,
            token_usage=final_usage,
            retrieval_mode=req.retrieval_mode,
            retrieval_status=req.retrieval_status,
            degraded_mode=req.degraded_mode,
            fallback_reason=req.fallback_reason,
            source_references=req.source_references,
            provider_request_id=str(prov_req_id) if prov_req_id else None,
        )

    async def invoke_async(
        self,
        context_package: ContextPackage,
        *,
        generation_config: ProviderGenerationConfig | None = None,
        request_id: str | None = None,
    ) -> ContextProviderResponse:
        """Run provider invocation off the FastAPI event loop."""
        return await asyncio.to_thread(
            self.invoke,
            context_package,
            generation_config=generation_config,
            request_id=request_id,
        )
