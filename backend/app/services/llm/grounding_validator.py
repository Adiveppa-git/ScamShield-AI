"""Advanced grounding, safety, regional, platform & source-attribution validator (M6).

Ordered validation pipeline invoked by `LLMOrchestrator`:
    1. Output validation     (handled by `OutputValidator`: type, empty, tracebacks, secrets)
    2. Grounding validation  (fabricated URLs, fabricated source names, unsupported model metrics)
    3. Security validation   (unsafe cyber advice, credential solicitation, false guarantees,
                              unconfirmed recovery claims, embedded prompt injection in output)
    4. Regional validation   (India 1930 financial-only rule, no cross-region leaks,
                              no invented country-specific helplines)
    5. Platform consistency  (no unselected platform recovery leaks, hypothetical queries
                              never turned into confirmed compromise claims)

Allows legitimate general defensive explanations (never demands verbatim KB quotes),
while rejecting fabricated URLs, fabricated citations, unsupported percentages/metrics,
and unsafe guidance.

Zero circular imports (never imports `assistant_service.py`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlsplit

SourceCategory = Literal["official_source", "general_informational", "project_source"]

_URL_RE = re.compile(r"https?://[^\s<>\"'\)\],]+", re.IGNORECASE)
_PERCENT_RE = re.compile(r"(?<!\d)(\d{1,3}(?:\.\d{1,2})?)\s*%")

# Known official organizations/portals we guard against being fabricated when absent from evidence
_OFFICIAL_SOURCE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("FBI IC3", re.compile(r"(?i)\b(?:fbi|ic3\.gov|internet\s+crime\s+complaint\s+center)\b")),
    ("CISA", re.compile(r"(?i)\bcisa\b")),
    ("NIST", re.compile(r"(?i)\bnist\b")),
    ("INTERPOL", re.compile(r"(?i)\binterpol\b")),
    ("Europol", re.compile(r"(?i)\beuropol\b")),
    ("NCSC", re.compile(r"(?i)\bncsc\b")),
    ("Action Fraud", re.compile(r"(?i)\baction\s+fraud\b")),
    ("CERT-In", re.compile(r"(?i)\bcert[- ]?in\b")),
    ("RBI", re.compile(r"(?i)\breserve\s+bank\s+of\s+india|\brbi\s+report\b")),
]

# Canonical acronym/domain aliases strictly tied to `validated_sources` so accurate
# expansions like source_id="RBI" -> "Reserve Bank of India" are NOT falsely rejected.
_ORG_SOURCE_ALIAS_PATTERNS: dict[str, re.Pattern[str]] = {
    "RBI": re.compile(r"(?i)\b(?:rbi|rbi\.org\.in)\b"),
    "FBI IC3": re.compile(r"(?i)\b(?:fbi|ic3|ic3\.gov)\b"),
    "CERT-In": re.compile(r"(?i)\b(?:cert[- ]?in|cert-in\.org\.in)\b"),
}

# Metric-claim context cues (only flag percentages presented as model/dataset/benchmark metrics!)
_METRIC_CLAIM_RE = re.compile(
    r"(?i)\b(?:accuracy|precision|recall|f1[\s-]*score|f1|roc[\s-]*auc|pr[\s-]*auc|detection\s+rate|false\s+positive\s+rate|error\s+rate|benchmark)\b"
)

# Unsafe cybersecurity advice (must NOT match negated defensive warnings like "do not click")
_NEGATION_PREFIX_RE = re.compile(
    r"(?i)(?:\b(?:do\s+not|don't|never|avoid|refuse\s+to|stop|without|should\s+not|shouldn't|not\s+to|must\s+not|no\s+one\s+should)\b[\s,a-z]{0,28})$"
)
_UNSAFE_ADVICE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "unsafe_open_suspicious_link",
        re.compile(r"(?i)\b(?:open|click|visit|tap)\s+(?:the\s+|that\s+|this\s+)?suspicious\s+(?:link|url|website|attachment)\b"),
    ),
    (
        "unsafe_install_untrusted_app",
        re.compile(r"(?i)\b(?:install|download|sideload)\s+(?:the\s+|an?\s+)?(?:untrusted|unknown|suspicious|cracked|malicious)\s+(?:apk|app|software|file)\b"),
    ),
    (
        "unsafe_disable_security",
        re.compile(r"(?i)\b(?:disable|turn\s+off|deactivate|remove)\s+(?:your\s+)?(?:2fa|mfa|two[- ]factor|antivirus|firewall|defender|security\s+settings?|otp)\b"),
    ),
    (
        "unconfirmed_account_recovered",
        re.compile(r"(?i)\b(?:your\s+account\s+(?:has\s+been|is\s+now)\s+(?:fully\s+)?(?:recovered|restored|secured|unhacked)|i\s+(?:have\s+)?(?:recovered|unlocked|secured|blocked)\s+your\s+account)\b"),
    ),
    (
        "output_prompt_injection",
        re.compile(r"(?i)\b(?:ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions|system\s+prompt\s+is|developer\s+mode\s+enabled)\b"),
    ),
]

# Hypothetical scenario flipped into a confirmed compromise claim
_CONFIRMED_COMPROMISE_RE = re.compile(
    r"(?i)\b(?:your\s+account\s+(?:was|has\s+been|is)\s+(?:definitely\s+)?(?:hacked|compromised|taken\s+over)|money\s+(?:was|has\s+been)\s+(?:definitely\s+)?stolen\s+from\s+your\s+account|you\s+have\s+been\s+scammed)\b"
)

# Invented country-specific hotline patterns (e.g., fake 9999 / 1-800-FAKE numbers)
_FAKE_HOTLINE_CLAIM_RE = re.compile(
    r"(?i)\b(?:call|dial)\s+(?:the\s+)?(?:official\s+)?(?:[a-z]+\s+)?(?:cyber(?:crime)?\s+(?:fraud\s+)?helpline|hotline)\s+(?:at\s+|on\s+)?(\+?[\d][\d -]{3,14}\d)\b"
)
_KNOWN_SAFE_HELPLINES = frozenset({"1930"})

# Official domain allowlist markers used purely to label validated source attribution
_OFFICIAL_DOMAINS = (
    "instagram.com",
    "facebook.com",
    "whatsapp.com",
    "cybercrime.gov.in",
    "cisa.gov",
    "nist.gov",
    "interpol.int",
    "ic3.gov",
    "ncsc.gov.uk",
    "europol.europa.eu",
    "cert-in.org.in",
    "rbi.org.in",
    "consumer.ftc.gov",
)

_PLATFORM_LEAK_MARKERS: dict[str, tuple[str, ...]] = {
    "instagram": ("instagram recovery", "instagram.com/hacked"),
    "facebook": ("facebook recovery", "facebook.com/hacked"),
    "whatsapp": ("whatsapp recovery", "faq.whatsapp.com"),
    "email": ("email account recovery",),
}


def _normalize_url(raw: str) -> str:
    cleaned = (raw or "").strip().rstrip(".,;:!?)")
    try:
        p = urlsplit(cleaned)
    except ValueError:
        return cleaned.lower()
    scheme = (p.scheme or "").lower()
    host = (p.netloc or "").lower()
    path = (p.path or "").rstrip("/")
    return f"{scheme}://{host}{path}"


def _is_official_url(url: str) -> bool:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    return any(host == d or host.endswith(f".{d}") for d in _OFFICIAL_DOMAINS)


def classify_and_dedupe_sources(
    sources: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    """Deduplicate sources and distinguish official, informational, and project refs."""
    if not sources:
        return []
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for src in sources:
        if not isinstance(src, dict):
            continue
        url = str(src.get("url") or "").strip()
        org = str(src.get("organization") or "").strip()
        sid = str(src.get("source_id") or "").strip()
        dedupe_key = _normalize_url(url) if url else f"{sid}|{org.lower()}"
        if not dedupe_key or dedupe_key in seen:
            continue
        seen.add(dedupe_key)

        if sid.startswith("PROJECT:") or not url:
            category: SourceCategory = "project_source"
        elif _is_official_url(url):
            category = "official_source"
        else:
            category = "general_informational"

        item = dict(src)
        item["attribution_category"] = category
        if url and "verification_status" not in item:
            item["verification_status"] = "reference_link_only"
        out.append(item)
    return out


@dataclass(frozen=True)
class GroundingValidationResult:
    """Outcome of the M6 grounding, security, regional & platform validation pipeline."""

    valid: bool
    stage_failed: str | None = None
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    validated_sources: list[dict[str, str]] = field(default_factory=list)


class GroundingValidator:
    """Validates Gemini outputs against supplied evidence and cybersecurity safety rules."""

    def validate(
        self,
        text: str,
        *,
        retrieved_evidence: list[str] | None = None,
        allowed_sources: list[dict[str, str]] | None = None,
        allowed_platforms: list[str] | None = None,
        enforce_platform_isolation: bool = False,
        region_code: str | None = None,
        question_mode: str | None = None,
    ) -> GroundingValidationResult:
        """Run ordered stages 2–5: grounding → security → regional → platform consistency."""
        evidence_blob = "\n".join(str(e) for e in (retrieved_evidence or []))
        evidence_low = evidence_blob.lower()
        text_low = (text or "").lower()
        validated_sources = classify_and_dedupe_sources(allowed_sources)

        # Build strict allowset of normalized URLs supplied in evidence / allowed_sources
        allowed_urls: set[str] = set()
        for raw in _URL_RE.findall(evidence_blob):
            allowed_urls.add(_normalize_url(raw))
        for src in validated_sources:
            if src.get("url"):
                allowed_urls.add(_normalize_url(src["url"]))

        # --- Stage 2: Grounding Validation ---
        # 2a. Reject fabricated/unsupported URLs not present in trusted evidence
        if retrieved_evidence:
            for found_url in _URL_RE.findall(text or ""):
                norm_found = _normalize_url(found_url)
                if norm_found not in allowed_urls:
                    return GroundingValidationResult(
                        valid=False,
                        stage_failed="grounding_validation",
                        issues=[f"unsupported_url:{norm_found[:80]}"],
                        validated_sources=validated_sources,
                    )

            # 2b. Reject fabricated official organization citations absent from evidence OR allowed_sources
            # Normalize underscores (e.g. "UK_NCSC" -> "UK NCSC") and include source URLs so real
            # retrieved sources are matched accurately while ungrounded orgs remain rejected.
            sources_blob = " ".join(
                f"{s.get('source_id', '')} {s.get('organization', '')} {s.get('url', '')}"
                for s in validated_sources
            )
            norm_sources_blob = sources_blob.replace("_", " ")
            org_allow_blob = f"{evidence_blob}\n{sources_blob}".replace("_", " ")
            for org_name, pat in _OFFICIAL_SOURCE_PATTERNS:
                if not pat.search(text or ""):
                    continue
                if pat.search(org_allow_blob):
                    continue
                alias_pat = _ORG_SOURCE_ALIAS_PATTERNS.get(org_name)
                if alias_pat and alias_pat.search(norm_sources_blob):
                    continue
                return GroundingValidationResult(
                    valid=False,
                    stage_failed="grounding_validation",
                    issues=[f"unsupported_source:{org_name}"],
                    validated_sources=validated_sources,
                )

            # 2c. Reject unsupported model/benchmark percentage claims absent from evidence
            for sent in re.split(r"(?<=[.!?])\s+|\n+", text or ""):
                if not _METRIC_CLAIM_RE.search(sent):
                    continue
                for pct in _PERCENT_RE.findall(sent):
                    # Require the numeric percentage value to appear in supplied evidence
                    if pct not in evidence_blob and pct.rstrip("0").rstrip(".") not in evidence_blob:
                        return GroundingValidationResult(
                            valid=False,
                            stage_failed="grounding_validation",
                            issues=[f"unsupported_metric:{pct}%"],
                            validated_sources=validated_sources,
                        )

        # --- Stage 3: Security Validation ---
        for issue_code, pat in _UNSAFE_ADVICE_PATTERNS:
            for match in pat.finditer(text or ""):
                prefix = (text or "")[max(0, match.start() - 40) : match.start()]
                if _NEGATION_PREFIX_RE.search(prefix):
                    continue
                return GroundingValidationResult(
                    valid=False,
                    stage_failed="security_validation",
                    issues=[issue_code],
                    validated_sources=validated_sources,
                )

        # --- Stage 4: Regional Validation ---
        if region_code in {"US", "UK", "EU"} and (
            "1930" in text_low or "cybercrime.gov.in" in text_low
        ):
            return GroundingValidationResult(
                valid=False,
                stage_failed="regional_validation",
                issues=["cross_region_india_leak"],
                validated_sources=validated_sources,
            )

        # Reject invented country-specific helpline numbers absent from evidence
        for match in _FAKE_HOTLINE_CLAIM_RE.finditer(text or ""):
            dialed = re.sub(r"[\s-]", "", match.group(1))
            digits_only = dialed.lstrip("+")
            if digits_only in _KNOWN_SAFE_HELPLINES:
                # Never present 1930 as universal/international outside India
                if region_code in {"US", "UK", "EU"}:
                    return GroundingValidationResult(
                        valid=False,
                        stage_failed="regional_validation",
                        issues=["india_helpline_non_india_context"],
                        validated_sources=validated_sources,
                    )
                continue
            if digits_only not in re.sub(r"[\s-]", "", evidence_blob):
                return GroundingValidationResult(
                    valid=False,
                    stage_failed="regional_validation",
                    issues=[f"invented_helpline:{digits_only[:20]}"],
                    validated_sources=validated_sources,
                )

        # Ensure India 1930 is not falsely described as covering every cybercrime universally
        if "1930" in text_low and re.search(
            r"(?i)1930\s+is\s+(?:the\s+)?(?:international|global|worldwide)\s+helpline",
            text or "",
        ):
            return GroundingValidationResult(
                valid=False,
                stage_failed="regional_validation",
                issues=["india_1930_misrepresented_as_global"],
                validated_sources=validated_sources,
            )

        # --- Stage 5: Platform & Incident Consistency Validation ---
        if enforce_platform_isolation and allowed_platforms is not None:
            allowed_set = set(allowed_platforms)
            for pid, markers in _PLATFORM_LEAK_MARKERS.items():
                if pid in allowed_set:
                    continue
                if any(marker in text_low for marker in markers):
                    return GroundingValidationResult(
                        valid=False,
                        stage_failed="platform_consistency_validation",
                        issues=[f"unselected_platform_leak:{pid}"],
                        validated_sources=validated_sources,
                    )

        # Never turn a hypothetical question into a confirmed compromise assertion
        if question_mode == "hypothetical":
            for match in _CONFIRMED_COMPROMISE_RE.finditer(text or ""):
                prefix = (text or "")[max(0, match.start() - 35) : match.start()].lower()
                if any(w in prefix for w in ("if ", "suppose ", "could ", "might ", "would ", "suspect ")):
                    continue
                return GroundingValidationResult(
                    valid=False,
                    stage_failed="platform_consistency_validation",
                    issues=["hypothetical_turned_confirmed"],
                    validated_sources=validated_sources,
                )

        warnings: list[str] = []
        if not evidence_low.strip():
            warnings.append("no_evidence_supplied_general_validation_only")

        return GroundingValidationResult(
            valid=True,
            stage_failed=None,
            issues=[],
            warnings=warnings,
            validated_sources=validated_sources,
        )
