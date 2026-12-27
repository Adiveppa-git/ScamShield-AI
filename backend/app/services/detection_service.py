"""Independent ML inference service for email, message, and URL detection (Task 6.4).

Reuses Milestone 5 preprocessing and finalized models verbatim:
    - Email  : `combine_email_text()` + fitted TF-IDF (`20,000`) + LogisticRegression
    - Message: `normalize_message_text()` + fitted TF-IDF (`9,502`) + MultinomialNB
    - URL    : `extract_static_url_features()` (`16` static features, exact order) + RandomForest

Zero network calls, zero refitting, zero `.toarray()` densification, and zero
logging of user-submitted email/message/URL contents.
"""

from __future__ import annotations

import ipaddress
import math
import re
from typing import Any
from urllib.parse import urlsplit

import numpy as np

from app.ml.email_detection.normalize import combine_email_text
from app.ml.message_detection.normalize import normalize_message_text
from app.ml.url_detection.feature_extraction import extract_static_url_features
from app.schemas.detection import DetectionResponse
from app.services.model_loader import LoadedModels
from app.services.risk_scoring_service import calculate_risk_assessment

EMAIL_LIMITATION_NOTE = (
    "Model trained on the CEAS_08 (2008) corpus; confidence is a model output, not a guarantee."
)
MESSAGE_LIMITATION_NOTE = (
    "Held-out test recall was 85.86% on English SMS data; social-media scams may differ, "
    "and confidence is a model output, not a guarantee."
)
URL_LIMITATION_NOTE = (
    "Analyzed statically with zero network requests. Known dataset bias: legitimate training URLs "
    "were predominantly root-level HTTPS homepages without paths or query parameters, so legitimate "
    "deep URLs may trigger false phishing predictions."
)

# Grounded indicator patterns (emitted ONLY when matched in the actual input)
_URGENCY_RE = re.compile(
    r"\b(?:urgent|immediately|act now|asap|right away|final notice|expires?\s+(?:today|soon)|limited time|last chance)\b",
    re.IGNORECASE,
)
_CREDENTIAL_RE = re.compile(
    r"\b(?:password|passwd|login|sign\s*in|verify\s+(?:your\s+)?(?:account|identity|email|bank)|credential|ssn|social security|credit card|card number|cvv|pin)\b",
    re.IGNORECASE,
)
_OTP_RE = re.compile(
    r"\b(?:otp|one[- ]time\s+(?:password|code|pin)|verification\s+code|security\s+code|passcode|password|pin)\b",
    re.IGNORECASE,
)
_SUSPENSION_THREAT_RE = re.compile(
    r"\b(?:suspend(?:ed)?|locked|closed|deactivat(?:e|ed|ion)|terminat(?:e|ed)|unauthorized|compromised|unusual activity)\b",
    re.IGNORECASE,
)
_PAYMENT_REQUEST_RE = re.compile(
    r"\b(?:wire transfer|gift card|crypto|bitcoin|pay\s+now|payment\s+(?:due|required|failed|link)|send\s+money|upi|refund|invoice\s+overdue)\b",
    re.IGNORECASE,
)
_BANK_DETAILS_REQUEST_RE = re.compile(
    r"\b(?:bank\s+(?:account\s+)?details|account\s+number|routing\s+number|ifsc(?:\s+code)?|iban|swift\s+code|sort\s+code|debit\s+card\s+details|credit\s+card\s+details|card\s+details|upi\s+(?:id|pin))\b",
    re.IGNORECASE,
)
_PII_REQUEST_RE = re.compile(
    r"(?:\b(?:send|share|provide|submit|reply\s+with|enter|confirm|give)\b.{0,55}\b(?:full\s+name|phone\s+number|mobile\s+number|home\s+address|residential\s+address|postal\s+address|mailing\s+address|date\s+of\s+birth|aadhaar|aadhar|pan\s+(?:card|number)|passport\s+number|voter\s+id|driving\s+licen[cs]e)\b|\b(?:aadhaar|aadhar|pan\s+card|pan\s+number|passport\s+number)\b)",
    re.IGNORECASE,
)
_HIGH_EARNINGS_RE = re.compile(
    r"(?:\b(?:earn|make|win|get\s+paid)\s+(?:up\s+to\s+|over\s+|around\s+)?(?:₹|rs\.?|inr|\$|£|€)\s?\d[\d,]*(?:\.\d+)?\s*(?:daily|per\s+day|a\s+day|every\s+day|weekly|per\s+week)\b|\b(?:guaranteed|easy|passive|instant)\s+(?:daily\s+|weekly\s+|monthly\s+)?(?:income|earnings|money|profit|returns?)\b|\b(?:earn|make)\s+(?:money|income|cash)\s+(?:easily|daily|from\s+home)\s+(?:with\s+no\s+experience|guaranteed)\b)",
    re.IGNORECASE,
)
_TASK_SCAM_RE = re.compile(
    r"\b(?:lik(?:e|ing)\s+(?:posts?|videos?|pages?|reels?|products?)|shar(?:e|ing)\s+(?:product\s+)?links?|rat(?:e|ing)\s+(?:products?|apps?|hotels?|reviews?)|subscrib(?:e|ing)\s+and\s+earn|watch(?:ing)?\s+videos?\s+(?:and|to)\s+earn|simple\s+online\s+tasks?|paid\s+promotional\s+campaign)\b",
    re.IGNORECASE,
)
_PRIZE_REWARD_RE = re.compile(
    r"\b(?:won|winner|prize|lottery|jackpot|voucher|congrat(?:s|ulations)|free\s+(?:cash|gift|money|iphone|entry)|claim\s+(?:now|your))\b",
    re.IGNORECASE,
)
_IMPERSONATION_RE = re.compile(
    r"\b(?:customer\s+(?:care|service|support)|helpdesk|bank\s+support|irs|hmrc|tax\s+authority|police|government|official\s+notice|it\s+department|admin(?:istrator)?)\b",
    re.IGNORECASE,
)
_SHORTENER_RE = re.compile(
    r"\b(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|cutt\.ly|rb\.gy|shorturl\.at)\b",
    re.IGNORECASE,
)
_URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)
_SUSPICIOUS_URL_KW_RE = re.compile(
    r"(?:login|signin|verify|account|update|secure|confirm|password|webscr|suspend|billing)",
    re.IGNORECASE,
)


