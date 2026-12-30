# ScamShield AI — Persistent Incident Context & Follow-up Orchestration Report

**Date:** 2026-12-27  
**Scope:** Structured persistent `IncidentState`, context-aware multi-turn follow-up orchestration, context-gated retrieval coherence, and welcome-message fallback elimination in the existing floating AI Assistant.  
**Excluded / Unchanged:** Email, Message, and URL ML detection models, vectorizers, feature schemas, detection APIs, authentication, dashboard, history, profile, M1–M7 streaming UX, and `cyber_fraud/` KB JSON (42 categories / 171 subcategories intact).

---

## 1. Root Causes Identified

1. **Missed natural unexpected-credit phrasing on Turn 1:** `_CREDITED_RE` and `unexpected_credit` only matched `"credited"`/`"unexpected credit"`, missing `"I received money in my bank account unexpectedly."`. This left `incident_type=None`, `transaction_direction="none"`, and polluted `affected_platforms=['bank_app']`.
2. **Irrelevant cross-domain retrieval hits (`Autopay Mandate Abuse` & `Vote-for-Me Account Phishing`):**
   - Turn 1 matched `cat11_upi_payment_app_fraud_04` (*Autopay Mandate Abuse*, `0.372`) without any autopay/mandate/recurring cue.
   - Turn 2 matched `cat06_social_media_fraud_02` (*Vote-for-Me Account Phishing*, `0.330`) on generic filler tokens (`link`, `asking`, `click`) because Turn 1 had not persisted an active `unexpected_credit` incident.
3. **No structured incident-state persistence across follow-ups:** `ConversationState` lacked typed fields for `incident_type`, `transaction_direction`, `payment_context`, `suspicious_link_present`, `link_opened`, `info_entered`, `payment_made`, `credentials_shared`, `otp_shared`, `incident_stage`, and `last_confirmed_facts`. Also, `build_conversation_state()` only scanned the last 8 messages (`[-8:]`), causing Turn 1 to fall off after Turn 5's append.
4. **Hypothetical click phrasing flipped fact state:** Without a guard against `_HYP_CLICK_RE`, `"What if I already clicked the link?"` risked flipping `link_opened` from `None` to `True`.
5. **Over-broad welcome-message fallback:** The generic capability introduction (`"I can answer cybersecurity, online fraud, privacy, and digital safety questions — without assuming anything happened to you."`) fired mid-conversation whenever `intent == "general_security"` and retrieval returned empty (Turns 4 & 5).

---

## 2. Routing Traces — Before vs. After Correction

### BEFORE Correction (Exact 5-Turn Reproduction)

| Turn | Query | `classify_question` | `state_BEFORE` | Raw Retrieval | Final Response |
|---|---|---|---|---|---|
| 1 | `"I received money in my bank account unexpectedly."` | `upi_banking_fraud` / `educational` | `inc=[]`, `aff=[]` | `cat11_04: Autopay Mandate Abuse (0.372)` | **`Autopay Mandate Abuse`** (`aff=['bank_app']`) |
| 2 | `"The sender is asking me to click a link to return it."` | `general_security` / `general` | `inc=[]`, `aff=['bank_app']` | `cat06_02: Vote-for-Me Account Phishing (0.330)` | **`Vote-for-Me Account Phishing`** |
| 3 | `"What if I already clicked the link?"` | `suspicious_link_website` / `hypothetical` | `inc=[]`, `aff=['bank_app']` | `[]` | Generic **`Website Security & Suspicious Links`** |
| 4 | `"Should I transfer the money back?"` | `general_security` / `general` | `inc=[]`, `aff=['bank_app']` | `[]` | **Generic Welcome / Capability Introduction** |
| 5 | `"What should I do now?"` | `general_security` / `general` | `inc=[]`, `aff=['bank_app']` | `[]` | **Generic Welcome / Capability Introduction** |

### AFTER Correction (Exact 5-Turn Verified Trace)

