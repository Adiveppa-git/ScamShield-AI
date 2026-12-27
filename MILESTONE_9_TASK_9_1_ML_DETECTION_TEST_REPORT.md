# ScamShield AI — Milestone 9, Task 9.1: ML Detection Modules Test Report

**Project Root:** `C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI`  
**Test Date:** `2026-12-26`  
**Task Scope:** Comprehensive functional, API-level, regression, and artifact-integrity testing of all three existing ML detection modules (`Email`, `Message`, `URL`).  
**Source Code / Models Modified:** **None** (read-only against all application source files, models, vectorizers, datasets, and risk-scoring rules).

---

## 1. Test Environment

| Component | Version / Detail |
|---|---|
| Operating System | `Windows-10-10.0.26300-SP0` |
| Python (venv) | `3.10.11` (`backend\venv\Scripts\python.exe`) |
| `scikit-learn` | `1.7.2` |
| `pandas` | `2.3.3` |
| `numpy` | `2.2.6` |
| `scipy` | `1.15.3` |
| `joblib` | `1.6.0` |
| `fastapi` | `0.162.5` |
| `pydantic` | `2.14.4` |
| `pymongo` | `4.18.3` |
| Live API Target | `http://127.0.0.1:8000` (Uvicorn + MongoDB `scamshield_ai`) |
| Pre-test DB Baseline | `users = 1`, `analysis_history = 8` |
| Post-test DB Baseline | `users = 1`, `analysis_history = 8` (`19` synthetic records created and deleted) |

---

## 2. Models and Artifacts Tested

Loaded once at FastAPI startup via `backend/app/services/model_loader.py` (relative paths under `backend/`):

| Module | Algorithm / Candidate | Model Path | Preprocessing / Schema | Input Dim | Labels (`0` / `1`) |
|---|---|---|---|---:|---|
| **Email** | `LogisticRegression` (`logreg_C5.0_cw_none`) | `app/ml/saved_models/email/email_phishing_model.joblib` (`160,891 B`) | `datasets/processed/final/email/email_vectorizer.joblib` (`TfidfVectorizer`, `687,119 B`) | `20,000` | `legitimate` / `phishing` |
| **Message** | `MultinomialNB` (`mnb_alpha_0.01`) | `app/ml/saved_models/message/message_scam_model.joblib` (`304,855 B`) | `datasets/processed/final/message/message_vectorizer.joblib` (`TfidfVectorizer`, `316,946 B`) | `9,502` | `legitimate` / `scam` |
| **URL** | `RandomForestClassifier` (`rf_est100_depth20_bal_njobs1`) | `app/ml/saved_models/url/url_phishing_model.joblib` (`4,691,193 B`) | `datasets/processed/final/url/url_feature_columns.json` (`931 B`, no scaler) + `extract_static_url_features()` | `16` | `legitimate` / `phishing` |

---

## 3. Email Phishing Detection — Functional Test Results (`POST /api/v1/detect/email`)

| ID | Scenario | HTTP (Exp/Act) | ML Prediction | Confidence | Risk Score / Level | Indicators | Persisted | Status |
|---|---|---:|---|---:|---|---:|---:|---|
| **E1** | Clearly legitimate business email | `200` / `200` | `legitimate` | `62.0%` | `9/100` (`Low`) | `0` | `True` | **PASS** |
| **E2** | Normal personal email | `200` / `200` | `legitimate` | `64.1%` | `9/100` (`Low`) | `0` | `True` | **PASS** |
| **E3** | Obvious phishing email (urgency, suspension, raw IP HTTP link) | `200` / `200` | `phishing` | `91.2%` | `97/100` (`High`) | `6` | `True` | **PASS** |
| **E4** | Fake bank verification email (account/routing/password + IP link) | `200` / `200` | `phishing` | `83.3%` | `94/100` (`High`) | `7` | `True` | **PASS** |
| **E5** | Suspicious password-reset email (IT dept + OTP + reset IP link) | `200` / `200` | `phishing` | `58.7%` | `86/100` (`High`) | `7` | `True` | **PASS** |
| **E6** | Email requesting sensitive PII & bank details | `200` / `200` | `phishing` | `77.3%` | `92/100` (`High`) | `3` | `True` | **PASS** |
| **E7** | Empty input (blank subject & body) | `422` / `422` | — | — | — | — | N/A | **PASS** |
| **E8** | Invalid input (null byte `\x00` in body) | `422` / `422` | — | — | — | — | N/A | **PASS** |