class DetectionError(RuntimeError):
    """Safe inference error raised without leaking raw input or internal paths."""


def _validate_and_format_proba(
    model: Any,
    features: Any,
    label_names: dict[int, str],
) -> tuple[int, float | None, dict[str, float] | None]:
    """Run prediction & validated probability extraction safely."""
    pred_arr = model.predict(features)
    pred_class = int(pred_arr[0])
    if pred_class not in (0, 1):
        raise DetectionError("Model produced an invalid class output.")

    confidence: float | None = None
    probabilities: dict[str, float] | None = None

    if hasattr(model, "predict_proba"):
        proba_arr = model.predict_proba(features)
        if proba_arr.shape != (1, 2):
            raise DetectionError("Model produced an unexpected probability shape.")
        p0 = float(proba_arr[0, 0])
        p1 = float(proba_arr[0, 1])
        if not (math.isfinite(p0) and math.isfinite(p1)):
            raise DetectionError("Model produced non-finite probability values.")
        if p0 < -1e-6 or p1 < -1e-6 or p0 > 1.0 + 1e-6 or p1 > 1.0 + 1e-6:
            raise DetectionError("Model produced out-of-range probability values.")
        if abs((p0 + p1) - 1.0) > 1e-4:
            raise DetectionError("Model probability distribution does not sum to 1.")
        p0 = round(min(max(p0, 0.0), 1.0), 6)
        p1 = round(min(max(p1, 0.0), 1.0), 6)
        probabilities = {label_names[0]: p0, label_names[1]: p1}
        confidence = probabilities[label_names[pred_class]]

    return pred_class, confidence, probabilities


def _inspect_embedded_urls(text: str) -> list[str]:
    """Inspect embedded HTTP(S) URLs purely as strings (zero network requests)."""
    found_urls = _URL_IN_TEXT_RE.findall(text)
    if not found_urls:
        return []

    indicators: list[str] = []
    has_http = False
    has_ip = False
    has_at = False
    has_susp_kw = False
    has_shortener = bool(_SHORTENER_RE.search(text))

    for raw_url in found_urls[:25]:
        try:
            parsed = urlsplit(raw_url)
        except ValueError:
            continue
        if (parsed.scheme or "").lower() == "http":
            has_http = True
        host = parsed.hostname or ""
        if host:
            try:
                ipaddress.ip_address(host)
                has_ip = True
            except ValueError:
                pass
        if "@" in raw_url:
            has_at = True
        if _SUSPICIOUS_URL_KW_RE.search((parsed.path or "") + "?" + (parsed.query or "")):
            has_susp_kw = True

    if has_ip:
        indicators.append("Contains an embedded link using a raw IP address instead of a domain name.")
    if has_at:
        indicators.append("Contains an embedded link with an '@' symbol, which can obscure the destination host.")
    if has_shortener:
        indicators.append("Contains a shortened URL domain that obscures the final destination.")
    if has_http:
        indicators.append("Contains an unencrypted HTTP link.")
    if has_susp_kw:
        indicators.append("Contains an embedded link with account/login/verification keywords.")
    return indicators


