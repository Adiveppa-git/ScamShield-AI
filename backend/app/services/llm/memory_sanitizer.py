"""Privacy-preserving credential & PII sanitizer for conversational memory (M5).

Ensures passwords, OTPs, PINs, CVVs, recovery/backup codes, auth tokens, API keys,
and unnecessary personal identifiers are NEVER stored in memory slots or summaries.
Reuses existing `assistant_security` and `base_provider` redaction utilities.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.assistant_security import (
    detect_prompt_injection,
    redact_sensitive_text,
    sanitize_untrusted_text,
)
from app.services.llm.base_provider import redact_secret_value

# Additional memory-specific redaction patterns (recovery codes, backup codes, PII)
_MEMORY_EXTRA_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Recovery / backup codes (e.g. "recovery code: AB12-CD34", "backup code 847291")
    (
        re.compile(
            r"(?i)\b(recovery\s+codes?|backup\s+codes?|2fa\s+codes?|mfa\s+codes?)"
            r"(\s*(?:is|was|:|=|-)\s*|\s+)"
            r"([A-Za-z0-9-]{4,24})\b"
        ),
        r"\1 [REDACTED_RECOVERY_CODE]",
    ),
    # Secret/session token key-value assignments
    (
        re.compile(
            r"(?i)\b(access[_\s-]*token|refresh[_\s-]*token|session[_\s-]*token|api[_\s-]*key|client[_\s-]*secret|jwt)"
            r"\s*(?:is|was|:|=)\s*([^\s,;]{6,})"
        ),
        r"\1: [REDACTED_TOKEN]",
    ),
    # Email addresses not required for conversation continuity
    (
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    # Phone numbers (10-15 digits with optional +, spaces, hyphens; supports 3-3-4 and 5-5 Indian format)
    (
        re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3}\)?[\s-]?\d{3}[\s-]?\d{4}|\d{5}[\s-]\d{5})(?!\d)"),
        "[REDACTED_PHONE]",
    ),
]


@dataclass(frozen=True)
class MemorySanitizationResult:
    """Outcome of sanitizing text before storing it in memory or summaries."""

    text: str
    redacted: bool
    injection_detected: bool


def sanitize_memory_text(
    text: str,
    *,
    max_length: int = 800,
    known_secrets: tuple[str, ...] = (),
) -> MemorySanitizationResult:
    """Redact credentials, tokens, recovery codes, and unnecessary PII for memory."""
    if not text or not isinstance(text, str):
        return MemorySanitizationResult(text="", redacted=False, injection_detected=False)

    inj = detect_prompt_injection(text)
    if inj:
        # Never persist prompt-injection payloads inside memory or summaries
        return MemorySanitizationResult(text="", redacted=False, injection_detected=True)

    res = redact_sensitive_text(text)
    cleaned = res.text
    redacted = res.redacted

    secret_scrubbed = redact_secret_value(cleaned, known_secrets=known_secrets)
    if secret_scrubbed != cleaned:
        cleaned = secret_scrubbed
        redacted = True

    for pattern, replacement in _MEMORY_EXTRA_PATTERNS:
        new_text, count = pattern.subn(replacement, cleaned)
        if count > 0:
            cleaned = new_text
            redacted = True

    cleaned = sanitize_untrusted_text(cleaned, max_length=max_length)
    return MemorySanitizationResult(text=cleaned, redacted=redacted, injection_detected=False)