**Key Email Observations:**
- All 6 valid emails passed full response schema validation and round-trip persistence verification via `GET /api/v1/history/{analysis_id}` (including `model_name`).
- **E1 / E2:** Both returned cautious Low-risk recommendation text (*"Some warning signs or model uncertainty were detected. Verify the sender independently..."*) because `model_confidence` was below `70%` (`62.0%` and `64.1%`) — intentional Phase A behavior.
- **E3–E6:** Exact suspicious indicators fired cleanly:
  - **E3:** urgency, credentials/verification, suspension threat, raw IP link, unencrypted HTTP link, account/login/verify link keywords.
  - **E4:** credentials/verification, suspension threat, bank/financial details request, authority impersonation, raw IP link, unencrypted HTTP link, login/verify link keywords.
  - **E5:** urgency, credentials/verification, suspension threat, authority impersonation, raw IP link, unencrypted HTTP link, login/verify link keywords.
  - **E6:** urgency, bank/financial details request, personal identity information (PII) request.
- Limitation note present verbatim: `"Model trained on the CEAS_08 (2008) corpus; confidence is a model output, not a guarantee."`

---

## 4. Message Scam Detection — Functional Test Results (`POST /api/v1/detect/message`)

| ID | Scenario | Channel | HTTP (Exp/Act) | ML Prediction | Confidence | Risk Score / Level | Indicators | Persisted | Status |
|---|---|---|---:|---|---:|---|---:|---:|---|
| **M1** | Normal personal message | `SMS` | `200` / `200` | `legitimate` | `100.0%` | `0/100` (`Low`) | `0` | `True` | **PASS** |
| **M2** | Legitimate business appointment confirmation | `SMS` | `200` / `200` | `legitimate` | `96.4%` | `1/100` (`Low`) | `0` | `True` | **PASS** |
| **M3** | Classic prize-winning scam | `SMS` | `200` / `200` | `scam` | `100.0%` | `70/100` (`High`) | `1` | `True` | **PASS** |
| **M4** | Fake job offer ($500 daily + PII + bank details) | `WhatsApp` | `200` / `200` | **`legitimate`** ⚠️ | `85.3%` | **`52/100` (`Medium`)** | `4` | `True` | **PASS** |
| **M5** | OTP / banking credential scam | `SMS` | `200` / `200` | `scam` | `67.6%` | `89/100` (`High`) | `4` | `True` | **PASS** |
| **M6** | WhatsApp task-based earning scam (exact regression) | `WhatsApp` | `200` / `200` | **`legitimate`** ⚠️ | `51.4%` | **`59/100` (`Medium`)** | `5` | `True` | **PASS** |
| **M7** | Investment / crypto / UPI payment scam | `Instagram` | `200` / `200` | `scam` | `99.9%` | `96/100` (`High`) | `3` | `True` | **PASS** |
| **M8** | Empty message input (whitespace only) | `SMS` | `422` / `422` | — | — | — | — | N/A | **PASS** |
| **M9** | Invalid channel (`Telegram`) | `Telegram` | `422` / `422` | — | — | — | — | N/A | **PASS** |

**Important ML vs. Risk-Scoring Separation:**
- **M4 (Fake job offer)** and **M6 (WhatsApp creator/task scam)** were **NOT classified as scams by the trained `MultinomialNB` model** — the ML model predicted **`legitimate`** (`85.3%` and `51.4%`, respectively).
- The **Phase A rule-based risk engine** accurately surfaced independent warning indicators and elevated both to **`Medium` risk** (`52/100` and `59/100`, capped at `59` because ML predicted `legitimate`):
  - **M4 indicators (`4`):** urgency, bank/financial details request, PII request, unusually high daily/weekly earnings claim.
  - **M6 indicators (`5`):** urgency, bank/financial details request, PII request, unusually high daily/weekly earnings claim, social-media task-based promotional scam pattern.
