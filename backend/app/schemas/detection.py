"""Pydantic v2 request and response schemas for ML detection APIs (Task 6.4).

Note: `confidence` and `probabilities` represent raw statistical model outputs
from the finalized Milestone 5 classifiers — not guaranteed probabilities of
fraud or legal proof.
"""

from __future__ import annotations

import re
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator, model_validator

MessageChannel = Literal["SMS", "WhatsApp", "Instagram", "Facebook", "Other"]

_CHANNEL_MAP: dict[str, MessageChannel] = {
    "sms": "SMS",
    "whatsapp": "WhatsApp",
    "instagram": "Instagram",
    "facebook": "Facebook",
    "other": "Other",
}

EMAIL_HEADERS_MAX_CHARS = 25000

_URL_WHITESPACE_OR_CTRL_RE = re.compile(r"[\s\x00-\x1f\x7f]")


class EmailDetectionRequest(BaseModel):
    """Request schema for POST /api/v1/detect/email."""

    subject: str = Field(default="", max_length=500, description="Email subject line")
    body: str = Field(default="", max_length=50000, description="Email body text")
    raw_headers: str | None = Field(
        default=None,
        max_length=EMAIL_HEADERS_MAX_CHARS,
        description=(
            "Optional raw RFC 5322 email headers (Task 11.1 input/validation only; "
            "not analyzed for SPF/DKIM/DMARC and never persisted to MongoDB)."
        ),
    )

    @field_validator("subject", "body")
    @classmethod
    def reject_null_bytes(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Input contains invalid null characters.")
        return value

    @field_validator("raw_headers")
    @classmethod
    def validate_raw_headers(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if "\x00" in value:
            raise ValueError("Email headers contain invalid null characters.")
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Email headers must not be empty when provided.")
        if len(trimmed) > EMAIL_HEADERS_MAX_CHARS:
            raise ValueError(
                f"Email headers must not exceed {EMAIL_HEADERS_MAX_CHARS} characters."
            )
        return trimmed

    @model_validator(mode="after")
    def require_subject_or_body(self) -> EmailDetectionRequest:
        if not self.subject.strip() and not self.body.strip():
            raise ValueError("At least one of 'subject' or 'body' must be non-empty.")
        return self


class MessageDetectionRequest(BaseModel):
    """Request schema for POST /api/v1/detect/message."""

    text: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="SMS, WhatsApp, Instagram, Facebook, or other message text",
    )
    channel: MessageChannel | None = Field(
        default=None,
        description="Optional source channel metadata (not used as a model feature)",
    )

    @field_validator("text", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError("Message text contains invalid null characters.")
            trimmed = value.strip()
            if not trimmed:
                raise ValueError("Message text must not be empty.")
            return trimmed
        return value

    @field_validator("channel", mode="before")
    @classmethod
    def normalize_channel(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip().lower()
            if not cleaned:
                return None
            if cleaned in _CHANNEL_MAP:
                return _CHANNEL_MAP[cleaned]
        return value


class URLDetectionRequest(BaseModel):
    """Request schema for POST /api/v1/detect/url (static parsing only; never visits URL)."""

    url: str = Field(
        ...,
        min_length=1,
        max_length=2048,
        description="URL string to inspect statically without making any network requests",
    )

    @field_validator("url", mode="before")
    @classmethod
    def validate_url_syntax(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("URL must be a string.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("URL must not be empty.")
        if _URL_WHITESPACE_OR_CTRL_RE.search(cleaned):
            raise ValueError("URL must not contain whitespace or control characters.")
        try:
            parsed = urlsplit(cleaned)
        except ValueError:
            raise ValueError("URL syntax is malformed.") from None

        scheme = (parsed.scheme or "").lower()
        if scheme not in ("http", "https"):
            raise ValueError("URL must start with 'http://' or 'https://'.")
        hostname = parsed.hostname or ""
        if not hostname or len(hostname) > 253 or hostname.startswith(".") or hostname.endswith("."):
            raise ValueError("URL must include a valid hostname.")
        return cleaned


class DetectionResponse(BaseModel):
    """Consistent structured response across email, message, and URL detection APIs."""

    detection_type: Literal["email", "message", "url"]
    prediction: Literal["legitimate", "phishing", "scam"]
    predicted_class: Literal[0, 1]
    confidence: float | None = Field(
        default=None,
        description="Model output probability for the predicted class (Task 6.4 backward-compatible field).",
    )
    model_confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Statistical model output confidence (kept strictly separate from risk_score).",
    )
    probabilities: dict[str, float] | None = Field(
        default=None,
        description="Model class probability distribution (finite values summing to ~1.0).",
    )
    risk_score: int = Field(
        ...,
        ge=0,
        le=100,
        description="Explainable application-level risk score (0–100), not simply confidence * 100.",
    )
    risk_level: Literal["Low", "Medium", "High"] = Field(
        ...,
        description="Proposed application risk band: 0–29 Low, 30–69 Medium, 70–100 High.",
    )
    reasons: list[str] = Field(
        default_factory=list,
        description="Ordered list distinguishing the ML prediction from rule-based indicators.",
    )
    suspicious_indicators: list[str] = Field(
        default_factory=list,
        description="Rule-based indicators actually detected in the submitted input.",
    )
    explanation: str = Field(
        ...,
        description="Human-readable summary explaining the prediction and risk assessment.",
    )
    recommended_action: str = Field(
        ...,
        description="Actionable safety recommendation based on detection type and risk level.",
    )
    model_name: str
    channel: MessageChannel | None = None
    limitations_note: str | None = None
    analysis_id: str | None = Field(
        default=None,
        description="MongoDB analysis_history record ID for this authenticated run.",
    )
    header_analysis: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Optional offline email header analysis (Task 11.9 additive field). "
            "Never alters Email V1 prediction/confidence/risk_score and is never persisted in MongoDB."
        ),
    )
    category_analysis: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Optional multi-class scam category analysis (Task 12.7 additive field). "
            "Never alters Message V1/V2 binary prediction/confidence/risk_score, never guesses "
            "categories without a valid trained model, and is never persisted in MongoDB."
        ),
    )
