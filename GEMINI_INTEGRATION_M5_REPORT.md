# ScamShield AI — Milestone M5 Report: Intelligent Conversational Memory

## 1. Summary

Milestone **M5** adds privacy-preserving, ephemeral, bounded **Intelligent Conversational Memory** to ScamShield AI's floating AI Assistant, extending (without replacing) the existing multi-turn platform clarification system, M1–M3 Gemini orchestration, and M4 Project Knowledge RAG.

All changes are strictly scoped to the **AI Assistant** backend layer. Detection modules, ML models, authentication, dashboard, analysis history, project knowledge RAG, cybersecurity RAG, and frontend design were preserved intact.

- **Status:** Complete (mocked Gemini + full regression verified)
- **Total Backend Tests Passing:** **189 / 189 OK**
  - M1 (`11`) + M2 (`17`) + M3 (`14`) + M4 (`11`) + M5 (`12`) + 8 existing RAG/Assistant suites (`75`): **140 / 140 OK** (`9.119s`)
  - Remaining 9 backend suites (`RUN_LIVE_MONGO_TESTS=1`): **49 / 49 OK** (`14.588s`)
- **ML Artifact Integrity:** **7 / 7 SHA-256 hashes unchanged**
- **Live Gemini API Status:** Unconfigured / disabled (`GEMINI_ENABLED=false`; all Gemini integration tests used deterministic mocks).
- **Boundary:** Stopped cleanly at **M5**; **M6** not started.

---

## 2. Existing Context Architecture Audit

- **Database Persistence (`backend/app/database/mongodb.py`):** MongoDB stores ONLY `users` and `analysis_history` (privacy-minimal summaries). There is **no** permanent chat-transcript collection.
- **API Contract (`backend/app/schemas/assistant.py`):** `AssistantChatRequest` accepts `conversation_history: list[AssistantConversationTurn]` (`max_length=8`, `content max_length=4000`).
- **Existing Multi-Turn Logic (`backend/app/services/conversation_context.py`):** Rebuilds `ConversationState` strictly from validated/redacted turns and keeps `affected_platforms` strictly separate from `alternative_platforms` and `comparison_platforms`.
- **Storage Decision:** Because ScamShield AI intentionally avoids storing raw user chat transcripts permanently, M5 uses an **in-process, TTL-expiring, bounded, user/session-isolated** memory manager (`ConversationMemoryManager`) with zero permanent DB storage and zero duplicate chat-history collections.

---

## 3. M5 Architecture & Components

### Added
1. **`backend/app/services/llm/memory_sanitizer.py`**
   - Reuses `assistant_security.redact_sensitive_text` and `base_provider.redact_secret_value`.
   - Adds redaction for recovery/backup/2FA/MFA codes, secret/session/API tokens, email addresses, and phone numbers (including US/international and Indian `5-5` mobile formats like `+91 98765 43210`).
   - Detects prompt-injection payloads and drops them completely (`text=""`, `injection_detected=True`) so injections are never stored in memory or summaries.
2. **`backend/app/services/llm/context_summarizer.py`**
   - Deterministic, extractive, **zero-hallucination** summarizer (`ContextSummarizer`).
   - Preserves topic, incident types, confirmed affected platforms (explicitly keeping unresolved alternatives marked as `NOT confirmed`), mentioned artifacts/entities, pending clarification, and deduplicated user points from evicted turns.
   - Enforces `max_summary_chars` (default `900`), sanitizes every line via `memory_sanitizer`, and never introduces facts absent from history.
3. **`backend/app/services/llm/conversation_memory.py`**
   - Thread-safe `ConversationMemoryManager` keyed strictly by `(user_id, session_id)` (prevents cross-user and cross-session leakage).
   - Tracks `recent_turns`, `summary`, `topic`, `last_domain_route`, `confirmed_platforms`, `alternative_platforms`, `comparison_platforms`, `incident_types`, `entities`, `user_clarifications`, `pending_clarification`, `updated_at`, and `expires_at`.
   - **Lifecycle controls:** TTL expiration (default `1800s`), bounded recent turns (default `6`), bounded session count (default `256`, oldest evicted first), automatic memory replacement after compaction/summarization, explicit `reset(user_id, session_id)`, and automatic reset when `conversation_history` is empty (`[]`).
   - `resolve_followup_with_memory()` resolves anaphoric/elliptical follow-ups cleanly without injecting unresolved alternatives or overriding explicit topic shifts.
