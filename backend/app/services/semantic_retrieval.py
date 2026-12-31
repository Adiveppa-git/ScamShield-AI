"""Dense semantic retrieval & RRF-based hybrid search service (Milestone 10, Task 10.10).

Integrates Task 10.6 dense embeddings (`BAAI/bge-small-en-v1.5`, ONNX CPU, 384-dim)
and Task 10.8–10.9 persistent Qdrant local vector storage (`scamshield_knowledge_base`)
with ScamShield AI's existing lexical RAG utilities (`knowledge_retrieval.py`).

Design invariants:
    - Reuses `normalize_user_query`, `expand_query_synonyms`, `_tokenize`,
      `sanitize_kb_text`, `RetrievalConfig.rrf_k`, and `is_retrieval_domain_coherent`
      from `app.services.knowledge_retrieval` (zero duplicate NLP/OOD logic).
    - Uses `qdrant-client`'s modern `query_points()` API (`1.20.1+`).
    - Supports strictly allowlisted metadata filters (`SemanticSearchFilters`,
      `extra="forbid"`) — never exposes arbitrary Qdrant filter expressions.
    - Deduplicates hybrid results strictly by stable `chunk_id`.
    - Dense similarity alone NEVER bypasses OOD rejection (calibrated against real
      `bge-small-en-v1.5` background similarity on unrelated queries).
    - Explicit degraded fallback: if Qdrant or the embedding model fails, falls back
      to lexical-only with `degraded_mode=True` and `retrieval_mode="lexical_fallback"`.
      Never claims `"hybrid"` when only lexical succeeded.
    - Does NOT modify existing `get_retriever()` default lexical behavior.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Sequence
from functools import lru_cache
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator
from qdrant_client.models import FieldCondition, Filter, MatchValue
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from app.core.config import Settings, get_settings
from app.services.embedding_service import (
    EmbeddingError,
    EmbeddingService,
    EmbeddingValidationError,
    get_embedding_service,
)
from app.services.knowledge_retrieval import (
    CyberFraudRetriever,
    RetrievalConfig,
    RetrievalMatch,
    _STOP_WORDS,
    _tokenize,
    expand_query_synonyms,
    get_retriever,
    is_retrieval_domain_coherent,
    normalize_user_query,
    sanitize_kb_text,
)
from app.services.vector_store_service import (
    VectorStoreConfigError,
    VectorStoreError,
    VectorStoreService,
    get_vector_store_service,
)

logger = logging.getLogger("scamshield_ai.semantic_retrieval")

MAX_QUERY_LENGTH = 2000
MAX_TOP_K = 50
DEFAULT_MIN_PROTOCOL_SCORE = 0.68
DEFAULT_HYBRID_DENSE_ONLY_FLOOR = 0.68
DEFAULT_LEXICAL_TFIDF_FLOOR = 0.08
DEFAULT_LEXICAL_BM25_FLOOR = 2.5
DEFAULT_RRF_K = RetrievalConfig().rrf_k  # Reuse existing 60

RetrievalMode = Literal["hybrid", "dense", "lexical"]
EffectiveRetrievalMode = Literal["hybrid", "dense_only", "lexical_only", "lexical_fallback"]


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class SemanticRetrievalError(Exception):
    """Base error raised by semantic or hybrid retrieval."""


class SemanticRetrievalValidationError(SemanticRetrievalError):
    """Raised when a query, top_k, or filter value is invalid."""


# ---------------------------------------------------------------------------
# Allowlisted Metadata Filter & Result Schemas
# ---------------------------------------------------------------------------

class SemanticSearchFilters(BaseModel):
    """Strictly allowlisted metadata filters mapped to Qdrant payload conditions."""

    model_config = ConfigDict(extra="forbid")

    file_type: str | None = Field(default=None, max_length=16)
    source_id: str | None = Field(default=None, max_length=64)
    document_id: str | None = Field(default=None, max_length=128)
    section: str | None = Field(default=None, max_length=256)
    title: str | None = Field(default=None, max_length=256)
    embedding_model_revision: str | None = Field(default=None, max_length=128)
    kb_domain: str | None = Field(default=None, max_length=64)
    category_id: str | None = Field(default=None, max_length=128)
    subcategory_id: str | None = Field(default=None, max_length=128)
    severity: str | None = Field(default=None, max_length=32)
    region: str | None = Field(default=None, max_length=64)

    @field_validator("*", mode="before")
    @classmethod
    def _strip_optional_strings(cls, value: Any) -> Any:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Filter values must be strings.")
        cleaned = value.strip()
        if "\x00" in cleaned:
            raise ValueError("Filter value contains invalid null characters.")
        return cleaned or None

    def to_applied_dict(self) -> dict[str, str]:
        return {k: v for k, v in self.model_dump().items() if v is not None}


_TOP_LEVEL_FILTER_MAP: dict[str, str] = {
    "file_type": "file_type",
    "source_id": "source_id",
    "document_id": "document_id",
    "section": "section",
    "title": "title",
    "embedding_model_revision": "embedding_model_revision",
}
_NESTED_FILTER_MAP: dict[str, str] = {
    "kb_domain": "metadata.kb_domain",
    "category_id": "metadata.category_id",
    "subcategory_id": "metadata.subcategory_id",
    "severity": "metadata.severity",
    "region": "metadata.regions",
}


def build_qdrant_filter(filters: SemanticSearchFilters | None) -> Filter | None:
    """Convert allowlisted `SemanticSearchFilters` into a safe Qdrant `Filter`."""
    if filters is None:
        return None
    conditions: list[FieldCondition] = []
    for field_name, payload_key in _TOP_LEVEL_FILTER_MAP.items():
        val = getattr(filters, field_name)
        if val is not None:
            conditions.append(FieldCondition(key=payload_key, match=MatchValue(value=val)))
    for field_name, payload_key in _NESTED_FILTER_MAP.items():
        val = getattr(filters, field_name)
        if val is not None:
            conditions.append(FieldCondition(key=payload_key, match=MatchValue(value=val)))
    return Filter(must=conditions) if conditions else None


def _matches_payload_filters(payload: dict[str, Any], filters: SemanticSearchFilters | None) -> bool:
    """Apply the exact same allowlisted filters in-memory (for lexical/fallback parity)."""
    if filters is None:
        return True
    for field_name, payload_key in _TOP_LEVEL_FILTER_MAP.items():
        expected = getattr(filters, field_name)
        if expected is not None and payload.get(payload_key) != expected:
            return False
    meta = payload.get("metadata") or {}
    if not isinstance(meta, dict):
        meta = {}
    for field_name in ("kb_domain", "category_id", "subcategory_id", "severity"):
        expected = getattr(filters, field_name)
        if expected is not None and meta.get(field_name) != expected:
            return False
    if filters.region is not None:
        regions = meta.get("regions") or []
        if isinstance(regions, list):
            if filters.region not in regions:
                return False
        elif regions != filters.region:
            return False
    return True


class SemanticChunkHit(BaseModel):
    """Single dense Qdrant retrieval hit with full source attribution & metadata."""

    model_config = ConfigDict(extra="forbid")

    point_id: str
    chunk_id: str
    document_id: str
    source_id: str
    source_reference: str
    filename: str
    file_type: str
    title: str
    section: str
    heading_path: list[str] = Field(default_factory=list)
    page_start: int | None = None
    page_end: int | None = None
    chunk_index: int
    total_chunks: int
    chunk_text: str
    content_hash: str
    similarity_score: float
    embedding_model_name: str
    embedding_model_revision: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class SemanticSearchResult(BaseModel):
    """Structured result returned by `QdrantSemanticRetriever.search()`."""

    model_config = ConfigDict(extra="forbid")

    hits: list[SemanticChunkHit] = Field(default_factory=list)
    query_used: str
    elapsed_ms: float
    embed_ms: float
    search_ms: float
    filters_applied: dict[str, str] = Field(default_factory=dict)
    model_name: str
    model_revision: str
    collection_name: str
    insufficient_evidence: bool
    degraded_mode: bool = False
    fallback_reason: str | None = None


class HybridSearchHit(BaseModel):
    """Single deduplicated hybrid search result with full ranking breakdown."""

    model_config = ConfigDict(extra="forbid")

    final_rank: int
    chunk_id: str
    point_id: str | None = None
    document_id: str
    source_id: str
    source_reference: str
    filename: str
    file_type: str
    title: str
    section: str
    heading_path: list[str] = Field(default_factory=list)
    page_start: int | None = None
    page_end: int | None = None
    chunk_index: int
    total_chunks: int
    chunk_text: str
    content_hash: str
    dense_score: float | None = None
    dense_rank: int | None = None
    tfidf_score: float | None = None
    tfidf_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    rrf_score: float
    retrieval_methods: list[str] = Field(default_factory=list)
    ranking_explanation: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class StageTimingsMs(BaseModel):
    """Per-stage latency instrumentation in milliseconds."""

    model_config = ConfigDict(extra="forbid")

    embed_ms: float = 0.0
    dense_search_ms: float = 0.0
    lexical_search_ms: float = 0.0
    fusion_ms: float = 0.0
    total_ms: float = 0.0


class HybridSearchResult(BaseModel):
    """Structured result returned by `HybridRetrievalService.search()`."""

    model_config = ConfigDict(extra="forbid")

    hits: list[HybridSearchHit] = Field(default_factory=list)
    query_used: str
    expanded_terms: list[str] = Field(default_factory=list)
    requested_mode: RetrievalMode
    retrieval_mode: EffectiveRetrievalMode
    degraded_mode: bool = False
    fallback_reason: str | None = None
    insufficient_evidence: bool
    ood_rejected: bool = False
    filters_applied: dict[str, str] = Field(default_factory=dict)
    rrf_k: int
    candidate_counts: dict[str, int] = Field(default_factory=dict)
    timings_ms: StageTimingsMs
    model_name: str
    collection_name: str


# ---------------------------------------------------------------------------
# Shared Helpers
# ---------------------------------------------------------------------------

def validate_search_query(query: object, *, max_length: int = MAX_QUERY_LENGTH) -> str:
    """Validate and clean an incoming retrieval query safely."""
    if not isinstance(query, str):
        raise SemanticRetrievalValidationError("Query must be a string.")
    if "\x00" in query:
        raise SemanticRetrievalValidationError("Query contains invalid null characters.")
    cleaned = query.strip()
    if len(cleaned) > max_length:
        raise SemanticRetrievalValidationError(
            f"Query exceeds maximum allowed length of {max_length} characters."
        )
    return cleaned


def validate_top_k(top_k: int, *, max_top_k: int = MAX_TOP_K) -> int:
    if not isinstance(top_k, int) or isinstance(top_k, bool):
        raise SemanticRetrievalValidationError("top_k must be a positive integer.")
    if top_k < 1 or top_k > max_top_k:
        raise SemanticRetrievalValidationError(f"top_k must be between 1 and {max_top_k}.")
    return top_k


def compute_rrf_score(
    ranks: dict[str, int],
    *,
    weights: dict[str, float] | None = None,
    rrf_k: int = DEFAULT_RRF_K,
) -> float:
    """Compute Reciprocal Rank Fusion score `sum(weight_i / (rrf_k + rank_i))`."""
    if rrf_k < 1:
        raise ValueError("rrf_k must be >= 1.")
    total = 0.0
    for method, rank in ranks.items():
        if rank is None or rank < 1:
            continue
        w = 1.0 if weights is None else float(weights.get(method, 1.0))
        if w > 0.0:
            total += w / (rrf_k + rank)
    return total


def _payload_to_semantic_hit(
    point_id: str,
    score: float,
    payload: dict[str, Any],
) -> SemanticChunkHit:
    raw_heading = payload.get("heading_path") or []
    heading_path = [str(h) for h in raw_heading] if isinstance(raw_heading, list) else []
    raw_meta = payload.get("metadata") or {}
    metadata = dict(raw_meta) if isinstance(raw_meta, dict) else {}
    return SemanticChunkHit(
        point_id=str(point_id),
        chunk_id=str(payload.get("chunk_id") or ""),
        document_id=str(payload.get("document_id") or ""),
        source_id=str(payload.get("source_id") or ""),
        source_reference=str(payload.get("source_reference") or ""),
        filename=str(payload.get("filename") or ""),
        file_type=str(payload.get("file_type") or ""),
        title=str(payload.get("title") or ""),
        section=str(payload.get("section") or ""),
        heading_path=heading_path,
        page_start=payload.get("page_start"),
        page_end=payload.get("page_end"),
        chunk_index=int(payload.get("chunk_index") or 0),
        total_chunks=int(payload.get("total_chunks") or 0),
        chunk_text=str(payload.get("chunk_text") or ""),
        content_hash=str(payload.get("content_hash") or ""),
        similarity_score=round(float(score), 6),
        embedding_model_name=str(payload.get("embedding_model_name") or ""),
        embedding_model_revision=str(payload.get("embedding_model_revision") or ""),
        metadata=metadata,
    )


def _apply_document_diversity(
    hits: Sequence[SemanticChunkHit],
    *,
    top_k: int,
    max_per_document: int = 1,
) -> list[SemanticChunkHit]:
    selected: list[SemanticChunkHit] = []
    doc_counts: dict[str, int] = {}
    deferred: list[SemanticChunkHit] = []
    for hit in hits:
        cnt = doc_counts.get(hit.document_id, 0)
        if cnt < max_per_document:
            selected.append(hit)
            doc_counts[hit.document_id] = cnt + 1
            if len(selected) >= top_k:
                return selected
        else:
            deferred.append(hit)
    for hit in deferred:
        if len(selected) >= top_k:
            break
        selected.append(hit)
    return selected


# ---------------------------------------------------------------------------
# Track A: Qdrant Dense Semantic Retriever (also satisfies SemanticRetriever)
# ---------------------------------------------------------------------------

class QdrantSemanticRetriever:
    """Real dense semantic retriever backed by BGE ONNX CPU + local Qdrant.

    Implements `knowledge_retrieval.SemanticRetriever` protocol so it can be
    plugged directly into `CyberFraudRetriever` without duplicating RRF fusion.
    """

    def __init__(
        self,
        *,
        embedding_service: EmbeddingService | None = None,
        vector_store_service: VectorStoreService | None = None,
        collection_name: str | None = None,
        min_protocol_score: float = DEFAULT_MIN_PROTOCOL_SCORE,
        protocol_top_k: int = 40,
        settings: Settings | None = None,
        subcategory_to_index: dict[str, int] | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self.embedding_service = embedding_service or get_embedding_service(settings=self._settings)
        self.vector_store = vector_store_service or get_vector_store_service(settings=self._settings)
        self.collection_name = (collection_name or self.vector_store.config.collection_name).strip()
        self.min_protocol_score = float(min_protocol_score)
        self.protocol_top_k = int(protocol_top_k)
        self._subcategory_to_index = subcategory_to_index
        self._last_error: str | None = None
        self._enabled = True

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def model_name(self) -> str:
        return self.embedding_service.config.model_name

    @property
    def model_revision(self) -> str:
        return self.embedding_service.config.model_revision or "default"

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def _get_subcategory_index(self) -> dict[str, int]:
        if self._subcategory_to_index is None:
            retriever = get_retriever()
            self._subcategory_to_index = {
                item.subcategory.subcategory_id: idx
                for idx, item in enumerate(retriever.items)
            }
        return self._subcategory_to_index

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        filters: SemanticSearchFilters | None = None,
        score_threshold: float | None = None,
        diverse_documents: bool = False,
        max_per_document: int = 1,
        enforce_model_revision: bool = True,
    ) -> SemanticSearchResult:
        """Run dense cosine similarity search against Qdrant using `query_points()`."""
        t0 = time.perf_counter()
        cleaned = validate_search_query(query)
        k = validate_top_k(top_k)
        filters_applied = filters.to_applied_dict() if filters else {}

        if not cleaned or len(cleaned) < 2:
            return SemanticSearchResult(
                hits=[],
                query_used=cleaned,
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                embed_ms=0.0,
                search_ms=0.0,
                filters_applied=filters_applied,
                model_name=self.model_name,
                model_revision=self.model_revision,
                collection_name=self.collection_name,
                insufficient_evidence=True,
            )

        # Stage 1: Embed query using configured BGE ONNX CPU model
        t_emb = time.perf_counter()
        try:
            q_vec = self.embedding_service.embed_query(cleaned)
        except (EmbeddingError, EmbeddingValidationError) as exc:
            self._last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("Dense query embedding failed: %s", self._last_error)
            return SemanticSearchResult(
                hits=[],
                query_used=cleaned,
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                embed_ms=round((time.perf_counter() - t_emb) * 1000.0, 3),
                search_ms=0.0,
                filters_applied=filters_applied,
                model_name=self.model_name,
                model_revision=self.model_revision,
                collection_name=self.collection_name,
                insufficient_evidence=True,
                degraded_mode=True,
                fallback_reason=f"embedding_error:{type(exc).__name__}",
            )
        embed_ms = round((time.perf_counter() - t_emb) * 1000.0, 3)

        # Stage 2: Query persistent local Qdrant collection
        t_srch = time.perf_counter()
        effective_filters = filters
        if enforce_model_revision and self.model_revision != "default":
            if effective_filters is None:
                effective_filters = SemanticSearchFilters(embedding_model_revision=self.model_revision)
            elif effective_filters.embedding_model_revision is None:
                effective_filters = effective_filters.model_copy(
                    update={"embedding_model_revision": self.model_revision}
                )
        q_filter = build_qdrant_filter(effective_filters)

        try:
            client = self.vector_store.initialize()
            if not client.collection_exists(self.collection_name):
                raise VectorStoreConfigError(
                    f"Qdrant collection '{self.collection_name}' does not exist."
                )
            fetch_limit = min(MAX_TOP_K, k * 4) if diverse_documents else k
            response = client.query_points(
                collection_name=self.collection_name,
                query=q_vec.tolist(),
                query_filter=q_filter,
                limit=fetch_limit,
                with_payload=True,
                with_vectors=False,
                score_threshold=score_threshold,
            )
        except (VectorStoreError, Exception) as exc:
            self._last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("Qdrant dense search failed collection=%s err=%s", self.collection_name, self._last_error)
            return SemanticSearchResult(
                hits=[],
                query_used=cleaned,
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                embed_ms=embed_ms,
                search_ms=round((time.perf_counter() - t_srch) * 1000.0, 3),
                filters_applied=filters_applied,
                model_name=self.model_name,
                model_revision=self.model_revision,
                collection_name=self.collection_name,
                insufficient_evidence=True,
                degraded_mode=True,
                fallback_reason=f"vector_store_error:{type(exc).__name__}",
            )
        search_ms = round((time.perf_counter() - t_srch) * 1000.0, 3)
        self._last_error = None

        raw_hits: list[SemanticChunkHit] = []
        seen_chunks: set[str] = set()
        for pt in response.points:
            payload = pt.payload if isinstance(pt.payload, dict) else {}
            chunk_id = str(payload.get("chunk_id") or "")
            if not chunk_id or chunk_id in seen_chunks:
                continue
            seen_chunks.add(chunk_id)
            raw_hits.append(_payload_to_semantic_hit(str(pt.id), float(pt.score), payload))

        raw_hits.sort(key=lambda h: (-h.similarity_score, h.chunk_id))
        hits = (
            _apply_document_diversity(raw_hits, top_k=k, max_per_document=max_per_document)
            if diverse_documents
            else raw_hits[:k]
        )

        return SemanticSearchResult(
            hits=hits,
            query_used=cleaned,
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            embed_ms=embed_ms,
            search_ms=search_ms,
            filters_applied=filters_applied,
            model_name=self.model_name,
            model_revision=self.model_revision,
            collection_name=self.collection_name,
            insufficient_evidence=len(hits) == 0,
        )

    def score(self, query: str, num_docs: int) -> np.ndarray:
        """`knowledge_retrieval.SemanticRetriever` protocol adapter.

        Projects max dense cosine similarity per `cyber_fraud` `subcategory_id` onto
        `CyberFraudRetriever`'s 171-doc index. Scores below `min_protocol_score` are
        zeroed so BGE's background similarity on unrelated OOD queries (~0.45–0.55)
        never bypasses `CyberFraudRetriever`'s OOD gate.
        """
        scores = np.zeros(num_docs, dtype=np.float32)
        if num_docs <= 0:
            return scores
        sub_map = self._get_subcategory_index()
        res = self.search(
            query,
            top_k=min(MAX_TOP_K, self.protocol_top_k),
            filters=SemanticSearchFilters(kb_domain="cyber_fraud"),
            score_threshold=self.min_protocol_score,
        )
        if res.degraded_mode or not res.hits:
            return scores
        for hit in res.hits:
            sub_id = str((hit.metadata or {}).get("subcategory_id") or "")
            idx = sub_map.get(sub_id)
            if idx is not None and 0 <= idx < num_docs:
                if hit.similarity_score > scores[idx]:
                    scores[idx] = np.float32(hit.similarity_score)
        return scores

    def close(self) -> None:
        self.vector_store.close()


# ---------------------------------------------------------------------------
# Track B: Chunk-Level Hybrid Search (Dense + TF-IDF + Okapi BM25 + RRF)
# ---------------------------------------------------------------------------

class _ChunkLexicalIndex:
    """In-memory TF-IDF + Okapi BM25 index scrolled directly from Qdrant payloads.

    Ensures 1:1 chunk identity alignment with the vector collection — works
    identically for the 1,388-chunk production store and small temp test stores.
    """

    def __init__(self, records: list[tuple[str, dict[str, Any]]]) -> None:
        self.records: list[tuple[str, dict[str, Any]]] = records
        self.chunk_ids: list[str] = []
        self.point_ids: list[str] = []
        self.payloads: list[dict[str, Any]] = []
        self.term_freqs: list[dict[str, int]] = []
        self.doc_lengths: list[int] = []
        corpus: list[str] = []
        doc_freqs: dict[str, int] = {}
        total_len = 0

        for point_id, payload in records:
            chunk_id = str(payload.get("chunk_id") or "")
            title = str(payload.get("title") or "")
            section = str(payload.get("section") or "")
            chunk_text = str(payload.get("chunk_text") or "")
            text = f"{title} {section} {chunk_text}".strip()
            toks = _tokenize(text)
            tf: dict[str, int] = {}
            for tok in toks:
                tf[tok] = tf.get(tok, 0) + 1
            for tok in tf:
                doc_freqs[tok] = doc_freqs.get(tok, 0) + 1
            dl = max(1, len(toks))
            total_len += dl

            self.chunk_ids.append(chunk_id)
            self.point_ids.append(point_id)
            self.payloads.append(payload)
            self.term_freqs.append(tf)
            self.doc_lengths.append(dl)
            corpus.append(text)

        self.num_docs = len(records)
        self.avg_dl = (total_len / self.num_docs) if self.num_docs else 1.0
        self.bm25_idf: dict[str, float] = {
            tok: math.log(1.0 + (self.num_docs - df + 0.5) / (df + 0.5))
            for tok, df in doc_freqs.items()
        }
        self.chunk_id_to_pos: dict[str, int] = {
            cid: idx for idx, cid in enumerate(self.chunk_ids) if cid
        }

        if corpus:
            self.vectorizer: TfidfVectorizer | None = TfidfVectorizer(
                ngram_range=(1, 2),
                sublinear_tf=True,
                stop_words="english",
                min_df=1,
                max_features=20000,
            )
            self.tfidf_matrix = self.vectorizer.fit_transform(corpus)
        else:
            self.vectorizer = None
            self.tfidf_matrix = None

    @classmethod
    def from_qdrant(
        cls,
        vector_store: VectorStoreService,
        collection_name: str,
        *,
        batch_size: int = 256,
    ) -> _ChunkLexicalIndex:
        client = vector_store.initialize()
        if not client.collection_exists(collection_name):
            raise VectorStoreConfigError(f"Qdrant collection '{collection_name}' does not exist.")
        records: list[tuple[str, dict[str, Any]]] = []
        seen_chunks: set[str] = set()
        offset: Any = None
        while True:
            points, offset = client.scroll(
                collection_name=collection_name,
                limit=batch_size,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            if not points:
                break
            for pt in points:
                payload = pt.payload if isinstance(pt.payload, dict) else {}
                cid = str(payload.get("chunk_id") or "")
                if not cid or cid in seen_chunks:
                    continue
                seen_chunks.add(cid)
                records.append((str(pt.id), payload))
            if offset is None:
                break
        return cls(records)

    def score_lexical(
        self,
        query: str,
        expanded_query: str,
        *,
        k1: float = 1.5,
        b: float = 0.75,
        filters: SemanticSearchFilters | None = None,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[bool]]:
        """Return `(tfidf_scores, bm25_raw, bm25_norm, filter_mask)` across chunks."""
        n = self.num_docs
        if n == 0 or self.vectorizer is None or self.tfidf_matrix is None:
            empty = np.zeros(0, dtype=np.float32)
            return empty, empty, empty, []

        mask = [_matches_payload_filters(p, filters) for p in self.payloads]

        q_orig = self.vectorizer.transform([query])
        tfidf_orig = linear_kernel(q_orig, self.tfidf_matrix).ravel().astype(np.float32)
        if expanded_query != query:
            q_exp = self.vectorizer.transform([expanded_query])
            tfidf_exp = linear_kernel(q_exp, self.tfidf_matrix).ravel().astype(np.float32)
            tfidf_scores = np.maximum(tfidf_orig, 0.72 * tfidf_exp)
        else:
            tfidf_scores = tfidf_orig

        q_tokens = list(dict.fromkeys(_tokenize(query)))
        bm25_raw = np.zeros(n, dtype=np.float32)
        for idx in range(n):
            if not mask[idx]:
                tfidf_scores[idx] = 0.0
                continue
            tf = self.term_freqs[idx]
            dl_norm = k1 * (1.0 - b + b * (self.doc_lengths[idx] / self.avg_dl))
            total = 0.0
            for tok in q_tokens:
                idf = self.bm25_idf.get(tok)
                if idf is None:
                    continue
                freq = tf.get(tok, 0)
                if freq > 0:
                    total += idf * ((freq * (k1 + 1.0)) / (freq + dl_norm))
            bm25_raw[idx] = total
        bm25_norm = bm25_raw / (bm25_raw + 7.5)
        return tfidf_scores, bm25_raw, bm25_norm, mask


class HybridRetrievalService:
    """Chunk-level hybrid search fusing Qdrant Dense + TF-IDF + Okapi BM25 via RRF."""

    def __init__(
        self,
        *,
        semantic_retriever: QdrantSemanticRetriever | None = None,
        rrf_k: int = DEFAULT_RRF_K,
        rrf_weights: dict[str, float] | None = None,
        dense_candidate_k: int = 40,
        lexical_candidate_k: int = 40,
        dense_floor: float = 0.50,
        dense_only_ood_floor: float = DEFAULT_HYBRID_DENSE_ONLY_FLOOR,
        tfidf_floor: float = DEFAULT_LEXICAL_TFIDF_FLOOR,
        bm25_floor: float = DEFAULT_LEXICAL_BM25_FLOOR,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self.semantic_retriever = semantic_retriever or QdrantSemanticRetriever(settings=self._settings)
        self.rrf_k = int(rrf_k)
        self.rrf_weights = dict(rrf_weights or {"dense": 1.15, "tfidf": 1.0, "bm25": 0.90})
        self.dense_candidate_k = int(dense_candidate_k)
        self.lexical_candidate_k = int(lexical_candidate_k)
        self.dense_floor = float(dense_floor)
        self.dense_only_ood_floor = float(dense_only_ood_floor)
        self.tfidf_floor = float(tfidf_floor)
        self.bm25_floor = float(bm25_floor)
        self._lexical_index: _ChunkLexicalIndex | None = None
        self._index_lock = threading.Lock()
        self._kb_retriever: CyberFraudRetriever | None = None

    def _get_lexical_index(self) -> _ChunkLexicalIndex:
        if self._lexical_index is not None:
            return self._lexical_index
        with self._index_lock:
            if self._lexical_index is None:
                self._lexical_index = _ChunkLexicalIndex.from_qdrant(
                    self.semantic_retriever.vector_store,
                    self.semantic_retriever.collection_name,
                )
            return self._lexical_index

    def _passes_domain_coherence(self, payload: dict[str, Any], query: str, tfidf_s: float) -> bool:
        """Reuse `is_retrieval_domain_coherent` logic when chunk belongs to `cyber_fraud`."""
        meta = payload.get("metadata") or {}
        if meta.get("kb_domain") != "cyber_fraud":
            return True
        sub_id = str(meta.get("subcategory_id") or "")
        cat_id = str(meta.get("category_id") or "")
        if not sub_id or not cat_id:
            return True
        if self._kb_retriever is None:
            self._kb_retriever = get_retriever()
        # Look up matching RetrievalMatch skeleton only for coherent rule check
        for item in self._kb_retriever.items:
            if item.subcategory.subcategory_id == sub_id:
                q_toks = set(_tokenize(query))
                doc_toks = set(_tokenize(f"{payload.get('title','')} {payload.get('chunk_text','')}"))
                matched_terms = sorted(t for t in (q_toks & doc_toks) if t not in _STOP_WORDS)[:8]
                probe = RetrievalMatch(
                    category_id=cat_id,
                    category_name=item.category.category_name,
                    subcategory_id=sub_id,
                    subcategory_name=item.subcategory.subcategory_name,
                    score=max(0.25, tfidf_s),
                    confidence="medium",
                    matched_terms=matched_terms,
                    category=item.category,
                    subcategory=item.subcategory,
                    signal_scores={"tfidf": tfidf_s, "phrase": 0.2 if tfidf_s >= 0.25 else 0.0},
                )
                return is_retrieval_domain_coherent(probe, query)
        return True

    def _is_ood_candidate(
        self,
        *,
        dense_s: float | None,
        tfidf_s: float | None,
        bm25_raw: float | None,
        overlap_count: int,
        mode: RetrievalMode,
    ) -> bool:
        """Strict OOD guard preventing incidental 1-word or weak-dense hits on unrelated queries.

        Chunk texts average ~42 tokens, so a single common word ("home", "law", "capital")
        can produce moderate TF-IDF/BM25 scores without real domain relevance. Admit a
        candidate only when:
            - Multi-token lexical evidence is strong (`overlap >= 2` + TF-IDF/BM25 floor), OR
            - Dense semantic similarity clears the calibrated floor (`>= dense_only_ood_floor`), OR
            - In hybrid mode, dense and lexical signals corroborate each other.
        """
        t = tfidf_s or 0.0
        b = bm25_raw or 0.0
        d = dense_s or 0.0
        if mode == "dense":
            return d < self.dense_only_ood_floor
        # Strong high-confidence dense match (well above BGE background noise)
        if mode == "hybrid" and d >= self.dense_only_ood_floor:
            return False
        # Multi-token lexical grounding requires BOTH TF-IDF and BM25 agreement (works in hybrid and fallback)
        if overlap_count >= 2 and t >= 0.16 and b >= 5.0:
            return False
        # Single-token exact jargon match only when both lexical signals are strong
        if overlap_count >= 1 and t >= 0.30 and b >= 6.0:
            return False
        # Hybrid cross-signal corroboration (moderate dense + real TF-IDF + BM25 support)
        if mode == "hybrid" and d >= 0.58 and t >= 0.14 and b >= 4.0 and overlap_count >= 1:
            return False
        return True

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        mode: RetrievalMode = "hybrid",
        filters: SemanticSearchFilters | None = None,
        diverse_documents: bool = False,
        max_per_document: int = 1,
        enforce_ood_gate: bool = True,
    ) -> HybridSearchResult:
        """Execute hybrid (Dense + TF-IDF + BM25 + RRF), dense-only, or lexical-only search."""
        t0 = time.perf_counter()
        cleaned_raw = validate_search_query(query)
        k = validate_top_k(top_k)
        if mode not in ("hybrid", "dense", "lexical"):
            raise SemanticRetrievalValidationError(f"Unsupported retrieval mode '{mode}'.")
        filters_applied = filters.to_applied_dict() if filters else {}
        cleaned = normalize_user_query(cleaned_raw)
        expanded_query, expanded_terms = expand_query_synonyms(cleaned) if cleaned else ("", [])

        if not cleaned or len(cleaned) < 2:
            eff_mode: EffectiveRetrievalMode = (
                "dense_only" if mode == "dense" else ("lexical_only" if mode == "lexical" else "hybrid")
            )
            return HybridSearchResult(
                hits=[],
                query_used=cleaned,
                expanded_terms=[],
                requested_mode=mode,
                retrieval_mode=eff_mode,
                insufficient_evidence=True,
                filters_applied=filters_applied,
                rrf_k=self.rrf_k,
                timings_ms=StageTimingsMs(total_ms=round((time.perf_counter() - t0) * 1000.0, 3)),
                model_name=self.semantic_retriever.model_name,
                collection_name=self.semantic_retriever.collection_name,
            )

        embed_ms = 0.0
        dense_search_ms = 0.0
        lexical_search_ms = 0.0
        degraded_mode = False
        fallback_reason: str | None = None
        dense_hits: list[SemanticChunkHit] = []
        dense_ran = False
        lexical_ran = False

        # Stage 1: Dense retrieval (for hybrid and dense modes)
        if mode in ("hybrid", "dense"):
            d_res = self.semantic_retriever.search(
                cleaned,
                top_k=min(MAX_TOP_K, max(k * 4, self.dense_candidate_k)),
                filters=filters,
                score_threshold=self.dense_floor if enforce_ood_gate else None,
            )
            embed_ms = d_res.embed_ms
            dense_search_ms = d_res.search_ms
            if d_res.degraded_mode:
                degraded_mode = True
                fallback_reason = d_res.fallback_reason
            else:
                dense_ran = True
                dense_hits = d_res.hits

        # Stage 2: Chunk-level lexical retrieval (TF-IDF + Okapi BM25)
        # Also runs automatically when hybrid dense retrieval fails (honest fallback!).
        tfidf_scores: np.ndarray | None = None
        bm25_raw: np.ndarray | None = None
        bm25_norm: np.ndarray | None = None
        lex_idx: _ChunkLexicalIndex | None = None
        run_lexical = (mode in ("hybrid", "lexical")) or (mode == "hybrid" and not dense_ran)
        if run_lexical:
            t_lex = time.perf_counter()
            try:
                lex_idx = self._get_lexical_index()
                tfidf_scores, bm25_raw, bm25_norm, _mask = lex_idx.score_lexical(
                    cleaned,
                    expanded_query,
                    filters=filters,
                )
                lexical_ran = True
            except Exception as exc:
                lex_err = f"lexical_error:{type(exc).__name__}"
                fallback_reason = f"{fallback_reason};{lex_err}" if fallback_reason else lex_err
                degraded_mode = True
                logger.warning("Chunk lexical search failed: %s", lex_err)
            lexical_search_ms = round((time.perf_counter() - t_lex) * 1000.0, 3)

        # Determine honest effective retrieval mode
        if mode == "dense":
            effective_mode: EffectiveRetrievalMode = "dense_only"
        elif mode == "lexical":
            effective_mode = "lexical_only"
        elif dense_ran and lexical_ran:
            effective_mode = "hybrid"
        elif lexical_ran:
            effective_mode = "lexical_fallback"
            degraded_mode = True
        else:
            effective_mode = "dense_only"
            degraded_mode = True

        # Stage 3: Deduplicated RRF fusion & OOD / coherence gating
        t_fus = time.perf_counter()
        merged: dict[str, dict[str, Any]] = {}

        # Populate dense ranks
        if dense_ran:
            for rank_idx, d_hit in enumerate(dense_hits, start=1):
                cid = d_hit.chunk_id
                entry = merged.setdefault(
                    cid,
                    {
                        "payload": {
                            "chunk_id": d_hit.chunk_id,
                            "document_id": d_hit.document_id,
                            "source_id": d_hit.source_id,
                            "source_reference": d_hit.source_reference,
                            "filename": d_hit.filename,
                            "file_type": d_hit.file_type,
                            "title": d_hit.title,
                            "section": d_hit.section,
                            "heading_path": d_hit.heading_path,
                            "page_start": d_hit.page_start,
                            "page_end": d_hit.page_end,
                            "chunk_index": d_hit.chunk_index,
                            "total_chunks": d_hit.total_chunks,
                            "chunk_text": d_hit.chunk_text,
                            "content_hash": d_hit.content_hash,
                            "metadata": d_hit.metadata,
                        },
                        "point_id": d_hit.point_id,
                        "ranks": {},
                        "methods": [],
                        "dense_score": None,
                        "tfidf_score": None,
                        "bm25_score": None,
                        "bm25_raw": None,
                    },
                )
                entry["point_id"] = d_hit.point_id
                entry["dense_score"] = d_hit.similarity_score
                entry["ranks"]["dense"] = rank_idx
                if "dense" not in entry["methods"]:
                    entry["methods"].append("dense")

        # Populate TF-IDF & BM25 ranks
        tfidf_count = 0
        bm25_count = 0
        if lexical_ran and lex_idx is not None and tfidf_scores is not None and bm25_raw is not None and bm25_norm is not None:
            t_order = np.argsort(-tfidf_scores)
            t_rank = 0
            for doc_pos in t_order[: self.lexical_candidate_k]:
                sc = float(tfidf_scores[doc_pos])
                if sc < self.tfidf_floor:
                    break
                t_rank += 1
                tfidf_count += 1
                cid = lex_idx.chunk_ids[doc_pos]
                entry = merged.setdefault(
                    cid,
                    {
                        "payload": lex_idx.payloads[doc_pos],
                        "point_id": lex_idx.point_ids[doc_pos],
                        "ranks": {},
                        "methods": [],
                        "dense_score": None,
                        "tfidf_score": None,
                        "bm25_score": None,
                        "bm25_raw": None,
                    },
                )
                entry["tfidf_score"] = round(sc, 6)
                entry["ranks"]["tfidf"] = t_rank
                if "tfidf" not in entry["methods"]:
                    entry["methods"].append("tfidf")

            b_order = np.argsort(-bm25_raw)
            b_rank = 0
            for doc_pos in b_order[: self.lexical_candidate_k]:
                raw_b = float(bm25_raw[doc_pos])
                if raw_b < self.bm25_floor:
                    break
                b_rank += 1
                bm25_count += 1
                cid = lex_idx.chunk_ids[doc_pos]
                entry = merged.setdefault(
                    cid,
                    {
                        "payload": lex_idx.payloads[doc_pos],
                        "point_id": lex_idx.point_ids[doc_pos],
                        "ranks": {},
                        "methods": [],
                        "dense_score": None,
                        "tfidf_score": None,
                        "bm25_score": None,
                        "bm25_raw": None,
                    },
                )
                entry["bm25_score"] = round(float(bm25_norm[doc_pos]), 6)
                entry["bm25_raw"] = raw_b
                entry["ranks"]["bm25"] = b_rank
                if "bm25" not in entry["methods"]:
                    entry["methods"].append("bm25")

            # Backfill exact lexical scores onto dense-only candidates for OOD check
            for cid, entry in merged.items():
                pos = lex_idx.chunk_id_to_pos.get(cid)
                if pos is not None:
                    if entry["tfidf_score"] is None:
                        entry["tfidf_score"] = round(float(tfidf_scores[pos]), 6)
                    if entry["bm25_raw"] is None:
                        entry["bm25_raw"] = float(bm25_raw[pos])
                        entry["bm25_score"] = round(float(bm25_norm[pos]), 6)

        q_tokens = set(_tokenize(cleaned))
        scored_entries: list[tuple[float, float, str, dict[str, Any]]] = []
        ood_filtered_out = 0

        for cid, entry in merged.items():
            payload = entry["payload"]
            if enforce_ood_gate:
                doc_text = f"{payload.get('title', '')} {payload.get('section', '')} {payload.get('chunk_text', '')}"
                doc_tokens = set(_tokenize(doc_text))
                overlap = q_tokens.intersection(doc_tokens)
                if self._is_ood_candidate(
                    dense_s=entry["dense_score"],
                    tfidf_s=entry["tfidf_score"],
                    bm25_raw=entry["bm25_raw"],
                    overlap_count=len(overlap),
                    mode=mode,
                ):
                    ood_filtered_out += 1
                    continue
                if mode != "dense" and not self._passes_domain_coherence(
                    payload, cleaned, float(entry["tfidf_score"] or 0.0)
                ):
                    ood_filtered_out += 1
                    continue

            rrf_score = compute_rrf_score(
                entry["ranks"],
                weights=self.rrf_weights,
                rrf_k=self.rrf_k,
            )
            tie_break = float(entry["dense_score"] or 0.0) + float(entry["tfidf_score"] or 0.0)
            scored_entries.append((rrf_score, tie_break, cid, entry))

        # Deterministic sorting: RRF desc, tie-breaker desc, chunk_id asc
        scored_entries.sort(key=lambda x: (-x[0], -x[1], x[2]))

        # Optional per-document diversity
        if diverse_documents and scored_entries:
            selected: list[tuple[float, float, str, dict[str, Any]]] = []
            deferred: list[tuple[float, float, str, dict[str, Any]]] = []
            doc_counts: dict[str, int] = {}
            for item in scored_entries:
                doc_id = str(item[3]["payload"].get("document_id") or "")
                cnt = doc_counts.get(doc_id, 0)
                if cnt < max_per_document:
                    selected.append(item)
                    doc_counts[doc_id] = cnt + 1
                    if len(selected) >= k:
                        break
                else:
                    deferred.append(item)
            for item in deferred:
                if len(selected) >= k:
                    break
                selected.append(item)
            final_entries = selected
        else:
            final_entries = scored_entries[:k]

        hits: list[HybridSearchHit] = []
        for rank_idx, (rrf_sc, _tb, cid, entry) in enumerate(final_entries, start=1):
            p = entry["payload"]
            ranks = entry["ranks"]
            methods = list(entry["methods"])
            parts = []
            if "dense" in ranks:
                parts.append(f"dense#{ranks['dense']} ({entry['dense_score']:.3f})")
            if "tfidf" in ranks:
                parts.append(f"tfidf#{ranks['tfidf']} ({entry['tfidf_score']:.3f})")
            if "bm25" in ranks:
                parts.append(f"bm25#{ranks['bm25']} ({entry['bm25_score']:.3f})")
            explanation = f"RRF={rrf_sc:.5f} via " + ", ".join(parts)

            raw_heading = p.get("heading_path") or []
            heading_path = [str(h) for h in raw_heading] if isinstance(raw_heading, list) else []
            raw_meta = p.get("metadata") or {}
            metadata = dict(raw_meta) if isinstance(raw_meta, dict) else {}
            chunk_text = sanitize_kb_text(str(p.get("chunk_text") or ""))

            hits.append(
                HybridSearchHit(
                    final_rank=rank_idx,
                    chunk_id=cid,
                    point_id=entry["point_id"],
                    document_id=str(p.get("document_id") or ""),
                    source_id=str(p.get("source_id") or ""),
                    source_reference=str(p.get("source_reference") or ""),
                    filename=str(p.get("filename") or ""),
                    file_type=str(p.get("file_type") or ""),
                    title=str(p.get("title") or ""),
                    section=str(p.get("section") or ""),
                    heading_path=heading_path,
                    page_start=p.get("page_start"),
                    page_end=p.get("page_end"),
                    chunk_index=int(p.get("chunk_index") or 0),
                    total_chunks=int(p.get("total_chunks") or 0),
                    chunk_text=chunk_text,
                    content_hash=str(p.get("content_hash") or ""),
                    dense_score=entry["dense_score"],
                    dense_rank=ranks.get("dense"),
                    tfidf_score=entry["tfidf_score"],
                    tfidf_rank=ranks.get("tfidf"),
                    bm25_score=entry["bm25_score"],
                    bm25_rank=ranks.get("bm25"),
                    rrf_score=round(float(rrf_sc), 6),
                    retrieval_methods=methods,
                    ranking_explanation=explanation,
                    metadata=metadata,
                )
            )

        fusion_ms = round((time.perf_counter() - t_fus) * 1000.0, 3)
        total_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        ood_rejected = enforce_ood_gate and len(hits) == 0 and ood_filtered_out > 0

        return HybridSearchResult(
            hits=hits,
            query_used=cleaned,
            expanded_terms=expanded_terms,
            requested_mode=mode,
            retrieval_mode=effective_mode,
            degraded_mode=degraded_mode,
            fallback_reason=fallback_reason,
            insufficient_evidence=len(hits) == 0,
            ood_rejected=ood_rejected,
            filters_applied=filters_applied,
            rrf_k=self.rrf_k,
            candidate_counts={
                "dense": len(dense_hits),
                "tfidf": tfidf_count,
                "bm25": bm25_count,
                "merged_unique": len(merged),
                "ood_filtered_out": ood_filtered_out,
            },
            timings_ms=StageTimingsMs(
                embed_ms=embed_ms,
                dense_search_ms=dense_search_ms,
                lexical_search_ms=lexical_search_ms,
                fusion_ms=fusion_ms,
                total_ms=total_ms,
            ),
            model_name=self.semantic_retriever.model_name,
            collection_name=self.semantic_retriever.collection_name,
        )

    def close(self) -> None:
        self.semantic_retriever.close()


# ---------------------------------------------------------------------------
# Opt-in Cached Factories (do NOT alter existing lexical get_retriever())
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def get_semantic_retriever() -> QdrantSemanticRetriever:
    """Return a cached `QdrantSemanticRetriever` bound to application settings."""
    return QdrantSemanticRetriever()


@lru_cache(maxsize=1)
def get_hybrid_retrieval_service() -> HybridRetrievalService:
    """Return a cached `HybridRetrievalService` bound to application settings."""
    return HybridRetrievalService(semantic_retriever=get_semantic_retriever())
