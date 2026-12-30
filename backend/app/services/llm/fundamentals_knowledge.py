"""Schema-validated Cybersecurity Fundamentals knowledge retriever.

Extends assistant educational coverage (HTTPS/TLS, AuthN vs AuthZ, Passwords,
MFA, Encryption, Privacy/Digital Footprint, Social Engineering, Browser/Device
Hygiene, Secure Payments/Org Security) WITHOUT altering the 42-category /
171-subcategory `cyber_fraud/` knowledge base or its benchmark baseline.

Zero circular imports (never imports `assistant_service.py`).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from sklearn.feature_extraction.text import TfidfVectorizer

from app.services.knowledge_retrieval import normalize_user_query, sanitize_kb_text

FUNDAMENTALS_PATH = (
    Path(__file__).resolve().parents[2]
    / "knowledge"
    / "cybersecurity_fundamentals"
    / "fundamentals.json"
)


class FundamentalsEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entry_id: str = Field(..., min_length=3)
    category: str = Field(..., min_length=2)
    title: str = Field(..., min_length=3)
    keywords: list[str] = Field(..., min_length=1)
    question_examples: list[str] = Field(default_factory=list)
    summary: str = Field(..., min_length=10)
    key_points: list[str] = Field(..., min_length=1)
    source_refs: list[str] = Field(..., min_length=1)
    verification_status: str = "general_recommendation"


class FundamentalsFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str
    domain: str
    source_disclaimer: str
    entries: list[FundamentalsEntry] = Field(..., min_length=1)


@dataclass(frozen=True)
class FundamentalsMatch:
    entry: FundamentalsEntry
    score: float


def load_fundamentals(path: Path | None = None) -> list[FundamentalsEntry]:
    target = path or FUNDAMENTALS_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    doc = FundamentalsFile.model_validate(data)
    return list(doc.entries)


class FundamentalsRetriever:
    """Lightweight TF-IDF + keyword retriever for cybersecurity fundamentals."""

    def __init__(self, entries: list[FundamentalsEntry]) -> None:
        self.entries = list(entries)
        corpus = [
            sanitize_kb_text(
                " ".join([e.title, e.title, " ".join(e.keywords), " ".join(e.question_examples), e.summary])
            ).lower()
            for e in self.entries
        ]
        self._vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
        self._mat = self._vec.fit_transform(corpus)
        self._kw = [[k.lower() for k in e.keywords] for e in self.entries]

    def retrieve(self, query: str, *, min_score: float = 0.28) -> FundamentalsMatch | None:
        norm = normalize_user_query(query or "").lower()
        if not norm:
            return None
        q_vec = self._vec.transform([norm])
        scores = np.asarray((self._mat @ q_vec.T).todense()).ravel()
        best: FundamentalsMatch | None = None
        for idx, entry in enumerate(self.entries):
            kw_hits = sum(
                1
                for kw in self._kw[idx]
                if len(kw) >= 3 and re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", norm)
            )
            combined = 0.55 * float(scores[idx]) + min(0.45, kw_hits * 0.22)
            if combined >= min_score and (best is None or combined > best.score):
                best = FundamentalsMatch(entry=entry, score=round(min(combined, 1.0), 4))
        return best


def format_fundamentals_reply(match: FundamentalsMatch) -> tuple[str, list[dict[str, str]]]:
    e = match.entry
    pts = "\n".join(f"- {pt}" for pt in e.key_points)
    refs = ", ".join(e.source_refs)
    reply = (
        f"**{e.title}** _(Educational Overview · General Guidance)_\n\n"
        f"Direct answer\n{e.summary}\n\n"
        f"Key points\n{pts}\n\n"
        f"_Sources (general recommendations): {refs}._"
    )
    source_dicts = [
        {
            "source_id": f"FUND:{e.entry_id}:{i}",
            "organization": ref,
            "url": "",
            "verification_status": "general_recommendation",
            "attribution_category": "general_informational",
        }
        for i, ref in enumerate(e.source_refs)
    ]
    return reply, source_dicts


@lru_cache(maxsize=1)
def get_fundamentals_retriever() -> FundamentalsRetriever:
    return FundamentalsRetriever(load_fundamentals())
