# ScamShield AI — Live Cybersecurity Retrieval & Topic Isolation Corrections Report

**Date:** `2026-12-29`  
**Operating Mode:** `guided_local` (`GEMINI_ENABLED=False`)  
**Scope:** Targeted fixes for live-testing retrieval accuracy and multi-turn topic isolation failures. No new knowledge categories added, no ML models retrained, no frontend redesign, no commits/pushes/deployments.

---

## 1. Reproduced Live Failures & Exact Root Causes

| Scenario | Observed Failure (Before Fix) | Exact Root Cause |
|---|---|---|
| **A.** `"Can someone hack my phone just by knowing my phone number?"` | Returned generic ScamShield capability introduction (`cat=None`) | No direct phone-number-exposure handler matched phrasing like *"just by knowing my phone number"*, causing fallback to the welcome/capability list. |
| **B.** `"My payment app asks for a PIN when opening. Is it safe?"` | Returned `cat11_upi_payment_app_fraud` — **Malicious UPI App Clones** | `extract_interaction_stages()` and `is_retrieval_domain_coherent()` only matched `"PIN to open"`, missing `"asks for a PIN when opening"`. |
| **C.** `"Someone accessed my Instagram and changed my email. What should I do?"` | Properly handled as HIGH-urgency `hacked_account`, combining Email + Instagram recovery | Verified working — retained intact and added to regression suite. |
| **D.** `"What is the difference between SQL injection and XSS?"` | Returned only **SQL Injection** (`ext_web_sql_injection`), omitting XSS completely | Single-entry retrieval selected the higher-scoring SQLi entry instead of composing a balanced SQLi vs. XSS comparison covering Reflected, Stored, and DOM-based XSS. |
| **T1.** `"Someone hacked my Instagram."` *(bonus defect found during multi-turn repro)* | Matched `cat05_whatsapp_telegram_scams_03` — **WhatsApp Account Takeover via Code** | `is_retrieval_domain_coherent()` did not reject WhatsApp/Telegram takeover categories when the user explicitly named Instagram without any messaging-app cues. |
| **T3 & T4.** `"What is SQL injection?"` and `"Explain XSS."` after Instagram incident | Both returned **`Account Takeover — Instagram (Mechanism Undetermined)`** | **Two compounding topic-isolation bugs:** (1) `resolve_followup_with_memory()` in `conversation_memory.py` treated any short query (`<= 8` words) lacking `_EXPLICIT_NEW_TOPIC_RE` as a follow-up and blindly appended `(instagram)`. (2) `assistant_service.py` (`elif intent == "general_security" and "account_takeover" in conv_state.incident_types and len(...) <= 25`) unconditionally overwrote standalone educational queries into `intent="hacked_account"`. |

---

## 2. Targeted Architectural Fixes Implemented

### Files Modified
1. **`backend/app/services/llm/conversation_memory.py`**
   - Added `_STANDALONE_EDUCATIONAL_RE` and `_EXPLICIT_FOLLOWUP_REF_RE` inside `resolve_followup_with_memory()`.
   - Standalone definitional/comparison queries (`What is ...?`, `Explain ...`, `Define ...`, `Compare ...`, `Difference between ...`) without anaphoric/personal references (`it`, `that`, `this`, `my account`, `my instagram`, etc.) **never** inherit stale prior `topic` or `confirmed_platforms`.
2. **`backend/app/services/scenario_understanding.py`**
   - Expanded `app_lock_pin_prompt` pattern inside `extract_interaction_stages()` to cover `"asks/asking/prompts for (a/my/the) PIN (to/when/on/while) open(ing)"`.
3. **`backend/app/services/knowledge_retrieval.py`**
   - Extended `is_retrieval_domain_coherent()` to:
     - Reject `cat11_upi_payment_app_fraud_03` (`Malicious UPI App Clones`) on `"when opening"` / `"asks for a pin when opening"` app-lock prompts without clone/APK cues.
     - Reject `cat05_whatsapp_telegram_scams` when the query explicitly names `Instagram`, `Facebook`, `Gmail`, `Outlook`, or `Email` without mentioning WhatsApp, Telegram, or messaging apps.
4. **`backend/app/services/assistant_service.py`**
   - Added `_is_phone_number_hack_query()` + `_build_phone_number_hack_reply(include_india=...)` — directly answers that knowing a phone number alone generally does **not** grant access to a phone, covers realistic risks (SIM swapping, phishing/smishing, account-recovery abuse, targeted social engineering), practical prevention steps (carrier SIM-lock PIN, authenticator/passkey MFA, never sharing OTPs, limiting public phone exposure), and scoped India reporting (`1930` for financial fraud only; `https://cybercrime.gov.in/` for general cybercrime).
   - Refined `_build_applock_pin_prompt_reply()` — explicitly distinguishes **app authentication** (app-lock / screen-lock PIN) vs. **payment authorization** (UPI PIN), asks **which PIN is requested**, avoids classifying as UPI collect-request fraud or assuming compromise, and notes you do **not** need to reset your UPI PIN without evidence of exposure.
   - Added `_is_sqli_vs_xss_comparison_query()` + `_build_sqli_vs_xss_comparison_reply()` — compares SQL injection (backend database queries) vs. XSS (browser-executed malicious scripts targeting users), explains **Stored**, **Reflected**, and **DOM-based XSS**, gives safe conceptual examples (zero exploit payloads), and explains defensive prevention (parameterized queries/ORMs vs. output encoding, HTML sanitization, CSP, `HttpOnly`/`Secure`/`SameSite` cookies).
   - Added standalone-educational negation guard on the two `general_security` incident-carry-forward branches (`financial_loss` and `account_takeover`), ensuring:
     - Standalone educational questions (`"What is SQL injection?"`, `"Explain XSS."`) stay completely isolated.
     - True follow-ups (`"How do I recover it?"`, `"They turned on a PIN I do not know and I am in India."`) continue the active incident smoothly.
     - Explicit returns (`"What should I do about my Instagram account?"`) resume the Instagram incident cleanly.

