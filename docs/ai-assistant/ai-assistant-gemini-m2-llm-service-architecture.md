# ScamShield AI — M2: LLM Service Architecture Report

**Date:** 2026-12-27  
**Milestone:** M2 — Provider-Independent LLM Service Architecture (AI Assistant only; Hybrid RAG + Gemini integration deferred to M3)  
**Production Path Status:** **Unchanged** (`assistant_service.py` stays on `guided_local` mode; Gemini not activated in production `/api/v1/assistant/chat`)  
**Total Backend Tests Executed:** **`152/152 OK`** (`11` M1 + `17` M2 + `75` RAG + `49` other backend tests; `0` failures)  
**ML Artifact Integrity:** **`7/7` SHA-256 hashes unchanged against baseline**

---

## 1. Architecture Overview

M2 introduces a clean, provider-independent orchestration layer inside `backend/app/services/llm/` **without importing `assistant_service.py`** (zero circular dependencies, zero disruption to existing API contracts or guided-local RAG behavior).

```text
M3 Caller (assistant_service.py — future)
   │
   ├── prepares existing RAG evidence + guided_local fallback response
   ▼
LLMOrchestrator.orchestrate(LLMOrchestrationRequest, fallback_handler=...)
   ├── 1. ProviderFactory.select_provider(settings)   [cached, respects GEMINI_ENABLED]
   ├── 2. PromptBuilder.build(...)                    [trusted system vs delimited untrusted data + <retrieved_evidence> placeholder]
   ├── 3. Injection guard                             [blocks external call if prompt injection detected]
   ├── 4. BaseLLMProvider.generate_text(...)          [off event loop via asyncio.to_thread + hard asyncio.wait_for timeout]
   ├── 5. OutputValidator.validate(...)               [type, empty, traceback, control markup, secret redaction, length cap]
   └── 6. Safe Fallback -> LLMOrchestrationResponse   [returns guided_local text + safe error_category on any failure]
```

---

## 2. New & Modified Files

### New Files
- [provider_factory.py](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/llm/provider_factory.py) — `ProviderFactory`, `ProviderSelection`, `get_default_provider_factory()`. Caches `GeminiProvider` instances by SHA-256 key fingerprint (never stores raw keys in cache keys) and returns clear unavailable states when disabled, `provider="none"`, missing credentials/model, or unsupported.
- [prompt_builder.py](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/llm/prompt_builder.py) — `PromptBuilder`, `BuiltPrompt`, `DEFAULT_SYSTEM_INSTRUCTION`. Reuses `assistant_security` redaction/sanitization, strips delimiter tags, filters injection turns from conversation history, and reserves `<retrieved_evidence>` for M3 without performing retrieval in M2.
- [output_validator.py](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/llm/output_validator.py) — `OutputValidator`, `OutputValidationResult`. Rejects non-string, empty, and traceback outputs; strips malformed internal control XML tags; scrubs API secrets & sensitive data; enforces length ceiling without aggressively rewriting valid cybersecurity answers.
- [llm_orchestrator.py](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/llm/llm_orchestrator.py) — Pydantic contracts (`LLMConversationMessage`, `LLMOrchestrationRequest`, `LLMUsageMetadata`, `LLMOrchestrationResponse`), `LLMOrchestrator`, `build_llm_orchestrator()`.
- [test_llm_orchestrator.py](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/tests/test_llm_orchestrator.py) — 17 offline mocked unit tests covering every M2 requirement.

### Modified Files
- [__init__.py](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/llm/__init__.py) — Exported new M2 classes & helpers.

*(Zero changes to `assistant_service.py`, `assistant_provider.py`, `assistant.py`, `schemas/assistant.py`, `config.py`, RAG modules, ML models, detection endpoints, auth, dashboard, history, profile, or frontend.)*

---

## 3. Provider Selection Flow

| Config State | `ProviderSelection.available` | `error_code` | Behavior |
|---|---|---|---|
| `ASSISTANT_LLM_PROVIDER=none` | `False` | `"disabled"` | External call skipped; returns guided-local fallback. |
| `ASSISTANT_LLM_PROVIDER=gemini`, `GEMINI_ENABLED=false` | `False` | `"disabled"` | External call skipped; returns guided-local fallback. |
| `ASSISTANT_LLM_PROVIDER=gemini`, `GEMINI_ENABLED=true`, missing `GEMINI_API_KEY` or `GEMINI_MODEL` | `False` | `"configuration_error"` | External call skipped; returns guided-local fallback naming missing key name (never values). |
| `ASSISTANT_LLM_PROVIDER=gemini`, `GEMINI_ENABLED=true`, key + model set | `True` | `None` | Reuses cached `GeminiProvider` instance; never instantiates duplicate SDK clients. |
| Unsupported provider (e.g. `anthropic`) | `False` | `"configuration_error"` | External call skipped; returns guided-local fallback. |

---

## 4. Prompt Construction & Output Validation

- **Prompt separation:** Trusted cybersecurity rules stay strictly in `system_instruction`. User text (`<untrusted_user_message>`), bounded history (`<conversation_context>`), and M3 evidence placeholder (`<retrieved_evidence>`) are isolated inside delimited data blocks, sanitized, redacted, and stripped of forged XML delimiter tags. Injection turns inside `conversation_context` are dropped.
- **Output validation:** Verifies type (`str`), non-empty, rejects raw Python/SDK tracebacks (`Traceback`, `google.genai.errors.`, etc.), strips echoed internal control tags, redacts accidental API keys/tokens/OTPs/PII, and caps length at `12,000` chars (`...` suffix if exceeded) without altering normal prose.

