# ScamShield AI — 100-Message Conversation History Upgrade Report

**Date:** 2026-12-27  
**Scope:** Aligned Frontend + Backend conversation-history capacity at **100 messages**, fixed hidden downstream `[-16:]` truncation and stale M5 topic/entity carryover, and verified both `/api/v1/assistant/chat` and `/api/v1/assistant/chat/stream`.  
**Excluded / Unchanged:** ML detection models/vectorizers/schemas, detection APIs, authentication, dashboard, history, profile, Gemini disabled status (`GEMINI_ENABLED=false`), and `cyber_fraud/` KB (42 categories / 171 subcategories intact).

---

## 1. Previous vs. New Limits

| Layer | Previous Limit | New Limit | Location |
|---|---|---|---|
| Frontend history selection | `6` messages (`slice(-6)`) | **`100` messages** | `assistantService.js` (`MAX_CONVERSATION_HISTORY_MESSAGES = 100`) & `ScamShieldAssistant.jsx` |
| Backend API schema (`chat` & `stream`) | `8` messages (`max_length=8`) | **`100` messages** (`101+` → HTTP `422`) | `backend/app/schemas/assistant.py` (`MAX_CONVERSATION_HISTORY_MESSAGES = 100`) |
| `build_conversation_state()` scan window | `16` messages (`[-16:]`) | **`100` messages** (`[-100:]`) | `backend/app/services/conversation_context.py:200` |
| M5 `ConversationMemoryManager` stale seed | Seeded `rec.entities` & `rec.topic` from prior sync | **Freshly rebuilt per supplied history** | `backend/app/services/llm/conversation_memory.py:250–253` |
| Per-message character cap | `user <= 2000`, `assistant <= 4000` | Unchanged (`2000` / `4000`) | Both frontend & backend |
| LLM prompt context window (`PromptBuilder`) | `max_history_turns = 6` + summary (`<= 900` chars) | Unchanged *(documented separately below)* | `backend/app/services/llm/prompt_builder.py` |

---

## 2. Modified & Added Files

- **Frontend:**
  - [`assistantService.js`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/frontend/src/services/assistantService.js): Added `MAX_CONVERSATION_HISTORY_MESSAGES = 100`, `MAX_USER_MESSAGE_CHARS = 2000`, `MAX_ASSISTANT_MESSAGE_CHARS = 4000`, and `selectConversationHistory(messages)` (excludes `welcome`, `isStreaming`, `stopped`, `incomplete`, `failed`, and empty messages; preserves chronological order; slices latest `100`). Applied inside both `sendMessage()` and `streamMessage()`.
  - [`ScamShieldAssistant.jsx`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/frontend/src/components/assistant/ScamShieldAssistant.jsx): Replaced `.slice(-6)` with `selectConversationHistory(messages)` and reused `MAX_USER_MESSAGE_CHARS`. Preserved full visible chat history, streaming, stop/cancel, and retry-without-duplication.
