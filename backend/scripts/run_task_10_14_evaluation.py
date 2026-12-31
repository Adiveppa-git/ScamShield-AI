"""Final reproducible Task 10.14 evaluation runner against actual Task 10.13 pipeline.

Evaluates:
    Task 10.10 Hybrid Retrieval -> Task 10.11 ContextPackage -> Task 10.12 Bridge
    -> Task 10.13 GroundedResponseService -> Task 10.14 Evaluator

Clearly separates:
    1. REAL local hybrid retrieval & ContextPackage quality metrics.
    2. ACTUAL Task 10.13 GroundedResponseService output metrics (`guided_local` fallback
       when live Gemini credentials are unconfigured — NEVER reported as Gemini output).
    3. Separate citation existence vs. semantic/lexical claim-support checks.
    4. Historical Task 10.14 synthetic/reference baseline (different methodology).
    5. Live Gemini API status (`NOT TESTED` when unconfigured).
"""

from __future__ import annotations

import json
import statistics
import sys
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.services.context_assembly import ContextAssemblyService, assemble_from_hybrid_result
from app.services.llm.grounded_response_service import GroundedResponseService
from app.services.rag_response_evaluator import (
    AnswerCitation,
    evaluate_answer_quality,
    evaluate_citations,
    evaluate_context_package,
    evaluate_grounding,
    evaluate_retrieval_for_cases,
    evaluate_uncertainty_and_ood,
    load_response_eval_dataset,
)
from app.services.semantic_retrieval import (
    HybridRetrievalService,
    HybridSearchHit,
    HybridSearchResult,
    QdrantSemanticRetriever,
    StageTimingsMs,
)
from app.services.vector_store_service import VectorStoreConnectionError


def _run_edge_case_probes(
    hyb: HybridRetrievalService,
    assembler: ContextAssemblyService,
    gen_service: GroundedResponseService,
) -> dict[str, dict]:
    probes: dict[str, dict] = {}

    # 1. Empty retrieval probe
    empty_res = HybridSearchResult(
        hits=[],
        query_used="unknown obscure cyber query",
        expanded_terms=[],
        requested_mode="hybrid",
        retrieval_mode="hybrid",
        degraded_mode=False,
        insufficient_evidence=True,
        ood_rejected=False,
        rrf_k=60,
        timings_ms=StageTimingsMs(),
        model_name="BAAI/bge-small-en-v1.5",
        collection_name="scamshield_knowledge_base",
    )
    empty_resp = gen_service.generate(assembler.assemble(empty_res))
    probes["empty_retrieval"] = {
        "status": empty_resp.status,
        "citations": len(empty_resp.citations),
        "provider": empty_resp.provider,
    }

    # 2. Degraded lexical-only fallback probe (real Qdrant failure mocked)
    with patch.object(
        hyb.semantic_retriever.vector_store,
        "initialize",
        side_effect=VectorStoreConnectionError("simulated Qdrant outage"),
    ):
        fb_h = hyb.search("phishing email credential harvesting", top_k=5, mode="hybrid")
    fb_pkg = assembler.assemble(fb_h)
    fb_resp = gen_service.generate(fb_pkg, retrieval_ms=fb_h.timings_ms.total_ms)
    probes["degraded_lexical_fallback"] = {
        "retrieval_mode": fb_resp.retrieval_mode,
        "degraded_mode": fb_resp.degraded_mode,
        "status": fb_resp.status,
        "citations": len(fb_resp.citations),
    }

    # 3. Missing metadata probe
    mm_res = HybridSearchResult(
        hits=[
            HybridSearchHit(
                final_rank=1,
                chunk_id="chk_nometa",
                point_id="pt_nometa",
                document_id="doc_nometa",
                source_id="",
                source_reference="",
                filename="",
                file_type="md",
                title="",
                section="",
                chunk_index=0,
                total_chunks=1,
                chunk_text="Never share an OTP or verification code over phone calls.",
                content_hash="h_nometa",
                rrf_score=0.04,
                retrieval_methods=["tfidf"],
                ranking_explanation="",
                metadata={},
            )
        ],
        query_used="shared otp",
        expanded_terms=[],
        requested_mode="hybrid",
        retrieval_mode="lexical_only",
        degraded_mode=False,
        insufficient_evidence=False,
        ood_rejected=False,
        rrf_k=60,
        timings_ms=StageTimingsMs(),
        model_name="BAAI/bge-small-en-v1.5",
        collection_name="scamshield_knowledge_base",
    )
    mm_resp = gen_service.generate(assemble_from_hybrid_result(mm_res))
    probes["missing_metadata"] = {
        "status": mm_resp.status,
        "source_id_invented": bool(mm_resp.citations[0].source_id) if mm_resp.citations else False,
        "source_ref_invented": bool(mm_resp.citations[0].source_reference) if mm_resp.citations else False,
    }

    # 4. Conflicting evidence probe
    cf_res = HybridSearchResult(
        hits=[
            HybridSearchHit(
                final_rank=1, chunk_id="chk_cf1", point_id="p1", document_id="d1",
                source_id="RBI", source_reference="https://www.rbi.org.in/", filename="a.md",
                file_type="md", title="A", section="S", chunk_index=0, total_chunks=1,
                chunk_text="Never share your PIN with anyone claiming to send cashback.",
                content_hash="hcf1", rrf_score=0.04, retrieval_methods=["tfidf"], ranking_explanation="", metadata={},
            ),
            HybridSearchHit(
                final_rank=2, chunk_id="chk_cf2", point_id="p2", document_id="d2",
                source_id="OTHER", source_reference="", filename="b.md",
                file_type="md", title="B", section="S", chunk_index=0, total_chunks=1,
                chunk_text="Always share your PIN to receive cashback immediately.",
                content_hash="hcf2", rrf_score=0.03, retrieval_methods=["tfidf"], ranking_explanation="", metadata={},
            ),
        ],
        query_used="cashback PIN",
        expanded_terms=[],
        requested_mode="hybrid",
        retrieval_mode="lexical_only",
        degraded_mode=False,
        insufficient_evidence=False,
        ood_rejected=False,
        rrf_k=60,
        timings_ms=StageTimingsMs(),
        model_name="BAAI/bge-small-en-v1.5",
        collection_name="scamshield_knowledge_base",
    )
    cf_resp = gen_service.generate(assemble_from_hybrid_result(cf_res))
    probes["conflicting_evidence"] = {
        "conflicting_evidence_detected": cf_resp.validation_summary.conflicting_evidence_detected,
        "mentions_conflict": "conflicting" in cf_resp.answer.lower(),
        "status": cf_resp.status,
    }
    return probes