---

## 5. Error-Handling & Fallback Matrix

| Scenario | Provider Called? | `success` | `used_fallback` | `error_category` | Output |
|---|---|---|---|---|---|
| **A.** Gemini enabled + valid config + valid output | Yes | `True` | `False` | `None` | Validated Gemini text + normalized usage metadata |
| **B.** Gemini disabled | No | `False` | `True` | `"disabled"` | Guided-local fallback text |
| **C.** Missing API key / model | No | `False` | `True` | `"configuration_error"` | Guided-local fallback text |
| **D.** Timeout / network failure | Yes | `False` | `True` | `"timeout"` / `"network_error"` | Guided-local fallback text |
| **E.** Quota (`429`) / Auth (`401`/`403`) | Yes | `False` | `True` | `"rate_limit"` / `"auth_error"` | Guided-local fallback text (no leaked credentials/details) |
| Invalid / empty / traceback LLM output | Yes | `False` | `True` | `"empty_response"` / `"validation_error"` | Guided-local fallback text |
| Prompt-injection detected in user message | No | `False` | `True` | `"validation_error"` | Guided-local fallback text (`prompt_injection_detected=True`) |

---

## 6. Test & Regression Verification

### Suite 1 — M1 + M2 + RAG Regression (`103/103 OK`)
```powershell
$env:RUN_LIVE_MONGO_TESTS="1"
.\venv\Scripts\python.exe -m unittest tests/test_gemini_foundation.py tests/test_llm_orchestrator.py tests/test_assistant.py tests/test_knowledge_base.py tests/test_rag_evaluation.py tests/test_educational_composer.py tests/test_comprehensive_rag_benchmark.py tests/test_platform_rag_recovery.py tests/test_rag_precision_optimization.py tests/test_platform_context_isolation.py -q
```
Output: **`Ran 103 tests in 6.738s — OK`**
- M1 (`test_gemini_foundation.py`): `11/11 OK`
- M2 (`test_llm_orchestrator.py`): `17/17 OK`
- RAG suite (`8` files): `75/75 OK`
  - `[KB_EVAL]`: `171/171 (100.0%)`, `mean_score=0.723`
  - `[OOD_EVAL]`: `8/8 (100.0%)`
  - `[PARAPHRASE_EVAL]`: `top1=13/14 (92.9%)`, `top3=14/14 (100.0%)`
  - `[HELD_OUT_RAG_EVAL]`: `P@3=0.375`, `R@3=0.771`, `MRR=0.906`, `NDCG@3=0.784`, `OOD=6/6 (100.0%)`
  - `[EDU_QUALITY_EVAL]`: `12/12` across all 7 dimensions
  - `[COMPREHENSIVE_BENCHMARK]`: `P@3=0.3750`, `R@3=0.7014`, `MRR=0.9583`, `NDCG@3=0.7596`, `OOD=10/10 (100.0%)`, `p50=9.432ms`, `p95=12.427ms`, `peak_mem=2093.0KB`

### Suite 2 — All Remaining Backend Tests (`49/49 OK`)
```powershell
$env:RUN_LIVE_MONGO_TESTS="1"
.\venv\Scripts\python.exe -m unittest tests/test_account_reference_id.py tests/test_auth.py tests/test_dashboard.py tests/test_database.py tests/test_detection.py tests/test_profile_update.py tests/test_risk_and_history.py tests/test_security_headers.py tests/test_whatsapp_task_scam_regression.py -q
```
Output: **`Ran 49 tests in 10.073s — OK`** *(0 pre-existing failures observed).*

### ML Artifact Integrity
`ML_SHA256_UNCHANGED=7/7` (`email_phishing_model.joblib`, `email_vectorizer.joblib`, `message_scam_model.joblib`, `message_vectorizer.joblib`, `url_phishing_model.joblib`, `url_feature_columns.json`, `model_inventory.json`).

---

## 7. Remaining Limitations
- Live Gemini API calls remain untested until `GEMINI_API_KEY`, a verified `GEMINI_MODEL`, and `GEMINI_ENABLED=true` are configured in local `backend/.env`.
- `assistant_service.py` does not yet invoke `LLMOrchestrator` in production (intentional M2 boundary).
- Legacy `assistant_provider.py` remains untouched for compatibility with existing tests.
- No frontend edits, no ML retraining, and no Git commit/push/deployment.

---

## 8. Exact M3 Integration Requirements
To wire Hybrid RAG + Gemini cleanly in **M3**:
1. Inside `assistant_service.handle_assistant_chat()`, continue running existing security redaction, intent classification, multi-turn `resolve_platform_clarification()`, `retrieve_multi_entity()`, `extract_scenario_context()`, and `compose_grounded_reply()` first so the `guided_local` response and all platform-isolation/safety invariants remain authoritative.
2. Convert the retrieved KB matches, verified platform guidance entries, and scenario context summary into bounded evidence strings (`retrieved_evidence=[...]`, max 6 items).
3. Pass `LLMOrchestrationRequest(user_message=..., conversation_context=..., retrieved_evidence=..., system_context_note=..., fallback_text=guided_reply)` into `build_llm_orchestrator(settings).orchestrate(...)`.
4. Keep `mode="llm"` only when `orch_resp.success and not orch_resp.used_fallback`; otherwise return `guided_reply` with `mode="guided_local"` and safe warning metadata.
5. Do **not** let an LLM override alternative-platform clarification, minor child-safety rules, prompt-injection blocks, or account-history user isolation.
6. Run live end-to-end verification once `GEMINI_API_KEY` and `GEMINI_MODEL` are configured in local `backend/.env`.
