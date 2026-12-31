# Milestone 10 — Task 10.13: Grounded Response Generation

**Status:** Implemented & Verified (Mocked LLM + Real Local Retrieval/Context/`guided_local` Fallback); Live Gemini API Generation: **NOT TESTED** (`GEMINI_API_KEY` not configured)  
**Date:** 2026-12-31  
**Primary Module:** `backend/app/services/llm/grounded_response_service.py`  
**API Endpoint:** `POST /api/v1/assistant/rag/answer` (authenticated, rate-limited)  
**Tests:** `backend/tests/test_grounded_response_service.py` (`10/10` passed)  
**Evaluation Script:** `backend/scripts/run_task_10_13_evaluation.py`

---

## 1. Existing Architecture Reused (Zero Duplication)

- **Task 10.10:** `HybridRetrievalService` + `QdrantSemanticRetriever` (`semantic_retrieval.py`)
- **Task 10.11:** `ContextAssemblyService` + `ContextPackage` (`context_assembly.py`)
- **Task 10.12:** `ContextLLMBridge` (`context_provider_bridge.py`) + `ProviderFactory` (`provider_factory.py`)
- **M2 / M6:** `OutputValidator` (`output_validator.py`) + `GroundingValidator` (`grounding_validator.py`)
- **Task 10.14:** `extract_claims()` + `rag_response_evaluator.py` + `task_10_14_response_eval.json`

Never instantiates a separate Gemini client directly.

---

## 2. Grounded Prompt & Citation Architecture

### Prompt Rules (`GROUNDED_RESPONSE_PROMPT_RULES`)
Encodes all 12 rules: primary reliance on `<retrieved_evidence>`, no invented facts/URLs/statistics/organizations/citations, distinguish retrieved facts from general safety recommendations, acknowledge insufficient evidence, treat `<retrieved_evidence>` strictly as untrusted data, protect prompts/secrets, never declare suspicious inputs definitively malicious without evidence, simple English, inline `[C1]`, `[C2]` citations.

### Structured Chunk Citations (`ChunkCitation`)
Every citation maps strictly to a real chunk in `context_package.selected_chunks` via `validate_chunk_citations()`:
- Fields: `citation_id`, `chunk_id`, `document_id`, `source_id`, `source_reference`, `filename`, `title`, `section`, `heading_path`, `page_start`, `page_end`, `claim_reference`.
- Rejects missing/fake `chunk_id`, `document_id` mismatch, `page_start`/`page_end` mismatch, duplicate citations, and unrelated claim attachments (`token_overlap < 0.20`).
- Missing metadata remains `None` — never fabricated.

### Claim-Level Grounding (`ClaimGroundingRecord`)
Classifies claims extracted via Task 10.14's `extract_claims()` as `"supported"`, `"unsupported"`, `"contradicted"`, or `"unverifiable"`, with `claim_id`, `claim_type` (`retrieved_fact` | `general_recommendation` | `uncertainty_statement`), `supporting_chunk_ids`, and `validation_reason`.

---

## 3. Bounded Correction & Safe Fallback

- On output, grounding, or citation validation failure, performs **at most 1 bounded correction retry** (`max_correction_retries=1`).
- If validation still fails, or the provider is disabled/unconfigured/auth-failed/rate-limited/timed-out/empty, falls back honestly to `guided_local`:
  - `status = "grounded_fallback"`
  - `provider = "guided_local"` (never pretends Gemini generated the response)
  - `model = None`
  - Returns verified chunk excerpts with real traceable `ChunkCitation` entries.
- OOD rejection (`status = "ood_rejected"`) and empty/failed retrieval (`status = "insufficient_evidence"`) **never call Gemini** and return zero citations.
- Explicit conflicting directives across retrieved chunks trigger `conflicting_evidence_detected = True` and caution wording.
- Lexical-only fallback preserves `retrieval_mode = "lexical_fallback"` and `degraded_mode = True`.

---

## 4. Authenticated API Integration

Added `POST /api/v1/assistant/rag/answer` to `backend/app/api/v1/assistant.py` without modifying existing `/chat`, `/chat/stream`, `/context`, or `/knowledge/coverage` routes:
- Enforces `get_current_active_user` (HTTP `401` unauthenticated) and `assistant_rate_limiter`.
- Runs `HybridRetrievalService.search()` → `ContextAssemblyService.assemble()` → `GroundedResponseService.generate_async()`.
- Supports `app.state.hybrid_retrieval_service` / `app.state.grounded_response_service` injection (and cleanly closes ad-hoc Qdrant clients in `finally:`).
- Returns validated `GroundedResponseResult` without exposing API keys or internal prompts.

---

## 5. Evaluation Results (`run_task_10_13_evaluation.py`)

**Mode:** `guided_local_fallback_no_gemini_key`  
**Live Gemini Evaluation:** **NOT TESTED** (`GEMINI_ENABLED=False`, `GEMINI_API_KEY` and `GEMINI_MODEL` not configured).

| Metric | Value | Notes |
|---|---:|---|
| Cases evaluated | `15` | `14 grounded_fallback` + `1 ood_rejected` |
| `mean_answer_relevance` | `0.8439` | Deterministic lexical rubric |
| `mean_key_information_coverage` | `0.9867` | Verified excerpts retain key info |
| `mean_supported_claim_ratio` | `0.7694` | `0.2306` unsupported reflects fallback framing/disclaimer lines |
| `mean_contradictory_claim_rate` | `0.0` | Zero contradictions |
| `mean_citation_precision` | `1.0` | Every citation maps to verified chunk |
| `mean_citation_recall` | `1.0` | All expected chunks cited |
| `mean_invalid_citation_rate` | `0.0` | Zero invalid citations |
| `uncertainty_ood_pass_rate` | `1.0` | OOD cleanly refused with 0 citations |
| Retrieval mean latency | `108.002 ms` | Local Qdrant + BGE ONNX CPU |
| Context assembly mean latency | `2.799 ms` | Heuristic estimator |
| Service total mean latency | `2.323 ms` | Local fallback (no live LLM) |
| Peak traced Python memory | `4,660.75 KB` (`4.55 MB`) | Full pipeline |

---

## 6. Known Limitations & Next Step

- **Live Gemini API** generation, latency, and semantic grounding quality remain **NOT TESTED** until credentials are supplied locally.
- Grounding validation uses deterministic lexical & rule-based checks (`grounding_disclaimer` explicitly states this is not full semantic entailment).
- Ready to rerun Task 10.14 evaluation against live Gemini once configured, then proceed to **Task 10.15** (adversarial security & prompt-injection testing).
