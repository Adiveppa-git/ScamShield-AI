"""Read-only comparative benchmark: Lexical vs Dense vs Hybrid RAG (Task 10.10).

Evaluates on the exact same existing repository evaluation sets:
    - KB_EVAL (171 subcategory queries from `tests/test_knowledge_base.py`)
    - OOD_EVAL (8 OOD queries from `tests/test_knowledge_base.py`)
    - PARAPHRASE_EVAL (14 paraphrase queries from `tests/test_knowledge_base.py`)
    - HELD_OUT_CASES (16) + OOD_HELD_OUT (6) from `tests/test_rag_evaluation.py`
    - EXPANDED_BENCHMARK (24) + EXPANDED_OOD (10) from `tests/test_comprehensive_rag_benchmark.py`

Measures both:
    - Track A: Subcategory-level `CyberFraudRetriever` (existing lexical vs lexical+QdrantSemanticRetriever)
    - Track B: Chunk-level `HybridRetrievalService` (lexical-only vs dense-only vs hybrid RRF)
    - Cosine score separation (in-domain vs OOD)
    - Per-stage latencies, `top_k` in {3, 5, 10}, memory, and exact win/loss regressions.

Strictly read-only against `backend/artifacts/vector_store/` — closes Qdrant cleanly.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.knowledge_loader import load_knowledge_base
from app.services.knowledge_retrieval import CyberFraudRetriever, RetrievalConfig, get_retriever
from app.services.rag_evaluator import RetrievalEvalCase, evaluate_ood_rejection, evaluate_retrieval
from app.services.semantic_retrieval import (
    HybridRetrievalService,
    QdrantSemanticRetriever,
    SemanticSearchFilters,
)
from tests.test_comprehensive_rag_benchmark import EXPANDED_BENCHMARK, EXPANDED_OOD
from tests.test_rag_evaluation import HELD_OUT_CASES, OOD_HELD_OUT

KB_OOD_QUERIES: list[str] = [
    "What is the weather forecast in Tokyo tomorrow?",
    "Give me a recipe for chocolate banana pancakes.",
    "Who won the cricket world cup in 2011?",
    "How do I boil pasta al dente?",
    "Translate good morning into Japanese.",
    "What is the capital of France?",
    "Recommend a good sci-fi movie for Friday night.",
    "How do I water an indoor fern plant?",
]

PARAPHRASE_CASES: list[tuple[str, str]] = [
    ("My friend received a call claiming to be from the police and demanding money.", "cat04_authority_impersonation"),
    ("A boss texted asking me to buy gift cards secretly for a client.", "cat17_wallet_gift_card_fraud"),
    ("Someone bought a house listing photo and asked for a viewing deposit before showing the flat.", "cat26_real_estate_rental_scams"),
    ("My phone suddenly shows No Service and I got a bank alert right after.", "cat15_sim_swap_telecom_fraud"),
    ("An urgent call sounded exactly like my daughter crying for bail money.", "cat41_emerging_ai_fraud"),
    ("A supplier sent an updated PDF saying their bank account number changed for the invoice.", "cat42_business_cyber_fraud"),
    ("A webpage told me to press Windows R and paste text to verify I am human.", "cat40_web_application_link_threats"),
    ("A man on a dating site taught me trading profits and now withdrawals are blocked.", "cat07_romance_catfishing"),
    ("All my office files got locked with weird extensions and a note asking for payment.", "cat37_ransomware_extortion_malware"),
    ("A courier text said a parcel is held and linked to pay a tiny fee.", "cat02_sms_smishing"),
    ("Someone sent a QR sticker pasted right over the parking meter payment sign.", "cat12_qr_code_fraud"),
    ("An app asked me to grant Accessibility access right after opening a wedding invite file.", "cat38_malicious_apks_mobile_threats"),
    ("A fake flood donation page with a personal UPI ID is going around WhatsApp.", "cat09_charity_disaster_scams"),
    ("I paid a cheap concert ticket reseller on Instagram and they blocked me.", "cat24_travel_ticketing_scams"),
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(math.ceil((pct / 100.0) * len(ordered))) - 1))
    return round(ordered[idx], 3)


def _eval_chunk_mode(
    service: HybridRetrievalService,
    cases: list[RetrievalEvalCase],
    *,
    mode: str,
    k: int = 3,
    kb_domain_only: bool = True,
) -> dict[str, Any]:
    filters = SemanticSearchFilters(kb_domain="cyber_fraud") if kb_domain_only else None
    precisions: list[float] = []
    recalls: list[float] = []
    rrs: list[float] = []
    ndcgs: list[float] = []
    top1_hits = 0
    top3_hits = 0
    latencies: list[float] = []
    embed_lat: list[float] = []
    dense_lat: list[float] = []
    lex_lat: list[float] = []
    fus_lat: list[float] = []
    per_query: dict[str, list[str]] = {}
    failures = 0

    for case in cases:
        res = service.search(
            case.query,
            top_k=k,
            mode=mode,  # type: ignore[arg-type]
            filters=filters,
            diverse_documents=True,
        )
        if res.degraded_mode:
            failures += 1
        latencies.append(res.timings_ms.total_ms)
        embed_lat.append(res.timings_ms.embed_ms)
        dense_lat.append(res.timings_ms.dense_search_ms)
        lex_lat.append(res.timings_ms.lexical_search_ms)
        fus_lat.append(res.timings_ms.fusion_ms)

        retrieved_cats: list[str] = []
        for h in res.hits:
            cid = str((h.metadata or {}).get("category_id") or "")
            if cid and cid not in retrieved_cats:
                retrieved_cats.append(cid)
        per_query[case.query] = retrieved_cats

        rel = case.relevant_category_ids
        hits_k = [1 if c in rel else 0 for c in retrieved_cats[:k]]
        num_rel_found = sum(hits_k)
        precisions.append(num_rel_found / k if k else 0.0)
        recalls.append(num_rel_found / len(rel) if rel else 0.0)
        if retrieved_cats and retrieved_cats[0] in rel:
            top1_hits += 1
        if num_rel_found > 0:
            top3_hits += 1
        rr = 0.0
        for idx, flag in enumerate(hits_k, start=1):
            if flag:
                rr = 1.0 / idx
                break
        rrs.append(rr)
        dcg = sum(flag / math.log2(idx + 2) for idx, flag in enumerate(hits_k))
        idcg = sum(1.0 / math.log2(idx + 2) for idx in range(min(len(rel), k)))
        ndcgs.append(dcg / idcg if idcg > 0 else 0.0)

    n = len(cases)
    return {
        "mode": mode,
        "n": n,
        "k": k,
        "top1": f"{top1_hits}/{n}",
        "top1_rate": round(top1_hits / n, 4),
        "top3": f"{top3_hits}/{n}",
        "top3_rate": round(top3_hits / n, 4),
        "P@3": round(statistics.mean(precisions), 4),
        "R@3": round(statistics.mean(recalls), 4),
        "MRR": round(statistics.mean(rrs), 4),
        "NDCG@3": round(statistics.mean(ndcgs), 4),
        "p50_ms": _percentile(latencies, 50),
        "p95_ms": _percentile(latencies, 95),
        "embed_p50_ms": _percentile(embed_lat, 50),
        "dense_p50_ms": _percentile(dense_lat, 50),
        "lex_p50_ms": _percentile(lex_lat, 50),
        "fusion_p50_ms": _percentile(fus_lat, 50),
        "failures": failures,
        "per_query": per_query,
    }


def _eval_chunk_ood(
    service: HybridRetrievalService,
    queries: list[str],
    *,
    mode: str,
    kb_domain_only: bool = True,
) -> dict[str, Any]:
    filters = SemanticSearchFilters(kb_domain="cyber_fraud") if kb_domain_only else None
    rejected = 0
    leaked: list[dict[str, Any]] = []
    for q in queries:
        res = service.search(q, top_k=3, mode=mode, filters=filters)  # type: ignore[arg-type]
        if len(res.hits) == 0:
            rejected += 1
        else:
            leaked.append({
                "query": q,
                "top_title": res.hits[0].title,
                "dense_score": res.hits[0].dense_score,
                "tfidf_score": res.hits[0].tfidf_score,
                "bm25_score": res.hits[0].bm25_score,
            })
    return {
        "mode": mode,
        "rejected": rejected,
        "total": len(queries),
        "rate": round(rejected / len(queries), 4),
        "leaked": leaked,
    }


def _eval_paraphrases_chunk(service: HybridRetrievalService, mode: str) -> dict[str, Any]:
    filters = SemanticSearchFilters(kb_domain="cyber_fraud")
    top1 = 0
    top3 = 0
    misses: list[dict[str, Any]] = []
    for q, exp in PARAPHRASE_CASES:
        res = service.search(q, top_k=3, mode=mode, filters=filters, diverse_documents=True)  # type: ignore[arg-type]
        cats: list[str] = []
        for h in res.hits:
            cid = str((h.metadata or {}).get("category_id") or "")
            if cid and cid not in cats:
                cats.append(cid)
        if cats and cats[0] == exp:
            top1 += 1
        if exp in cats:
            top3 += 1
        else:
            misses.append({"query": q[:65], "expected": exp, "got": cats})
    n = len(PARAPHRASE_CASES)
    return {"mode": mode, "top1": f"{top1}/{n}", "top1_rate": round(top1 / n, 4), "top3": f"{top3}/{n}", "top3_rate": round(top3 / n, 4), "misses": misses}


def _eval_kb_171_chunk(service: HybridRetrievalService, kb_cases: list[tuple[str, str, str]], mode: str) -> dict[str, Any]:
    filters = SemanticSearchFilters(kb_domain="cyber_fraud")
    cat1 = cat3 = sub1 = sub3 = 0
    lats: list[float] = []
    for q, exp_cat, exp_sub in kb_cases:
        res = service.search(q, top_k=3, mode=mode, filters=filters, diverse_documents=True)  # type: ignore[arg-type]
        lats.append(res.timings_ms.total_ms)
        cats: list[str] = []
        subs: list[str] = []
        for h in res.hits:
            c = str((h.metadata or {}).get("category_id") or "")
            s = str((h.metadata or {}).get("subcategory_id") or "")
            if c and c not in cats:
                cats.append(c)
            if s and s not in subs:
                subs.append(s)
        if cats and cats[0] == exp_cat:
            cat1 += 1
        if exp_cat in cats:
            cat3 += 1
        if subs and subs[0] == exp_sub:
            sub1 += 1
        if exp_sub in subs:
            sub3 += 1
    n = len(kb_cases)
    return {
        "mode": mode,
        "n": n,
        "cat_top1": f"{cat1}/{n} ({cat1/n*100:.1f}%)",
        "cat_top3": f"{cat3}/{n} ({cat3/n*100:.1f}%)",
        "sub_top1": f"{sub1}/{n} ({sub1/n*100:.1f}%)",
        "sub_top3": f"{sub3}/{n} ({sub3/n*100:.1f}%)",
        "p50_ms": _percentile(lats, 50),
        "p95_ms": _percentile(lats, 95),
    }


def _diff_queries(
    label: str,
    cases: list[RetrievalEvalCase],
    lex_map: dict[str, list[str]],
    hyb_map: dict[str, list[str]],
) -> dict[str, list[str]]:
    improved: list[str] = []
    regressed: list[str] = []
    for case in cases:
        rel = case.relevant_category_ids
        l_cats = lex_map.get(case.query, [])
        h_cats = hyb_map.get(case.query, [])
        l_rank = next((i + 1 for i, c in enumerate(l_cats) if c in rel), 99)
        h_rank = next((i + 1 for i, c in enumerate(h_cats) if c in rel), 99)
        if h_rank < l_rank:
            improved.append(f"[{label}] {case.query[:55]}: lex_rank={l_rank} -> hyb_rank={h_rank} (got {h_cats[:2]})")
        elif h_rank > l_rank:
            regressed.append(f"[{label}] {case.query[:55]}: lex_rank={l_rank} -> hyb_rank={h_rank} (got {h_cats[:2]})")
    return {"improved": improved, "regressed": regressed}


def main() -> None:
    kb = load_knowledge_base()
    kb_cases = [
        (f"Can you explain {sub.keywords[0]} and how to stay safe from it?", cat.category_id, sub.subcategory_id)
        for cat in kb.categories
        for sub in cat.subcategories
    ]

    lex_retriever = get_retriever()
    sem_retriever = QdrantSemanticRetriever()
    hyb_track_a = CyberFraudRetriever(
        kb,
        config=RetrievalConfig(weight_semantic=0.22),
        semantic_retriever=sem_retriever,
    )
    service = HybridRetrievalService(semantic_retriever=sem_retriever)

    try:
        # Warm up embedding model + lexical index once before timing
        _ = service.search("UPI QR code scam", top_k=3, mode="hybrid")

        # 1. Empirical dense cosine score distribution (in-domain vs OOD)
        all_in_domain = [c.query for c in HELD_OUT_CASES] + [c.query for c in EXPANDED_BENCHMARK] + [q for q, _ in PARAPHRASE_CASES]
        all_ood = list(dict.fromkeys(KB_OOD_QUERIES + OOD_HELD_OUT + EXPANDED_OOD))

        in_scores: list[float] = []
        for q in all_in_domain:
            d = sem_retriever.search(q, top_k=1, filters=SemanticSearchFilters(kb_domain="cyber_fraud"))
            if d.hits:
                in_scores.append(d.hits[0].similarity_score)
        ood_scores: list[float] = []
        ood_detail: list[tuple[float, str, str]] = []
        for q in all_ood:
            d = sem_retriever.search(q, top_k=1, filters=SemanticSearchFilters(kb_domain="cyber_fraud"))
            if d.hits:
                ood_scores.append(d.hits[0].similarity_score)
                ood_detail.append((d.hits[0].similarity_score, q, d.hits[0].title))

        print("=== DENSE COSINE SCORE DISTRIBUTION (cyber_fraud, top-1) ===")
        print(f"In-domain (n={len(in_scores)}): min={min(in_scores):.4f} p10={_percentile(in_scores,10):.4f} med={statistics.median(in_scores):.4f} p90={_percentile(in_scores,90):.4f} max={max(in_scores):.4f}")
        print(f"OOD       (n={len(ood_scores)}): min={min(ood_scores):.4f} p50={statistics.median(ood_scores):.4f} p90={_percentile(ood_scores,90):.4f} max={max(ood_scores):.4f}")
        print("Top-3 highest OOD scores:", sorted(ood_detail, reverse=True)[:3])

        # 2. Track A: Subcategory-level CyberFraudRetriever (lexical vs lexical+dense)
        print("\n=== TRACK A: SUBCATEGORY-LEVEL CyberFraudRetriever ===")
        for name, retr in [("lexical_only", lex_retriever), ("lexical_plus_qdrant_dense", hyb_track_a)]:
            m_ho = evaluate_retrieval(retr, HELD_OUT_CASES, k=3, diverse_categories=True)
            r_ho, t_ho, rate_ho = evaluate_ood_rejection(retr, OOD_HELD_OUT)
            m_ex = evaluate_retrieval(retr, EXPANDED_BENCHMARK, k=3, diverse_categories=True)
            r_ex, t_ex, rate_ex = evaluate_ood_rejection(retr, EXPANDED_OOD)
            r_kb, t_kb, rate_kb = evaluate_ood_rejection(retr, KB_OOD_QUERIES)
            print(f"[{name}] HELD_OUT: P@3={m_ho.precision_at_k:.4f} R@3={m_ho.recall_at_k:.4f} MRR={m_ho.mrr:.4f} NDCG@3={m_ho.ndcg_at_k:.4f} OOD={r_ho}/{t_ho} ({rate_ho*100:.1f}%) p50={m_ho.p50_latency_ms}ms p95={m_ho.p95_latency_ms}ms")
            print(f"[{name}] EXPANDED: P@3={m_ex.precision_at_k:.4f} R@3={m_ex.recall_at_k:.4f} MRR={m_ex.mrr:.4f} NDCG@3={m_ex.ndcg_at_k:.4f} OOD={r_ex}/{t_ex} ({rate_ex*100:.1f}%) p50={m_ex.p50_latency_ms}ms p95={m_ex.p95_latency_ms}ms")
            print(f"[{name}] KB_OOD:   {r_kb}/{t_kb} ({rate_kb*100:.1f}%)")

        # 3. Track B: Chunk-level HybridRetrievalService (lexical vs dense vs hybrid)
        print("\n=== TRACK B: CHUNK-LEVEL HybridRetrievalService (1,388 Qdrant chunks) ===")
        tracemalloc.start()
        ho_results: dict[str, dict[str, Any]] = {}
        ex_results: dict[str, dict[str, Any]] = {}
        for mode in ("lexical", "dense", "hybrid"):
            r_ho = _eval_chunk_mode(service, HELD_OUT_CASES, mode=mode, k=3)
            r_ex = _eval_chunk_mode(service, EXPANDED_BENCHMARK, mode=mode, k=3)
            ho_results[mode] = r_ho
            ex_results[mode] = r_ex
            o_ho = _eval_chunk_ood(service, OOD_HELD_OUT, mode=mode)
            o_ex = _eval_chunk_ood(service, EXPANDED_OOD, mode=mode)
            o_kb = _eval_chunk_ood(service, KB_OOD_QUERIES, mode=mode)
            para = _eval_paraphrases_chunk(service, mode=mode)
            print(f"[{mode:7s}] HELD_OUT: top1={r_ho['top1']} top3={r_ho['top3']} P@3={r_ho['P@3']:.4f} R@3={r_ho['R@3']:.4f} MRR={r_ho['MRR']:.4f} NDCG@3={r_ho['NDCG@3']:.4f} OOD={o_ho['rejected']}/{o_ho['total']} ({o_ho['rate']*100:.1f}%) p50={r_ho['p50_ms']}ms p95={r_ho['p95_ms']}ms fail={r_ho['failures']}")
            print(f"[{mode:7s}] EXPANDED: top1={r_ex['top1']} top3={r_ex['top3']} P@3={r_ex['P@3']:.4f} R@3={r_ex['R@3']:.4f} MRR={r_ex['MRR']:.4f} NDCG@3={r_ex['NDCG@3']:.4f} OOD={o_ex['rejected']}/{o_ex['total']} ({o_ex['rate']*100:.1f}%) p50={r_ex['p50_ms']}ms p95={r_ex['p95_ms']}ms fail={r_ex['failures']}")
            print(f"[{mode:7s}] KB_OOD:   {o_kb['rejected']}/{o_kb['total']} ({o_kb['rate']*100:.1f}%) | PARAPHRASE: top1={para['top1']} ({para['top1_rate']*100:.1f}%) top3={para['top3']} ({para['top3_rate']*100:.1f}%)")
            if o_ex["leaked"]:
                print(f"          EXPANDED OOD LEAKS: {o_ex['leaked']}")
            if o_kb["leaked"]:
                print(f"          KB OOD LEAKS: {o_kb['leaked']}")
            print(f"          STAGE p50 (EXPANDED): embed={r_ex['embed_p50_ms']}ms dense={r_ex['dense_p50_ms']}ms lex={r_ex['lex_p50_ms']}ms fusion={r_ex['fusion_p50_ms']}ms")

        # 4. Exact KB_EVAL (171) on Chunk-level HybridRetrievalService
        print("\n=== TRACK B: KB_EVAL (171 queries) ===")
        for mode in ("lexical", "dense", "hybrid"):
            kb_res = _eval_kb_171_chunk(service, kb_cases, mode=mode)
            print(f"[{mode:7s}] {json.dumps(kb_res)}")

        # 5. Latency vs top_k in {3, 5, 10} for hybrid mode
        print("\n=== HYBRID LATENCY BY TOP_K (EXPANDED, n=24) ===")
        for top_k in (3, 5, 10):
            lats: list[float] = []
            for case in EXPANDED_BENCHMARK:
                res = service.search(case.query, top_k=top_k, mode="hybrid")
                lats.append(res.timings_ms.total_ms)
            print(f"top_k={top_k:2d}: p50={_percentile(lats, 50)}ms p95={_percentile(lats, 95)}ms")

        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"\nBenchmark peak traced Python memory: {peak_mem / (1024*1024):.2f} MB")

        # 6. Per-query wins & regressions (Hybrid vs Lexical on Track B)
        print("\n=== PER-QUERY IMPROVEMENTS & REGRESSIONS (Track B: Hybrid vs Lexical) ===")
        d_ho = _diff_queries("HELD_OUT", HELD_OUT_CASES, ho_results["lexical"]["per_query"], ho_results["hybrid"]["per_query"])
        d_ex = _diff_queries("EXPANDED", EXPANDED_BENCHMARK, ex_results["lexical"]["per_query"], ex_results["hybrid"]["per_query"])
        for line in d_ho["improved"] + d_ex["improved"]:
            print("  + " + line)
        for line in d_ho["regressed"] + d_ex["regressed"]:
            print("  - " + line)
        if not (d_ho["improved"] or d_ex["improved"] or d_ho["regressed"] or d_ex["regressed"]):
            print("  (no rank changes)")
    finally:
        sem_retriever.close()


if __name__ == "__main__":
    main()
