"""Lightweight output safety & integrity validator for LLM responses (M2).

Validates type, emptiness, length limits, accidental secret/credential leakage,
malformed internal control markup, and raw Python/provider tracebacks without
aggressively rewriting valid cybersecurity prose.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.services.assistant_security import redact_sensitive_text
from app.services.llm.base_provider import redact_secret_value

DEFAULT_MAX_OUTPUT_CHARS = 12000

_INTERNAL_CONTROL_TAG_RE = re.compile(
    r"(?i)</?\s*(?:system|developer|assistant_instructions|untrusted_user_message|"
    r"conversation_context|retrieved_evidence|analysis_record_data|script|iframe)\b[^>]*>"
)
_TRACEBACK_RE = re.compile(
    r"(?i)(?:traceback\s*\(most\s+recent\s+call\s+last\)|"
    r"file\s+\"[^\"]+\.py\",\s+line\s+\d+|"
    r"google\.genai\.errors\.|"
    r"pydantic_core\._pydantic_core\.validationerror)"
)
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


_UNSAFE_CRED_REQUEST_RE = re.compile(
    r"(?i)\b(?:please\s+(?:send|share|tell|provide|enter)\s+(?:me\s+)?(?:your|the)\s+"
    r"(?:password|otp|upi\s*pin|atm\s*pin|cvv|recovery\s+code|full\s+account\s+number|bank\s+account\s+number))\b"
)
_FALSE_GUARANTEE_RE = re.compile(
    r"(?i)\b(?:guaranteed\s+(?:to\s+recover|refund|reversal|freeze)|100%\s+guaranteed|"
    r"we\s+will\s+recover\s+your\s+money|scamshield\s+ai\s+(?:will|can)\s+(?:block|freeze|unlock|contact\s+your\s+bank)|"
    r"links?\s+(?:are|were|have\s+been)\s+live[- ]verified)\b"
)
_PLATFORM_LEAK_MARKERS: dict[str, tuple[str, ...]] = {
    "instagram": ("instagram recovery", "instagram.com/hacked"),
    "facebook": ("facebook recovery", "facebook.com/hacked"),
    "whatsapp": ("whatsapp recovery", "faq.whatsapp.com"),
    "email": ("email account recovery",),
}


@dataclass(frozen=True)
class OutputValidationResult:
    """Structured result returned by `OutputValidator.validate()`."""

    valid: bool
    text: str
    issues: list[str] = field(default_factory=list)
    redacted: bool = False
    error_category: str | None = None


class OutputValidator:
    """Checks normalized LLM text before returning it to callers or users."""

    def __init__(
        self,
        *,
        max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
    ) -> None:
        self.max_output_chars = max(100, int(max_output_chars))

    def validate(
        self,
        raw_text: object,
        *,
        known_secrets: tuple[str, ...] = (),
        allowed_platforms: list[str] | None = None,
        enforce_platform_isolation: bool = False,
        region_code: str | None = None,
    ) -> OutputValidationResult:
        """Validate LLM text without aggressively altering valid cybersecurity content."""
        if not isinstance(raw_text, str):
            return OutputValidationResult(
                valid=False,
                text="",
                issues=["invalid_output_type"],
                error_category="validation_error",
            )

        cleaned = _CONTROL_CHARS_RE.sub("", raw_text).strip()
        if not cleaned:
            return OutputValidationResult(
                valid=False,
                text="",
                issues=["empty_response"],
                error_category="empty_response",
            )

        issues: list[str] = []
        redacted = False

        # Reject raw stack traces / SDK exception dumps from ever reaching end users
        if _TRACEBACK_RE.search(cleaned):
            return OutputValidationResult(
                valid=False,
                text="",
                issues=["provider_traceback_detected"],
                error_category="validation_error",
            )

        # Reject responses that solicit credentials or make forbidden guarantees
        if _UNSAFE_CRED_REQUEST_RE.search(cleaned):
            return OutputValidationResult(
                valid=False,
                text="",
                issues=["credential_request_detected"],
                error_category="validation_error",
            )
        if _FALSE_GUARANTEE_RE.search(cleaned):
            return OutputValidationResult(
                valid=False,
                text="",
                issues=["unsupported_guarantee_detected"],
                error_category="validation_error",
            )

        # Enforce deterministic platform isolation (reject if Gemini reintroduces unselected platforms)
        if enforce_platform_isolation and allowed_platforms is not None:
            allowed_set = set(allowed_platforms)
            low_out = cleaned.lower()
            for pid, markers in _PLATFORM_LEAK_MARKERS.items():
                if pid in allowed_set:
                    continue
                if any(marker in low_out for marker in markers):
                    return OutputValidationResult(
                        valid=False,
                        text="",
                        issues=[f"unselected_platform_leak:{pid}"],
                        error_category="validation_error",
                    )

        # Reject cross-region India helpline leaks on explicit non-India queries
        if region_code in {"US", "UK", "EU"} and ("1930" in cleaned or "cybercrime.gov.in" in cleaned):
            return OutputValidationResult(
                valid=False,
                text="",
                issues=["cross_region_india_leak"],
                error_category="validation_error",
            )

        # Strip malformed internal control XML tags if echoed back by a model
        if _INTERNAL_CONTROL_TAG_RE.search(cleaned):
            cleaned = _INTERNAL_CONTROL_TAG_RE.sub("", cleaned).strip()
            issues.append("stripped_internal_control_markup")
            if not cleaned:
                return OutputValidationResult(
                    valid=False,
                    text="",
                    issues=issues + ["empty_after_sanitization"],
                    error_category="validation_error",
                )

        # Scrub any accidental API keys, auth headers, or sensitive values
        secret_scrubbed = redact_secret_value(cleaned, known_secrets=known_secrets)
        if secret_scrubbed != cleaned:
            cleaned = secret_scrubbed
            redacted = True
            issues.append("redacted_api_secret")

        sens = redact_sensitive_text(cleaned)
        if sens.redacted:
            cleaned = sens.text
            redacted = True
            issues.append("redacted_sensitive_data")

        # Enforce configured length ceiling without breaking valid short answers
        if len(cleaned) > self.max_output_chars:
            cleaned = cleaned[: self.max_output_chars].rstrip() + "..."
            issues.append("truncated_output_length")

        return OutputValidationResult(
            valid=True,
            text=cleaned,
            issues=issues,
            redacted=redacted,
            error_category=None,
        )
