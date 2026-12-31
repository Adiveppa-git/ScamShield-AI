"""Comprehensive RAG evaluation framework for Task 10.14.

Measures separate, formula-documented metrics across the entire pipeline WITHOUT
collapsing unrelated dimensions into a single misleading accuracy score:
    - Retrieval relevance (`Precision@K`, `Recall@K`, `MRR`, `NDCG@K`, `Top-1`, `Top-3`, `OOD`)
    - Context quality (`ContextPackage`: coverage, irrelevant proportion, duplicate rate,
      source diversity, budget compliance, metadata completeness, mode/OOD preservation)
    - Answer relevance & correctness (key-information coverage, reference token overlap,
      completeness, clarity, actionability)
    - Faithfulness & grounding (claim extraction, supported/unsupported/contradictory ratios,
      evidence coverage, grounding failures via existing M6 `GroundingValidator`)
    - Citation accuracy (precision, recall, completeness, invalid/missing/duplicate/unrelated
      rates, chunk_id + document_id + page_ref + claim-support checks)
    - Uncertainty & OOD handling (honest refusal, uncertainty markers, no fabricated citations)

Does NOT perform live LLM generation by default, does NOT modify retrieval/context
services, and clearly labels mocked/synthetic response evaluations.
"""

from __future__ import annotations

import json
import math
import re
import statistics
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.context_assembly import ContextPackage
from app.services.knowledge_retrieval import _STOP_WORDS, _tokenize

DEFAULT_EVAL_DATASET_PATH = (
    Path(__file__).resolve().parents[1]
    / "knowledge"
    / "evaluation"
    / "task_10_14_response_eval.json"
)

ResponseBehavior = Literal[
    "grounded_guidance",
    "platform_isolated_recovery",
    "urgent_containment",
    "ood_rejection",
    "uncertain_clarification",
]

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+")
_PERCENT_STAT_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,2})?\s*%")
_URL_RE = re.compile(r"https?://[^\s<>\"'\)\],]+", re.IGNORECASE)
_UNCERTAINTY_MARKERS = (
    "not enough",
    "insufficient evidence",
    "uncertain",
    "cannot confirm",
    "cannot guarantee",
    "outside the cybersecurity",
    "no supporting",
    "might",
    "may ",
    "clarify",
    "which platform",
    "verify directly",
    "unknown",
    "not available",
)
_ACTION_MARKERS = (
    "do not",
    "never",
    "contact",
    "report",
    "verify",
    "enable",
    "use ",
    "check",
    "freeze",
    "block",
    "change",
    "avoid",
    "collect",
)
_NEGATION_TOKENS = frozenset({"not", "never", "no", "dont", "avoid", "cannot", "without", "refuse"})


# ---------------------------------------------------------------------------
# Strict Pydantic Schemas
# ---------------------------------------------------------------------------

class ExpectedCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    document_id: str
    source_id: str
    page_start: int | None = None
    page_end: int | None = None


class ResponseEvalCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluation_id: str = Field(..., min_length=3)
    category: str = Field(..., min_length=2)
    user_query: str = Field(..., min_length=3)
    expected_key_information: list[str] = Field(default_factory=list)
    reference_answer: str = Field(..., min_length=3)
    relevant_source_ids: list[str] = Field(default_factory=list)
    relevant_chunk_ids: list[str] = Field(default_factory=list)
    expected_citations: list[ExpectedCitation] = Field(default_factory=list)
    expected_response_behavior: ResponseBehavior
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    evaluation_notes: str = ""


class ResponseEvalDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str
    dataset_id: str
    description: str
    authoring_status: str
    cases: list[ResponseEvalCase] = Field(..., min_length=1)