- **M3 / M5 / M7** were classified as `scam` by `MultinomialNB` and scored `High` (`70`, `89`, `96/100`).
- Limitation note present verbatim: `"Held-out test recall was 85.86% on English SMS data; social-media scams may differ, and confidence is a model output, not a guarantee."`

---

## 5. Malicious URL Detection — Functional & Feature-Order Test Results (`POST /api/v1/detect/url`)

*All URLs were tested strictly as local text strings. Zero network requests, DNS lookups, or page visits were performed.*

### 5.1 Direct Static Feature Extraction & Order Verification
- Sample URL: `http://198.51.100.42/login/verify?account=update` (RFC 5737 reserved documentation IP)
- Extracted feature count: **`16` / `16`**
- Matches `url_feature_columns.json`: **`True`**
- Matches `STATIC_FEATURE_COLUMNS`: **`True`**
- Sample vector: `url_length=48`, `domain_length=13`, `num_dots=3`, `num_hyphens=0`, `num_digits=10`, `num_special_chars=10`, `num_subdomains=0`, `has_ip_address=1`, `has_at_symbol=0`, `has_suspicious_pattern=1`, `is_https=0`, `is_http=1`, `path_length=13`, `num_query_params=1`, `has_url_encoding=0`, `has_punycode=0`.
- Result: **PASS**

### 5.2 Endpoint Test Cases

| ID | Scenario | HTTP (Exp/Act) | ML Prediction | Confidence | Risk Score / Level | Indicators | Persisted | Status |
|---|---|---:|---|---:|---|---:|---:|---|
| **U1** | Legitimate HTTPS website (`https://www.wikipedia.org`) | `200` / `200` | `legitimate` | `99.6%` | `0/100` (`Low`) | `0` | `True` | **PASS** |
| **U2** | Legitimate deep URL (`https://github.com/python/cpython?tab=readme-ov-file`) | `200` / `200` | **`phishing`** ⚠️ | `100.0%` | `64/100` (`Medium`) | `0` | `True` | **PASS** |
| **U3** | Reserved documentation IP (`http://198.51.100.42/login/verify?account=update`) | `200` / `200` | `phishing` | `100.0%` | `100/100` (`High`) | `4` | `True` | **PASS** |
| **U4** | Suspicious keywords (`https://secure-account-verify.example.com/signin/password/confirm?billing=update`) | `200` / `200` | `phishing` | `100.0%` | `76/100` (`High`) | `2` | `True` | **PASS** |
| **U5** | Unusual structure (`@` symbol + punycode `xn--`, HTTP, 3 params) | `200` / `200` | `phishing` | `100.0%` | `100/100` (`High`) | `7` | `True` | **PASS** |
| **U6** | Plain HTTP benign domain (`http://example.com`) | `200` / `200` | **`phishing`** ⚠️ | `100.0%` | `76/100` (`High`) | `1` | `True` | **PASS** |
| **U7** | Invalid URL (`ftp://example.com/file.zip`) | `422` / `422` | — | — | — | — | N/A | **PASS** |
| **U8** | Empty URL input (`"   "`) | `422` / `422` | — | — | — | — | N/A | **PASS** |

**Key URL Observations:**
- **U2 & U6** confirm the documented `PhiUSIIL` dataset bias: legitimate training URLs were bare root-level `https://` homepages, causing the Random Forest model to classify legitimate deep links (U2, `0` rule indicators → `64/100 Medium` with manual-review guidance) and plain HTTP root domains (U6, `1` indicator → `76/100 High`) as `phishing`.
- **U3 & U5** fired exact static indicators (IP address, HTTP, `@` symbol, punycode `xn--`, suspicious keywords, digits, hyphens, query param count, length) and reached `100/100 High`.
- Limitation note present verbatim on every URL response.

---

## 6. API-Level Security & Validation Results

