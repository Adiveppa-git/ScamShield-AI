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


def _extract_retry_after(exc: Exception) -> float | None:
    """Safely extract numeric Retry-After seconds from an SDK/HTTP exception if present."""
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None) if resp is not None else getattr(exc, "headers", None)
    if headers is None:
        return None
    raw = None
    if isinstance(headers, dict):
        for k, v in headers.items():
            if str(k).lower() == "retry-after":
                raw = v
                break
    elif hasattr(headers, "get"):
        raw = headers.get("Retry-After") or headers.get("retry-after")
    if raw is None:
        return None
    try:
        val = float(str(raw).strip())
        if val >= 0.0:
            return min(val, 5.0)  # Hard safety cap to avoid hanging requests
    except (TypeError, ValueError):
        return None
    return None


def _classify_exception(exc: Exception, *, api_key: str) -> LLMError:
    """Translate raw SDK/HTTP/network exceptions into safe typed `LLMError`s."""
    if isinstance(exc, LLMError):
        return exc

    status_code = _extract_status_code(exc)
    retry_after = _extract_retry_after(exc)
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
            retry_after_seconds=retry_after,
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

    if status_code == 404 or "model not found" in low_msg or "not supported" in low_msg:
        return LLMConfigurationError(
            "Configured GEMINI_MODEL was not found or is unsupported by the Gemini API.",
            provider="gemini",
        )

    return LLMProviderError(
        f"Gemini API request failed ({type(exc).__name__}).",
        code="provider_error",
        provider="gemini",
        retryable=bool(status_code and status_code >= 500),
        retry_after_seconds=retry_after,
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
        max_retries: int = 0,
        retry_backoff_seconds: float = 0.25,
        sleep_fn: Callable[[float], None] | None = None,
        client_factory: ClientFactory | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self.model = (model or "").strip()
        self.timeout_seconds = float(timeout_seconds)
        self.default_max_output_tokens = int(default_max_output_tokens)
        self.max_retries = max(0, min(int(max_retries), 3))
        self.retry_backoff_seconds = max(0.0, min(float(retry_backoff_seconds), 5.0))
        self._sleep_fn: Callable[[float], None] = sleep_fn or time.sleep
        self._client_factory: ClientFactory = client_factory or _default_client_factory
        self._client: Any | None = None

    def is_configured(self) -> bool:
        return bool(self._api_key and self.model)

    def health_status(self) -> dict[str, Any]:
        """Return safe configuration readiness without network calls or secrets."""
        return {
            "provider": self.provider_name,
            "configured": self.is_configured(),
            "api_key_set": bool(self._api_key),
            "model": self.model or None,
            "timeout_seconds": self.timeout_seconds,
            "default_max_output_tokens": self.default_max_output_tokens,
            "max_retries": self.max_retries,
        }

    def count_tokens(
        self,
        contents: str,
        *,
        system_instruction: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ) -> int | None:
        """Count tokens using the official Gemini SDK `models.count_tokens()` API.

        Returns `None` only if the SDK response omits `total_tokens`; raises typed
        `LLMError` on configuration/SDK failures so callers can decide whether to
        fall back to a heuristic estimator.
        """
        text = (contents or "").strip()
        if not text:
            return 0
        if not self._api_key:
            raise LLMConfigurationError("GEMINI_API_KEY is not configured.", provider=self.provider_name)
        selected_model = (model or self.model or "").strip()
        if not selected_model:
            raise LLMConfigurationError(
                "GEMINI_MODEL is not configured. Specify a valid Gemini model identifier.",
                provider=self.provider_name,
            )
        combined_text = (
            f"{system_instruction.strip()}\n\n{text}"
            if system_instruction and system_instruction.strip()
            else text
        )
        timeout = float(timeout_seconds or self.timeout_seconds)
        try:
            client = self._get_client(timeout)
            response = client.models.count_tokens(
                model=selected_model,
                contents=combined_text,
            )
        except Exception as exc:
            safe_err = _classify_exception(exc, api_key=self._api_key)
            logger.warning("Gemini count_tokens failed code=%s model=%s", safe_err.code, selected_model)
            raise safe_err from None

        total = _extract_token_int(response, "total_tokens", "total_token_count")
        return total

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
        response: Any = None
        last_err: LLMError | None = None
        attempts = 1 + self.max_retries
        for attempt in range(attempts):
            try:
                client = self._get_client(timeout)
                response = client.models.generate_content(
                    model=selected_model,
                    contents=prompt,
                    config=config,
                )
                last_err = None
                break
            except Exception as exc:
                safe_err = _classify_exception(exc, api_key=self._api_key)
                last_err = safe_err
                can_retry = safe_err.retryable and attempt < self.max_retries
                logger.warning(
                    "Gemini generation failed code=%s retryable=%s attempt=%d/%d model=%s",
                    safe_err.code,
                    safe_err.retryable,
                    attempt + 1,
                    attempts,
                    selected_model,
                )
                if not can_retry:
                    raise safe_err from None
                delay = (
                    safe_err.retry_after_seconds
                    if safe_err.retry_after_seconds is not None
                    else min(5.0, self.retry_backoff_seconds * (2 ** attempt))
                )
                if delay > 0.0:
                    self._sleep_fn(delay)

        if last_err is not None:
            raise last_err

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if response is None or (not hasattr(response, "text") and not isinstance(response, dict)):
            raise LLMProviderError(
                "Gemini API returned a malformed response object.",
                code="provider_error",
                provider=self.provider_name,
                retryable=False,
            )

        raw_text = response.get("text") if isinstance(response, dict) else getattr(response, "text", None)
        if raw_text is not None and not isinstance(raw_text, str):
            raise LLMProviderError(
                "Gemini API returned a malformed non-string text payload.",
                code="provider_error",
                provider=self.provider_name,
                retryable=False,
            )
        text = (raw_text or "").strip()
        if not text:
            raise LLMProviderError(
                "Gemini API returned an empty text response.",
                code="empty_response",
                provider=self.provider_name,
                retryable=False,
            )

        finish_reason: str | None = None
        candidates = (
            response.get("candidates")
            if isinstance(response, dict)
            else getattr(response, "candidates", None)
        )
        if isinstance(candidates, (list, tuple)) and candidates:
            first = candidates[0]
            raw_reason = first.get("finish_reason") if isinstance(first, dict) else getattr(first, "finish_reason", None)
            if raw_reason is not None:
                finish_reason = str(raw_reason)

        usage = (
            response.get("usage_metadata")
            if isinstance(response, dict)
            else getattr(response, "usage_metadata", None)
        )
        input_tokens = _extract_token_int(usage, "prompt_token_count", "input_tokens")
        output_tokens = _extract_token_int(usage, "candidates_token_count", "output_tokens")
        total_tokens = _extract_token_int(usage, "total_token_count", "total_tokens")

        response_id_raw = (
            response.get("response_id")
            if isinstance(response, dict)
            else getattr(response, "response_id", None)
        )
        meta: dict[str, Any] = {}
        if isinstance(response_id_raw, str) and response_id_raw.strip():
            meta["provider_request_id"] = response_id_raw.strip()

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
            metadata=meta,
        )

    def __repr__(self) -> str:
        # Guarantee API key can never leak via repr() or tracebacks
        return (
            f"GeminiProvider(model={self.model!r}, configured={self.is_configured()}, "
            f"timeout_seconds={self.timeout_seconds}, max_output_tokens={self.default_max_output_tokens})"
        )
