# Milestone 10 — Task 10.12: Connect Retrieved Context to Selected LLM Provider

**Status:** Implemented & Verified (Mocked Tests); Live Gemini API Connectivity: **NOT TESTED** (`GEMINI_API_KEY` not configured)  
**Date:** 2026-12-31  
**Primary Modules:**
- `backend/app/services/llm/context_provider_bridge.py` (new)
- `backend/app/services/llm/gemini_provider.py` (extended, backwards-compatible)
- `backend/app/services/llm/base_provider.py` (extended, backwards-compatible)
**Tests:** `backend/tests/test_context_provider_bridge.py` (`9/9` passed) + existing `backend/tests/test_gemini_foundation.py` (`11/11` passed)

---

## 1. Existing Architecture Audit

Reused directly (zero duplicate implementations):
- **Official SDK:** `google-genai==2.33.0` (already pinned in `backend/requirements.txt`, compatible with Python `3.10.11`, exposes `client.models.generate_content` and `client.models.count_tokens`).
- **Base interface:** `BaseLLMProvider`, `LLMGenerationRequest`, `LLMGenerationResult`, `LLMError` hierarchy, `redact_secret_value()` (`backend/app/services/llm/base_provider.py`).
- **Gemini adapter:** `GeminiProvider` (`backend/app/services/llm/gemini_provider.py`).
- **Provider selection:** `ProviderFactory` & `ProviderSelection` (`backend/app/services/llm/provider_factory.py`), using non-reversible SHA-256 key fingerprints for caching.
- **Configuration:** `ASSISTANT_LLM_PROVIDER`, `GEMINI_ENABLED`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_TIMEOUT_SECONDS`, `GEMINI_MAX_OUTPUT_TOKENS`, `ASSISTANT_LLM_FALLBACK` (`backend/app/core/config.py`, placeholders only in `backend/.env.example`).

No live credentials were present during this task (`ASSISTANT_LLM_PROVIDER=none`, `GEMINI_ENABLED=False`, `GEMINI_API_KEY_SET=False`, `GEMINI_MODEL_SET=False`).

---

## 2. Extensions & ContextPackage Integration

### `base_provider.py` & `gemini_provider.py`
- Added `"token_limit_exceeded"` to `LLMErrorCode`.
- Added optional `retry_after_seconds` on `LLMError`, `LLMRateLimitError`, and `LLMProviderError` (forwarding cleanly to `super().__init__`).
- Added `GeminiProvider.count_tokens()` wrapping official `client.models.count_tokens()`.
- Added `GeminiProvider.health_status()` (safe config readiness with zero network calls or secret exposure).
- Added optional bounded retries (`max_retries=0` default for backwards compatibility; up to `3`) strictly for `retryable=True` transient errors (`429`, `5xx`, network/timeout), honoring `Retry-After` capped at `5.0 s`. Permanent errors (`auth_error`, `configuration_error`, `validation_error`, `empty_response`) are never retried.
- Added malformed response validation (`None`, non-string `text`, unexpected objects) and safe extraction of `provider_request_id` (`response_id`) when present.
- Added `404` / `"model not found"` / `"not supported"` mapping to `LLMConfigurationError`.

### `context_provider_bridge.py`
- Strict Pydantic v2 schemas (`extra="forbid"`): `ProviderGenerationConfig`, `ProviderTokenUsage`, `ContextProviderRequest`, `ContextProviderResponse`.
- `ContextLLMBridge` consumes Task 10.11's validated `ContextPackage` directly — never rebuilds context assembly or mutates retrieved evidence.
- Preserves `context_id`, `retrieval_mode`, `retrieval_status`, `degraded_mode`, `fallback_reason`, `ood_rejected`, and `source_references`.
- Separates trusted system instructions (`DEFAULT_SYSTEM_INSTRUCTION` + `trusted_instruction_boundary_note` + context metadata) from `<retrieved_evidence>` and `<untrusted_user_message>` (redacted via `_clean_data_block`).
- **OOD / Empty / Degraded Policy:**
  - `ood_rejected` → returns `status="skipped_ood"`, `text=None` without invoking the LLM.
  - `empty` / `retrieval_failed` → returns `status="skipped_empty"`, `text=None` without pretending evidence exists.
  - `degraded_fallback` (lexical-only with valid chunks) → invokes provider while preserving `retrieval_mode="lexical_fallback"`, `degraded_mode=True`, `fallback_reason`, and adding a system caution note.
- Supports both synchronous `invoke()` and asynchronous `invoke_async()` (via `asyncio.to_thread()`).

---

## 3. Token Management

- Task 10.11's heuristic estimate (`context_estimated_tokens`, `heuristic_char_word_v1`) is kept strictly separate from provider counts.
- When the selected provider supports `count_tokens()` (e.g. `GeminiProvider`), the bridge populates `provider_counted_input_tokens` and sets `token_count_source="provider_count_tokens"`.
- Reserves `max_output_tokens` and rejects calls where `effective_input_tokens + reserved_output_tokens > model_context_limit` with `error_code="token_limit_exceeded"` before sending a request.
- If `count_tokens()` fails, safely falls back to `context_estimated_tokens` with `token_count_source="heuristic_estimate"` — never invents provider token counts.
- Actual API `usage_metadata` (`actual_input_tokens`, `actual_output_tokens`, `actual_total_tokens`) is preserved verbatim when returned, or `None` if unavailable.

---

## 4. Security Controls

- API keys are never hardcoded, logged, printed, or returned in exceptions, `repr()`, or `health_status()`.
- All raw SDK exceptions pass through `redact_secret_value(..., known_secrets=(api_key,))` before classification.
- Trusted instructions remain isolated from `<retrieved_evidence>` and `<untrusted_user_message>`.
- Delimiter separation reduces risk but does **not** eliminate prompt injection; deeper adversarial testing belongs to Task 10.15.
- Every `ContextProviderResponse` includes a `grounding_disclaimer` noting that successful provider generation does **not** guarantee factual correctness.

---

## 5. Testing & Live Connectivity Status

- **Dedicated Task 10.12 mocked tests (`test_context_provider_bridge.py`):** `9/9` passed (covers init/health/secret safety, missing key, disabled, factory selection, unsupported provider, `ContextPackage` validation/conversion, mocked generation + token accounting, async wrapper, OOD/empty/degraded fallback, `token_limit_exceeded`, `count_tokens` error fallback, auth/rate-limit/timeout/network/model-not-found/empty/malformed response handling, bounded transient retry, and no-retry on auth error).
- **Existing M1 Gemini tests (`test_gemini_foundation.py`):** `11/11` passed.
- **Bug found & fixed during testing:** `LLMProviderError.__init__` did not accept/forward `retry_after_seconds`; fixed in `base_provider.py` and verified by asserting `LLMProviderError` (not `TypeError`) in `test_07`.
- **Live Gemini API connectivity test:** **NOT TESTED** — `GEMINI_API_KEY`, `GEMINI_MODEL`, and `GEMINI_ENABLED` are not configured locally. No real API calls were executed, and mocked tests are not reported as live API verification.

---

## 6. Known Limitations & Preparation for Task 10.13

- Live Gemini API behavior (model availability, latency, actual `count_tokens` vs `usage_metadata` variance) cannot be verified until a valid `GEMINI_API_KEY` and `GEMINI_MODEL` are supplied locally.
- `model_context_limit` defaults to a conservative `32,768` tokens and should be matched to the chosen model in production.
- **Ready for Task 10.13:** Grounded response generation, citation verification, and claim-to-source alignment using `ContextProviderResponse.source_references` and `ContextPackage.selected_chunks`.