| Turn | Query | Category / Subcategory | Urgency | `incident_state` AFTER |
|---|---|---|---|---|
| 1 | `"I received money in my bank account unexpectedly."` | `cat18_refund_overpayment_fraud` — `Unexpected Bank Credit` | `medium` | `incident_type='unexpected_credit'`, `tx_dir='credited'`, `payment_context='bank_account'`, `suspicious_link_present=False`, `link_opened=None`, `stage='initial'` |
| 2 | `"The sender is asking me to click a link to return it."` | `cat18_refund_overpayment_fraud` — `Unexpected Bank Credit — Return Link` | `high` | `incident_type='unexpected_credit'`, `suspicious_link_present=True`, `link_opened=None`, `stage='link_reported'` |
| 3 | `"What if I already clicked the link?"` | `cat18_refund_overpayment_fraud` — `Unexpected Bank Credit — Link Opened Check` | `high` | `incident_type='unexpected_credit'`, `suspicious_link_present=True`, **`link_opened=None`** *(kept unknown)*, `stage='link_opened_check'` |
| 4 | `"Should I transfer the money back?"` | `cat18_refund_overpayment_fraud` — `Unexpected Bank Credit — Return Decision` | `high` | `incident_type='unexpected_credit'`, `suspicious_link_present=True`, `link_opened=None`, `stage='return_decision'` |
| 5 | `"What should I do now?"` | `cat18_refund_overpayment_fraud` — `Unexpected Bank Credit — Next Steps` | `high` | `incident_type='unexpected_credit'`, `suspicious_link_present=True`, `link_opened=None`, `stage='return_decision'` |

---

## 3. Context-State Design (`IncidentState`)

Added `IncidentState` inside [`conversation_context.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/conversation_context.py) (attached as `ConversationState.incident_state` and exposed additively inside `AssistantChatResponse.scenario_context["incident_state"]`):

- Fields: `incident_type`, `transaction_direction`, `payment_context`, `delivery_channel`, `social_platform`, `suspicious_link_present`, `link_opened`, `info_entered`, `payment_made`, `credentials_shared`, `otp_shared`, `pending_clarification`, `incident_stage`, `last_confirmed_facts`.
- Unknown boolean facts remain **`None`** — never converted into confirmed facts.
- Hypothetical questions (`"What if I already clicked...?"`) update `incident_stage="link_opened_check"` without flipping `link_opened=True`.
- Window inside `build_conversation_state()` expanded from `[-8:]` to `[-16:]`, cleanly preserving Turn 1–5 context.
- Explicit standalone new topics set `topic_shifted_away=True` without leaking the prior incident; explicit return cues (`"going back to the unexpected bank credit..."`) clear `topic_shifted_away` and resume the incident.

---

## 4. Retrieval & Fallback Changes

- **Context-aware coherence gating** ([`knowledge_retrieval.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/knowledge_retrieval.py)):
  - `is_retrieval_domain_coherent()` now accepts `active_incident` and `tx_direction`.
  - Rejects `cat11_upi_payment_app_fraud_04` (*Autopay Mandate Abuse*) without autopay/mandate/recurring/auto-debit cues.
  - Rejects `cat06_social_media_fraud_02` (*Vote-for-Me Account Phishing*) inside banking/credit/financial contexts (or active `unexpected_credit` / `financial_loss` state) without voting/contest/poll cues.
- **Follow-up orchestration** ([`assistant_service.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/assistant_service.py)):
  - `_detect_active_credit_followup_stage()` resolves `return_link`, `link_opened_check`, `return_decision`, `info_entered`, `otp_shared`, `payment_made`, and `next_steps` cleanly against the active `unexpected_credit` state.
  - `_build_unexpected_credit_followup_reply()` delivers direct answers for each stage (including all 4 conditional link-opened cases and the explicit *"Do NOT independently transfer the money back"* guidance).
  - Escalates `otp_shared` to `incident_otp_bank` (`critical`) and `payment_made` to `incident_money_lost` (`critical` + `1930`/`cybercrime.gov.in`).
- **Welcome-message fallback elimination** ([`assistant_service.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/assistant_service.py)):
  - The generic capability introduction now appears **only** when starting a fresh conversation (`not conv_state.has_prior_context`) or when the user explicitly greets / asks what the assistant can do (`_EXPLICIT_CAPABILITY_RE`).
  - Mid-conversation low-confidence turns preserve any active incident, give safe precautionary guidance, and ask one targeted clarification.

---

## 5. Multi-Turn Regression & Full Verification Results

