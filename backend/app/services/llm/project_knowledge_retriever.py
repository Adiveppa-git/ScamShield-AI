"""Schema-validated ScamShield AI Project Knowledge RAG retriever (M4).

Loads the separate `backend/app/knowledge/scamshield_project/` domain (15 JSON
files), normalizes queries using existing `knowledge_retrieval` helpers, scores
entries with lightweight hybrid TF-IDF (word + char_wb) + keyword/example overlap,
deduplicates, enforces relevance thresholds, and preserves source references and
verification status (`verified_implemented`, `partially_implemented`,
`planned_or_not_implemented`, `unverified`).

Zero vector database, zero extra dependencies, zero circular imports.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sklearn.feature_extraction.text import TfidfVectorizer

from app.services.knowledge_retrieval import normalize_user_query, sanitize_kb_text

PROJECT_KNOWLEDGE_DIR = (
    Path(__file__).resolve().parents[2] / "knowledge" / "scamshield_project"
)

ProjectVerificationStatus = Literal[
    "verified_implemented",
    "partially_implemented",
    "planned_or_not_implemented",
    "unverified",
]

DEFAULT_PROJECT_MIN_SCORE = 0.22
DEFAULT_PROJECT_SECONDARY_RATIO = 0.55

_WORD_RE = re.compile(r"[a-z0-9_/.:-]+")
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
        "for", "from", "get", "how", "i", "in", "is", "it", "me", "my", "of",
        "on", "or", "should", "tell", "that", "the", "this", "to", "use", "used",
        "using", "what", "when", "where", "which", "who", "why", "with", "you",
        "your",
    }
)


class ProjectKnowledgeValidationError(ValueError):
    """Raised when the ScamShield project knowledge base fails schema validation."""


class ProjectKnowledgeEntry(BaseModel):
    """Single traceable factual entry describing ScamShield AI."""

    model_config = ConfigDict(extra="forbid")

    entry_id: str = Field(..., min_length=3)
    domain: str = Field(..., min_length=3)
    category: str = Field(..., min_length=2)
    title: str = Field(..., min_length=3)
    description: str = Field(..., min_length=5)
    keywords: list[str] = Field(..., min_length=1)
    question_examples: list[str] = Field(default_factory=list)
    answer: str = Field(..., min_length=10)
    source_refs: list[str] = Field(..., min_length=1)
    verification_status: ProjectVerificationStatus
    limitations: list[str] = Field(default_factory=list)

    @field_validator("entry_id", "domain", "category", "title", "description", "answer")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Required text field must not be empty.")
        return cleaned


class ProjectKnowledgeFile(BaseModel):
    """Top-level schema for each JSON file in `scamshield_project/`."""

    model_config = ConfigDict(extra="forbid")

    domain: str = Field(..., min_length=3)
    title: str = Field(..., min_length=3)
    entries: list[ProjectKnowledgeEntry] = Field(..., min_length=1)


@dataclass(frozen=True)
class ProjectRetrievalMatch:
    """Single ranked project-knowledge retrieval hit."""

    entry: ProjectKnowledgeEntry
    score: float
    confidence: Literal["high", "medium", "low"]
    matched_terms: list[str] = field(default_factory=list)
    signal_scores: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class ProjectRetrievalResult:
    """Bounded outcome returned by `ProjectKnowledgeRetriever.retrieve()`."""

    matches: list[ProjectRetrievalMatch]
    insufficient_evidence: bool
    elapsed_ms: float
    query_used: str
    has_unverified_only: bool = False


def _tokenize_content(text: str) -> set[str]:
    return {
        tok
        for tok in _WORD_RE.findall((text or "").lower())
        if len(tok) >= 2 and tok not in _STOPWORDS
    }


def load_project_knowledge(
    knowledge_dir: Path | None = None,
) -> tuple[list[ProjectKnowledgeEntry], list[str]]:
    """Load and strictly validate all project knowledge JSON files."""
    target_dir = knowledge_dir or PROJECT_KNOWLEDGE_DIR
    if not target_dir.is_dir():
        raise ProjectKnowledgeValidationError(
            f"Project knowledge directory not found: {target_dir}"
        )

    json_files = sorted(target_dir.glob("*.json"))
    if not json_files:
        raise ProjectKnowledgeValidationError(
            f"No JSON knowledge files found in: {target_dir}"
        )

    entries: list[ProjectKnowledgeEntry] = []
    domains: list[str] = []
    seen_ids: set[str] = set()
    seen_domains: set[str] = set()

    for path in json_files:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectKnowledgeValidationError(
                f"Failed to parse project knowledge file {path.name}: {exc}"
            ) from exc

        doc = ProjectKnowledgeFile.model_validate(raw)
        if doc.domain in seen_domains:
            raise ProjectKnowledgeValidationError(
                f"Duplicate project knowledge domain: {doc.domain!r}"
            )
        seen_domains.add(doc.domain)
        domains.append(doc.domain)

        for entry in doc.entries:
            if entry.entry_id in seen_ids:
                raise ProjectKnowledgeValidationError(
                    f"Duplicate project knowledge entry_id: {entry.entry_id!r}"
                )
            if entry.domain != doc.domain:
                raise ProjectKnowledgeValidationError(
                    f"Entry {entry.entry_id!r} domain {entry.domain!r} does not match file domain {doc.domain!r}"
                )
            seen_ids.add(entry.entry_id)
            entries.append(entry)

    return entries, domains


def _build_entry_document(entry: ProjectKnowledgeEntry) -> str:
    parts = [
        entry.title,
        entry.title,
        entry.category.replace("_", " "),
        entry.domain.replace("_", " "),
        entry.description,
        " ".join(entry.keywords),
        " ".join(entry.keywords),
        " ".join(entry.question_examples),
        entry.answer,
    ]
    return sanitize_kb_text(" ".join(parts)).lower()


class ProjectKnowledgeRetriever:
    """Hybrid lexical retriever for ScamShield AI application knowledge (M4)."""

    def __init__(
        self,
        entries: list[ProjectKnowledgeEntry],
        domains: list[str],
        *,
        min_score: float = DEFAULT_PROJECT_MIN_SCORE,
        secondary_ratio: float = DEFAULT_PROJECT_SECONDARY_RATIO,
    ) -> None:
        self.entries = list(entries)
        self.domains = list(domains)
        self.min_score = float(min_score)
        self.secondary_ratio = float(secondary_ratio)

        corpus = [_build_entry_document(e) for e in self.entries]
        self._word_vec = TfidfVectorizer(
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=1,
            stop_words="english",
        )
        self._char_vec = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            sublinear_tf=True,
            min_df=1,
        )
        self._word_matrix = self._word_vec.fit_transform(corpus)
        self._char_matrix = self._char_vec.fit_transform(corpus)

        self._entry_keywords = [
            [k.strip().lower() for k in e.keywords if k.strip()]
            for e in self.entries
        ]
        self._entry_tokens = [
            _tokenize_content(
                " ".join([e.title, e.description, " ".join(e.keywords), " ".join(e.question_examples)])
            )
            for e in self.entries
        ]
        self._example_tokens = [
            [_tokenize_content(q) for q in e.question_examples if q.strip()]
            for e in self.entries
        ]

    def _confidence_for(self, score: float) -> Literal["high", "medium", "low"]:
        if score >= 0.45:
            return "high"
        if score >= 0.30:
            return "medium"
        return "low"

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = 3,
        min_score: float | None = None,
    ) -> ProjectRetrievalResult:
        """Retrieve ranked, deduplicated project knowledge entries for a query."""
        t0 = time.perf_counter()
        normalized = normalize_user_query(query or "")
        # Normalize common British/American spelling variants for retrieval consistency
        normalized = normalized.replace("analyse", "analyze").replace("analyser", "analyzer")
        normalized = normalized.replace("organisation", "organization").replace("colour", "color")
        if not normalized:
            return ProjectRetrievalResult(
                matches=[],
                insufficient_evidence=True,
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                query_used="",
            )

        q_tokens = _tokenize_content(normalized)
        q_word = self._word_vec.transform([normalized])
        q_char = self._char_vec.transform([normalized])

        word_scores = np.asarray((self._word_matrix @ q_word.T).todense()).ravel()
        char_scores = np.asarray((self._char_matrix @ q_char.T).todense()).ravel()

        threshold = self.min_score if min_score is None else float(min_score)
        scored: list[ProjectRetrievalMatch] = []

        for idx, entry in enumerate(self.entries):
            w = float(word_scores[idx])
            c = float(char_scores[idx])

            # Keyword phrase hits (bounded contribution)
            kw_hits: list[str] = []
            for kw in self._entry_keywords[idx]:
                if len(kw) >= 3 and re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", normalized):
                    kw_hits.append(kw)
            kw_score = min(1.0, len(kw_hits) * 0.25)

            # Question-example token Jaccard / overlap
            best_ex = 0.0
            if q_tokens:
                for ex_toks in self._example_tokens[idx]:
                    if not ex_toks:
                        continue
                    overlap = len(q_tokens & ex_toks) / max(len(q_tokens), len(ex_toks), 1)
                    if overlap > best_ex:
                        best_ex = overlap

            # Token overlap against entry metadata
            tok_overlap = 0.0
            if q_tokens:
                tok_overlap = len(q_tokens & self._entry_tokens[idx]) / max(len(q_tokens), 1)

            combined = (
                0.38 * w
                + 0.18 * c
                + 0.22 * kw_score
                + 0.14 * best_ex
                + 0.08 * tok_overlap
            )
            if combined < threshold:
                continue

            matched = sorted(set(kw_hits) | (q_tokens & self._entry_tokens[idx]))[:8]
            scored.append(
                ProjectRetrievalMatch(
                    entry=entry,
                    score=round(min(combined, 1.0), 4),
                    confidence=self._confidence_for(combined),
                    matched_terms=matched,
                    signal_scores={
                        "word_tfidf": round(w, 4),
                        "char_tfidf": round(c, 4),
                        "keyword": round(kw_score, 4),
                        "example": round(best_ex, 4),
                        "token_overlap": round(tok_overlap, 4),
                    },
                )
            )

        scored.sort(key=lambda m: (m.score, m.signal_scores.get("keyword", 0.0)), reverse=True)

        # Deduplicate by entry_id and apply secondary relevance gap ratio
        selected: list[ProjectRetrievalMatch] = []
        seen_ids: set[str] = set()
        if scored:
            top_score = scored[0].score
            sec_floor = max(threshold, top_score * self.secondary_ratio)
            for match in scored:
                if match.entry.entry_id in seen_ids:
                    continue
                if selected and match.score < sec_floor:
                    continue
                selected.append(match)
                seen_ids.add(match.entry.entry_id)
                if len(selected) >= max(1, int(top_k)):
                    break

        unverified_only = bool(selected) and all(
            m.entry.verification_status in {"unverified", "planned_or_not_implemented"}
            for m in selected
        )
        elapsed = round((time.perf_counter() - t0) * 1000.0, 3)
        return ProjectRetrievalResult(
            matches=selected,
            insufficient_evidence=not bool(selected),
            elapsed_ms=elapsed,
            query_used=normalized,
            has_unverified_only=unverified_only,
        )

    def coverage_summary(self) -> dict[str, object]:
        """Return compact validation/coverage stats for tests and diagnostics."""
        by_status: dict[str, int] = {}
        for entry in self.entries:
            by_status[entry.verification_status] = by_status.get(entry.verification_status, 0) + 1
        return {
            "domain_count": len(self.domains),
            "entry_count": len(self.entries),
            "domains": list(self.domains),
            "by_verification_status": by_status,
        }


@lru_cache(maxsize=1)
def get_project_retriever() -> ProjectKnowledgeRetriever:
    """Return cached singleton `ProjectKnowledgeRetriever`."""
    entries, domains = load_project_knowledge()
    return ProjectKnowledgeRetriever(entries=entries, domains=domains)
