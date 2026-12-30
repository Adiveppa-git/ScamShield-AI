# ScamShield AI — Milestone M4 Report: Project Knowledge RAG

## 1. Summary

Milestone **M4** adds a separate, source-verified **ScamShield AI Project Knowledge RAG** domain, a lightweight hybrid lexical retriever, and a deterministic **Domain Router** to the existing floating AI Assistant — integrated cleanly with the M3 `EvidenceAssembler` and `LLMOrchestrator`.

All changes are strictly scoped to the **AI Assistant** backend layer. Detection models, detection algorithms, authentication, dashboard, history, profile, frontend UI, and existing cybersecurity RAG behavior were not modified.

- **Status:** Complete (mocked integration & full regression verified)
- **Total Backend Tests Passing:** **177 / 177 OK**
  - M1 (`11`) + M2 (`17`) + M3 (`14`) + M4 (`11`) + 8 existing RAG/Assistant suites (`75`): **128 / 128 OK** (`8.856s`)
  - Remaining 9 backend suites (`RUN_LIVE_MONGO_TESTS=1`): **49 / 49 OK** (`9.928s`)
- **ML Artifact Integrity:** **7 / 7 SHA-256 hashes unchanged**
- **Live Gemini API Status:** Unconfigured / disabled (`GEMINI_ENABLED=false`; no live Gemini call claimed as verified).
- **Boundary:** Stopped cleanly at **M4**; **M5** not started.

---

## 2. Stage A — Repository Audit (Source-Code Verified)

### 2.1 Implemented
- **Frontend (`frontend/package.json`, `frontend/src/App.jsx`, `frontend/src/utils/constants.js`):**
  - React `19.3.1`, React Router DOM `7.18.8`, Vite `8.4.5`, Tailwind CSS `4.3.5`, Axios `1.23.0`, Lucide React `1.96.0`, oxlint `1.98.0`.
  - Routes: `/login`, `/register`, `/dashboard`, `/detect/email`, `/detect/message`, `/detect/url`, `/results/:analysisId`, `/history`, `/profile`, `/` → `/dashboard`, `*` → `NotFoundPage`. Floating AI Assistant mounted inside `AppLayout` on authenticated pages.
