# ScamShield AI — Assistant Live Testing: Incident Classification & Context Correction Report

## 1. Summary

Following the first live multi-turn test of the ScamShield AI floating AI Assistant, we reproduced and fixed the critical defect where a **WhatsApp lottery/prize scam message** was erroneously promoted into **Account Takeover — WhatsApp** on follow-up turns (`"It contains a payment link."`, `"Should I click it?"`, `"What should I do if I already opened it?"`). We also fixed the general phishing educational response so it covers general phishing first (with **clone phishing** as one subtype) and eliminates duplicated MFA advice.

- **Status:** Complete & verified
- **Total Backend Tests Passing:** **215 / 215 OK**
  - M1–M7 + live correction (`6`) + 8 existing RAG/Assistant suites: **166 / 166 OK** (`11.174s`)
  - Remaining 9 backend suites (`RUN_LIVE_MONGO_TESTS=1`): **49 / 49 OK** (`11.001s`)
- **ML Artifact Integrity:** **7 / 7 SHA-256 hashes unchanged**
- **Scope:** AI Assistant backend classification/context/composition only. No frontend redesign, no ML model changes, no retraining, no commits/pushes, no M8 work.

---

## 2. Exact Root Causes Reproduced

1. **Channel-only platform promoted into `affected_platforms` (`conversation_context.py`):**
   - On Turn 1 (`"I received a suspicious WhatsApp message saying I won a lottery."`), `extract_platforms()` detected `whatsapp`, and `build_conversation_state()` placed it directly into `affected_platforms` even though WhatsApp was merely the **message delivery channel**, not a compromised account.
2. **Unsafe follow-up hijack into `hacked_account` (`assistant_service.py`):**
   - Both the `"What should I do next?"` handler and the `general_security` follow-up handler checked `("account_takeover" in conv_state.incident_types or bool(conv_state.affected_platforms))`.
   - Because `affected_platforms` contained `["whatsapp"]` from Turn 1, **every** short follow-up classified as `general_security` (`"It contains a payment link."`, `"Should I click it?"`, `"What should I do if I already opened it?"`) was unconditionally rewritten to `intent="hacked_account"`, `q_mode="incident"`, and `retrieval_query="My whatsapp account was hacked. How can I recover my account?"`.
3. **Missing non-takeover scam-topic retention (`conversation_context.py` & `assistant_service.py`):**
   - `lottery_prize_scam` and `suspicious_payment_link` were not tracked across turns, and no dedicated link-exposure follow-up handler retained the lottery scam classification without escalating to account takeover.
4. **General phishing query matched a narrow subtype + duplicated MFA (`assistant_service.py`, `response_composer.py`):**
   - `"What is phishing, and how can I identify a phishing message?"` matched `cat01_email_phishing / Clone Phishing`, making clone phishing the entire answer.
   - `Prevention` listed both `"Enable MFA on email accounts"` and `"Enable multi-factor authentication (MFA) with an authenticator app where available."` because `_dedupe()` did not collapse MFA synonym phrasing.
5. **Minor regex gap found during regression testing (`scenario_understanding.py`):**
   - `"My Instagram account may be compromised."` did not match `account_takeover` (only `was|got|gets?|is`), causing M5 Example C to miss `account_takeover` once the unsafe `or bool(conv_state.affected_platforms)` shortcut was removed.

---

## 3. Targeted Fixes Applied

- **`backend/app/services/conversation_context.py`:**
  - Added `channel_platforms` and `scam_topics` (`lottery_prize_scam`, `suspicious_payment_link`, `suspicious_link`, `suspicious_message`, `job_scam`).
  - Kept message-channel platforms out of `affected_platforms` on non-takeover scam-message topics (e.g., WhatsApp lottery/job scams) while preserving `affected_platforms` for explicit compromise/link-click cases.
  - Added negation awareness in `_extract_scam_topics()` so explicit incident corrections like `"Actually, it is a fake job offer scam, not a lottery."` drop the negated topic cleanly.
  - Updated `resolve_effective_query()` to carry `scam_topics` cleanly without treating channel-only platforms as hacked accounts.
- **`backend/app/services/scenario_understanding.py`:**
  - Expanded `account_takeover` matcher to include `may be compromised` / `might be compromised`.
- **`backend/app/services/response_composer.py`:**
  - Upgraded `_dedupe()` to collapse duplicate MFA / multi-factor / two-factor authentication lines across sections.
