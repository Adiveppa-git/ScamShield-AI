"""Lightweight general-technology, CS, and focused cybersecurity-concept retriever.

Covers AI/ML/DL, operating systems, APIs, internet fundamentals, cloud computing,
Excel macros, programming/CS basics, digital literacy, and concise cybersecurity
comparison/how-to answers WITHOUT altering the 42-category / 171-subcategory
`cyber_fraud/` KB or adding heavy dependencies.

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

GENERAL_KB_PATH = (
    Path(__file__).resolve().parents[2]
    / "knowledge"
    / "general_technology"
    / "general_knowledge.json"
)


class GeneralSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    heading: str = Field(..., min_length=2)
    items: list[str] = Field(..., min_length=1)


class GeneralKnowledgeEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entry_id: str = Field(..., min_length=3)
    category: str = Field(..., min_length=2)
    format_type: str = Field(..., pattern=r"^(definition|comparison|how_to)$")
    title: str = Field(..., min_length=3)
    keywords: list[str] = Field(..., min_length=1)
    question_examples: list[str] = Field(default_factory=list)
    summary: str = Field(..., min_length=10)
    sections: list[GeneralSection] = Field(..., min_length=1)
    takeaway: str = Field(..., min_length=5)


class GeneralKnowledgeFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str
    domain: str
    source_disclaimer: str
    entries: list[GeneralKnowledgeEntry] = Field(..., min_length=1)


@dataclass(frozen=True)
class GeneralKnowledgeMatch:
    entry: GeneralKnowledgeEntry
    score: float


def load_general_knowledge(path: Path | None = None) -> list[GeneralKnowledgeEntry]:
    target = path or GENERAL_KB_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    doc = GeneralKnowledgeFile.model_validate(data)
    return list(doc.entries)


class GeneralKnowledgeRetriever:
    """TF-IDF + phrase/keyword retriever for general tech & focused conceptual questions."""

    def __init__(self, entries: list[GeneralKnowledgeEntry]) -> None:
        self.entries = list(entries)
        corpus = [
            sanitize_kb_text(
                " ".join(
                    [
                        e.title,
                        e.title,
                        " ".join(e.keywords),
                        " ".join(e.question_examples),
                        e.summary,
                    ]
                )
            ).lower()
            for e in self.entries
        ]
        self._vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
        self._mat = self._vec.fit_transform(corpus)
        self._kw = [[k.lower() for k in e.keywords] for e in self.entries]

    def retrieve(self, query: str, *, min_score: float = 0.28) -> GeneralKnowledgeMatch | None:
        norm = normalize_user_query(query or "").lower().strip()
        if not norm:
            return None
        q_vec = self._vec.transform([norm])
        scores = np.asarray((self._mat @ q_vec.T).todense()).ravel()
        best: GeneralKnowledgeMatch | None = None
        for idx, entry in enumerate(self.entries):
            kw_hits = 0
            phrase_hit = False
            for kw in self._kw[idx]:
                if len(kw) < 2:
                    continue
                if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", norm):
                    kw_hits += 1
                    if " " in kw:
                        phrase_hit = True
            kw_bonus = min(0.60, kw_hits * 0.28 + (0.15 if phrase_hit else 0.0))
            combined = 0.50 * float(scores[idx]) + kw_bonus
            if combined >= min_score and (best is None or combined > best.score):
                best = GeneralKnowledgeMatch(entry=entry, score=round(min(combined, 1.0), 4))
        return best


def format_general_knowledge_reply(match: GeneralKnowledgeMatch) -> str:
    """Format answer using the entry's natural structure (comparison / definition / how_to)."""
    e = match.entry
    badge = {
        "comparison": "Comparison",
        "definition": "Explanation",
        "how_to": "Practical Guide",
    }.get(e.format_type, "Overview")
    parts = [f"**{e.title}** _({badge})_\n\n{e.summary}"]
    for sec in e.sections:
        lines = "\n".join(f"- {item}" if not item.startswith(("1.", "2.", "3.", "4.", "5.", "6.")) else item for item in sec.items)
        parts.append(f"{sec.heading}\n{lines}")
    parts.append(f"**Key takeaway:** {e.takeaway}")
    return "\n\n".join(parts)


@lru_cache(maxsize=1)
def get_general_knowledge_retriever() -> GeneralKnowledgeRetriever:
    return GeneralKnowledgeRetriever(load_general_knowledge())