- **Backend (`backend/requirements.txt`, `backend/app/main.py`):**
  - Python `3.10.11`, FastAPI `0.162.5`, Uvicorn `0.54.0`, PyMongo `4.18.3` (`AsyncMongoClient`), Pydantic Settings `2.15.0`, PyJWT[crypto] `2.15.1`, pwdlib[argon2] `0.3.1`, scikit-learn `1.7.2`, pandas `2.3.3`, numpy `2.2.6`, scipy `1.15.3`, joblib `1.6.0`, `google-genai` `2.33.0`.
  - Security headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Cache-Control: no-store` on `/api/v1/*`. Safe JSON error envelope.
- **REST API Endpoints:**
  - Health: `GET /health`, `GET /health/database` (503 when disconnected).
  - Auth (`/api/v1/auth`): `POST /register` (201/409), `POST /login` (200/401, Bearer JWT `HS256`, default 60 min), `GET /me`, `PATCH /me` (full name only, `extra="forbid"`). Account Reference ID `SS-XXXX-XXXX` (unambiguous alphabet excluding `O/0`, `I/1`).
  - Detection (`/api/v1/detect`, JWT required): `POST /email`, `POST /message`, `POST /url` (static only, zero network calls).
  - History (`/api/v1/history`, JWT required): `GET /` (paginated, `limit 1–50`, optional `detection_type`), `GET /{analysis_id}` (user-isolated ObjectId).
  - Dashboard (`/api/v1/dashboard`, JWT required): `GET /summary`, `GET /recent` (`limit 1–20`, default `5`).
  - Assistant (`/api/v1/assistant`, JWT required): `GET /context`, `POST /chat` (rate-limited, default `20/60s`), `GET /knowledge/coverage`.
- **Database (`backend/app/database/mongodb.py`):**
  - Default DB `scamshield_ai`; collections `users` (`uq_users_email`, `idx_users_created_at`, sparse unique `uq_users_account_reference_id`) and `analysis_history` (`idx_history_user_id`, `idx_history_created_at_desc`, `idx_history_user_created_desc`). Privacy-minimal summaries only.
- **ML Detection Models (`backend/app/ml/saved_models/`):**
  - Email: `LogisticRegression` (`logreg_C5.0_cw_none`), 20,000 TF-IDF features, CEAS_08 (2008). Held-out test: Acc `99.78%`, P `99.78%`, R `99.82%`, F1 `99.80%`, ROC-AUC `0.999957`, PR-AUC `0.999966`.
  - Message: `MultinomialNB` (`mnb_alpha_0.01`), 9,502 TF-IDF features, 5,160-row English SMS dataset. Held-out test: Acc `98.06%`, P `98.84%`, R `85.86%`, F1 `91.89%`, ROC-AUC `0.973438`, PR-AUC `0.94063`.
  - URL: `RandomForestClassifier` (`rf_est100_depth20_bal_njobs1`), 16 static features, 235,370-row PhiUSIIL dataset. Held-out test: Acc `99.48%`, P `99.84%`, R `98.95%`, F1 `99.40%`, ROC-AUC `0.997688`, PR-AUC `0.998134`. Documented bias: 100% of legitimate training URLs are bare HTTPS root homepages.
- **Risk Scoring (`backend/app/services/risk_scoring_service.py`):** Separate from ML confidence; Low `0–29`, Medium `30–69`, High `70–100`; legitimate capped at `59`.

### 2.2 Partially Implemented / Unconfigured
- **Google Gemini live generation (M1–M3):** Architecture implemented and mocked-tested; live API currently disabled/unconfigured (`GEMINI_ENABLED=false`, no API key/model in `backend/.env`).

### 2.3 Planned or Not Implemented
- Admin console, MFA/2FA login, email-based password reset, deleting/editing saved history records, CSV/PDF export endpoints, multi-user sharing, live URL fetching/DNS/WHOIS/reputation lookup, email headers/SPF/DKIM/DMARC inspection, and vector database retrieval.

### 2.4 Unverified
- Production cloud deployment status (Vercel / Render / MongoDB Atlas) is unverified in this local backend session and explicitly tagged `verification_status: "unverified"` in `15_project_faq.json`.

---

## 3. Project Knowledge Structure (`backend/app/knowledge/scamshield_project/`)

15 schema-validated JSON files (`30` traceable entries across `verified_implemented`, `planned_or_not_implemented`, and `unverified`):

1. `01_project_overview.json`
2. `02_system_architecture.json`
3. `03_technology_stack.json`
4. `04_email_detection.json`
5. `05_message_detection.json`
6. `06_url_detection.json`
7. `07_authentication_and_security.json`
8. `08_dashboard_and_history.json`
9. `09_user_profile.json`
10. `10_ai_assistant.json`
11. `11_api_reference.json`
12. `12_user_guide.json`
13. `13_troubleshooting.json`
14. `14_model_performance_and_limitations.json`
15. `15_project_faq.json`

Every entry enforces `extra="forbid"` with: `entry_id`, `domain`, `category`, `title`, `description`, `keywords`, `question_examples`, `answer`, `source_refs`, `verification_status`, and `limitations`.

---

## 4. Retriever, Domain Router & Evidence Integration

- **`backend/app/services/llm/project_knowledge_retriever.py`**:
  - Validates unique `entry_id`, matching file/entry `domain`, non-empty `source_refs`, and `verification_status`.
  - Reuses `normalize_user_query` and `sanitize_kb_text` from `knowledge_retrieval.py` (normalizing spelling variants like `analyse` → `analyze`).
  - Hybrid lexical scoring (`word TF-IDF 0.38` + `char_wb TF-IDF 0.18` + `keyword match 0.22` + `question-example overlap 0.14` + `token overlap 0.08`), deduplication, minimum threshold (`0.22`), secondary gap ratio (`0.55`), and `has_unverified_only` flag. Zero vector DB.
- **`backend/app/services/llm/domain_router.py`**:
  - Deterministic explainable routing into `cybersecurity`, `scamshield_project`, `mixed`, or `general_or_unknown`.
  - Personal incidents (`"My Instagram was hacked"`) always stay in `cybersecurity`.
  - Unrelated queries (`"What is the weather in Tokyo?"`) return `general_or_unknown` and are never forced into project knowledge.
- **`backend/app/services/llm/evidence_assembler.py`**:
  - Logically separates cybersecurity evidence (`[E*]`) from project evidence (`[P*]`).
  - Added `include_cyber`, `project_matches`, and `domain_route` parameters (100% backward-compatible with M3).
  - Pure project queries supply **only** `[P*]` evidence; mixed queries supply **both** `[E*]` and `[P*]`.
  - Neutralizes embedded prompt injection inside project entries identically to cybersecurity KB entries.
  - Preserves `source_refs` without inventing HTTPS URLs and flags `has_unverified_project_evidence`.
- **`backend/app/services/assistant_service.py`**:
  - Integrates `DomainRouter` + `get_project_retriever()` for non-incident, non-history, non-injection queries.
  - Preserves exact legacy overview reply for `"Explain how ScamShield AI works."` (keeps `"16 static URL features"`).
  - Mixed-domain queries ensure cyber retrieval runs even if `_PROJECT_INFO_RE` initially matched `project_info`, fixing the edge case caught during M4 testing (`test_08`).
  - Unsupported project queries honestly report that the detail is **not verified**.
- **`backend/app/services/llm/__init__.py`**: Exported all M4 classes/functions without circular imports.

---

## 5. Verification Results

### 5.1 Test Suites
| Suite | Result |
|---|---|
| `test_gemini_foundation.py` (M1) | 11 / 11 OK |
| `test_llm_orchestrator.py` (M2) | 17 / 17 OK |
| `test_hybrid_rag_gemini_m3.py` (M3) | 14 / 14 OK |
| `test_project_knowledge_rag_m4.py` (M4) | 11 / 11 OK |
| 8 existing RAG / Assistant suites | 75 / 75 OK |
| **Combined M1–M4 + RAG** | **128 / 128 OK (`8.856s`)** |
| 9 remaining backend suites (`RUN_LIVE_MONGO_TESTS=1`) | **49 / 49 OK (`9.928s`)** |
| **Grand Total** | **177 / 177 OK** |

### 5.2 Existing RAG Benchmarks (Preserved)
- `[KB_EVAL]` `171/171 (100.0%)`, `mean_score=0.723`
- `[OOD_EVAL]` `8/8 (100.0%)`
- `[PARAPHRASE_EVAL]` `top1=13/14 (92.9%)`, `top3=14/14 (100.0%)`
- `[HELD_OUT_RAG_EVAL]` `n=16 k=3 P@3=0.375 R@3=0.771 MRR=0.906 NDCG@3=0.784 p50=3.769ms p95=5.38ms OOD=6/6 (100.0%)`
- `[EDU_QUALITY_EVAL]` `12/12` across all 7 dimensions
- `[COMPREHENSIVE_BENCHMARK]` `n=24 k=3 P@3=0.3750 R@3=0.7014 MRR=0.9583 NDCG@3=0.7596 conf=0.5707 p50=8.087ms p95=9.515ms OOD=10/10 (100.0%) peak_mem=2121.1KB`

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

- Project knowledge retrieval uses lightweight hybrid lexical TF-IDF + keyword/example scoring rather than dense embeddings / a vector database.
- `DomainRouter` is rule/signal-based; subtle ambiguous phrasings without explicit project cues default conservatively to `cybersecurity` or `general_or_unknown`.
- Live Google Gemini API calls remain unconfigured/disabled (`GEMINI_ENABLED=false`); all M4 Gemini tests used deterministic mocks.
- Production cloud deployment remains unverified in this local session.
- **No frontend redesign, ML model changes, deployments, Git commits, or M5 work performed.**