4. **`backend/tests/test_conversational_memory_m5.py`** — 12 focused unit and integration tests.

### Updated
- **`backend/app/services/llm/prompt_builder.py`** — Added optional `conversation_summary` and `memory_metadata`, rendered inside a sanitized, delimited `<conversation_memory>` block; updated `DEFAULT_SYSTEM_INSTRUCTION` rule 1 and `_DELIMITER_TAG_RE` so content inside `<conversation_memory>` is strictly treated as untrusted data.
- **`backend/app/services/llm/llm_orchestrator.py`** — Added `conversation_summary` (`max_length=1200`) and `memory_metadata` to `LLMOrchestrationRequest` and forwarded them to `PromptBuilder.build()`.
- **`backend/app/services/llm/__init__.py`** — Exported all M5 classes and helpers cleanly (zero circular imports).
- **`backend/app/services/assistant_service.py`** —
  - Resets `(user_id, "default")` memory on empty `conversation_history` (new chat / Clear chat).
  - Syncs validated/redacted history on multi-turn requests while keeping `conversation_context.py` platform isolation authoritative.
  - Passes bounded `recent_turns`, `conversation_summary`, and `memory_metadata` to Gemini orchestration.
  - Supports **Example E** project-knowledge follow-up routing (`"Which model does it use?"` → `scamshield_project` + inherited topic `"malicious urls"`).
  - **Bug fix discovered during M5 testing:** Fixed `_LATEST_ANALYSIS_RE` hijacking `"What should I do next?"` into `account_history` when the user is in an active `account_takeover`/platform incident; active incident follow-ups now properly continue the incident response instead of querying MongoDB history.

---

## 4. Multi-Turn Examples Verified

| Example | Sequence | Verified Behavior |
|---|---|---|
| **A** | `"Someone hacked my WhatsApp."` → `"I cannot receive the verification code."` → `"What should I do next?"` | Retains `whatsapp` + `account_takeover` + `verification code` entity; does NOT misroute to `account_history`. |
| **B** | `"I received a suspicious message."` → `"It contains a payment link."` → `"Should I open it?"` | Tracks `suspicious message` and `payment link` entities across turns in memory. |
| **C** | `"My Instagram account may be compromised."` → `"I also noticed an unknown login."` → `"How do I secure it?"` | Retains confirmed `instagram` + `unknown login` entity; no WhatsApp/Facebook leakage. |
| **D** | `"Explain phishing."` → `"What are its warning signs?"` | Resolves `"its"` → `phishing`, preserves `educational` mode, returns phishing warning signs (`cat01`–`cat03`). |
| **E** | `"How does ScamShield detect malicious URLs?"` → `"Which model does it use?"` | Inherits `scamshield_project` + `malicious urls` topic and retrieves Random Forest URL model details. |

---

## 5. Privacy, Security & Platform Isolation

- **Zero raw credentials stored:** Passwords, OTPs, PINs, CVVs, recovery/backup codes, JWTs, API keys, email addresses, and phone numbers (including Indian `5-5` format) are redacted prior to memory insertion and summarization.
- **Prompt-injection isolation:** Injection turns are dropped before entering memory, summaries, or Gemini prompts; `<conversation_memory>` is explicitly delimited and listed as untrusted data in the system prompt.
- **Cross-user / cross-session isolation:** Keyed by `(user_id, session_id)`; empty history triggers clean reset.
- **Platform isolation preserved:** Unresolved alternatives (`"Instagram, WhatsApp or Facebook"`) stay in `alternative_platforms`, never `confirmed_platforms`; explicit corrections (`"Actually, I meant WhatsApp"`), `none of these`, multiple confirmed, and comparison modes all pass identically.

