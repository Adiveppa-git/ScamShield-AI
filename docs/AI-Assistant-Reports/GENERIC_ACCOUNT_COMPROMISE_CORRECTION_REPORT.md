# ScamShield AI — Generic Account Compromise & Email Follow-Up Correction Report

## 1. Summary

Reproduced and fixed the live-testing defect where a generic account-compromise question (`"what i have to do if someone hacked my account"`) defaulted to **WhatsApp Account Takeover via Code**, and the short follow-up `"mail"` jumped to **Online & Mobile Banking Takeover — Pre-Approved Loan Hijacking**.

- **Status:** Complete & verified
- **Total Backend Tests Passing:** **220 / 220 OK**
  - M1–M7 (`85`) + live lottery correction (`6`) + generic compromise correction (`5`) + 8 existing RAG/Assistant suites (`75`): **171 / 171 OK** (`11.604s`)
  - Remaining 9 backend suites (`RUN_LIVE_MONGO_TESTS=1`): **49 / 49 OK** (`11.344s`)
- **ML Artifact Integrity:** **7 / 7 SHA-256 hashes unchanged**
- **Scope:** Targeted assistant context and scenario-classification correction only. No frontend redesign, ML model changes, retraining, deployment, or Git commits/pushes.

---

## 2. Root Causes Identified

1. **Generic compromise drifted to WhatsApp (`assistant_service.py` + retrieval):**
   - With no platform named, Hybrid RAG ranked `cat05_whatsapp_telegram_scams_03` (*WhatsApp Account Takeover via Code*) as `#1` for `"what i have to do if someone hacked my account"` and `"What should I do if someone hacked my account?"`.
   - The generic fallback also previously told users to `"Recover your primary email first"` unconditionally.
2. **Short `"mail"` / `"email"` follow-ups were unrecognized (`scenario_understanding.py` / `conversation_context.py`):**
   - `extract_platforms("mail")` and `extract_platforms("email")` both returned `[]`.
   - Because `Turn 1` had not set `pending_clarification="affected_platform"` when routed through the KB, `resolve_platform_clarification()` returned `kind="none"` for `"mail"`, `"email"`, `"Instagram"`, and `"WhatsApp"`.
3. **Unconstrained `"mail"` retrieval drifted to Loan Hijacking:**
   - Falling through with `followup_platforms=[]`, Hybrid RAG retrieved `cat14_online_banking_takeover` (*Pre-Approved Loan Hijacking*) on `"mail (account takeover)"`.
4. **Follow-up financial override conflict caught in testing:**
   - An explicit new banking incident (`"Money was deducted from my bank account without my permission!"`) contains `"bank account"` (`bank_app`), which needed a `"financial_loss"` guard inside `resolve_platform_clarification()` so it cleanly overrides an active account-takeover clarification.

---

## 3. Files Modified & Added

- **`backend/app/services/conversation_context.py`**
  - Added `_EMAIL_SHORT_CLARIFICATION_RE` so short clarification replies (`"mail"`, `"email"`, `"e-mail"`, `"gmail"`, `"outlook"`, etc.) resolve to `["email"]` **only** during active clarification (never disturbing unrelated sentences like `"received an email"`).
  - Updated `resolve_platform_clarification()` to treat short platform replies as clarifications of an active generic `account_takeover` incident (`"account_takeover" in state.incident_types and not state.affected_platforms`).
  - Recognized `"which account or platform is affected"` in `_PENDING_PLATFORM_Q_RE`.
  - Added `"financial_loss"` bypass so explicit new banking/money-loss incidents override account-takeover clarification.
- **`backend/app/services/assistant_service.py`**
  - Added `_build_generic_account_compromise_reply()` (platform-neutral, `Platform: Undetermined`, `Attack mechanism: Undetermined`, `Urgency: High`, safe general containment, no universal `"primary email first"` claim, international `https://www.interpol.int/` reporting link without India `1930` leak on global queries, asks `"Which account was compromised — Instagram, WhatsApp, Facebook or your email?"`).
  - Added `_build_email_account_takeover_reply()` (`Incident: Email Account Takeover`, `Platform: Email`, `Attack mechanism: Undetermined`, `**Email Account Recovery**` section containing all 7 required email-specific steps, zero loan-hijacking guidance).
  - Wired `is_generic_account_compromise` (scoped to `q_mode in {"incident", "hypothetical"}` so educational questions still use Hybrid RAG) and `is_email_takeover_only`.
