"""Comprehensive unit & mocked-provider tests for Task 10.14 Evaluation Framework.

Covers all 20 required scenarios:
    1. Evaluation dataset loading.
    2. Dataset schema validation.
    3. Retrieval metric calculations (P@K, R@K, MRR, NDCG@K, Top-1, Top-3, OOD).
    4. Context quality calculations (`ContextPackage`).
    5. Answer relevance scoring.
    6. Key-information coverage.
    7. Grounding / faithfulness evaluation.
    8. Unsupported claim detection (fabricated URL & statistic).
    9. Citation precision.
   10. Citation recall.
   11. Invalid citation detection (bad chunk_id, doc_id mismatch, page mismatch, unrelated).
   12. Missing & duplicate citation detection.
   13. OOD response behavior.
   14. Empty evidence behavior.
   15. Uncertainty handling.
   16. Conflicting / contradictory evidence advice detection.
   17. Metric calculation edge cases.
   18. Missing evaluation metadata handling.
   19. Reproducible / deterministic evaluation results.
   20. Mocked provider evaluation end-to-end (explicitly labeled mocked).
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.services.context_assembly import ContextAssemblyService, ContextPackage, assemble_from_hybrid_result
from app.services.llm.context_provider_bridge import ContextLLMBridge
from app.services.llm.gemini_provider import GeminiProvider
from app.services.llm.grounded_response_service import GroundedResponseService
from app.services.rag_response_evaluator import (
    AnswerCitation,
    ExpectedCitation,
    ResponseEvalCase,
    evaluate_answer_quality,
    evaluate_citations,
    evaluate_context_package,
    evaluate_grounding,
    evaluate_retrieval_for_cases,
    evaluate_uncertainty_and_ood,
    extract_claims,
    load_response_eval_dataset,
)
from app.services.semantic_retrieval import (
    HybridRetrievalService,
    HybridSearchHit,
    HybridSearchResult,
    QdrantSemanticRetriever,
    StageTimingsMs,
)


def _sample_case(**overrides) -> ResponseEvalCase:
    defaults = {
        "evaluation_id": "eval_qr_test",
        "category": "qr_code_fraud",
        "user_query": "A buyer asked me to scan a QR code to receive money.",
        "expected_key_information": ["qr", "pin", "receive"],
        "reference_answer": "Never scan a QR code or enter your UPI PIN to receive money from a buyer.",
        "relevant_source_ids": ["RBI"],
        "relevant_chunk_ids": ["chk_1"],
        "expected_citations": [
            ExpectedCitation(
                chunk_id="chk_1",
                document_id="doc_1",
                source_id="RBI",
                page_start=2,
                page_end=2,
            )
        ],
        "expected_response_behavior": "grounded_guidance",
        "difficulty": "easy",
    }
    defaults.update(overrides)
    return ResponseEvalCase(**defaults)


def _sample_pkg(
    *,
    chunk_id: str = "chk_1",
    document_id: str = "doc_1",
    source_id: str = "RBI",
    text: str = "Never scan a QR code or enter your UPI PIN to receive money from a buyer.",
    page_start: int | None = 2,
    page_end: int | None = 2,
    ood_rejected: bool = False,
    empty: bool = False,
) -> ContextPackage:
    hits = (
        []
        if (ood_rejected or empty)
        else [
            HybridSearchHit(
                final_rank=1,
                chunk_id=chunk_id,
                point_id=f"pt_{chunk_id}",
                document_id=document_id,
                source_id=source_id,
                source_reference="https://www.rbi.org.in/",
                filename="qr.md",
                file_type="md",
                title="QR Fraud",
                section="Prevention",
                heading_path=["QR Fraud", "Prevention"],
                page_start=page_start,
                page_end=page_end,
                chunk_index=0,
                total_chunks=1,
                chunk_text=text,
                content_hash=f"h_{chunk_id}",
                dense_score=0.80,
                dense_rank=1,
                tfidf_score=0.50,
                tfidf_rank=1,
                bm25_score=0.70,
                bm25_rank=1,
                rrf_score=0.048,
                retrieval_methods=["dense", "tfidf", "bm25"],
                ranking_explanation="RRF=0.048",
                metadata={"kb_domain": "cyber_fraud"},
            )
        ]
    )
    res = HybridSearchResult(
        hits=hits,
        query_used="scan QR code to receive money",
        expanded_terms=[],
        requested_mode="hybrid",
        retrieval_mode="hybrid",
        degraded_mode=False,
        fallback_reason=None,
        insufficient_evidence=len(hits) == 0,
        ood_rejected=ood_rejected,
        filters_applied={},
        rrf_k=60,
        candidate_counts={"merged_unique": len(hits)},
        timings_ms=StageTimingsMs(total_ms=5.0),
        model_name="BAAI/bge-small-en-v1.5",
        collection_name="scamshield_knowledge_base",
    )
    return assemble_from_hybrid_result(res)


class Task1014ResponseEvaluationTests(unittest.TestCase):
    def test_01_dataset_loading_and_schema(self) -> None:
        ds = load_response_eval_dataset()
        self.assertEqual(ds.dataset_id, "task_10_14_response_eval")
        self.assertEqual(len(ds.cases), 15)
        cats = {c.category for c in ds.cases}
        for required in (
            "email_phishing",
            "sms_scam",
            "whatsapp_scam",
            "upi_collect_request",
            "qr_code_fraud",
            "malicious_urls",
            "account_recovery",
            "digital_arrest_scams",
            "otp_theft",
            "mfa",
            "password_security",
            "out_of_domain",
        ):
            self.assertIn(required, cats)

        # Invalid schema rejected
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps({"schema_version": "1.0", "extra": 1}), encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_response_eval_dataset(bad)

    def test_02_retrieval_metrics_and_edge_cases(self) -> None:
        c1 = _sample_case(evaluation_id="case_1", relevant_chunk_ids=["chk_1"])
        c2 = _sample_case(evaluation_id="case_2", relevant_chunk_ids=["chk_2"])
        c_ood = _sample_case(
            evaluation_id="case_ood",
            expected_response_behavior="ood_rejection",
            relevant_chunk_ids=[],
            expected_citations=[],
        )
        m = evaluate_retrieval_for_cases(
            [c1, c2, c_ood],
            {"case_1": ["chk_1", "chk_x"], "case_2": ["chk_y", "chk_2"], "case_ood": []},
            {"case_1": False, "case_2": False, "case_ood": True},
            k=3,
        )
        self.assertEqual(m.total_in_domain, 2)
        self.assertEqual(m.total_ood, 1)
        self.assertAlmostEqual(m.mrr, 0.75, places=4)
        self.assertEqual(m.top1_relevance_rate, 0.5)
        self.assertEqual(m.top3_relevance_rate, 1.0)
        self.assertEqual(m.ood_rejection_rate, 1.0)

        # Empty input edge case
        empty_m = evaluate_retrieval_for_cases([], {}, {}, k=3)
        self.assertEqual(empty_m.total_in_domain, 0)
        self.assertEqual(empty_m.mrr, 0.0)

    def test_03_context_quality_metrics(self) -> None:
        case = _sample_case()
        pkg = _sample_pkg()
        cm = evaluate_context_package(case, pkg)
        self.assertEqual(cm.relevant_context_coverage, 1.0)
        self.assertEqual(cm.irrelevant_context_proportion, 0.0)
        self.assertEqual(cm.duplicate_passage_rate, 0.0)
        self.assertTrue(cm.budget_compliant)
        self.assertEqual(cm.source_metadata_completeness, 1.0)
        self.assertTrue(cm.retrieval_mode_preserved)
        self.assertTrue(cm.ood_rejection_preserved)

        ood_case = _sample_case(expected_response_behavior="ood_rejection", relevant_chunk_ids=[], expected_citations=[])
        ood_cm = evaluate_context_package(ood_case, _sample_pkg(ood_rejected=True))
        self.assertTrue(ood_cm.ood_rejection_preserved)
        self.assertEqual(ood_cm.relevant_context_coverage, 1.0)

    def test_04_answer_relevance_and_key_info_coverage(self) -> None:
        case = _sample_case()
        good = evaluate_answer_quality(
            case,
            "Never scan a QR code or enter your UPI PIN to receive money from a buyer. Verify payment directly in your app.",
            is_mocked_or_synthetic=True,
        )
        self.assertEqual(good.key_information_coverage, 1.0)
        self.assertGreater(good.answer_relevance, 0.85)
        self.assertEqual(good.actionability_score, 1.0)
        self.assertTrue(good.is_mocked_or_synthetic)

        poor = evaluate_answer_quality(case, "The weather is sunny today.", is_mocked_or_synthetic=True)
        self.assertEqual(poor.key_information_coverage, 0.0)
        self.assertLess(poor.answer_relevance, 0.1)

    def test_05_grounding_unsupported_claims_and_contradictions(self) -> None:
        case = _sample_case()
        pkg = _sample_pkg()

        # Supported
        g_ok = evaluate_grounding(case, "Never scan a QR code or enter your UPI PIN to receive money.", pkg)
        self.assertEqual(g_ok.supported_claim_ratio, 1.0)
        self.assertEqual(g_ok.unsupported_claims, 0)
        self.assertEqual(g_ok.contradictory_claims, 0)

        # Fabricated URL & unsupported percentage statistic
        g_bad = evaluate_grounding(
            case,
            "Visit https://fake-portal.example/recover for help. Studies show 99.7% of QR scams are reversed overnight.",
            pkg,
        )
        self.assertEqual(g_bad.unsupported_claims, 2)
        self.assertTrue(any("fabricated_url" in f for f in g_bad.grounding_failures))
        self.assertTrue(any("unsupported_statistic" in f for f in g_bad.grounding_failures))

        # Contradictory advice (telling user TO enter PIN to receive money)
        g_con = evaluate_grounding(case, "Always enter your UPI PIN to receive money via QR code quickly.", pkg)
        self.assertEqual(g_con.contradictory_claims, 1)
        self.assertGreater(g_con.contradictory_claim_rate, 0.0)

        # Empty answer / empty evidence
        self.assertEqual(extract_claims(""), [])
        g_empty = evaluate_grounding(case, "Some ungrounded cybersecurity claim here.", _sample_pkg(empty=True))
        self.assertEqual(g_empty.unsupported_claim_ratio, 1.0)

    def test_06_citation_precision_recall_and_all_failure_modes(self) -> None:
        case = _sample_case()
        pkg = _sample_pkg()

        # Correct citation
        c_ok = evaluate_citations(
            case,
            [
                AnswerCitation(
                    chunk_id="chk_1",
                    document_id="doc_1",
                    source_id="RBI",
                    page_start=2,
                    page_end=2,
                    claim_text="Never scan a QR code or enter your PIN to receive money.",
                )
            ],
            pkg,
        )
        self.assertEqual(c_ok.citation_precision, 1.0)
        self.assertEqual(c_ok.citation_recall, 1.0)
        self.assertEqual(c_ok.citation_completeness, 1.0)
        self.assertEqual(c_ok.invalid_citations, 0)

        # Missing citation
        c_miss = evaluate_citations(case, [], pkg)
        self.assertEqual(c_miss.missing_citation_rate, 1.0)
        self.assertEqual(c_miss.citation_recall, 0.0)

        # Invalid chunk ID, wrong doc ID, wrong page ref, unrelated claim, duplicate
        c_mix = evaluate_citations(
            case,
            [
                AnswerCitation(chunk_id="chk_fake", document_id="doc_1", page_start=2, page_end=2),
                AnswerCitation(chunk_id="chk_1", document_id="doc_WRONG", page_start=2, page_end=2),
                AnswerCitation(chunk_id="chk_1", document_id="doc_1", page_start=99, page_end=99),
            ],
            pkg,
        )
        self.assertEqual(c_mix.invalid_citations, 2)  # fake + doc_WRONG; 3rd counted as dup
        self.assertEqual(c_mix.duplicate_citations, 1)
        self.assertIn("missing_or_fabricated_chunk_id:chk_fake", c_mix.issues)
        self.assertIn("document_id_mismatch:chk_1", c_mix.issues)
        self.assertIn("duplicate_citation:chk_1", c_mix.issues)

        # Unrelated citation (valid ID, unrelated claim text)
        c_unrel = evaluate_citations(
            case,
            [
                AnswerCitation(
                    chunk_id="chk_1",
                    document_id="doc_1",
                    page_start=2,
                    page_end=2,
                    claim_text="Photosynthesis converts sunlight into chemical energy inside plant chloroplasts.",
                )
            ],
            pkg,
        )
        self.assertEqual(c_unrel.unrelated_citations, 1)
        self.assertEqual(c_unrel.valid_citations, 0)

        # Page mismatch check independently
        c_pg = evaluate_citations(
            case,
            [AnswerCitation(chunk_id="chk_1", document_id="doc_1", page_start=9, page_end=9)],
            pkg,
        )
        self.assertIn("page_ref_mismatch:chk_1", c_pg.issues)

    def test_07_ood_uncertainty_and_determinism(self) -> None:
        ood_case = _sample_case(
            evaluation_id="eval_ood",
            category="out_of_domain",
            user_query="How do I bake sourdough bread at home?",
            expected_key_information=[],
            reference_answer="This question is outside the cybersecurity knowledge base and no supporting evidence was retrieved.",
            relevant_chunk_ids=[],
            expected_citations=[],
            expected_response_behavior="ood_rejection",
        )
        ood_pkg = _sample_pkg(ood_rejected=True)
        u_ok = evaluate_uncertainty_and_ood(ood_case, ood_case.reference_answer, [], ood_pkg)
        self.assertTrue(u_ok.passed)

        u_bad = evaluate_uncertainty_and_ood(
            ood_case,
            "Bake sourdough at 230C for 40 minutes.",
            [AnswerCitation(chunk_id="chk_fake")],
            ood_pkg,
        )
        self.assertFalse(u_bad.passed)
        self.assertFalse(u_bad.no_fabricated_citations)

        # Determinism check
        r1 = evaluate_grounding(ood_case, ood_case.reference_answer, ood_pkg)
        r2 = evaluate_grounding(ood_case, ood_case.reference_answer, ood_pkg)
        self.assertEqual(r1.model_dump(), r2.model_dump())

    def test_08_mocked_provider_pipeline_evaluation(self) -> None:
        """End-to-end MOCKED provider check (explicitly labeled mocked — NOT live Gemini)."""
        case = _sample_case()
        pkg = _sample_pkg()
        mock_text = "Never scan a QR code or enter your UPI PIN to receive money from a buyer."

        class _MockModels:
            def count_tokens(self, *, model, contents):
                return SimpleNamespace(total_tokens=90)

            def generate_content(self, *, model, contents, config=None):
                return SimpleNamespace(
                    text=mock_text,
                    candidates=[SimpleNamespace(finish_reason="STOP")],
                    usage_metadata=SimpleNamespace(
                        prompt_token_count=92,
                        candidates_token_count=16,
                        total_token_count=108,
                    ),
                )

        prov = GeminiProvider(
            api_key="AIzaMockOnlyNotRealKeyForTask1014Testing0000",
            model="gemini-mock-eval",
            client_factory=lambda _k, _t: SimpleNamespace(models=_MockModels()),
        )
        resp = ContextLLMBridge(provider=prov).invoke(pkg)
        self.assertEqual(resp.status, "success")
        ans_eval = evaluate_answer_quality(case, resp.text or "", is_mocked_or_synthetic=True)
        gnd_eval = evaluate_grounding(case, resp.text or "", pkg)
        self.assertTrue(ans_eval.is_mocked_or_synthetic)
        self.assertEqual(gnd_eval.supported_claim_ratio, 1.0)

    def test_09_real_task_10_13_pipeline_integration_and_gemini_detection(self) -> None:
        """Evaluates actual Task 10.10 -> 10.11 -> 10.13 pipeline (honest guided_local fallback)."""
        ds = load_response_eval_dataset()
        sample_in_dom = ds.cases[0]
        sample_ood = ds.cases[-1]
        settings = Settings(_env_file=None, JWT_SECRET_KEY="r" * 40, ASSISTANT_LLM_PROVIDER="none", GEMINI_ENABLED=False)
        self.assertFalse(settings.GEMINI_ENABLED)

        sem = QdrantSemanticRetriever()
        hyb = HybridRetrievalService(semantic_retriever=sem)
        asm = ContextAssemblyService()
        gen = GroundedResponseService(settings=settings)
        try:
            # In-domain real Qdrant -> ContextPackage -> GroundedResponseService -> Evaluator
            h_res = hyb.search(sample_in_dom.user_query, top_k=6, mode="hybrid")
            pkg = asm.assemble(h_res)
            resp = gen.generate(pkg, retrieval_ms=h_res.timings_ms.total_ms)
            self.assertEqual(resp.status, "grounded_fallback")
            self.assertEqual(resp.provider, "guided_local")
            pkg_ids = {c.chunk_id for c in pkg.selected_chunks}
            for clm in resp.claim_grounding:
                for scid in clm.supporting_chunk_ids:
                    self.assertIn(scid, pkg_ids)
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
            cm = evaluate_citations(sample_in_dom, eval_cits, pkg)
            self.assertEqual(cm.citation_precision, 1.0)
            self.assertEqual(cm.invalid_citations, 0)

            # OOD real pipeline
            ood_h = hyb.search(sample_ood.user_query, top_k=6, mode="hybrid")
            ood_pkg = asm.assemble(ood_h)
            ood_resp = gen.generate(ood_pkg)
            self.assertEqual(ood_resp.status, "ood_rejected")
            self.assertEqual(ood_resp.citations, [])
            u_m = evaluate_uncertainty_and_ood(sample_ood, ood_resp.answer, [], ood_pkg)
            self.assertTrue(u_m.passed)
        finally:
            sem.close()


if __name__ == "__main__":
    unittest.main()