def _extract_email_indicators(subject: str, body: str) -> list[str]:
    combined = f"{subject}\n{body}"
    indicators: list[str] = []

    if _URGENCY_RE.search(combined):
        indicators.append("Uses urgency or deadline-pressure phrasing.")
    if _CREDENTIAL_RE.search(combined):
        indicators.append("References credentials, account verification, or sensitive personal/financial information.")
    if _SUSPENSION_THREAT_RE.search(combined):
        indicators.append("Mentions account suspension, locking, deactivation, or unauthorized activity.")
    if _BANK_DETAILS_REQUEST_RE.search(combined):
        indicators.append("Requests bank or financial account details.")
    if _PII_REQUEST_RE.search(combined):
        indicators.append("Requests personal identity information (name, phone, address, or government ID).")
    if _PAYMENT_REQUEST_RE.search(combined):
        indicators.append("Contains payment, transfer, refund, or billing demand phrasing.")
    if _IMPERSONATION_RE.search(combined):
        indicators.append("References support desks, banks, or official authorities (verify sender independently).")
    indicators.extend(_inspect_embedded_urls(combined))
    return indicators


def _extract_message_indicators(text: str) -> list[str]:
    indicators: list[str] = []

    if _URGENCY_RE.search(text):
        indicators.append("Uses urgent or time-pressure phrasing.")
    if _OTP_RE.search(text):
        indicators.append("Requests or references an OTP, verification code, password, or PIN.")
    if _BANK_DETAILS_REQUEST_RE.search(text):
        indicators.append("Requests bank or financial account details.")
    if _PII_REQUEST_RE.search(text):
        indicators.append("Requests personal identity information (name, phone, address, or government ID).")
    if _PAYMENT_REQUEST_RE.search(text):
        indicators.append("Contains payment, money-transfer, gift-card, or refund language.")
    if _HIGH_EARNINGS_RE.search(text):
        indicators.append("Promises unusually high daily/weekly earnings or guaranteed income.")
    if _TASK_SCAM_RE.search(text):
        indicators.append("Describes social-media task-based promotional or earning activity commonly used in scams.")
    if _PRIZE_REWARD_RE.search(text):
        indicators.append("Contains prize, lottery, free-reward, or claim-now wording.")
    if _IMPERSONATION_RE.search(text):
        indicators.append("Uses bank, customer-support, or official-authority impersonation language.")
    if _SUSPENSION_THREAT_RE.search(text):
        indicators.append("Mentions account suspension, locking, or unusual activity.")
    indicators.extend(_inspect_embedded_urls(text))
    return indicators


def _extract_url_indicators(features: dict[str, int]) -> list[str]:
    indicators: list[str] = []

    if features["is_http"] == 1:
        indicators.append("Uses unencrypted HTTP instead of HTTPS.")
    if features["has_ip_address"] == 1:
        indicators.append("Uses an IP address directly as the hostname.")
    if features["has_at_symbol"] == 1:
        indicators.append("Contains an '@' symbol in the URL, which can obscure the actual host.")
    if features["has_punycode"] == 1:
        indicators.append("Uses punycode ('xn--') encoding in the hostname (possible lookalike domain).")
    if features["has_url_encoding"] == 1:
        indicators.append("Contains percent-encoded characters in the URL.")
    if features["has_suspicious_pattern"] == 1:
        indicators.append("Contains suspicious path/query keywords (e.g., login, verify, account, update) or extra '//'.")
    if features["num_subdomains"] >= 2:
        indicators.append(f"Contains multiple subdomains ({features['num_subdomains']}).")
    if features["url_length"] > 75:
        indicators.append(f"Unusually long URL ({features['url_length']} characters).")
    if features["num_hyphens"] >= 3:
        indicators.append(f"High number of hyphens in the URL ({features['num_hyphens']}).")
    if features["num_digits"] >= 6:
        indicators.append(f"High number of digits in the URL ({features['num_digits']}).")
    if features["num_query_params"] >= 3:
        indicators.append(f"Contains multiple query parameters ({features['num_query_params']}).")
    return indicators