### Regression Test File Created
- **`backend/tests/test_live_retrieval_topic_isolation.py`** (`7` tests):
  - Standalone Scenarios **A**, **B**, **C**, **D**, and **E**
  - Direct coherence test rejecting `cat05_whatsapp_telegram_scams` on `"Someone hacked my Instagram."`
  - Full **5-turn continuous conversation** (`Instagram hacked` → `How do I recover it?` → `What is SQL injection?` → `Explain XSS.` → `What should I do about my Instagram account?`)

---

## 3. Exact Verification Results

### New Regression Suite (`test_live_retrieval_topic_isolation.py`)
- **`7 / 7` passed (`0.670s`, `OK`)** *(and re-verified inside the full 259-test discovery run)*:
  - `A`: Direct answer on phone-number risk, zero generic intro (`urgency=low`).
  - `B`: Distinguishes app-lock PIN, screen-lock PIN, UPI PIN, app authentication vs. payment authorization; asks which PIN; does not recommend resetting UPI PIN without evidence; does not classify as UPI clone/collect-request fraud (`urgency=medium`).
  - `C`: High-urgency `hacked_account` recovery covering Instagram + changed email.
  - `D`: Balanced SQLi vs. XSS comparison covering database vs. browser, Stored/Reflected/DOM-based XSS, safe examples, and prevention (no Instagram leakage).
  - `E`: Lower-risk guidance for clicking a link without entering details.
  - **5-turn conversation:** T1 routes to Instagram recovery (not WhatsApp), T2 continues Instagram recovery, T3 answers SQL injection independently (no Instagram), T4 answers XSS independently (no Instagram), T5 resumes high-urgency Instagram recovery.

### Full Backend Regression Suite (`unittest discover -s tests -p "test_*.py"`)
- **Result:** **`Ran 259 tests in 28.569s — OK (skipped=7)`**
  - **Passed:** `252`
  - **Skipped:** `7` (all live-MongoDB integration tests gated behind `RUN_LIVE_MONGO_TESTS=1`)
  - **Failed:** `0`
  - **Errors:** `0`
- *(Interim catch during verification: an overly narrow allowlist version of the incident-carry-forward guard briefly broke `test_13_multiturn_followup_using_previous_incident_context` on `"They turned on a PIN I do not know and I am in India."` Refining the guard to negate standalone educational queries fixed it immediately while keeping T3 & T4 isolated — verified in the final `259`-test `OK` run.)*

### All Evaluation Suites & RAG Benchmarks
- **Existing 19 assistant eval categories:** **`85 / 85` `[PASS]`**
- **108-question extended cybersecurity eval (`[EXTENDED_CYBER_EVAL]`):** **`108 / 108` passed (`100.0%`)**
- **`KB_EVAL` (`n=171`):** **`171/171 (100.0%)`**, mean score **`0.723`**
- **`OOD_EVAL`:** **`8/8 (100.0%)`**
- **`PARAPHRASE_EVAL`:** **`top1=13/14 (92.9%)`**, **`top3=14/14 (100.0%)`**
- **`EDU_QUALITY_EVAL` (`n=12`):** **`12/12`** across all 7 dimensions
- **`HELD_OUT_RAG_EVAL` (`n=16, k=3`):** `P@3=0.375 · R@3=0.771 · MRR=0.906 · NDCG@3=0.784 · mean_conf=0.563 · p50=4.222ms · p95=4.966ms · OOD_rejected=6/6 (100.0%)`
- **`COMPREHENSIVE_BENCHMARK` (`n=24, k=3`):** `P@3=0.3750 · R@3=0.7014 · MRR=0.9583 · NDCG@3=0.7596 · conf=0.5707 · p50=8.315ms · p95=9.471ms · OOD=10/10 (100.0%) · peak_mem=2095.7KB`

### Frontend & ML Integrity Checks
- **`node --test src/utils/authSession.test.js`:** **`8 / 8` passed** (`136.81ms`)
- **`npm run lint` (`oxlint`):** **`0` warnings, `0` errors** (`111ms`, 45 files, 104 rules)
- **`npm run build` (`vite build`):** **succeeded in `910ms`** (`dist/assets/index-BNuZVosk.js 476.58 kB`)
- **7 ML Artifact SHA-256 Hashes:** **`7 / 7` matched** (unchanged)
- **Gemini Configuration:** **`GEMINI_ENABLED = False`** (`guided_local`)

---

## 4. Remaining Limitations / Notes
- **7 skipped backend tests:** Require `RUN_LIVE_MONGO_TESTS=1` (skipped to avoid mutating local MongoDB data).
- **Live browser UI verification:** Not executed inside this backend fix task; backend and frontend dev servers were restarted (`http://127.0.0.1:8000` and `http://localhost:5173`).
- **Remaining failures in automated tests:** **None (`0` failures, `0` errors).**
- **Preserved unchanged:** All 11 extended cybersecurity domains (53 entries), original 42 categories / 171 subcategories, Hybrid RAG, M1–M7, 100-message history support, authentication, detection APIs, and all 7 ML artifacts.