### Category `18_persistent_incident_context` (`10/10 PASS`)
1. `01_unexpected_credit` — PASS (`cat18_refund_overpayment_fraud`, `credited`, no `Autopay`, `affected_platforms=[]`)
2. `02_suspicious_return_link` — PASS (`cat18_refund_overpayment_fraud`, no `Vote-for-Me`, do not click/share/transfer independently)
3. `03_link_opened_conditional` — PASS (4 conditional branches: opened only, entered info, downloaded/installed file, authorized payment)
4. `04_credentials_entered` — PASS (`cat18_refund_overpayment_fraud`, `critical`, targeted password/card steps)
5. `05_otp_shared` — PASS (`incident_otp_bank`, `critical`)
6. `06_payment_authorized` — PASS (`incident_money_lost`, `critical`, `1930`)
7. `07_should_transfer_back` — PASS (direct *"Do NOT independently transfer"*, bank official process)
8. `08_what_should_i_do_now` — PASS (`cat18_refund_overpayment_fraud`, bank contact, evidence, `1930`, no welcome intro)
9. `09_topic_switch_ransomware` — PASS (clean switch to ransomware, zero credit-incident leak)
10. `10_return_to_original_incident` — PASS (cleanly resumes unexpected-credit return guidance)

### Full Repository Test Results (**238/238 Passing**; 1 live test intentionally skipped)
- `test_comprehensive_assistant_eval.py`: **18/18 tests, `63/63` assertions PASS** across all **18/18** categories (incl. `17_financial_social_commerce` `10/10` and `18_persistent_incident_context` `10/10`).
- **M1–M7 & Live/Generic Correction Suites (9 suites):** `96/96 OK`.
- **Assistant, RAG, Benchmark Suites (8 other suites):** `75/75 OK` (1 skipped).
- **Remaining Backend Suites w/ `RUN_LIVE_MONGO_TESTS=1` (9 suites):** `49/49 OK` (confirming live run completion).

### RAG Benchmarks
- **`KB_EVAL`:** `171/171` category top-1 (`100.0%`), `171/171` subcategory top-1 (`100.0%`), `mean_score=0.723`
- **`OOD_EVAL`:** `8/8` (`100.0%`) rejected
- **`PARAPHRASE_EVAL`:** top-1 `13/14` (`92.9%`), top-3 `14/14` (`100.0%`)
- **`HELD_OUT_RAG_EVAL` (`n=16, k=3`):** `P@3=0.375`, `R@3=0.771`, `MRR=0.906`, `NDCG@3=0.784`, `p50=5.171ms`, `p95=8.617ms`, `OOD=6/6 (100.0%)`
- **`COMPREHENSIVE_BENCHMARK` (`n=24, k=3`):** `P@3=0.3750`, `R@3=0.7014`, `MRR=0.9583`, `NDCG@3=0.7596`, `p50=8.747ms`, `p95=9.676ms`, `OOD=10/10 (100.0%)`, `peak_mem=2090.0KB`
- **`EDU_QUALITY_EVAL` (`n=12`):** `12/12` across all 7 dimensions

### Frontend & Integrity Checks
- **`npm run lint` (`oxlint`):** `0 warnings, 0 errors` (`116 ms`, 46 files).
- **`npm run build` (`vite build`):** Succeeded in `1.13 s` (`index-D8-sHWfP.js` `470.14 kB`).
- **7/7 ML Artifact SHA-256 Hashes:** Exact match unchanged.
- **Gemini live status:** Confirmed disabled (`GEMINI_ENABLED=false`, `configured=false`, `fallback_mode="guided_local"`).

---

## 6. Remaining Limitations

1. **API `conversation_history` cap:** `AssistantChatRequest.conversation_history` currently enforces `max_length=8` (4 user–assistant turn pairs) at the Pydantic schema boundary, so very long stateless conversations (6+ turns) without server-side session persistence drop the earliest turn from the request payload. Expanding server-side `IncidentState` persistence or raising the schema cap is a clean optional follow-up.
2. **Live Gemini disabled:** Assistant runs honestly in `guided_local` mode until `GEMINI_ENABLED=true`, `GEMINI_API_KEY`, and `GEMINI_MODEL` are configured.
3. **Live browser DevTools:** Chrome remote debugging (`DevToolsActivePort`) was unavailable; frontend was verified via `oxlint` and `vite build`.