def detect_email(subject: str, body: str, models: LoadedModels) -> DetectionResponse:
    """Classify an email using the Milestone 5 normalization, vectorizer, and LogReg model."""
    combined_text = combine_email_text(subject, body)
    if not combined_text:
        raise DetectionError("Email content is empty after normalization.")

    label_names = {0: "legitimate", 1: "phishing"}
    try:
        with models.lock:
            features = models.email_vectorizer.transform([combined_text])
            if features.shape[1] != models.email_n_features:
                raise DetectionError("Email vectorizer output dimension mismatch.")
            pred_class, confidence, probabilities = _validate_and_format_proba(
                models.email_model, features, label_names
            )
    except DetectionError:
        raise
    except Exception:
        raise DetectionError("Email classification failed.") from None

    indicators = _extract_email_indicators(subject, body)
    prediction = label_names[pred_class]
    risk = calculate_risk_assessment(
        detection_type="email",
        prediction=prediction,  # type: ignore[arg-type]
        model_confidence=confidence,
        suspicious_indicators=indicators,
    )

    return DetectionResponse(
        detection_type="email",
        prediction=prediction,  # type: ignore[arg-type]
        predicted_class=pred_class,  # type: ignore[arg-type]
        confidence=confidence,
        model_confidence=confidence,
        probabilities=probabilities,
        risk_score=risk.risk_score,
        risk_level=risk.risk_level,
        reasons=risk.reasons,
        suspicious_indicators=indicators,
        explanation=risk.explanation,
        recommended_action=risk.recommended_action,
        model_name=models.email_model_name,
        limitations_note=EMAIL_LIMITATION_NOTE,
    )


def detect_message(
    text: str,
    models: LoadedModels,
    channel: str | None = None,
) -> DetectionResponse:
    """Classify a message using the Milestone 5 normalization, vectorizer, and MNB model."""
    normalized = normalize_message_text(text)
    if not normalized:
        raise DetectionError("Message text is empty after normalization.")

    label_names = {0: "legitimate", 1: "scam"}
    try:
        with models.lock:
            features = models.message_vectorizer.transform([normalized])
            if features.shape[1] != models.message_n_features:
                raise DetectionError("Message vectorizer output dimension mismatch.")
            if features.nnz > 0 and float(features.data.min()) < 0.0:
                raise DetectionError("Unexpected negative TF-IDF feature value.")
            pred_class, confidence, probabilities = _validate_and_format_proba(
                models.message_model, features, label_names
            )
    except DetectionError:
        raise
    except Exception:
        raise DetectionError("Message classification failed.") from None

    indicators = _extract_message_indicators(text)
    prediction = label_names[pred_class]
    risk = calculate_risk_assessment(
        detection_type="message",
        prediction=prediction,  # type: ignore[arg-type]
        model_confidence=confidence,
        suspicious_indicators=indicators,
    )

    return DetectionResponse(
        detection_type="message",
        prediction=prediction,  # type: ignore[arg-type]
        predicted_class=pred_class,  # type: ignore[arg-type]
        confidence=confidence,
        model_confidence=confidence,
        probabilities=probabilities,
        risk_score=risk.risk_score,
        risk_level=risk.risk_level,
        reasons=risk.reasons,
        suspicious_indicators=indicators,
        explanation=risk.explanation,
        recommended_action=risk.recommended_action,
        model_name=models.message_model_name,
        channel=channel,  # type: ignore[arg-type]
        limitations_note=MESSAGE_LIMITATION_NOTE,
    )


def detect_url(url: str, models: LoadedModels) -> DetectionResponse:
    """Classify a URL statically (zero network requests) using the 16-feature RF model."""
    extracted = extract_static_url_features(url)
    ordered_values = [extracted[col] for col in models.url_feature_columns]
    if len(ordered_values) != models.url_n_features:
        raise DetectionError("URL feature vector dimension mismatch.")

    feature_matrix = np.array([ordered_values], dtype=np.float32)
    if not np.all(np.isfinite(feature_matrix)):
        raise DetectionError("URL feature vector contains non-finite values.")

    label_names = {0: "legitimate", 1: "phishing"}
    try:
        with models.lock:
            pred_class, confidence, probabilities = _validate_and_format_proba(
                models.url_model, feature_matrix, label_names
            )
    except DetectionError:
        raise
    except Exception:
        raise DetectionError("URL classification failed.") from None

    indicators = _extract_url_indicators(extracted)
    prediction = label_names[pred_class]
    risk = calculate_risk_assessment(
        detection_type="url",
        prediction=prediction,  # type: ignore[arg-type]
        model_confidence=confidence,
        suspicious_indicators=indicators,
    )

    return DetectionResponse(
        detection_type="url",
        prediction=prediction,  # type: ignore[arg-type]
        predicted_class=pred_class,  # type: ignore[arg-type]
        confidence=confidence,
        model_confidence=confidence,
        probabilities=probabilities,
        risk_score=risk.risk_score,
        risk_level=risk.risk_level,
        reasons=risk.reasons,
        suspicious_indicators=indicators,
        explanation=risk.explanation,
        recommended_action=risk.recommended_action,
        model_name=models.url_model_name,
        limitations_note=URL_LIMITATION_NOTE,
    )