| ID | Test Case | Endpoint | Expected HTTP | Actual HTTP | Error Code | Status |
|---|---|---|---:|---:|---|---|
| **A1** | Missing JWT | `POST /api/v1/detect/email` | `401` | `401` | `UNAUTHORIZED` | **PASS** |
| **A2** | Invalid JWT (`invalid.jwt.token`) | `POST /api/v1/detect/message` | `401` | `401` | `UNAUTHORIZED` | **PASS** |
| **A3** | Missing JWT | `POST /api/v1/detect/url` | `401` | `401` | `UNAUTHORIZED` | **PASS** |
| **A4** | Missing required field `text` | `POST /api/v1/detect/message` | `422` | `422` | `VALIDATION_ERROR` | **PASS** |
| **A5** | Missing required field `url` | `POST /api/v1/detect/url` | `422` | `422` | `VALIDATION_ERROR` | **PASS** |
| **A6** | Invalid type (`int` instead of `str`) on `body` | `POST /api/v1/detect/email` | `422` | `422` | `VALIDATION_ERROR` | **PASS** |
| **A7** | Invalid type (`list` instead of `str`) on `text` | `POST /api/v1/detect/message` | `422` | `422` | `VALIDATION_ERROR` | **PASS** |
| **A8** | Invalid type (`bool` instead of `str`) on `url` | `POST /api/v1/detect/url` | `422` | `422` | `VALIDATION_ERROR` | **PASS** |
| **A9** | Malformed JSON body | `POST /api/v1/detect/email` | `422` | `422` | `VALIDATION_ERROR` | **PASS** |
| **A10** | Empty JSON body `{}` | `POST /api/v1/detect/email` | `422` | `422` | `VALIDATION_ERROR` | **PASS** |

---

## 7. Existing Backend Regression Test Results

Command executed (with `RUN_LIVE_MONGO_TESTS=1`):
```powershell
.\venv\Scripts\python.exe -m unittest tests/test_database.py tests/test_auth.py tests/test_detection.py tests/test_risk_and_history.py tests/test_whatsapp_task_scam_regression.py tests/test_dashboard.py -v
```

- **Result:** **`Ran 44 tests in 8.146s` — `OK`** (`44` passed, `0` failed, `0` skipped).
- Covered suites: MongoDB integration (`test_database.py`), Argon2id/JWT auth (`test_auth.py`), ML model loading & detection APIs (`test_detection.py`), risk scoring & history isolation (`test_risk_and_history.py`), Phase A WhatsApp task-scam regression (`test_whatsapp_task_scam_regression.py`), and dashboard aggregation (`test_dashboard.py`).

---

## 8. Model Artifact Integrity Verification (SHA-256 Before vs. After)

| Artifact (relative to `backend/`) | Size (B) | SHA-256 Before | SHA-256 After | Match |
|---|---:|---|---|---|
| `app/ml/saved_models/email/email_phishing_model.joblib` | `160,891` | `B785CE4963BC15030018A57AAE692A42B8D6E8B9DE2463EC61720080EC4C1170` | `B785CE4963BC15030018A57AAE692A42B8D6E8B9DE2463EC61720080EC4C1170` | **YES** |
| `datasets/processed/final/email/email_vectorizer.joblib` | `687,119` | `E3E88E3C411F1D48E72AFE4C7BD51793FECEDB36E986E00BA6F793B6237C411C` | `E3E88E3C411F1D48E72AFE4C7BD51793FECEDB36E986E00BA6F793B6237C411C` | **YES** |
| `app/ml/saved_models/message/message_scam_model.joblib` | `304,855` | `A0A639C1B61332B37EB5753E81A8E39D16C971623DFBA0E4C301B415CF3D8CF9` | `A0A639C1B61332B37EB5753E81A8E39D16C971623DFBA0E4C301B415CF3D8CF9` | **YES** |
| `datasets/processed/final/message/message_vectorizer.joblib` | `316,946` | `622714C479BA70FA9AF37684E90E7DF78E637EF0C915F4B04A26338FD3663EFA` | `622714C479BA70FA9AF37684E90E7DF78E637EF0C915F4B04A26338FD3663EFA` | **YES** |
| `app/ml/saved_models/url/url_phishing_model.joblib` | `4,691,193` | `9FA4B21AB46B8334E7B2980708C1EBDA1CD937E288D2A262417976787C69AA1B` | `9FA4B21AB46B8334E7B2980708C1EBDA1CD937E288D2A262417976787C69AA1B` | **YES** |
| `datasets/processed/final/url/url_feature_columns.json` | `931` | `5581625EC7A14E90F11714F13D913533AE4B8105909BC66222D6E7D845EBE700` | `5581625EC7A14E90F11714F13D913533AE4B8105909BC66222D6E7D845EBE700` | **YES** |
| `app/ml/saved_models/model_inventory.json` | `3,984` | `38091308177E6991F1E878FA1FBC14ACE6EEDCDCF7C23BE1C33FF91C3293D0AD` | `38091308177E6991F1E878FA1FBC14ACE6EEDCDCF7C23BE1C33FF91C3293D0AD` | **YES** |