---

## 6. Verification Results

### 6.1 Test Suites
| Suite | Result |
|---|---|
| `test_gemini_foundation.py` (M1) | 11 / 11 OK |
| `test_llm_orchestrator.py` (M2) | 17 / 17 OK |
| `test_hybrid_rag_gemini_m3.py` (M3) | 14 / 14 OK |
| `test_project_knowledge_rag_m4.py` (M4) | 11 / 11 OK |
| `test_conversational_memory_m5.py` (M5) | 12 / 12 OK |
| 8 existing RAG / Assistant suites | 75 / 75 OK |
| **Combined M1–M5 + RAG** | **140 / 140 OK (`9.119s`)** |
| 9 remaining backend suites (`RUN_LIVE_MONGO_TESTS=1`) | **49 / 49 OK (`14.588s`)** |
| **Grand Total** | **189 / 189 OK** |

### 6.2 Existing RAG Benchmarks (Preserved)
- `[KB_EVAL]` `171/171 (100.0%)`, `mean_score=0.723`
- `[OOD_EVAL]` `8/8 (100.0%)`
- `[PARAPHRASE_EVAL]` `top1=13/14 (92.9%)`, `top3=14/14 (100.0%)`
- `[HELD_OUT_RAG_EVAL]` `n=16 k=3 P@3=0.375 R@3=0.771 MRR=0.906 NDCG@3=0.784 p50=4.205ms p95=5.944ms OOD=6/6 (100.0%)`
- `[EDU_QUALITY_EVAL]` `12/12` across all 7 dimensions
- `[COMPREHENSIVE_BENCHMARK]` `n=24 k=3 P@3=0.3750 R@3=0.7014 MRR=0.9583 NDCG@3=0.7596 conf=0.5707 p50=8.048ms p95=9.578ms OOD=10/10 (100.0%) peak_mem=2108.7KB`

### 6.3 ML Artifact SHA-256 Integrity (7 / 7 Unchanged)
| File | SHA-256 |
|---|---|
| `app/ml/saved_models/email/email_phishing_model.joblib` | `B785CE4963BC15030018A57AAE692A42B8D6E8B9DE2463EC61720080EC4C1170` |
| `datasets/processed/final/email/email_vectorizer.joblib` | `E3E88E3C411F1D48E72AFE4C7BD51793FECEDB36E986E00BA6F793B6237C411C` |
| `app/ml/saved_models/message/message_scam_model.joblib` | `A0A639C1B61332B37EB5753E81A8E39D16C971623DFBA0E4C301B415CF3D8CF9` |
| `datasets/processed/final/message/message_vectorizer.joblib` | `622714C479BA70FA9AF37684E90E7DF78E637EF0C915F4B04A26338FD3663EFA` |
| `app/ml/saved_models/url/url_phishing_model.joblib` | `9FA4B21AB46B8334E7B2980708C1EBDA1CD937E288D2A262417976787C69AA1B` |
| `datasets/processed/final/url/url_feature_columns.json` | `5581625EC7A14E90F11714F13D913533AE4B8105909BC66222D6E7D845EBE700` |
| `app/ml/saved_models/model_inventory.json` | `38091308177E6991F1E878FA1FBC14ACE6EEDCDCF7C23BE1C33FF91C3293D0AD` |

---

## 7. Remaining Limitations

- Memory is ephemeral and in-process per worker (resets on backend restart or TTL expiry; not shared across multiple horizontal worker processes).
- Summarization is deterministic and extractive (preserves factual integrity with zero hallucination, rather than abstractive LLM compression).
- Because the existing `AssistantChatRequest` schema has no explicit `session_id` field, REST requests use `session_id="default"` keyed per authenticated `user_id` and reset automatically when `conversation_history` is empty (`[]`); multi-tab concurrent chats share `default` only if both send non-empty histories simultaneously.
- Live Google Gemini API remains unconfigured/disabled (`GEMINI_ENABLED=false`).
- **No frontend redesign, ML modifications, deployments, Git commits, or M6 work performed.**
