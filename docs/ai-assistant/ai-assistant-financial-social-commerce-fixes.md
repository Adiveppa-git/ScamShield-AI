# ScamShield AI — Live Financial & Social-Commerce Intelligence Correction Report

**Date:** 2026-12-27  
**Scope:** Targeted architectural correction to the existing ScamShield AI floating AI Assistant (transaction direction, platform/channel separation, retrieval domain-coherence validation, financial emergency priority, social-commerce & collaboration evaluation).  
**Excluded / Unchanged:** Email, Message, and URL ML detection models, vectorizers, feature schemas, detection APIs, authentication, dashboard, history, profile, streaming UX, and `cyber_fraud/` JSON taxonomy (42 categories / 171 subcategories intact).

---

## 1. Root-Cause Findings (Traced Through Live Pipeline)

| Failure | Input | Observed Failure | Confirmed Root Cause |
|---|---|---|---|
| **A — Actual financial loss** | `"I got a link and clicked by mistake. My account got deducted money. What should I do now?"` | Returned generic capability introduction (`"without assuming anything happened to you"`). | `classify_question()` detected `q_mode="incident"` (from `"clicked"`) but returned `intent="general_security"` because `_TOPIC_PATTERNS["upi_banking_fraud"]`, `_INCIDENT_TYPE_SIGNALS["financial_loss"]`, and `_DEBITED_RE` expected `"money ... deducted"` word order, missing `"account got deducted money"`. `retrieve_multi_entity()` returned `insufficient=True`, falling through to the generic welcome introduction even when `q_mode == "incident"`. |
| **B — Instagram collaboration offer** | `"I got a collaboration offer from Instagram. They are asking to pay 50% money before video."` | Generic `Educational Overview` that placed `instagram` in `affected_platforms` and lacked nuanced advance-payment evaluation. | No `transaction_direction="requested"` or `social_platform` vs. `affected_platforms` separation; `classify_question()` returned `general_security`/`general` and rendered a broad educational KB entry without noting that not all advance-payment arrangements are fraudulent. |
| **C — Unexpected credit + suspicious link** | `"Some money credited to my bank account. They are asking to click link."` | Classified as **`Vote-for-Me Account Phishing`** (`cat06_social_media_fraud_02`) with **`affected_platforms=['bank_app']`**. | Two compounding defects: (1) No `transaction_direction="credited"` model and `bank_app` was copied straight into `affected_platforms`. (2) `retrieve_multi_entity()` scored `Vote-for-Me Account Phishing` at **`0.4389` (`medium`)** purely on generic filler tokens (`['account', 'click', 'link', 'to']`, `phrase=0.0`, `tfidf=0.1847`) with zero domain-coherence check! |
| **D — Instagram dress prepayment** | `"I am ordering the dress through Instagram link. They are asking for pre payment."` | Returned generic capability introduction. | Missing social-commerce / prepayment synonym bridges (`prepayment`, `prepay`, `ordering`, `dress`), missing `transaction_direction="requested"`, and `instagram` stuffed into `affected_platforms`. `retrieve_multi_entity()` returned `insufficient=True`, falling straight into the generic welcome introduction. |

---

## 2. Generalized Architectural Corrections Implemented

1. **Transaction Direction & Channel Separation** ([`scenario_understanding.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/scenario_understanding.py), [`intent_classifier.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/llm/intent_classifier.py)):
   - Added explicit `transaction_direction`: `"none" | "debited" | "credited" | "requested" | "transferred"` via reusable `extract_transaction_direction()`.
   - Added separate `social_platform`, `delivery_channel`, and `payment_channel` fields alongside `affected_platforms` (all automatically exposed via `serialize_scenario_context()`).
   - Prevented `bank_app` from entering `affected_platforms` on unexpected-credit queries and prevented `instagram`/`facebook` from entering `affected_platforms` on collaboration/shopping evaluation queries.
   - Broadened financial-loss, unexpected-credit, advance-payment-request, and `clicked ... by mistake` patterns grammatically (informal word orders like `<account> got deducted money`).
   - Added `unexpected_credit` and `advance_payment_request` incident types distinct from `financial_loss` (`unexpected_credit` never marks `money_lost=True`).