- **`backend/tests/test_assistant.py`** *(1 disclosed assertion update)*
  - Line 654 updated from expecting `"primary email first"` to asserting `"email account"` IS mentioned **and** `"primary email first"` is NOT claimed universally, matching the new requirement directly.
- **`backend/tests/test_generic_account_compromise_correction.py`** *(new)*
  - 5 test methods covering all 9 required scenarios (generic compromise avoids WhatsApp & banking, `"mail"`/`"email"` follow-ups with all 7 email steps & no loan hijacking, `"Instagram"` follow-up, `"WhatsApp"` follow-up, undetermined attack mechanism, and explicit new banking incident override).

---

## 4. Verification Results

### 4.1 Test Suites
| Suite | Result |
|---|---|
| `test_generic_account_compromise_correction.py` (new) | 5 / 5 OK |
| `test_live_incident_context_correction.py` (lottery/phishing) | 6 / 6 OK |
| M1–M7 suites (`test_gemini_foundation` … `test_streaming_m7`) | 85 / 85 OK |
| 8 existing RAG / Assistant suites | 75 / 75 OK |
| **Combined M1–M7 + corrections + RAG** | **171 / 171 OK (`11.604s`)** |
| Remaining 9 backend suites (`RUN_LIVE_MONGO_TESTS=1`) | **49 / 49 OK (`11.344s`)** |
| **Grand Total** | **220 / 220 OK** |

### 4.2 RAG Benchmarks (Preserved)
- `[KB_EVAL]` `171/171 (100.0%)`, `mean_score=0.723`
- `[OOD_EVAL]` `8/8 (100.0%)`
- `[PARAPHRASE_EVAL]` `top1=13/14 (92.9%)`, `top3=14/14 (100.0%)`
- `[HELD_OUT_RAG_EVAL]` `n=16 k=3 P@3=0.375 R@3=0.771 MRR=0.906 NDCG@3=0.784 p50=4.094ms p95=6.663ms OOD=6/6 (100.0%)`
- `[EDU_QUALITY_EVAL]` `12/12` across all 7 dimensions
- `[COMPREHENSIVE_BENCHMARK]` `n=24 k=3 P@3=0.3750 R@3=0.7014 MRR=0.9583 NDCG@3=0.7596 conf=0.5707 p50=9.559ms p95=11.679ms OOD=10/10 (100.0%) peak_mem=2097.8KB`

### 4.3 ML Artifact SHA-256 Integrity (7 / 7 Unchanged)
| File | SHA-256 |
|---|---|
| `app/ml/saved_models/email/email_phishing_model.joblib` | `B785CE4963BC15030018A57AAE692A42B8D6E8B9DE2463EC61720080EC4C1170` |
| `datasets/processed/final/email/email_vectorizer.joblib` | `E3E88E3C411F1D48E72AFE4C7BD51793FECEDB36E986E00BA6F793B6237C411C` |
| `app/ml/saved_models/message/message_scam_model.joblib` | `A0A639C1B61332B37EB5753E81A8E39D16C971623DFBA0E4C301B415CF3D8CF9` |
| `datasets/processed/final/message/message_vectorizer.joblib` | `622714C479BA70FA9AF37684E90E7DF78E637EF0C915F4B04A26338FD3663EFA` |
| `app/ml/saved_models/url/url_phishing_model.joblib` | `9FA4B21AB46B8334E7B2980708C1EBDA1CD937E288D2A262417976787C69AA1B` |
| `datasets/processed/final/url/url_feature_columns.json` | `5581625EC7A14E90F11714F13D913533AE4B8105909BC66222D6E7D845EBE700` |
| `app/ml/saved_models/model_inventory.json` | `38091308177E6991F1E878FA1FBC14ACE6EEDCDCF7C23BE1C33FF91C3293D0AD` |
