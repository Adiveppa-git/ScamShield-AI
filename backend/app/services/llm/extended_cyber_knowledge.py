"""Schema-validated Extended Cybersecurity Knowledge Base & Hybrid Retriever.

Covers 11 domains (A-K) without modifying or duplicating the existing
42-category / 171-subcategory `cyber_fraud/` KB or its benchmark baseline:
    A. Account Security
    B. Banking and Payment Security (incl. App-Lock PIN vs Screen-Lock PIN vs UPI PIN vs OTP)
    C. Email and Messaging Security
    D. Mobile Security
    E. Computer Security
    F. Social Media Security
    G. Network Security
    H. Web and Application Security
    I. Privacy and Data Protection
    J. Emerging Cyber Threats
    K. Cybersecurity Fundamentals

Zero circular imports (never imports `assistant_service.py`).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sklearn.feature_extraction.text import TfidfVectorizer

from app.services.knowledge_retrieval import normalize_user_query, sanitize_kb_text

EXTENDED_KB_DIR = (
    Path(__file__).resolve().parents[2]
    / "knowledge"
    / "cybersecurity_extended"
)

_ALLOWED_DOMAINS = frozenset({"A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K"})
_REVIEW_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ReportingInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    global_info: str = Field(..., alias="global", min_length=10)
    india: str = Field(..., min_length=10)


class ExtendedCyberEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    topic_id: str = Field(..., min_length=5, pattern=r"^ext_[a-z0-9_]+$")
    domain: str = Field(..., min_length=1, max_length=1)
    category: str = Field(..., min_length=3)
    subcategory: str = Field(..., min_length=3)
    title: str = Field(..., min_length=3)
    keywords: list[str] = Field(..., min_length=1)
    question_examples: list[str] = Field(..., min_length=1)
    definition: str = Field(..., min_length=15)
    how_it_works: str = Field(..., min_length=15)
    real_world_example: str = Field(..., min_length=15)
    warning_signs: list[str] = Field(..., min_length=1)
    prevention_steps: list[str] = Field(..., min_length=1)
    immediate_response: list[str] = Field(..., min_length=1)
    recovery_guidance: list[str] = Field(..., min_length=1)
    reporting_information: ReportingInfo
    common_misconceptions: list[str] = Field(..., min_length=1)
    safety_limitations: str = Field(..., min_length=10)
    source_urls: list[str] = Field(..., min_length=1)
    review_date: str = Field(..., min_length=10)

    @field_validator("domain")
    @classmethod
    def validate_domain(cls, value: str) -> str:
        if value not in _ALLOWED_DOMAINS:
            raise ValueError(f"Invalid domain code: {value!r}")
        return value

    @field_validator("source_urls")
    @classmethod
    def validate_https_urls(cls, urls: list[str]) -> list[str]:
        for url in urls:
            if not url.startswith("https://"):
                raise ValueError(f"Source URL must use HTTPS: {url!r}")
        return urls

    @field_validator("review_date")
    @classmethod
    def validate_review_date(cls, value: str) -> str:
        if not _REVIEW_DATE_RE.match(value):
            raise ValueError(f"review_date must be YYYY-MM-DD: {value!r}")
        return value


class ExtendedCyberFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str
    domain: str
    domain_name: str
    review_date: str
    entries: list[ExtendedCyberEntry] = Field(..., min_length=1)


@dataclass(frozen=True)
class ExtendedCyberMatch:
    entry: ExtendedCyberEntry
    score: float
    word_score: float
    char_score: float
    keyword_hits: int


def load_extended_cyber_knowledge(kb_dir: Path | None = None) -> list[ExtendedCyberEntry]:
    """Load and strictly validate all extended cybersecurity JSON files."""
    target_dir = kb_dir or EXTENDED_KB_DIR
    if not target_dir.exists():
        return []
    entries: list[ExtendedCyberEntry] = []
    seen_ids: set[str] = set()
    for path in sorted(target_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        parsed = ExtendedCyberFile.model_validate(payload)
        for entry in parsed.entries:
            if entry.topic_id in seen_ids:
                raise ValueError(f"Duplicate topic_id in extended KB: {entry.topic_id}")
            seen_ids.add(entry.topic_id)
            entries.append(entry)
    return entries


# Informal & misspelling normalization bridges applied before vectorization/matching
_INFORMAL_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bphising\b|\bfishing\b|\bphishng\b"), "phishing"),
    (re.compile(r"\bransomwear\b|\bransomeware\b|\bransmwre\b"), "ransomware"),
    (re.compile(r"\bmalwar\b|\bmalwre\b"), "malware"),
    (re.compile(r"\bkeyloger\b|\bkeyloggr\b"), "keylogger"),
    (re.compile(r"\brootkt\b|\brootkits\b"), "rootkit"),
    (re.compile(r"\bcyberbulying\b|\bcyberbuly\b|\bcyber\s+bullying\b"), "cyberbullying"),
    (re.compile(r"\bstalkerwar\b|\bstalkrware\b"), "stalkerware"),
    (re.compile(r"\bspoofig\b|\bspoofng\b"), "spoofing"),
    (re.compile(r"\bfirewal\b|\bfirwall\b"), "firewall"),
    (re.compile(r"\bencription\b|\bencryptn\b"), "encryption"),
    (re.compile(r"\bauthentiction\b|\bauthentcatn\b"), "authentication"),
    (re.compile(r"\bpentesting\b|\bpen\s+testing\b|\bpenetest\b"), "penetration testing"),
    (re.compile(r"\bsqli\b|\bsql\s+injecton\b"), "sql injection"),
    (re.compile(r"\bzeroday\b|\b0[\s-]?day\b|\bzero[\s-]day\b"), "zero day"),
    (re.compile(r"\bsupply[\s-]chain\b"), "supply chain"),
    (re.compile(r"\bapp[\s-]?lock\b"), "app lock"),
    (re.compile(r"\bscreen[\s-]?lock\b"), "screen lock"),
    (re.compile(r"\baadhar\b"), "aadhaar"),
    (re.compile(r"\bwhatsap\b"), "whatsapp"),
    (re.compile(r"\binstagrm\b|\binsta\b"), "instagram"),
    (re.compile(r"\bfacebok\b"), "facebook"),
    (re.compile(r"\bsuspicous\b|\bsuspicius\b"), "suspicious"),
    (re.compile(r"\bpasword\b|\bpasswrd\b|\bpwd\b"), "password"),
    (re.compile(r"\bscamer\b|\bscammr\b"), "scammer"),
    (re.compile(r"\bquishing\b"), "qr phishing"),
    (re.compile(r"\bmitm\b"), "man in the middle"),
    (re.compile(r"\bcertifict\b|\bcertificat\b"), "certificate"),
    (re.compile(r"\bbrech\b"), "breach"),
    (re.compile(r"\bdoxing\b"), "doxxing"),
    (re.compile(r"\badress\b"), "address"),
)


def _normalize_for_extended_search(text: str) -> str:
    norm = normalize_user_query(text or "").lower().strip()
    norm = re.sub(r"[-_/]+", " ", norm)
    for pat, repl in _INFORMAL_REPLACEMENTS:
        norm = pat.sub(repl, norm)
    return re.sub(r"\s+", " ", norm).strip()


class ExtendedCyberRetriever:
    """Hybrid word TF-IDF + char n-gram TF-IDF + phrase/keyword retriever."""

    def __init__(self, entries: list[ExtendedCyberEntry]) -> None:
        self.entries = list(entries)
        corpus = [
            _normalize_for_extended_search(
                sanitize_kb_text(
                    " ".join(
                        [
                            e.title,
                            e.title,
                            e.subcategory,
                            e.category,
                            " ".join(e.keywords),
                            " ".join(e.question_examples),
                            e.definition,
                        ]
                    )
                )
            )
            for e in self.entries
        ]
        self._word_vec = TfidfVectorizer(
            ngram_range=(1, 2), sublinear_tf=True, stop_words="english"
        )
        self._char_vec = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True
        )
        self._word_mat = self._word_vec.fit_transform(corpus) if corpus else None
        self._char_mat = self._char_vec.fit_transform(corpus) if corpus else None
        self._keywords = [
            [_normalize_for_extended_search(k) for k in e.keywords]
            for e in self.entries
        ]

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = 3,
        min_score: float = 0.34,
    ) -> list[ExtendedCyberMatch]:
        if not self.entries or self._word_mat is None or self._char_mat is None:
            return []
        norm = _normalize_for_extended_search(query)
        if not norm:
            return []
        w_scores = np.asarray((self._word_mat @ self._word_vec.transform([norm]).T).todense()).ravel()
        c_scores = np.asarray((self._char_mat @ self._char_vec.transform([norm]).T).todense()).ravel()
        matches: list[ExtendedCyberMatch] = []
        for idx, entry in enumerate(self.entries):
            kw_hits = 0
            phrase_hit = False
            for kw in self._keywords[idx]:
                if len(kw) < 3:
                    continue
                if re.search(rf"(?<![a-z0-9]){re.escape(kw)}s?(?![a-z0-9])", norm):
                    kw_hits += 1
                    if " " in kw:
                        phrase_hit = True
            kw_bonus = min(0.55, kw_hits * 0.25 + (0.14 if phrase_hit else 0.0))
            w_s = float(w_scores[idx])
            c_s = float(c_scores[idx])
            combined = min(1.0, 0.42 * w_s + 0.24 * c_s + kw_bonus)
            if combined >= min_score:
                matches.append(
                    ExtendedCyberMatch(
                        entry=entry,
                        score=round(combined, 4),
                        word_score=round(w_s, 4),
                        char_score=round(c_s, 4),
                        keyword_hits=kw_hits,
                    )
                )
        matches.sort(key=lambda m: m.score, reverse=True)
        return matches[:top_k]

    def retrieve_best(
        self,
        query: str,
        *,
        min_score: float = 0.34,
    ) -> ExtendedCyberMatch | None:
        hits = self.retrieve(query, top_k=1, min_score=min_score)
        return hits[0] if hits else None


def format_extended_cyber_reply(
    match: ExtendedCyberMatch,
    *,
    is_incident: bool = False,
    include_india: bool = False,
) -> tuple[str, list[dict[str, str]]]:
    """Render concise, evidence-grounded reply with official HTTPS source attribution."""
    e = match.entry
    mode_label = "Incident Guidance" if is_incident else "Educational Overview"
    parts: list[str] = [
        f"**{e.title}** _({e.category} · {mode_label})_\n\n"
        f"**Direct answer**\n{e.definition}",
        f"**How it works**\n{e.how_it_works}",
    ]
    if is_incident:
        parts.append(
            "**Immediate steps**\n"
            + "\n".join(f"{i}. {s}" for i, s in enumerate(e.immediate_response, 1))
        )
        parts.append(
            "**Recovery guidance**\n"
            + "\n".join(f"- {s}" for s in e.recovery_guidance)
        )
        parts.append(
            "**Warning signs to verify**\n"
            + "\n".join(f"- {s}" for s in e.warning_signs[:4])
        )
    else:
        parts.append(f"**Example**\n{e.real_world_example}")
        parts.append(
            "**Warning signs**\n"
            + "\n".join(f"- {s}" for s in e.warning_signs)
        )
        parts.append(
            "**How to protect yourself**\n"
            + "\n".join(f"{i}. {s}" for i, s in enumerate(e.prevention_steps, 1))
        )
        parts.append(
            "**If affected**\n"
            + "\n".join(f"- {s}" for s in e.immediate_response[:3])
        )

    parts.append(
        "**Common misconceptions**\n"
        + "\n".join(f"- {s}" for s in e.common_misconceptions)
    )

    rep_text = e.reporting_information.india if include_india else e.reporting_information.global_info
    parts.append(f"**Reporting**\n{rep_text}")

    src_lines = "\n".join(f"- {u}" for u in e.source_urls[:4])
    parts.append(
        f"**Safety note:** {e.safety_limitations}\n\n"
        f"**Sources** _(reviewed {e.review_date})_\n{src_lines}"
    )

    source_dicts: list[dict[str, str]] = [
        {
            "source_id": f"EXT:{e.topic_id}:{i}",
            "organization": url.replace("https://", "").replace("www.", "").strip("/"),
            "url": url,
            "scope": "India" if any(h in url for h in ("cybercrime.gov.in", "rbi.org.in", "npci.org.in", "cert-in.org.in")) else "Global",
            "last_reviewed": e.review_date,
            "source_type": "official_guidance",
            "verification_status": "verified_https_link",
        }
        for i, url in enumerate(e.source_urls[:4])
    ]
    return "\n\n".join(parts), source_dicts


def get_extended_kb_coverage() -> dict[str, Any]:
    entries = load_extended_cyber_knowledge()
    by_domain: dict[str, int] = {}
    for entry in entries:
        by_domain[entry.domain] = by_domain.get(entry.domain, 0) + 1
    return {
        "total_entries": len(entries),
        "domains_covered": len(by_domain),
        "entries_by_domain": dict(sorted(by_domain.items())),
        "review_dates": sorted({e.review_date for e in entries}),
    }


@lru_cache(maxsize=1)
def get_extended_cyber_retriever() -> ExtendedCyberRetriever:
    return ExtendedCyberRetriever(load_extended_cyber_knowledge())
