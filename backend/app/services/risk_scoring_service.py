"""Explainable application-level risk scoring service for ScamShield AI (Task 6.5).

Design principles:
    - Model confidence and risk score are strictly SEPARATE values.
    - Risk score is NOT simply `model_confidence * 100`.
    - Consistent additive formula across email, message, and URL channels using:
        1. Detection prediction (`legitimate` vs. `phishing` / `scam`).
        2. Statistical model confidence (finite float in `[0.0, 1.0]`).
        3. Grounded rule-based suspicious indicators actually detected in input.
    - Legitimate predictions are bounded below High risk (`<= 59`) so clean
      legitimate content is never falsely escalated to High risk without cause.
    - Risk levels align with `docs/architecture.md`:
        - 0–29  : Low
        - 30–69 : Medium
        - 70–100: High

Disclaimer: Risk scores represent proposed application-level heuristic ranges,
NOT calibrated fraud probabilities or legal certainty.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

DetectionType = Literal["email", "message", "url"]
PredictionLabel = Literal["legitimate", "phishing", "scam"]
RiskLevel = Literal["Low", "Medium", "High"]

VALID_DETECTION_TYPES = frozenset({"email", "message", "url"})
VALID_PREDICTIONS = frozenset({"legitimate", "phishing", "scam"})

# Indicator severity keywords (+12 each; standard indicators +6 each)
_HIGH_SEVERITY_KEYWORDS = (
    "raw ip address",
    "ip address directly",
    "otp",
    "credentials",
    "password",
    "bank or financial account details",
    "personal identity information",
    "'@' symbol",
    "punycode",
    "unencrypted http",
    "account suspension",
    "payment, money-transfer",
    "payment, transfer",
)

LOW_RISK_MAX = 29
MEDIUM_RISK_MAX = 69
LEGITIMATE_RISK_CAP = 59


@dataclass(frozen=True)
class RiskAssessment:
    """Validated risk score, level, reasons, explanation, and safety action."""

    risk_score: int
    risk_level: RiskLevel
    reasons: list[str]
    explanation: str
    recommended_action: str


def _validate_confidence(model_confidence: float | None) -> float | None:
    if model_confidence is None:
        return None
    if isinstance(model_confidence, bool) or not isinstance(model_confidence, (int, float)):
        raise ValueError("model_confidence must be a finite number between 0 and 1.")
    val = float(model_confidence)
    if not math.isfinite(val) or val < 0.0 or val > 1.0:
        raise ValueError("model_confidence must be a finite number between 0 and 1.")
    return val


def _score_indicators(indicators: list[str], *, cap: int) -> int:
    total = 0
    high_severity_count = 0
    for item in indicators:
        lowered = item.lower()
        if any(kw in lowered for kw in _HIGH_SEVERITY_KEYWORDS):
            total += 12
            high_severity_count += 1
        else:
            total += 6

    # Modest corroboration bonus when multiple independent indicators co-occur
    unique_count = len(indicators)
    if unique_count >= 4:
        total += 12
    elif unique_count == 3:
        total += 8
    elif high_severity_count >= 2:
        total += 6

    return min(total, cap)


def map_risk_level(risk_score: int) -> RiskLevel:
    """Map validated integer risk score (0–100) to Low / Medium / High."""
    if isinstance(risk_score, bool) or not isinstance(risk_score, (int, float)):
        raise ValueError("risk_score must be a finite integer between 0 and 100.")
    if not math.isfinite(risk_score) or risk_score < 0 or risk_score > 100:
        raise ValueError("risk_score must be within 0–100.")
    score = int(risk_score)
    if score <= LOW_RISK_MAX:
        return "Low"
    if score <= MEDIUM_RISK_MAX:
        return "Medium"
    return "High"


def _build_recommendation(
    detection_type: DetectionType,
    risk_level: RiskLevel,
    *,
    has_indicators: bool = False,
    model_confidence: float | None = None,
) -> str:
    if risk_level == "High":
        if detection_type == "email":
            return (
                "Do not click links, download attachments, or reply with personal details. "
                "Verify the sender independently using the organization's official website or contact channel."
            )
        if detection_type == "message":
            return (
                "Do not share OTPs, passwords, or payment details, and do not tap links in this message. "
                "Block the sender if unverified and confirm directly with the official organization."
            )
        return (
            "Do not open the link or enter credentials on this website. "
            "Navigate directly to the official domain by typing it yourself or using a trusted bookmark."
        )

    if risk_level == "Medium":
        if detection_type == "email":
            return (
                "Treat this email with caution. Verify the sender address and avoid clicking embedded "
                "links until the request is confirmed through a trusted channel."
            )
        if detection_type == "message":
            return (
                "Proceed cautiously before responding or following links. Do not share bank details, "
                "personal IDs, or OTPs until you confirm the sender through a separate trusted channel."
            )
        return (
            "Review the URL carefully before visiting. Note that legitimate deep links can occasionally "
            "be flagged conservatively; verify the domain spelling and source independently."
        )

    # Low risk — never claim no indicators exist when rules fired or model is uncertain
    is_uncertain = model_confidence is not None and model_confidence < 0.70
    if has_indicators or is_uncertain:
        if detection_type == "email":
            return (
                "Some warning signs or model uncertainty were detected. Verify the sender independently "
                "before clicking links or sharing sensitive information."
            )
        if detection_type == "message":
            return (
                "Some warning signs or model uncertainty were detected. Avoid sharing OTPs, personal "
                "information, or bank details until you verify the sender independently."
            )
        return (
            "Some warning signs or model uncertainty were detected during static inspection. "
            "Verify the domain spelling and source before visiting."
        )

    if detection_type == "email":
        return (
            "No strong phishing indicators were detected. Still verify unexpected requests involving "
            "payments, passwords, or sensitive information."
        )
    if detection_type == "message":
        return (
            "No strong scam indicators were detected. Remember that no automated detector is perfect; "
            "remain cautious with unsolicited links or OTP requests."
        )
    return (
        "No strong malicious URL indicators were detected during static inspection. "
        "Confirm the destination domain matches the intended site before entering credentials."
    )


def _build_reasons_and_explanation(
    detection_type: DetectionType,
    prediction: PredictionLabel,
    model_confidence: float | None,
    indicators: list[str],
    risk_score: int,
    risk_level: RiskLevel,
) -> tuple[list[str], str]:
    reasons: list[str] = []
    conf_text = f"{model_confidence * 100:.1f}%" if model_confidence is not None else "unavailable"
    channel_label = detection_type.upper() if detection_type == "url" else detection_type.capitalize()

    if prediction == "legitimate":
        reasons.append(
            f"ML model classified this {channel_label} as 'legitimate' (model confidence: {conf_text})."
        )
    else:
        reasons.append(
            f"ML model classified this {channel_label} as '{prediction}' (model confidence: {conf_text})."
        )

    if indicators:
        for indicator in indicators:
            reasons.append(indicator)
    else:
        reasons.append("No rule-based suspicious indicators were matched in the submitted input.")

    if prediction == "legitimate":
        if indicators:
            explanation = (
                f"Risk assessed as {risk_level} ({risk_score}/100). Although the ML model predicted "
                f"'legitimate' (confidence {conf_text}), {len(indicators)} rule-based warning "
                f"indicator(s) increased the risk score. Automated results are not a guarantee."
            )
        else:
            explanation = (
                f"Risk assessed as {risk_level} ({risk_score}/100). The ML model predicted 'legitimate' "
                f"(confidence {conf_text}) and no rule-based suspicious indicators were detected. "
                f"Automated results are not a guarantee."
            )
    else:
        if indicators:
            explanation = (
                f"Risk assessed as {risk_level} ({risk_score}/100). The ML model predicted '{prediction}' "
                f"(confidence {conf_text}), supported by {len(indicators)} rule-based suspicious "
                f"indicator(s). Automated results are not a guarantee."
            )
        else:
            explanation = (
                f"Risk assessed as {risk_level} ({risk_score}/100). The ML model predicted '{prediction}' "
                f"(confidence {conf_text}), though no additional rule-based suspicious indicators were "
                f"matched. Review manually; automated results are not a guarantee."
            )

    return reasons, explanation


def calculate_risk_assessment(
    *,
    detection_type: DetectionType,
    prediction: PredictionLabel,
    model_confidence: float | None,
    suspicious_indicators: list[str] | None = None,
) -> RiskAssessment:
    """Compute a consistent, explainable risk assessment (0–100) separate from confidence."""
    if detection_type not in VALID_DETECTION_TYPES:
        raise ValueError(f"Unsupported detection_type: {detection_type!r}")
    if prediction not in VALID_PREDICTIONS:
        raise ValueError(f"Unsupported prediction label: {prediction!r}")

    conf = _validate_confidence(model_confidence)
    # Preserve order while deduplicating to prevent double-counting identical indicators
    indicators = list(
        dict.fromkeys(str(item).strip() for item in (suspicious_indicators or []) if str(item).strip())
    )

    if prediction == "legitimate":
        uncertainty = (1.0 - conf) if conf is not None else 0.25
        model_component = round(uncertainty * 24)
        indicator_component = _score_indicators(indicators, cap=50)
        raw_score = min(model_component + indicator_component, LEGITIMATE_RISK_CAP)
    else:
        base_score = 30
        model_component = round((conf if conf is not None else 0.5) * 34)
        indicator_component = _score_indicators(indicators, cap=36)
        raw_score = base_score + model_component + indicator_component

    risk_score = max(0, min(100, int(raw_score)))
    if not math.isfinite(risk_score):
        raise ValueError("Calculated risk_score is not finite.")

    risk_level = map_risk_level(risk_score)
    reasons, explanation = _build_reasons_and_explanation(
        detection_type=detection_type,
        prediction=prediction,
        model_confidence=conf,
        indicators=indicators,
        risk_score=risk_score,
        risk_level=risk_level,
    )
    recommended_action = _build_recommendation(
        detection_type,
        risk_level,
        has_indicators=bool(indicators),
        model_confidence=conf,
    )

    return RiskAssessment(
        risk_score=risk_score,
        risk_level=risk_level,
        reasons=reasons,
        explanation=explanation,
        recommended_action=recommended_action,
    )