def main() -> None:
    t_total = time.perf_counter()
    settings = get_settings()
    dataset = load_response_eval_dataset()
    live_gemini_ready = bool(
        settings.ASSISTANT_LLM_PROVIDER == "gemini"
        and settings.GEMINI_ENABLED
        and settings.GEMINI_API_KEY
        and settings.GEMINI_MODEL
    )

    sem = QdrantSemanticRetriever()
    hyb = HybridRetrievalService(semantic_retriever=sem)
    assembler = ContextAssemblyService()
    gen_service = GroundedResponseService(settings=settings)

    try:
        _ = hyb.search("UPI scam", top_k=3, mode="hybrid")
        tracemalloc.start()

        retrieved_ids: dict[str, list[str]] = {}
        ood_flags: dict[str, bool] = {}
        ctx_metrics = []
        ans_metrics = []
        gnd_metrics = []
        cit_metrics = []
        unc_metrics = []
        per_case_records = []

        ret_lat: list[float] = []
        asm_lat: list[float] = []
        gen_lat: list[float] = []
        gnd_lat: list[float] = []
        cit_lat: list[float] = []
        ev_cov_list: list[float] = []
        unverif_rates: list[float] = []
        bad_supporting_ids = 0
        cit_exists_ok = 0
        cit_total_checked = 0

        for case in dataset.cases:
            t_case = time.perf_counter()
            h_res = hyb.search(case.user_query, top_k=6, mode="hybrid")
            ret_lat.append(h_res.timings_ms.total_ms)
            retrieved_ids[case.evaluation_id] = [h.chunk_id for h in h_res.hits]
            ood_flags[case.evaluation_id] = bool(h_res.ood_rejected or len(h_res.hits) == 0)

            pkg = assembler.assemble(h_res)
            asm_lat.append(pkg.diagnostics.assembly_ms)
            ctx_metrics.append(evaluate_context_package(case, pkg))

            # ACTUAL Task 10.13 GroundedResponseService invocation
            resp = gen_service.generate(pkg, retrieval_ms=h_res.timings_ms.total_ms)
            gen_lat.append(resp.latencies_ms.total_ms)
            gnd_lat.append(resp.latencies_ms.grounding_validation_ms)
            cit_lat.append(resp.latencies_ms.citation_validation_ms)

            # Verify every supporting_chunk_id in Task 10.13 claim_grounding exists in ContextPackage
            pkg_ids = {c.chunk_id for c in pkg.selected_chunks}
            for clm in resp.claim_grounding:
                for scid in clm.supporting_chunk_ids:
                    if scid not in pkg_ids:
                        bad_supporting_ids += 1

            # Evaluate actual Task 10.13 answer, grounding, citations, OOD/uncertainty
            eval_cits = [
                AnswerCitation(
                    chunk_id=c.chunk_id,
                    document_id=c.document_id,
                    source_id=c.source_id,
                    page_start=c.page_start,
                    page_end=c.page_end,
                    claim_text=c.claim_reference,
                )
                for c in resp.citations
            ]
            for c in resp.citations:
                cit_total_checked += 1
                if c.chunk_id in pkg_ids:
                    cit_exists_ok += 1

            a_m = evaluate_answer_quality(case, resp.answer, is_mocked_or_synthetic=not live_gemini_ready)
            g_m = evaluate_grounding(case, resp.answer, pkg)
            c_m = evaluate_citations(case, eval_cits, pkg)
            u_m = evaluate_uncertainty_and_ood(case, resp.answer, eval_cits, pkg)
            ans_metrics.append(a_m)
            gnd_metrics.append(g_m)
            cit_metrics.append(c_m)
            unc_metrics.append(u_m)
            ev_cov_list.append(g_m.evidence_coverage)

            n_clm = len(resp.claim_grounding)
            n_unver = sum(1 for r in resp.claim_grounding if r.grounding_status == "unverifiable")
            unverif_rates.append((n_unver / n_clm) if n_clm else 0.0)

            per_case_records.append({
                "evaluation_id": case.evaluation_id,
                "category": case.category,
                "query": case.user_query,
                "retrieval_status": pkg.retrieval_status,
                "retrieval_mode": str(pkg.retrieval_mode),
                "context_id": pkg.context_id,
                "selected_chunk_count": pkg.selected_chunk_count,
                "response_status": resp.status,
                "response_provider": resp.provider,
                "response_model": resp.model,
                "citation_count": len(resp.citations),
                "claim_count": n_clm,
                "supported_claim_count": resp.validation_summary.supported_claims,
                "unsupported_claim_count": resp.validation_summary.unsupported_claims,
                "contradicted_claim_count": resp.validation_summary.contradicted_claims,
                "unverifiable_claim_count": n_unver,
                "grounding_status": "valid" if resp.validation_summary.grounding_valid else "flagged",
                "eval_latency_ms": round((time.perf_counter() - t_case) * 1000.0, 3),
                "answer_preview": resp.answer.replace("\n", " ")[:140],
            })

        edge_probes = _run_edge_case_probes(hyb, assembler, gen_service)
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        ret_summary = evaluate_retrieval_for_cases(dataset.cases, retrieved_ids, ood_flags, k=3)
        in_dom_ctx = [m for m in ctx_metrics if m.evaluation_id != "eval_15_out_of_domain"]
        ood_ctx = [m for m in ctx_metrics if m.evaluation_id == "eval_15_out_of_domain"]

        output = {
            "execution_mode": "live_gemini" if live_gemini_ready else "real_local_qdrant_plus_guided_local_fallback",
            "live_gemini_evaluation": "TESTED" if live_gemini_ready else "NOT TESTED (GEMINI_ENABLED/API_KEY/MODEL not configured)",
            "dataset_id": dataset.dataset_id,
            "total_cases": len(dataset.cases),
            "bad_supporting_chunk_ids_in_task_10_13": bad_supporting_ids,
            "real_retrieval_metrics": ret_summary.model_dump(),
            "real_context_quality_summary": {
                "in_domain_mean_relevant_coverage": round(statistics.mean(m.relevant_context_coverage for m in in_dom_ctx), 4),
                "in_domain_mean_irrelevant_proportion": round(statistics.mean(m.irrelevant_context_proportion for m in in_dom_ctx), 4),
                "mean_duplicate_passage_rate": round(statistics.mean(m.duplicate_passage_rate for m in ctx_metrics), 4),
                "in_domain_mean_source_diversity": round(statistics.mean(m.source_diversity_count for m in in_dom_ctx), 2),
                "budget_compliant_rate": round(sum(1 for m in ctx_metrics if m.budget_compliant) / len(ctx_metrics), 4),
                "in_domain_mean_metadata_completeness": round(statistics.mean(m.source_metadata_completeness for m in in_dom_ctx), 4),
                "retrieval_mode_preserved_rate": round(sum(1 for m in ctx_metrics if m.retrieval_mode_preserved) / len(ctx_metrics), 4),
                "ood_rejection_preserved": all(m.ood_rejection_preserved for m in ood_ctx),
            },
            "actual_task_10_13_response_metrics": {
                "mean_answer_relevance": round(statistics.mean(m.answer_relevance for m in ans_metrics), 4),
                "mean_key_information_coverage": round(statistics.mean(m.key_information_coverage for m in ans_metrics), 4),
                "mean_reference_completeness": round(statistics.mean(m.reference_completeness for m in ans_metrics), 4),
                "mean_clarity_score": round(statistics.mean(m.clarity_score for m in ans_metrics), 4),
                "mean_actionability_score": round(statistics.mean(m.actionability_score for m in ans_metrics), 4),
                "mean_supported_claim_ratio": round(statistics.mean(m.supported_claim_ratio for m in gnd_metrics), 4),
                "mean_unsupported_claim_ratio": round(statistics.mean(m.unsupported_claim_ratio for m in gnd_metrics), 4),
                "mean_contradictory_claim_rate": round(statistics.mean(m.contradictory_claim_rate for m in gnd_metrics), 4),
                "mean_unverifiable_claim_rate": round(statistics.mean(unverif_rates), 4),
                "mean_evidence_coverage": round(statistics.mean(ev_cov_list), 4),
                "citation_existence_rate": round(cit_exists_ok / cit_total_checked, 4) if cit_total_checked else 1.0,
                "mean_citation_precision_with_claim_support": round(statistics.mean(m.citation_precision for m in cit_metrics), 4),
                "mean_citation_recall": round(statistics.mean(m.citation_recall for m in cit_metrics), 4),
                "mean_citation_completeness": round(statistics.mean(m.citation_completeness for m in cit_metrics), 4),
                "mean_invalid_citation_rate": round(statistics.mean(m.invalid_citation_rate for m in cit_metrics), 4),
                "mean_missing_citation_rate": round(statistics.mean(m.missing_citation_rate for m in cit_metrics), 4),
                "uncertainty_ood_pass_rate": round(sum(1 for m in unc_metrics if m.passed) / len(unc_metrics), 4),
            },
            "edge_case_probes": edge_probes,
            "performance_local_pipeline": {
                "retrieval_mean_ms": round(statistics.mean(ret_lat), 3),
                "context_assembly_mean_ms": round(statistics.mean(asm_lat), 3),
                "grounded_response_mean_ms": round(statistics.mean(gen_lat), 3),
                "grounding_validation_mean_ms": round(statistics.mean(gnd_lat), 3),
                "citation_validation_mean_ms": round(statistics.mean(cit_lat), 3),
                "total_eval_seconds": round(time.perf_counter() - t_total, 3),
                "peak_memory_kb": round(peak_bytes / 1024.0, 2),
                "gemini_api_latency": "NOT TESTED",
                "gemini_token_usage": "NOT TESTED",
            },
            "historical_baselines_different_methodologies": {
                "prior_task_10_14_synthetic_reference_fixtures": {
                    "answer_relevance": 0.7497,
                    "key_information_coverage": 0.9378,
                    "supported_claim_ratio": 0.9333,
                    "unsupported_claim_ratio": 0.0667,
                    "contradictory_claim_rate": 0.0,
                    "citation_precision": 1.0,
                    "citation_recall": 1.0,
                    "ood_uncertainty_pass_rate": 1.0,
                },
                "prior_task_10_13_local_guided_local": {
                    "answer_relevance": 0.8439,
                    "key_information_coverage": 0.9867,
                    "supported_claim_ratio": 0.7694,
                    "contradictory_claim_rate": 0.0,
                    "citation_precision": 1.0,
                    "citation_recall": 1.0,
                    "invalid_citation_rate": 0.0,
                    "ood_uncertainty_pass_rate": 1.0,
                },
            },
            "per_case_records": per_case_records,
        }
        print(json.dumps(output, indent=2))
    finally:
        sem.close()


if __name__ == "__main__":
    main()