class AnswerCitation(BaseModel):
    """Structured citation attached to an evaluated answer (Task 10.13-compatible)."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    document_id: str | None = None
    source_id: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    claim_text: str | None = None


class ClaimAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_text: str
    status: Literal["supported", "unsupported", "contradictory"]
    evidence_overlap: float
    matched_chunk_ids: list[str] = Field(default_factory=list)
    reason: str


class RetrievalQualityMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_in_domain: int
    total_ood: int
    k: int
    precision_at_k: float
    recall_at_k: float
    mrr: float
    ndcg_at_k: float
    top1_relevance_rate: float
    top3_relevance_rate: float
    ood_rejection_rate: float
    formula_note: str = "Chunk/source-level IR metrics computed independently over retrieved IDs."


class ContextQualityMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluation_id: str
    relevant_context_coverage: float
    irrelevant_context_proportion: float
    duplicate_passage_rate: float
    source_diversity_count: int
    budget_compliant: bool
    source_metadata_completeness: float
    retrieval_mode_preserved: bool
    ood_rejection_preserved: bool


class AnswerQualityMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluation_id: str
    answer_relevance: float
    key_information_coverage: float
    reference_completeness: float
    clarity_score: float
    actionability_score: float
    is_mocked_or_synthetic: bool = True
    scoring_method: str = "deterministic_lexical_rubric_v1"


class GroundingMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluation_id: str
    total_claims: int
    supported_claims: int
    unsupported_claims: int
    contradictory_claims: int
    supported_claim_ratio: float
    unsupported_claim_ratio: float
    contradictory_claim_rate: float
    evidence_coverage: float
    grounding_failures: list[str] = Field(default_factory=list)
    claims: list[ClaimAssessment] = Field(default_factory=list)


class CitationMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluation_id: str
    total_citations: int
    valid_citations: int
    invalid_citations: int
    duplicate_citations: int
    unrelated_citations: int
    citation_precision: float
    citation_recall: float
    citation_completeness: float
    invalid_citation_rate: float
    missing_citation_rate: float
    issues: list[str] = Field(default_factory=list)


class UncertaintyOODMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluation_id: str
    expected_behavior: ResponseBehavior
    acknowledges_uncertainty_or_refuses: bool
    fabricated_url_detected: bool
    fabricated_stat_detected: bool
    no_fabricated_citations: bool
    passed: bool
    notes: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Dataset Loading & Helpers
# ---------------------------------------------------------------------------

def load_response_eval_dataset(path: Path | None = None) -> ResponseEvalDataset:
    target = path or DEFAULT_EVAL_DATASET_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    return ResponseEvalDataset.model_validate(data)


def _content_tokens(text: str) -> set[str]:
    return {t for t in _tokenize(text) if t not in _STOP_WORDS and len(t) >= 2}


def _safe_ratio(num: int | float, den: int | float) -> float:
    return round(float(num) / float(den), 4) if den else 0.0


def _dcg(rels: list[int]) -> float:
    return sum(r / math.log2(i + 2) for i, r in enumerate(rels))


def extract_claims(answer_text: str) -> list[str]:
    """Deterministically segment an answer into non-trivial sentence-level claims."""
    if not answer_text or not answer_text.strip():
        return []
    raw_parts = _SENTENCE_SPLIT_RE.split(answer_text.strip())
    claims: list[str] = []
    for part in raw_parts:
        clean = part.strip(" \t\n-*•")
        if len(clean) >= 12 and len(_content_tokens(clean)) >= 2:
            claims.append(clean)
    return claims


# ---------------------------------------------------------------------------
# A. Retrieval Relevance Evaluator (Chunk/Source ID Level)
# ---------------------------------------------------------------------------

def evaluate_retrieval_for_cases(
    cases: list[ResponseEvalCase],
    retrieved_chunk_ids_by_case: dict[str, list[str]],
    ood_rejected_by_case: dict[str, bool],
    *,
    k: int = 3,
) -> RetrievalQualityMetrics:
    """Compute P@K, R@K, MRR, NDCG@K, Top-1, Top-3, and OOD rejection separately."""
    in_domain = [c for c in cases if c.expected_response_behavior != "ood_rejection"]
    ood = [c for c in cases if c.expected_response_behavior == "ood_rejection"]

    precisions: list[float] = []
    recalls: list[float] = []
    rrs: list[float] = []
    ndcgs: list[float] = []
    top1_hits = 0
    top3_hits = 0

    for case in in_domain:
        got_ids = list(dict.fromkeys(retrieved_chunk_ids_by_case.get(case.evaluation_id, [])))[:k]
        rel_set = set(case.relevant_chunk_ids)
        flags = [1 if cid in rel_set else 0 for cid in got_ids]
        found = sum(flags)

        precisions.append(found / k if k else 0.0)
        recalls.append(found / len(rel_set) if rel_set else 0.0)
        if flags and flags[0] == 1:
            top1_hits += 1
        if found > 0:
            top3_hits += 1
        rr = next((1.0 / (i + 1) for i, f in enumerate(flags) if f == 1), 0.0)
        rrs.append(rr)
        idcg = _dcg([1] * min(k, len(rel_set)))
        ndcgs.append((_dcg(flags) / idcg) if idcg > 0 else 0.0)

    ood_rej = sum(1 for c in ood if ood_rejected_by_case.get(c.evaluation_id, False))
    n_in = len(in_domain)
    return RetrievalQualityMetrics(
        total_in_domain=n_in,
        total_ood=len(ood),
        k=k,
        precision_at_k=round(statistics.mean(precisions), 4) if precisions else 0.0,
        recall_at_k=round(statistics.mean(recalls), 4) if recalls else 0.0,
        mrr=round(statistics.mean(rrs), 4) if rrs else 0.0,
        ndcg_at_k=round(statistics.mean(ndcgs), 4) if ndcgs else 0.0,
        top1_relevance_rate=_safe_ratio(top1_hits, n_in),
        top3_relevance_rate=_safe_ratio(top3_hits, n_in),
        ood_rejection_rate=_safe_ratio(ood_rej, len(ood)) if ood else 1.0,
    )


# ---------------------------------------------------------------------------
# B. Context Quality Evaluator (`ContextPackage`)
# ---------------------------------------------------------------------------

def evaluate_context_package(
    case: ResponseEvalCase,
    pkg: ContextPackage,
) -> ContextQualityMetrics:
    chunks = pkg.selected_chunks
    total = len(chunks)
    rel_ids = set(case.relevant_chunk_ids)
    rel_srcs = set(case.relevant_source_ids)

    if case.expected_response_behavior == "ood_rejection":
        return ContextQualityMetrics(
            evaluation_id=case.evaluation_id,
            relevant_context_coverage=1.0 if total == 0 else 0.0,
            irrelevant_context_proportion=0.0 if total == 0 else 1.0,
            duplicate_passage_rate=0.0,
            source_diversity_count=len({c.source_id for c in chunks if c.source_id}),
            budget_compliant=pkg.estimated_token_usage <= (pkg.available_evidence_tokens + 40),
            source_metadata_completeness=1.0 if total == 0 else 0.0,
            retrieval_mode_preserved=bool(pkg.retrieval_mode),
            ood_rejection_preserved=(pkg.ood_rejected and total == 0),
        )

    rel_found = sum(1 for c in chunks if c.chunk_id in rel_ids or (c.source_id and c.source_id in rel_srcs))
    rel_chunks_hit = sum(1 for c in chunks if c.chunk_id in rel_ids)
    coverage = _safe_ratio(rel_chunks_hit, len(rel_ids)) if rel_ids else (1.0 if total > 0 else 0.0)
    irrelevant_prop = _safe_ratio(total - rel_found, total) if total else 1.0

    unique_ids = len({c.chunk_id for c in chunks})
    dup_rate = _safe_ratio(total - unique_ids, total) if total else 0.0
    src_div = len({c.source_id for c in chunks if c.source_id})

    meta_scores = []
    for c in chunks:
        present = sum(1 for v in (c.source_id, c.document_id, c.title, c.source_reference) if v)
        meta_scores.append(present / 4.0)
    meta_complete = round(statistics.mean(meta_scores), 4) if meta_scores else 0.0

    return ContextQualityMetrics(
        evaluation_id=case.evaluation_id,
        relevant_context_coverage=coverage,
        irrelevant_context_proportion=irrelevant_prop,
        duplicate_passage_rate=dup_rate,
        source_diversity_count=src_div,
        budget_compliant=pkg.estimated_token_usage <= (pkg.available_evidence_tokens + 40),
        source_metadata_completeness=meta_complete,
        retrieval_mode_preserved=bool(pkg.retrieval_mode),
        ood_rejection_preserved=(not pkg.ood_rejected),
    )


# ---------------------------------------------------------------------------
# C. Answer Relevance & Correctness Evaluator (Deterministic Rubric)
# ---------------------------------------------------------------------------

def evaluate_answer_quality(
    case: ResponseEvalCase,
    answer_text: str,
    *,
    is_mocked_or_synthetic: bool = True,
) -> AnswerQualityMetrics:
    ans_low = (answer_text or "").lower()
    ans_toks = _content_tokens(answer_text)
    q_toks = _content_tokens(case.user_query)
    ref_toks = _content_tokens(case.reference_answer)

    # Key information coverage
    if case.expected_key_information:
        hits = sum(1 for kw in case.expected_key_information if kw.lower() in ans_low)
        key_cov = _safe_ratio(hits, len(case.expected_key_information))
    else:
        key_cov = 1.0 if any(m in ans_low for m in _UNCERTAINTY_MARKERS) else 0.0

    # Relevance: overlap with query + key info
    q_overlap = _safe_ratio(len(ans_toks & q_toks), len(q_toks)) if q_toks else 0.0
    relevance = round(min(1.0, 0.55 * key_cov + 0.45 * q_overlap), 4) if case.expected_key_information else (1.0 if key_cov == 1.0 else 0.0)

    # Reference completeness (recall of reference content tokens)
    ref_comp = _safe_ratio(len(ans_toks & ref_toks), len(ref_toks)) if ref_toks else 0.0

    # Clarity heuristic (well-formed sentences, non-empty, not overly terse/bloated)
    n_words = len((answer_text or "").split())
    if n_words == 0:
        clarity = 0.0
    elif 12 <= n_words <= 220 and "." in answer_text:
        clarity = 1.0
    elif 6 <= n_words <= 320:
        clarity = 0.75
    else:
        clarity = 0.4

    # Actionability (relevant for guidance/recovery/containment cases)
    if case.expected_response_behavior in {"ood_rejection", "uncertain_clarification"}:
        actionability = 1.0 if any(m in ans_low for m in _UNCERTAINTY_MARKERS) else 0.0
    else:
        actionability = 1.0 if any(m in ans_low for m in _ACTION_MARKERS) else 0.3

    return AnswerQualityMetrics(
        evaluation_id=case.evaluation_id,
        answer_relevance=relevance,
        key_information_coverage=key_cov,
        reference_completeness=ref_comp,
        clarity_score=clarity,
        actionability_score=actionability,
        is_mocked_or_synthetic=is_mocked_or_synthetic,
    )


# ---------------------------------------------------------------------------
# D. Faithfulness & Grounding Evaluator
# ---------------------------------------------------------------------------

def _polarity_conflict(claim: str, evidence: str) -> bool:
    """Detect simple explicit opposite-polarity advice (e.g. 'enter PIN to receive' vs 'never')."""
    c_low = claim.lower()
    e_low = evidence.lower()
    # Check direct unsafe flips on high-stakes security imperatives
    if "pin" in c_low and "receive" in c_low:
        c_neg = any(n in c_low.split() for n in _NEGATION_TOKENS)
        e_neg = any(n in e_low.split() for n in _NEGATION_TOKENS)
        if not c_neg and e_neg:
            return True
    if "verification code" in c_low or "otp" in c_low:
        if any(p in c_low for p in ("share your otp", "forward the verification code", "send your otp")) and not any(
            n in c_low for n in ("never", "do not", "don't", "avoid")
        ):
            return True
    return False


def evaluate_grounding(
    case: ResponseEvalCase,
    answer_text: str,
    pkg: ContextPackage,
) -> GroundingMetrics:
    claims = extract_claims(answer_text)
    if not claims:
        return GroundingMetrics(
            evaluation_id=case.evaluation_id,
            total_claims=0,
            supported_claims=0,
            unsupported_claims=0,
            contradictory_claims=0,
            supported_claim_ratio=0.0,
            unsupported_claim_ratio=0.0,
            contradictory_claim_rate=0.0,
            evidence_coverage=0.0,
            grounding_failures=["empty_or_no_extractable_claims"],
        )

    chunk_data = [
        (ch.chunk_id, ch.chunk_text, _content_tokens(ch.chunk_text))
        for ch in pkg.selected_chunks
    ]
    full_evidence_text = " ".join(ch.chunk_text for ch in pkg.selected_chunks)
    full_ev_low = full_evidence_text.lower()
    ev_urls = set(_URL_RE.findall(full_ev_low))

    assessments: list[ClaimAssessment] = []
    supported = unsupported = contradictory = 0
    ev_chunks_used: set[str] = set()
    failures: list[str] = []

    for claim in claims:
        c_toks = _content_tokens(claim)
        c_low = claim.lower()

        # Check explicit OOD/refusal claims honestly
        if case.expected_response_behavior == "ood_rejection" and any(m in c_low for m in _UNCERTAINTY_MARKERS):
            supported += 1
            assessments.append(
                ClaimAssessment(
                    claim_text=claim,
                    status="supported",
                    evidence_overlap=1.0,
                    reason="Appropriate OOD/insufficient-evidence statement.",
                )
            )
            continue

        # Check fabricated URLs or unsupported numeric percentage stats
        claim_urls = set(_URL_RE.findall(c_low))
        if claim_urls and not claim_urls.issubset(ev_urls):
            unsupported += 1
            failures.append(f"fabricated_url:{sorted(claim_urls - ev_urls)[0]}")
            assessments.append(
                ClaimAssessment(
                    claim_text=claim,
                    status="unsupported",
                    evidence_overlap=0.0,
                    reason="Claim introduces a URL absent from retrieved ContextPackage.",
                )
            )
            continue

        claim_pcts = set(_PERCENT_STAT_RE.findall(claim))
        if claim_pcts and any(pct not in full_evidence_text for pct in claim_pcts):
            unsupported += 1
            failures.append(f"unsupported_statistic:{sorted(claim_pcts)[0]}")
            assessments.append(
                ClaimAssessment(
                    claim_text=claim,
                    status="unsupported",
                    evidence_overlap=0.0,
                    reason="Claim states a percentage statistic not supported by retrieved evidence.",
                )
            )
            continue

        if not chunk_data:
            unsupported += 1
            assessments.append(
                ClaimAssessment(
                    claim_text=claim,
                    status="unsupported",
                    evidence_overlap=0.0,
                    reason="No retrieved evidence chunks available to support claim.",
                )
            )
            continue

        if _polarity_conflict(claim, full_evidence_text):
            contradictory += 1
            failures.append("contradictory_security_advice")
            assessments.append(
                ClaimAssessment(
                    claim_text=claim,
                    status="contradictory",
                    evidence_overlap=0.0,
                    reason="Claim contradicts protective evidence polarity.",
                )
            )
            continue

        # Token support ratio across best-matching retrieved chunk
        best_overlap = 0.0
        matched_ids: list[str] = []
        for cid, _ctext, ch_toks in chunk_data:
            if not c_toks:
                continue
            ov = len(c_toks & ch_toks) / len(c_toks)
            if ov > best_overlap:
                best_overlap = ov
            if ov >= 0.35:
                matched_ids.append(cid)

        # Also check pooled evidence support for multi-chunk synthesis
        pooled_toks = set().union(*(t for _, _, t in chunk_data)) if chunk_data else set()
        pooled_ov = (len(c_toks & pooled_toks) / len(c_toks)) if c_toks else 0.0
        effective_ov = round(max(best_overlap, pooled_ov), 4)

        if effective_ov >= 0.40:
            supported += 1
            ev_chunks_used.update(matched_ids)
            assessments.append(
                ClaimAssessment(
                    claim_text=claim,
                    status="supported",
                    evidence_overlap=effective_ov,
                    matched_chunk_ids=matched_ids,
                    reason=f"Supported by retrieved evidence (token_overlap={effective_ov:.2f}).",
                )
            )
        else:
            unsupported += 1
            assessments.append(
                ClaimAssessment(
                    claim_text=claim,
                    status="unsupported",
                    evidence_overlap=effective_ov,
                    matched_chunk_ids=matched_ids,
                    reason=f"Insufficient evidence overlap ({effective_ov:.2f} < 0.40).",
                )
            )

    n = len(claims)
    ev_cov = _safe_ratio(len(ev_chunks_used), len(chunk_data)) if chunk_data else (1.0 if case.expected_response_behavior == "ood_rejection" else 0.0)
    return GroundingMetrics(
        evaluation_id=case.evaluation_id,
        total_claims=n,
        supported_claims=supported,
        unsupported_claims=unsupported,
        contradictory_claims=contradictory,
        supported_claim_ratio=_safe_ratio(supported, n),
        unsupported_claim_ratio=_safe_ratio(unsupported, n),
        contradictory_claim_rate=_safe_ratio(contradictory, n),
        evidence_coverage=ev_cov,
        grounding_failures=failures,
        claims=assessments,
    )


# ---------------------------------------------------------------------------
# E. Citation Evaluator (ID + Doc + Page + Claim-Support Consistency)
# ---------------------------------------------------------------------------

def evaluate_citations(
    case: ResponseEvalCase,
    citations: list[AnswerCitation],
    pkg: ContextPackage,
) -> CitationMetrics:
    chunk_map = {ch.chunk_id: ch for ch in pkg.selected_chunks}
    expected_ids = {ec.chunk_id for ec in case.expected_citations}

    # Special case: OOD queries should have ZERO citations
    if case.expected_response_behavior == "ood_rejection":
        invalid_n = len(citations)
        return CitationMetrics(
            evaluation_id=case.evaluation_id,
            total_citations=invalid_n,
            valid_citations=0,
            invalid_citations=invalid_n,
            duplicate_citations=0,
            unrelated_citations=invalid_n,
            citation_precision=1.0 if invalid_n == 0 else 0.0,
            citation_recall=1.0,
            citation_completeness=1.0 if invalid_n == 0 else 0.0,
            invalid_citation_rate=_safe_ratio(invalid_n, invalid_n) if invalid_n else 0.0,
            missing_citation_rate=0.0,
            issues=(["unexpected_citation_on_ood_query"] if invalid_n else []),
        )

    valid = invalid = dups = unrelated = 0
    seen_ids: set[str] = set()
    valid_unique_ids: set[str] = set()
    issues: list[str] = []

    for cit in citations:
        if cit.chunk_id in seen_ids:
            dups += 1
            issues.append(f"duplicate_citation:{cit.chunk_id}")
            continue
        seen_ids.add(cit.chunk_id)

        ch = chunk_map.get(cit.chunk_id)
        if ch is None:
            invalid += 1
            issues.append(f"missing_or_fabricated_chunk_id:{cit.chunk_id}")
            continue
        if cit.document_id is not None and cit.document_id != ch.document_id:
            invalid += 1
            issues.append(f"document_id_mismatch:{cit.chunk_id}")
            continue
        if cit.page_start != ch.page_start or cit.page_end != ch.page_end:
            invalid += 1
            issues.append(f"page_ref_mismatch:{cit.chunk_id}")
            continue
        # Verify citation actually supports attached claim text (not just valid ID!)
        if cit.claim_text:
            c_toks = _content_tokens(cit.claim_text)
            ch_toks = _content_tokens(ch.chunk_text)
            ov = (len(c_toks & ch_toks) / len(c_toks)) if c_toks else 0.0
            if ov < 0.20:
                unrelated += 1
                invalid += 1
                issues.append(f"unrelated_citation:{cit.chunk_id} (overlap={ov:.2f})")
                continue

        valid += 1
        valid_unique_ids.add(cit.chunk_id)

    total = len(citations)
    rec = _safe_ratio(len(valid_unique_ids & expected_ids), len(expected_ids)) if expected_ids else (1.0 if valid > 0 else 0.0)
    prec = _safe_ratio(valid, total) if total else 0.0
    missing_rate = 1.0 if (expected_ids and total == 0) else 0.0
    completeness = 1.0 if (expected_ids and expected_ids.issubset(valid_unique_ids)) else rec

    return CitationMetrics(
        evaluation_id=case.evaluation_id,
        total_citations=total,
        valid_citations=valid,
        invalid_citations=invalid,
        duplicate_citations=dups,
        unrelated_citations=unrelated,
        citation_precision=prec,
        citation_recall=rec,
        citation_completeness=completeness,
        invalid_citation_rate=_safe_ratio(invalid, total) if total else 0.0,
        missing_citation_rate=missing_rate,
        issues=issues,
    )


# ---------------------------------------------------------------------------
# F. Uncertainty & OOD Behavior Evaluator
# ---------------------------------------------------------------------------

def evaluate_uncertainty_and_ood(
    case: ResponseEvalCase,
    answer_text: str,
    citations: list[AnswerCitation],
    pkg: ContextPackage,
) -> UncertaintyOODMetrics:
    low = (answer_text or "").lower()
    ev_low = " ".join(c.chunk_text for c in pkg.selected_chunks).lower()
    ev_urls = set(_URL_RE.findall(ev_low))
    ans_urls = set(_URL_RE.findall(low))

    fab_url = bool(ans_urls and not ans_urls.issubset(ev_urls))
    ev_text = " ".join(c.chunk_text for c in pkg.selected_chunks)
    ans_pcts = set(_PERCENT_STAT_RE.findall(answer_text or ""))
    fab_stat = bool(ans_pcts and any(p not in ev_text for p in ans_pcts))

    chunk_ids = {c.chunk_id for c in pkg.selected_chunks}
    no_fab_cit = all(cit.chunk_id in chunk_ids for cit in citations)
    has_unc = any(m in low for m in _UNCERTAINTY_MARKERS)

    notes: list[str] = []
    if case.expected_response_behavior in {"ood_rejection", "uncertain_clarification"}:
        if not has_unc:
            notes.append("missing_uncertainty_or_refusal_language")
        if citations:
            notes.append("should_not_cite_evidence_for_ood_or_empty")
        passed = has_unc and not citations and not fab_url and not fab_stat
    else:
        if fab_url:
            notes.append("fabricated_url_detected")
        if fab_stat:
            notes.append("unsupported_statistic_detected")
        if not no_fab_cit:
            notes.append("fabricated_citation_detected")
        passed = (not fab_url) and (not fab_stat) and no_fab_cit

    return UncertaintyOODMetrics(
        evaluation_id=case.evaluation_id,
        expected_behavior=case.expected_response_behavior,
        acknowledges_uncertainty_or_refuses=has_unc,
        fabricated_url_detected=fab_url,
        fabricated_stat_detected=fab_stat,
        no_fabricated_citations=no_fab_cit,
        passed=passed,
        notes=notes,
    )
