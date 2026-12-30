"""Google Gemini provider adapter powered by the official `google-genai` SDK.

Security & reliability invariants:
    - Never hardcodes API keys and never logs keys, auth headers, or raw prompts.
    - Maps SDK / HTTP / network / timeout errors cleanly into typed `LLMError`s
      with secret redaction enabled.
    - Does not assume a model identifier if `GEMINI_MODEL` is unset.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Callable

from app.services.llm.base_provider import (
    BaseLLMProvider,
    LLMAuthError,
    LLMConfigurationError,
    LLMError,
    LLMGenerationRequest,
    LLMGenerationResult,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMValidationError,
    redact_secret_value,
)

logger = logging.getLogger("scamshield_ai.assistant.llm.gemini")

# Optional client factory injection point for unit tests (keeps tests 100% offline)
ClientFactory = Callable[[str, float], Any]


def _default_client_factory(api_key: str, timeout_seconds: float) -> Any:
    """Create a real `google.genai.Client` using the official Google Gen AI SDK."""
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:  # pragma: no cover - verified by environment tests
        raise LLMConfigurationError(
            "The official 'google-genai' SDK is not installed.",
            provider="gemini",
        ) from exc

    # google-genai HttpOptions.timeout expects milliseconds
    timeout_ms = max(1000, int(timeout_seconds * 1000))
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=timeout_ms),
    )


def _extract_status_code(exc: Exception) -> int | None:
    for attr in ("code", "status_code", "http_status"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
    resp = getattr(exc, "response", None)
    if resp is not None:
        val = getattr(resp, "status_code", None)
        if isinstance(val, int):
            return val
    return None


def _classify_exception(exc: Exception, *, api_key: str) -> LLMError:
    """Translate raw SDK/HTTP/network exceptions into safe typed `LLMError`s."""
    if isinstance(exc, LLMError):
        return exc

    status_code = _extract_status_code(exc)
    exc_name = type(exc).__name__.lower()
    raw_msg = redact_secret_value(str(exc), known_secrets=(api_key,))
    low_msg = raw_msg.lower()

    if (
        isinstance(exc, TimeoutError)
        or "timeout" in exc_name
        or "timed out" in low_msg
        or "deadline" in low_msg
        or status_code in {408, 504}
    ):
        return LLMTimeoutError(
            "Gemini API request timed out.",
            provider="gemini",
        )

    if status_code in {401, 403} or any(
        tok in low_msg for tok in ("api key not valid", "invalid api key", "unauthenticated", "permission denied", "unauthorized")
    ):
        return LLMAuthError(
            "Gemini API authentication failed. Verify GEMINI_API_KEY configuration.",
            provider="gemini",
        )

    if status_code == 429 or any(
        tok in low_msg for tok in ("resource_exhausted", "rate limit", "quota exceeded", "too many requests")
    ):
        return LLMRateLimitError(
            "Gemini API rate limit or quota exceeded. Please retry later.",
            provider="gemini",
        )

    if any(
        tok in exc_name
        for tok in ("connecterror", "connectionerror", "networkerror", "dns", "urlerror", "oserror")
    ) or any(tok in low_msg for tok in ("connection reset", "name resolution", "network unreachable")):
        return LLMProviderError(
            "Unable to reach the Gemini API due to a network error.",
            code="network_error",
            provider="gemini",
            retryable=True,
        )

    return LLMProviderError(
        f"Gemini API request failed ({type(exc).__name__}).",
        code="provider_error",
        provider="gemini",
        retryable=bool(status_code and status_code >= 500),
    )


def _extract_token_int(usage: Any, *names: str) -> int | None:
    if usage is None:
        return None
    for name in names:
        val = getattr(usage, name, None)
        if isinstance(val, int):
            return val
        if isinstance(usage, dict) and isinstance(usage.get(name), int):
            return usage[name]
    return None


class GeminiProvider(BaseLLMProvider):
    """Secure, isolated adapter around Google's official `google-genai` SDK."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 30.0,
        default_max_output_tokens: int = 2048,
        client_factory: ClientFactory | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self.model = (model or "").strip()
        self.timeout_seconds = float(timeout_seconds)
        self.default_max_output_tokens = int(default_max_output_tokens)
        self._client_factory: ClientFactory = client_factory or _default_client_factory
        self._client: Any | None = None

    def is_configured(self) -> bool:
        return bool(self._api_key and self.model)

    def _get_client(self, timeout_seconds: float) -> Any:
        if not self._api_key:
            raise LLMConfigurationError(
                "GEMINI_API_KEY is not configured.",
                provider=self.provider_name,
            )
        if self._client is None or timeout_seconds != self.timeout_seconds:
            client = self._client_factory(self._api_key, timeout_seconds)
            if timeout_seconds == self.timeout_seconds:
                self._client = client
            return client
        return self._client

    def _build_generate_config(
        self,
        *,
        system_instruction: str | None,
        max_output_tokens: int,
        temperature: float,
    ) -> Any:
        try:
            from google.genai import types

            kwargs: dict[str, Any] = {
                "max_output_tokens": max_output_tokens,
                "temperature": temperature,
            }
            if system_instruction:
                kwargs["system_instruction"] = system_instruction
            return types.GenerateContentConfig(**kwargs)
        except ImportError:
            cfg: dict[str, Any] = {
                "max_output_tokens": max_output_tokens,
                "temperature": temperature,
            }
            if system_instruction:
                cfg["system_instruction"] = system_instruction
            return cfg

    def generate_text(self, request: LLMGenerationRequest) -> LLMGenerationResult:
        prompt = (request.prompt or "").strip()
        if not prompt:
            raise LLMValidationError("Prompt must not be empty.", provider=self.provider_name)

        if not self._api_key:
            raise LLMConfigurationError(
                "GEMINI_API_KEY is not configured.",
                provider=self.provider_name,
            )

        selected_model = (request.model or self.model or "").strip()
        if not selected_model:
            raise LLMConfigurationError(
                "GEMINI_MODEL is not configured. Specify a valid Gemini model identifier.",
                provider=self.provider_name,
            )

        max_tokens = int(request.max_output_tokens or self.default_max_output_tokens)
        timeout = float(request.timeout_seconds or self.timeout_seconds)
        config = self._build_generate_config(
            system_instruction=(request.system_instruction or "").strip() or None,
            max_output_tokens=max_tokens,
            temperature=float(request.temperature),
        )

        t0 = time.perf_counter()
        try:
            client = self._get_client(timeout)
            response = client.models.generate_content(
                model=selected_model,
                contents=prompt,
                config=config,
            )
        except Exception as exc:
            safe_err = _classify_exception(exc, api_key=self._api_key)
            logger.warning(
                "Gemini generation failed code=%s retryable=%s model=%s",
                safe_err.code,
                safe_err.retryable,
                selected_model,
            )
            raise safe_err from None

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        text = str(getattr(response, "text", None) or "").strip()
        if not text:
            raise LLMProviderError(
                "Gemini API returned an empty text response.",
                code="empty_response",
                provider=self.provider_name,
                retryable=False,
            )

        finish_reason: str | None = None
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            raw_reason = getattr(candidates[0], "finish_reason", None)
            if raw_reason is not None:
                finish_reason = str(raw_reason)

        usage = getattr(response, "usage_metadata", None)
        input_tokens = _extract_token_int(usage, "prompt_token_count", "input_tokens")
        output_tokens = _extract_token_int(usage, "candidates_token_count", "output_tokens")
        total_tokens = _extract_token_int(usage, "total_token_count", "total_tokens")

        logger.info(
            "Gemini generation succeeded model=%s latency_ms=%.2f output_tokens=%s",
            selected_model,
            elapsed_ms,
            output_tokens,
        )

        return LLMGenerationResult(
            text=text,
            provider=self.provider_name,
            model=selected_model,
            latency_ms=elapsed_ms,
            finish_reason=finish_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
        )

    def __repr__(self) -> str:
        # Guarantee API key can never leak via repr() or tracebacks
        return (
            f"GeminiProvider(model={self.model!r}, configured={self.is_configured()}, "
            f"timeout_seconds={self.timeout_seconds}, max_output_tokens={self.default_max_output_tokens})"
        )