- **`backend/app/services/assistant_service.py`:**
  - Removed `or bool(conv_state.affected_platforms)` from both follow-up takeover branches — follow-ups only continue `hacked_account` when `"account_takeover" in conv_state.incident_types`.
  - Added `_detect_scam_link_followup_stage()` & `_build_scam_link_followup_reply()` for `payment_link`, `should_click`, and `already_opened` while preserving **Lottery / Prize Scam**, `WhatsApp` as message channel, **Suspicious payment link** indicator, and **Account takeover: Not established**.
  - Added `_is_general_phishing_question()` & `_build_general_phishing_reply()` covering general phishing first, all 6 warning signs, **clone phishing** as one subtype, clean 1–6 deduplicated prevention steps, and conditional if-affected actions.
  - Scoped clearing of channel-only `affected_platforms` to non-takeover lottery/job categories (`cat25_lottery_prize_sweepstakes`, `cat20_employment_job_scams`) so legitimate educational platform-phishing responses keep official platform links.
- **`backend/tests/test_live_incident_context_correction.py`:**
  - Added 6 targeted regression tests covering the full 4-turn lottery conversation, channel-only WhatsApp mention, confirmed WhatsApp takeover, explicit incident correction, multiple incident types in one conversation, and the general phishing educational response.

---

## 4. Before vs. After Behaviour

| Turn / Query | Before | After |
|---|---|---|
| Turn 1: `"I received a suspicious WhatsApp message saying I won a lottery."` | Lottery scam, **but** stored `affected_platforms=['whatsapp']` | Lottery scam (`cat25_lottery_prize_sweepstakes`), `affected_platforms=[]`, `channel_platforms=['whatsapp']`, `account_takeover` not set |
| Turn 2: `"It contains a payment link."` | Hijacked to `Account Takeover — WhatsApp (Mechanism Undetermined)` | Retains **Lottery / Prize Scam**, adds **Suspicious payment link** indicator, states **Account takeover: Not established** |
| Turn 3: `"Should I click it?"` | WhatsApp account recovery steps | Clearly advises **Do not click**, independent official verification, **Account takeover: Not established** |
| Turn 4: `"What should I do if I already opened it?"` | WhatsApp account recovery steps | Staged link-exposure guidance (close page; no passwords/OTPs/PINs/payment info; change creds if entered; don't install APK/scan if installed; India bank + **1930** + `https://cybercrime.gov.in/` if paid; preserve evidence) |
| `"What is phishing, and how can I identify a phishing message?"` | `Clone Phishing` as entire answer + duplicate MFA lines | General phishing overview + all 6 indicators + clone phishing as one subtype + clean deduplicated 1–6 prevention list |

---

## 5. Verification Results

### 5.1 Test Suites
| Suite | Result |
|---|---|
| `test_live_incident_context_correction.py` (new) | 6 / 6 OK |
| M1–M7 suites (`test_gemini_foundation` … `test_streaming_m7`) | 85 / 85 OK |
| 8 existing RAG / Assistant suites (incl. Instagram/WhatsApp/Facebook isolation) | 75 / 75 OK |
| **Combined M1–M7 + correction + RAG** | **166 / 166 OK (`11.174s`)** |
| Remaining 9 backend suites (`RUN_LIVE_MONGO_TESTS=1`) | **49 / 49 OK (`11.001s`)** |
| **Grand Total** | **215 / 215 OK** |

### 5.2 RAG Benchmarks (Preserved)
- `[KB_EVAL]` `171/171 (100.0%)`, `mean_score=0.723`
- `[OOD_EVAL]` `8/8 (100.0%)`
- `[PARAPHRASE_EVAL]` `top1=13/14 (92.9%)`, `top3=14/14 (100.0%)`
- `[HELD_OUT_RAG_EVAL]` `n=16 k=3 P@3=0.375 R@3=0.771 MRR=0.906 NDCG@3=0.784 p50=4.262ms p95=6.566ms OOD=6/6 (100.0%)`
- `[EDU_QUALITY_EVAL]` `12/12` across all 7 dimensions
- `[COMPREHENSIVE_BENCHMARK]` `n=24 k=3 P@3=0.3750 R@3=0.7014 MRR=0.9583 NDCG@3=0.7596 conf=0.5707 p50=9.36ms p95=11.28ms OOD=10/10 (100.0%) peak_mem=2094.3KB`

### 5.3 ML Artifact SHA-256 Integrity (7 / 7 Unchanged)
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

## 6. Remaining Limitations

- The non-takeover scam-link follow-up handler currently tracks `lottery_prize_scam`, `job_scam`, `suspicious_message`, `suspicious_payment_link`, and `suspicious_link` patterns; additional novel scam categories could still benefit from structured KB retrieval when live Gemini (`GEMINI_ENABLED=false`) is unconfigured.
- Legacy `test_rag_evaluation.py::test_d_multi_turn_anaphora_fact_retention_and_topic_shift` expects `"I got a suspicious link on WhatsApp in India."` to retain `whatsapp` in `state.affected_platforms`, so `channel_platforms` separation is scoped specifically to non-takeover scam-message topics while the hijack guard requires explicit `"account_takeover" in conv_state.incident_types`.
- **No frontend changes, ML modifications, deployments, Git commits, or M8 work performed.**
