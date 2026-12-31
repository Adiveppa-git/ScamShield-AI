"""Minimal provider interface, normalized results, and safe errors for LLM integrations."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

LLMErrorCode = Literal[
    "disabled",
    "configuration_error",
    "validation_error",
    "auth_error",
    "rate_limit",
    "timeout",
    "network_error",
    "provider_error",
    "empty_response",
    "token_limit_exceeded",
]

# Defense-in-depth secret scrubber for exception messages & logs
_SECRET_SCRUB_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"(?i)(?:api[_-]?key|x-goog-api-key|authorization)\s*[:=]\s*(?:bearer\s+)?['\"]?[A-Za-z0-9\-._~+/=]{8,}['\"]?"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-._~+/=]{8,}"),
    re.compile(r"(?i)key=[A-Za-z0-9\-._~+/=]{8,}"),
)


def redact_secret_value(text: str, *, known_secrets: tuple[str, ...] = ()) -> str:
    """Scrub API keys, tokens, and auth headers from strings before logging or returning."""
    if not text:
        return ""
    cleaned = str(text)
    for secret in known_secrets:
        if secret and len(secret) >= 6:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    for pattern in _SECRET_SCRUB_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


class LLMError(RuntimeError):
    """Base safe exception carrying a structured error code and never leaking secrets."""

    def __init__(
        self,
        message: str,
        *,
        code: LLMErrorCode = "provider_error",
        provider: str = "unknown",
        retryable: bool = False,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(redact_secret_value(message))
        self.code: LLMErrorCode = code
        self.provider = provider
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


class LLMConfigurationError(LLMError):
    def __init__(self, message: str, *, provider: str = "unknown") -> None:
        super().__init__(message, code="configuration_error", provider=provider, retryable=False)


class LLMValidationError(LLMError):
    def __init__(self, message: str, *, provider: str = "unknown") -> None:
        super().__init__(message, code="validation_error", provider=provider, retryable=False)


class LLMAuthError(LLMError):
    def __init__(self, message: str, *, provider: str = "unknown") -> None:
        super().__init__(message, code="auth_error", provider=provider, retryable=False)


class LLMRateLimitError(LLMError):
    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(
            message,
            code="rate_limit",
            provider=provider,
            retryable=True,
            retry_after_seconds=retry_after_seconds,
        )


class LLMTimeoutError(LLMError):
    def __init__(self, message: str, *, provider: str = "unknown") -> None:
        super().__init__(message, code="timeout", provider=provider, retryable=True)


class LLMProviderError(LLMError):
    def __init__(
        self,
        message: str,
        *,
        code: LLMErrorCode = "provider_error",
        provider: str = "unknown",
        retryable: bool = False,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(
            message,
            code=code,
            provider=provider,
            retryable=retryable,
            retry_after_seconds=retry_after_seconds,
        )


@dataclass(frozen=True)
class LLMGenerationRequest:
    """Normalized provider-agnostic text-generation request."""

    prompt: str
    system_instruction: str | None = None
    model: str | None = None
    max_output_tokens: int | None = None
    temperature: float = 0.2
    timeout_seconds: float | None = None


@dataclass(frozen=True)
class LLMGenerationResult:
    """Normalized provider-agnostic text-generation result."""

    text: str
    provider: str
    model: str
    latency_ms: float
    finish_reason: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    fallback_mode: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseLLMProvider(ABC):
    """Minimal abstract interface for isolated LLM providers."""

    provider_name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True only when required credentials and model settings are present."""

    @abstractmethod
    def generate_text(self, request: LLMGenerationRequest) -> LLMGenerationResult:
        """Execute a single text-generation request and return a normalized result."""
