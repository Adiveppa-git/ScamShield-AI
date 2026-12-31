"""Evaluate real Task 10.10 -> 10.11 -> 10.13 pipeline using Task 10.14 evaluator.

Explicitly distinguishes:
    - Real local hybrid retrieval + ContextPackage assembly.
    - Honest `guided_local` grounded fallback (when live Gemini credentials are absent).
    - Live Gemini evaluation status (`NOT TESTED` when unconfigured).
"""

from __future__ import annotations

import json
import statistics
import sys
import tracemalloc
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.services.context_assembly import ContextAssemblyService
from app.services.llm.grounded_response_service import GroundedResponseService
from app.services.rag_response_evaluator import (
    AnswerCitation,
    evaluate_answer_quality,
    evaluate_citations,
    evaluate_grounding,
    evaluate_uncertainty_and_ood,
    load_response_eval_dataset,
)
from app.services.semantic_retrieval import HybridRetrievalService, QdrantSemanticRetriever


def main() -> None:
    settings = get_settings()
    live_ready = bool(
        settings.ASSISTANT_LLM_PROVIDER == "gemini"
        and settings.GEMINI_ENABLED
        and settings.GEMINI_API_KEY
        and settings.GEMINI_MODEL
    )
    dataset = load_response_eval_dataset()
    sem = QdrantSemanticRetriever()
    hyb = HybridRetrievalService(semantic_retriever=sem)
    assembler = ContextAssemblyService()
    gen_service = GroundedResponseService(settings=settings)

    try:
        _ = hyb.search("UPI scam", top_k=3, mode="hybrid")
        tracemalloc.start()

        ret_lat = []
        asm_lat = []
        gnd_lat = []
        cit_lat = []
        tot_lat = []
        ans_scores = []
        gnd_scores = []
        cit_scores = []
        unc_scores = []
        statuses: dict[str, int] = {}

        for case in dataset.cases:
            h_res = hyb.search(case.user_query, top_k=6, mode="hybrid")
            pkg = assembler.assemble(h_res)
            resp = gen_service.generate(pkg, retrieval_ms=h_res.timings_ms.total_ms)

            statuses[resp.status] = statuses.get(resp.status, 0) + 1
            ret_lat.append(resp.latencies_ms.retrieval_ms)
            asm_lat.append(resp.latencies_ms.context_assembly_ms)
            gnd_lat.append(resp.latencies_ms.grounding_validation_ms)
            cit_lat.append(resp.latencies_ms.citation_validation_ms)
            tot_lat.append(resp.latencies_ms.total_ms)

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
            ans_scores.append(evaluate_answer_quality(case, resp.answer, is_mocked_or_synthetic=not live_ready))
            gnd_scores.append(evaluate_grounding(case, resp.answer, pkg))
            cit_scores.append(evaluate_citations(case, eval_cits, pkg))
            unc_scores.append(evaluate_uncertainty_and_ood(case, resp.answer, eval_cits, pkg))

        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        print(json.dumps({
            "mode": "live_gemini" if live_ready else "guided_local_fallback_no_gemini_key",
            "live_gemini_evaluation": "TESTED" if live_ready else "NOT TESTED (credentials not configured)",
            "total_cases": len(dataset.cases),
            "status_counts": statuses,
            "latencies_mean_ms": {
                "retrieval": round(statistics.mean(ret_lat), 3),
                "context_assembly": round(statistics.mean(asm_lat), 3),
                "grounding_validation": round(statistics.mean(gnd_lat), 3),
                "citation_validation": round(statistics.mean(cit_lat), 3),
                "service_total": round(statistics.mean(tot_lat), 3),
            },
            "peak_memory_kb": round(peak_bytes / 1024.0, 2),
            "metrics": {
                "mean_answer_relevance": round(statistics.mean(m.answer_relevance for m in ans_scores), 4),
                "mean_key_information_coverage": round(statistics.mean(m.key_information_coverage for m in ans_scores), 4),
                "mean_supported_claim_ratio": round(statistics.mean(m.supported_claim_ratio for m in gnd_scores), 4),
                "mean_unsupported_claim_ratio": round(statistics.mean(m.unsupported_claim_ratio for m in gnd_scores), 4),
                "mean_contradictory_claim_rate": round(statistics.mean(m.contradictory_claim_rate for m in gnd_scores), 4),
                "mean_citation_precision": round(statistics.mean(m.citation_precision for m in cit_scores), 4),
                "mean_citation_recall": round(statistics.mean(m.citation_recall for m in cit_scores), 4),
                "mean_invalid_citation_rate": round(statistics.mean(m.invalid_citation_rate for m in cit_scores), 4),
                "uncertainty_ood_pass_rate": round(sum(1 for m in unc_scores if m.passed) / len(unc_scores), 4),
            },
        }, indent=2))
    finally:
        sem.close()


if __name__ == "__main__":
    main()