All **7 / 7** artifacts remain byte-for-byte identical.

---

## 9. Bugs Identified
- **No newly introduced or functional/API bugs identified** across all 36 functional/API tests and 44 regression tests.
- Every schema contract, HTTP status code, authentication guard, error envelope, persistence round-trip, and URL static feature mapping behaved exactly as designed.

---

## 10. Known Limitations & Recommendations
1. **Message ML False Negatives (Pre-existing, Phase B candidate):** Modern social-media scams (**M4** fake job offer: `legitimate 85.3%`; **M6** WhatsApp task scam: `legitimate 51.4%`) are missed by the SMS-trained `MultinomialNB` (`alpha=0.01`) model because key terms (`₹`, `WhatsApp`, `liking posts`) are out-of-vocabulary or smoothed aggressively. Phase A rules currently mitigate both to **`Medium` risk** (`52/100`, `59/100`). *Recommendation:* Expand the corpus with modern multi-channel scams and re-evaluate smoothing/classifiers in future ML Phase B.
2. **URL Model Root-HTTPS / HTTP Bias (Pre-existing, documented):** `PhiUSIIL` legitimate URLs are predominantly bare root `https://` homepages, causing **U2** (`https://github.com/python/cpython?tab=readme-ov-file`) to be flagged `phishing` (`100.0%`, `0` rule indicators → `64/100 Medium`) and **U6** (`http://example.com`) to be flagged `phishing` (`100.0%`, `1` HTTP indicator → `76/100 High`). *Recommendation:* Augment URL training data with legitimate deep links and benign HTTP sites in a future retraining milestone.
3. **Email Corpus Age (`CEAS_08`, 2008):** Clean modern business/personal emails (**E1**, **E2**) predicted `legitimate` correctly but with moderate confidence (`62.0%`–`64.1%`), triggering cautious Phase A recommendation copy (`< 70%`). *Recommendation:* Evaluate more recent corporate/personal phishing corpora if retraining is approved later.

---

## 11. Final Pass / Fail Summary

| Suite | Total | Passed | Failed | Skipped |
|---|---:|---:|---:|---:|
| Email detection functional & validation tests (`E1–E8`) | `8` | `8` | `0` | `0` |
| Message detection functional & validation tests (`M1–M9`) | `9` | `9` | `0` | `0` |
| URL detection functional & validation tests (`U1–U8`) | `8` | `8` | `0` | `0` |
| URL static feature-order check | `1` | `1` | `0` | `0` |
| API-level security & malformed request tests (`A1–A10`) | `10` | `10` | `0` | `0` |
| Existing backend regression suite (`6` modules, live MongoDB) | `44` | `44` | `0` | `0` |
| **Grand Total** | **`80`** | **`80`** | **`0`** | **`0`** |

- **Model artifacts unchanged:** **YES** (`7 / 7` SHA-256 hashes identical before & after).
- **Source code modified:** **NO** (report file `MILESTONE_9_TASK_9_1_ML_DETECTION_TEST_REPORT.md` created only; no commits/pushes).
- **Database records handled safely:** Created `1` synthetic test user and `19` synthetic analysis records during live testing; **all `1` user and `19` records were deleted immediately in cleanup** (`users=1, history=8` before and after).