- **Backend:**
  - [`assistant.py` (schema)](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/schemas/assistant.py): Added `MAX_CONVERSATION_HISTORY_MESSAGES = 100` on `AssistantChatRequest.conversation_history` (shared by both `/chat` and `/chat/stream`).
  - [`conversation_context.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/conversation_context.py): Updated `recent = list(conversation_history)[-100:]` so all 100 messages are visible to `IncidentState` reconstruction.
  - [`conversation_memory.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/llm/conversation_memory.py): Reset `extracted_entities = []` and `latest_topic = None` inside `sync_from_history()` so unrelated histories do not inherit stale topics/entities.
  - [`assistant_service.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/assistant_service.py): Guarded `gen_ai_ml_dl` against overriding cybersecurity deepfake/voice-cloning/money-scam questions (`EDU_QUALITY_EVAL` `12/12` preserved).
- **Tests:**
  - [`test_history_capacity_100.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/tests/test_history_capacity_100.py): New 5-test integration suite covering `6, 8, 16, 30, 60, 100 -> PASS` and `101 -> 422 REJECT` on both `/chat` and `/chat/stream`, 30-message Turn-1 incident recall, and M5 compaction/sanitization/no-stale-topic-leak.
  - [`test_assistant.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/tests/test_assistant.py#L1150) & [`test_rag_evaluation.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/tests/test_rag_evaluation.py#L266): Updated legacy 9-item / 10-item `422` assertions to **`101` items**.

---

## 3. Integration & History-Length Test Results

| History Length | `POST /api/v1/assistant/chat` | `POST /api/v1/assistant/chat/stream` | Latency (guided-local) |
|---|---|---|---|
| `6` messages | `200 PASS` | `200 PASS` (`meta` + `delta` + `done`) | `250.36 ms` *(cold retriever load)* |
| `8` messages | `200 PASS` | `200 PASS` (`meta` + `delta` + `done`) | `38.87 ms` |
| `16` messages | `200 PASS` | `200 PASS` (`meta` + `delta` + `done`) | `40.01 ms` |
| `30` messages | `200 PASS` | `200 PASS` (`meta` + `delta` + `done`) | `39.12 ms` |
| `60` messages | `200 PASS` | `200 PASS` (`meta` + `delta` + `done`) | `46.98 ms` |
| `100` messages | `200 PASS` | `200 PASS` (`meta` + `delta` + `done`) | `54.58 ms` |
| **`101` messages** | **`422 REJECT`** | **`422 REJECT`** | Validation error before handler |

- **Turn-1 incident recall across 30 messages (`test_04`):** `unexpected_credit` from Turn 1 preserved across 28 distractor messages and resumed accurately on `"What should I do about that money?"` (`cat18_refund_overpayment_fraud`).
- **M5 compaction & safety (`test_05`):** 100-message sync produced `6` recent turns + non-empty sanitized `summary` (`<= 900` chars), redacted OTP `482913`, dropped prompt injection payload, and confirmed fresh unrelated history clears `topic` and `entities`.
- **Frontend check (Node):** `FRONTEND_HISTORY_CHECK=PASS (limit=100, no .slice(-6))`.

---

## 4. Full Verification Summary

- **Backend tests:** **`244/244` passing** (1 live test intentionally skipped):
  - `test_history_capacity_100.py`: **`5/5 OK`**
  - `test_assistant.py`, `test_knowledge_base.py`, `test_rag_evaluation.py`, `test_comprehensive_rag_benchmark.py`, `test_rag_precision_optimization.py`, `test_platform_context_isolation.py`, `test_platform_rag_recovery.py`, `test_educational_composer.py`, `test_comprehensive_assistant_eval.py`: **`94/94 OK`** (1 skipped; `EDU_QUALITY_EVAL` **`12/12`**, `test_comprehensive_assistant_eval.py` **`85/85` across `19/19` categories**)
  - M1–M7 & live/generic corrections (9 suites): **`96/96 OK`**
  - Remaining backend suites w/ `RUN_LIVE_MONGO_TESTS=1` (9 suites): **`49/49 OK`**
- **RAG benchmarks:** `KB_EVAL 171/171 (100.0%, mean_score=0.723)`, `OOD 8/8`, `Paraphrase top1 13/14 / top3 14/14`, `Held-Out P@3=0.375 R@3=0.771 MRR=0.906 NDCG@3=0.784 p95=4.932ms OOD=6/6`, `Comprehensive P@3=0.3750 R@3=0.7014 MRR=0.9583 NDCG@3=0.7596 p95=17.84ms OOD=10/10 peak_mem=2090.0KB`.
- **Frontend:** `npm run lint` (`oxlint`) **`0 warnings, 0 errors`** (`137 ms`); `npm run build` (`vite build`) **succeeded in `1.51 s`** (`index-Bb8XZeCg.js` `470.31 kB`).
- **7/7 ML Artifact SHA-256 Hashes:** Exact match unchanged.
- **Gemini live status:** Confirmed disabled (`GEMINI_ENABLED=false`, `configured=false`, `fallback_mode="guided_local"`).

---

## 5. Remaining Memory & Architecture Limitations

1. **Accepting 100 messages ≠ sending all 100 raw messages into Gemini:** `PromptBuilder` intentionally caps raw LLM prompt history at `max_history_turns = 6` (`max_turn_chars = 1000`) plus the compacted M5 summary (`<= 900` chars) to avoid blowing past token limits and latency budgets.
2. **No permanent MongoDB chat storage:** Chat transcripts remain in browser RAM only (cleared on reload/logout); M5 remains an in-process singleton (`TTL=1800s`, `max_sessions=256`, lost on server restart / not shared across workers).
3. **No client `session_id` / explicit Clear Chat reset endpoint:** Multiple browser tabs for the same user still share backend `session_id="default"`, and Clear Chat resets backend M5 memory lazily on the next empty-history turn.
4. **Rate limit:** `ASSISTANT_RATE_LIMIT_REQUESTS = 20` per `60` seconds per user remains active.
5. **Payload size:** A worst-case 100-message request (`50 × 2000 + 50 × 4000`) can reach ~`300 KB` JSON per call; normal conversations are much smaller, and guided-local processing at 100 messages measured `54.58 ms`.
6. **Live browser DevTools:** Chrome remote debugging (`DevToolsActivePort`) was unavailable; frontend was verified via `oxlint`, `vite build`, and Node checks.