2. **Retrieval Domain-Coherence Validation & Synonym Expansion** ([`knowledge_retrieval.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/knowledge_retrieval.py)):
   - Added `is_retrieval_domain_coherent(match, query)` to reject weak cross-domain hits backed solely by generic filler tokens (`phrase == 0.0` and low `tfidf`) — specifically eliminating `Vote-for-Me Account Phishing` on banking-credit queries so `cat18_refund_overpayment_fraud_02` (*Accidental Transfer Return Trap*) is selected instead.
   - Added reusable query normalizations (`pre payment` → `prepayment`, `pre pay` → `prepay`) and synonym bridges (`prepayment`, `prepay`, `credited`, `deducted`, `ordering`, `dress`, `collaboration`, `collab`).
   - Preserved original `_STOP_WORDS` so all KB, paraphrase, and held-out benchmarks stay intact (`PARAPHRASE_EVAL` top-1 `13/14`, top-3 `14/14`).

3. **Active Incident Priority, Domain Evaluations & Continuity** ([`assistant_service.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/assistant_service.py), [`conversation_context.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/app/services/conversation_context.py)):
   - **Active financial loss priority:** `"account got deducted money"` and `"I already paid them"` route directly to `incident_money_lost` (`q_mode="incident"`, `urgency="critical"`), clear stale social-media `affected_platforms`, highlight *"Suspected Unauthorized Financial Transaction Following Suspicious-Link Interaction"* **only** when a link wasn't negated, give urgent bank contact/dispute + India `1930` / `cybercrime.gov.in` + evidence steps, and ask whether credentials/OTP/UPI PIN were shared without delaying urgent steps.
   - **Incident triage safety net:** `_build_active_incident_triage_reply()` ensures `q_mode == "incident"` can **never** fall back to the generic `"without assuming anything happened to you"` welcome introduction.
   - **Unexpected bank credit composer:** `_build_unexpected_credit_reply()` separates banking/payment context from messaging-app takeover, states `attack_mechanism="undetermined"`, warns not to assume theft or legitimacy, advises verifying via official bank app/statement, avoiding links/returns, preserving evidence, and conditional India `1930` / `cybercrime.gov.in` reporting. Negation-guarded so `"no suspicious link"` omits link-click alarms and lowers urgency to `medium`.
   - **Collaboration offer evaluation composer:** `_build_collaboration_offer_reply()` evaluates upfront-fee and impersonation risk, recommends independent official verification, explicitly notes *not all advance-payment arrangements are fraudulent*, warns against sharing social credentials/OTPs/unknown apps, and asks for public brand/domain info (never credentials).
   - **Social-commerce prepayment composer:** `_build_social_commerce_prepayment_reply()` evaluates seller identity, business details, independent reviews, fake storefronts/irreversible payments, and buyer-protection payment methods; explicitly notes *not every prepayment request is fraudulent*; asks for public profile/store domain only.
   - **Follow-up continuity:** `"What should I do next?"` on an active `financial_loss` conversation stays in `incident_money_lost` instead of pulling MongoDB analysis history.

4. **Reproducible Regression Evaluation** ([`test_comprehensive_assistant_eval.py`](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/tests/test_comprehensive_assistant_eval.py)):
   - Added category `17_financial_social_commerce` with all **10** required isolated and multi-turn scenarios.

---

## 3. Verification Results

### Backend Test Suites (`237/237` Passing; 1 live test intentionally skipped)
- **M1–M7 & Live/Generic Correction Suites (9 suites):** `96/96 OK`
- **Assistant, RAG, Benchmark & Comprehensive Eval Suites (9 suites):** `92/92 OK` (1 skipped) — including `test_comprehensive_assistant_eval.py`: **`53/53` assertions PASS across `17/17` categories**
- **Remaining Backend Suites w/ `RUN_LIVE_MONGO_TESTS=1` (9 suites):** `49/49 OK`

### Category `17_financial_social_commerce` Results (`10/10 PASS`)
1. `01_money_deducted_after_link` — PASS (`incident_money_lost`, `incident`, `critical`, `debited`, `1930`, `cybercrime.gov.in`, OTP follow-up)
2. `02_unexpected_credit_with_link` — PASS (`cat18_refund_overpayment_fraud`, no `Vote-for-Me`, `credited`, `affected_platforms=[]`, `undetermined`, conditional `1930`)
3. `03_instagram_collab_upfront_request` — PASS (`social_platform="instagram"`, `affected_platforms=[]`, `requested`, nuanced advance-payment guidance)
4. `04_instagram_dress_prepayment` — PASS (`social_platform="instagram"`, `affected_platforms=[]`, `requested`, buyer protection, public-profile follow-up)
5. `05_credit_no_suspicious_activity` — PASS (`credited`, `money_lost=False`, `medium`, no link-click alarm)
6. `06_deducted_without_link` — PASS (`incident_money_lost`, `critical`, omits suspicious-link header)
7. `07_new_financial_after_social_context` — PASS (clears stale Instagram takeover context, `critical`, `1930`)
8. `08_followup_what_to_do_next` — PASS (stays in `incident_money_lost`, no MongoDB history dump)
9. `09_followup_otp_shared` — PASS (`incident_otp_bank`, `critical`)
10. `10_followup_payment_made` — PASS (`incident_money_lost`, `critical`, `bank`, `1930`)

### RAG Benchmarks (Unregressed / Solo Run)
- **`KB_EVAL`:** `171/171` category top-1 (`100.0%`), `171/171` subcategory top-1 (`100.0%`), `mean_score=0.723`
- **`OOD_EVAL`:** `8/8` (`100.0%`) rejected
- **`PARAPHRASE_EVAL`:** top-1 `13/14` (`92.9%`), top-3 `14/14` (`100.0%`)
- **`HELD_OUT_RAG_EVAL` (`n=16, k=3`):** `P@3=0.375`, `R@3=0.771`, `MRR=0.906`, `NDCG@3=0.784`, `p50=4.522ms`, `p95=8.749ms`, `OOD=6/6 (100.0%)`
- **`COMPREHENSIVE_BENCHMARK` (`n=24, k=3`):** `P@3=0.3750`, `R@3=0.7014`, `MRR=0.9583`, `NDCG@3=0.7596`, `p50=7.99ms`, `p95=14.427ms`, `OOD=10/10 (100.0%)`, `peak_mem=2097.0KB`
- **`EDU_QUALITY_EVAL` (`n=12`):** `12/12` across all 7 dimensions

### Frontend Verification
- `npm run lint` (`oxlint`): **0 warnings, 0 errors** (`608 ms`, 46 files).
- `npm run build` (`vite build`): **Succeeded in `9.98 s`** (`index-D8-sHWfP.js` `470.14 kB`).

### ML Artifact Integrity (7/7 SHA-256 Hashes Unchanged)
- `email_phishing_model.joblib`: `B785CE4963BC15030018A57AAE692A42B8D6E8B9DE2463EC61720080EC4C1170` ✓
- `email_vectorizer.joblib`: `E3E88E3C411F1D48E72AFE4C7BD51793FECEDB36E986E00BA6F793B6237C411C` ✓
- `message_scam_model.joblib`: `A0A639C1B61332B37EB5753E81A8E39D16C971623DFBA0E4C301B415CF3D8CF9` ✓
- `message_vectorizer.joblib`: `622714C479BA70FA9AF37684E90E7DF78E637EF0C915F4B04A26338FD3663EFA` ✓
- `url_phishing_model.joblib`: `9FA4B21AB46B8334E7B2980708C1EBDA1CD937E288D2A262417976787C69AA1B` ✓
- `url_feature_columns.json`: `5581625EC7A14E90F11714F13D913533AE4B8105909BC66222D6E7D845EBE700` ✓
- `model_inventory.json`: `38091308177E6991F1E878FA1FBC14ACE6EEDCDCF7C23BE1C33FF91C3293D0AD` ✓

### Live Gemini Status
Checked via `backend/scripts/check_gemini_connectivity.py`:
- `ok: false`, `enabled: false`, `configured: false`, `model: null`, `fallback_mode: "guided_local"`, `error_code: "disabled"`.

---

## 4. Remaining Limitations

1. **Live Gemini disabled:** Assistant runs in `guided_local` mode; live LLM synthesis is not active until `GEMINI_ENABLED=true`, `GEMINI_API_KEY`, and `GEMINI_MODEL` are configured.
2. **Negation/paraphrase ceiling:** While common negation guards (`no link`, `no suspicious link`, `no debit`) are handled deterministically, very unusual double-negation or zero-overlap phrasing can still benefit from an eventual LLM or optional embedding plugin.
3. **Browser DevTools:** Live Chrome visual inspection was skipped because `DevToolsActivePort` is unavailable in this environment.
