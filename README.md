# ScamShield AI

**Multi-Channel Cyber Fraud Detection and Investigation Platform**

ScamShield AI is an AI/ML-powered cybersecurity platform designed to detect and investigate potential cyber fraud across emails, text messages, and URLs. It combines trained machine-learning classifiers, natural language processing, rule-based risk assessment, user-scoped analysis history, and an evidence-grounded cybersecurity assistant powered by a local hybrid Retrieval-Augmented Generation (RAG) pipeline.

- **Domain:** Artificial Intelligence, Machine Learning, and Cybersecurity
- **Stack:** React 19, Tailwind CSS v4, Vite, Python 3.10.11, FastAPI, MongoDB, Scikit-learn
- **Assistant Mode:** `guided_local` (structured knowledge base + hybrid lexical RAG; no external LLM configured)
- **Deployment Status:** Local development supported; cloud deployment is **pending**

> ScamShield AI treats automated predictions and risk assessments as **decision-support indicators**, not guaranteed proof of safety or fraud.

---

## Table of Contents

- [Overview & Problem Statement](#overview--problem-statement)
- [Objectives](#objectives)
- [Key Features & Detection Modules](#key-features--detection-modules)
- [Technology Stack](#technology-stack)
- [System Architecture & Workflow](#system-architecture--workflow)
- [Machine Learning Models & Evaluation Results](#machine-learning-models--evaluation-results)
- [Dataset Information](#dataset-information)
- [Advanced Cybersecurity Assistant & RAG Architecture](#advanced-cybersecurity-assistant--rag-architecture)
- [Educational Response Composer](#educational-response-composer)
- [Backend & Frontend Functionality](#backend--frontend-functionality)
- [API Endpoints](#api-endpoints)
- [Installation & Setup Instructions](#installation--setup-instructions)
- [Testing & Evaluation](#testing--evaluation)
- [Security & Privacy](#security--privacy)
- [Known Limitations](#known-limitations)
- [Future Enhancements](#future-enhancements)
- [Development Roadmap](#development-roadmap)
- [Project Structure](#project-structure)
- [Technical Documentation](#technical-documentation)
- [Deployment Status](#deployment-status)
- [Project Information & Repositories](#project-information--repositories)

---

## Overview & Problem Statement

Modern cyber fraud rarely stays within a single communication channel. Attackers combine phishing emails, SMS and social-media lures (WhatsApp, Telegram, Instagram, Facebook), deceptive QR codes, impersonation, and look-alike URLs to steal credentials, OTPs, personal documents, or funds. Users often lack a single tool that:

1. Evaluates suspicious emails, messages, and URLs **without** visiting dangerous links.
2. Separates statistical **ML predictions** from transparent **rule-based risk indicators**.
3. Keeps per-user analysis history isolated and privacy-minimal.
4. Explains threats clearly and guides next steps using grounded cybersecurity knowledge.

ScamShield AI addresses these needs through a modular full-stack platform supporting multi-channel fraud detection, investigation workflows, and evidence-grounded digital safety guidance.

---

## Objectives

- Detect phishing emails, scam messages, and potentially malicious URLs using trained ML models.
- Extract suspicious indicators and explain results without visiting submitted URLs.
- Provide independent rule-based risk scores (0–100) alongside ML predictions and confidence.
- Maintain strictly user-scoped analysis history and account profiles in MongoDB.
- Provide an evidence-grounded cybersecurity assistant backed by a validated hybrid RAG knowledge base.
- Extend detection in subsequent releases with email header authentication, multi-class scam categorization, external threat intelligence, SHAP explainability, and downloadable PDF investigation reports.
- Complete comprehensive security and end-to-end verification before cloud deployment.

---

## Key Features & Detection Modules

### 1. Email Phishing Detection
- Analyses submitted email **subject** and **body** text (sender address is excluded from the current ML model).
- Classifies content using a trained `TF-IDF + Logistic Regression` model.
- Produces ML prediction, confidence, independent rule-based risk score, suspicious indicators, and explanations.

### 2. Multi-Channel Scam Message Detection
- Analyses submitted message text with optional source-channel tags (`Unspecified`, `SMS`, `WhatsApp`, `Instagram`, `Facebook`, `Other`).
- Uses a trained `TF-IDF + Multinomial Naive Bayes` classifier trained on English SMS data (the channel tag is stored as metadata and does not alter the ML feature vector).
- Flags high-precision scam indicators including urgency, payment/bank-detail requests, personal information requests, unusually high earnings claims, and task-based promotions.

### 3. Malicious URL Detection
- Extracts **16 static URL features** directly from the submitted URL string.
- Enforces **zero-visit static analysis**: submitted URLs are never fetched, opened, resolved via DNS, or previewed.
- Classifies URLs using a trained `Random Forest` model.

### 4. Risk Assessment & Explanations
- Separates statistical **ML prediction/confidence** from the rule-based **risk score (0–100: Low, Medium, High)**.
- Surfaces suspicious indicators, model limitations, and cautious safety guidance.

### 5. Authentication, Dashboard & Investigation History
- User registration and login with **Argon2id** password hashing and **JWT Bearer** authentication.
- Protected frontend routes and user-scoped backend API endpoints.
- Personal dashboard summary statistics, charts, and recent analysis activity.
- Paginated analysis history, detailed persisted results view, and profile management (including human-readable Account Reference ID and Full Name updates).

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React.js 19 |
| Styling | Tailwind CSS v4 |
| Build Tool | Vite |
| Routing & HTTP | React Router, Axios |
| Icons | Lucide React |
| Backend | Python 3.10.11, FastAPI |
| Database | MongoDB (`PyMongo` async `AsyncMongoClient`) |
| Machine Learning | Scikit-learn |
| Detection NLP | TF-IDF and custom text preprocessing |
| Detection Models | Logistic Regression, Multinomial Naive Bayes, Random Forest |
| RAG Retrieval | Local hybrid word & char n-gram TF-IDF, Okapi BM25, synonym expansion, RRF |
| Schema Validation | Pydantic v2 |
| Authentication | JWT Bearer tokens |
| Password Hashing | Argon2id |
| Data Processing | Pandas, NumPy |
| Model Persistence | Joblib |
| Version Control | Git and GitHub |

---

## System Architecture & Workflow

```text
                             USER
                              |
                              v
                REACT + TAILWIND FRONTEND
                              |
        +---------------------+---------------------+
        |                     |                     |
        v                     v                     v
  EMAIL / MESSAGE / URL   DASHBOARD &        CYBERSECURITY
    DETECTION PAGES       HISTORY UI        ASSISTANT PANEL
        |                     |                     |
        +---------------------+---------------------+
                              |
                              v
                       FASTAPI BACKEND
                 (JWT Auth + Argon2id + CORS)
                              |
        +---------------------+---------------------+
        |                     |                     |
        v                     v                     v
   ML MODELS &           MONGODB           HYBRID RAG ASSISTANT
   RISK SCORING     (users, history)        (guided_local mode)
                                                    |
                              +---------------------+---------------------+
                              |                     |                     |
                              v                     v                     v
                       CONVERSATION &        TF-IDF + BM25 +       RESPONSE COMPOSER
                      SCENARIO CONTEXT       CHAR + RRF (KB)       & SOURCE ATTRIBUTION
```

### Core Analysis Workflow
1. User signs in and submits an email, message, or URL through the React frontend.
2. FastAPI authenticates the JWT Bearer token and validates the payload via Pydantic v2.
3. Module-specific preprocessing extracts text vectors or 16 static URL features (zero-visit guarantee).
4. The trained ML classifier generates a statistical prediction and confidence score.
5. Independent rule-based logic evaluates suspicious indicators and computes a risk score (`0–100`).
6. Privacy-minimal metadata is stored in MongoDB scoped to the authenticated user's `user_id`.
7. The result is displayed immediately and remains retrievable from Dashboard and Analysis History.

---

## Machine Learning Models & Evaluation Results

Three independent detection models are trained, saved, and loaded at startup without modification during inference:

| Detection Module | Selected Algorithm | Features | Reported Test F1-score |
|---|---|---|---:|
| Email Phishing Detection | Logistic Regression | 20,000 TF-IDF features | 99.80% |
| Scam Message Detection | Multinomial Naive Bayes | 9,502 TF-IDF features | 91.89% |
| Malicious URL Detection | Random Forest | 16 static URL features | 99.40% |

> **Limitations:** These test metrics reflect performance on the curated project datasets and do **not** guarantee equivalent accuracy on unseen, real-world, or cross-platform inputs (for example, WhatsApp/Instagram messages evaluated by the English SMS model, or deep links evaluated by the URL model). See individual evaluation reports under [Technical Documentation](#technical-documentation).

---

## Dataset Information

Three public datasets (280,521 raw records total) were collected, preserved unmodified under `backend/datasets/raw/`, and cleaned into separate processed copies under `backend/datasets/processed/`:

| Dataset | Source | Raw Records | Columns | Label Breakdown (Raw) | Key Notes |
|---|---|---:|---:|---|---|
| **CEAS_08 Email** | Zenodo (record 8339691) | 39,154 | 7 | `0` Legitimate / `1` Phishing | 490 missing cells (`receiver`: 462, `subject`: 28); 0 exact row duplicates. |
| **SMS Spam Collection** | UCI ML Repository | 5,572 | 2 | `ham`: 4,825 / `spam`: 747 | 0 missing values; 403 duplicate rows handled during preprocessing. |
| **PhiUSIIL URL** | UCI ML Repository | 235,795 | 56 | `0` Phishing: 100,945 / `1` Legitimate: 134,850 | Retains only 16 static URL-string features reproducible without visiting websites. |

See [backend/datasets/README.md](backend/datasets/README.md) and the preprocessing reports under [Technical Documentation](#technical-documentation) for exact cleaning, deduplication, and split details.

---

## Advanced Cybersecurity Assistant & RAG Architecture

ScamShield AI includes an authenticated, project-aware Cybersecurity Assistant accessible from the application layout.

### Transparency: Current AI Mode
- **Operating mode:** **`guided_local`** (deterministic evidence-grounded composition).
- **LLM provider:** **Not configured** (`ASSISTANT_LLM_PROVIDER=none`). No external LLM API or paid key is active or required.
- **Embeddings & vector database:** No vector database is configured, and optional dense-embedding libraries (`sentence_transformers`, `torch`) are not installed. Retrieval uses local **lexical hybrid retrieval**, exposing a clean `SemanticRetriever` protocol (`NullSemanticRetriever` fallback) and `LLMComposerInterface` contract for optional future integration.

### Implemented Pipeline Components
- **Knowledge Base (`backend/app/knowledge/cyber_fraud/`):** Schema-validated JSON store (`schema_version: 1.0.0`) containing **42 categories**, **171 subcategories**, **11 official reference sources** (CERT-In, I4C/NCRP, RBI, NPCI, INTERPOL, FBI IC3, CISA, Europol, NIST, UK NCSC, ENISA), **5 regions** (`IN`, `US`, `UK`, `EU`, `GLOBAL`), **9 incident playbooks**, and **6 prevention guidelines**.
- **Hybrid Retrieval Engine (`backend/app/services/knowledge_retrieval.py`):**
  - Word n-gram **TF-IDF** `(1, 2)` cosine similarity.
  - Saturation-scaled **Okapi BM25** (`k1=1.5`, `b=0.75`).
  - Character n-gram **TF-IDF** (`char_wb` `3–5`) for typo and morphology resilience.
  - Curated domain **synonym expansion** and exact phrase/keyword boosts.
  - Optional metadata filtering (`region`, `domain_group`, `severity`, `channel`, `language`).
  - **Reciprocal Rank Fusion (RRF)** and consensus reranking with strict out-of-domain relevance gating.
  - Latency instrumentation (`elapsed_ms`) and KB text sanitization.
- **Scenario Understanding (`backend/app/services/scenario_understanding.py`):** Extracts structured `ScenarioContext` (question mode, multi-incident types, threat categories, affected platforms, exposed info, attacker actions, negation-safe money/data loss, ongoing threat, minor/child-safety flag, region, urgency, missing info, contradictions).
- **Multi-Turn Context (`backend/app/services/conversation_context.py`):** Builds a bounded, redacted `ConversationState` (max 8 turns), resolves anaphoric references (`"it"`, `"that account"`, `"the link"`), avoids repeating answered questions, and handles explicit topic shifts.
- **Response Composition (`backend/app/services/response_composer.py`):** Grounded composition separating `educational`, `hypothetical`, `incident`, `emergency_help`, `account_history`, `project_info`, and `testing` modes, with HTTPS-only source attribution and honest insufficient-evidence fallback.
- **Regional Guidance:** Word-boundary detection for `IN`, `US`, `UK`, `EU`, and `GLOBAL`. For India, accurately distinguishes helpline **1930** for **financial cyber fraud** (not general cybercrime) and **https://cybercrime.gov.in/**.

### Specialized Threat Guidance
- Phishing emails, fake websites, and suspicious links.
- Banking, UPI, and payment fraud (distinguishing `no_debit`, `pending`, `debited`, `multiple_debits`, and `unsure` statuses).
- OTP, UPI PIN, ATM PIN, card/CVV/expiry, net-banking credentials, suspicious banking apps/websites, and remote-access apps.
- QR-code payment and collect-request scams.
- Hacked account recovery (Instagram, Facebook, WhatsApp, and email).
- Leaked personal photographs, non-consensual intimate imagery, deepfakes, impersonation, extortion/sextortion, and dedicated child-safety routing (Take It Down — NCMEC for under-18 cases, without substituting adult StopNCII).
- Fake job offers, internship scams, and 35+ additional cyber-fraud categories.

---

## Educational Response Composer

Educational answers use a generalized, adaptive structure across all 42 knowledge-base categories:

1. **Direct answer** — Immediately answers the user's question and distinguishes *exposure* from *confirmed harm* (e.g., scanning a QR code vs. authorizing a debit, clicking a link vs. submitting credentials, downloading a file vs. executing it, receiving an OTP vs. sharing it).
2. **Explanation** — Concise threat mechanism grounded in the retrieved record.
3. **Example** — Realistic illustrative scenario when helpful.
4. **Warning signs** — Key indicators to recognize the threat.
5. **How to protect yourself (Prevention)** — Numbered practical steps.
6. **If affected** — Conditional recovery and supported regional reporting (without assuming an incident occurred).
7. **Key takeaway** — Concise summary of the core safety principle.

Simple definition questions (such as `"What is phishing?"`) omit verbose example blocks to stay concise, while complex, platform-specific, or regional questions include full structured guidance with cross-section deduplication and HTTPS source attribution.

---

## Backend & Frontend Functionality

### Backend (`backend/app/`)
- **FastAPI app factory** with lifecycle-managed `AsyncMongoClient` connection and unique index setup.
- **Auth & Security:** Argon2id password hashing, JWT generation/verification, Account Reference ID generation, Full Name profile updates.
- **Detection & Risk:** Startup-cached ML model loading (`model_loader.py`), zero-visit static URL feature extraction, separate rule-based risk scoring (`risk_scoring_service.py`).
- **Assistant & RAG:** Modular services for KB validation, hybrid retrieval, scenario extraction, multi-turn context, response composition, redaction/prompt-injection defense, and per-user rate limiting.

### Frontend (`frontend/src/`)
- **Theme:** Dark obsidian navy Cybersecurity Operations Console (SOC) theme with emerald primary accents and blue supporting highlights (`src/themes/soc-console.css`).
- **Pages:** Login (with conditional, dismissible session-expired alert and open-redirect protection), Register, Dashboard, Email Detection, Message Detection, URL Detection, Results, History, and Profile.
- **Assistant Panel:** Floating launcher and slide-over chat panel (`ScamShieldAssistant.jsx`) with compact Quick Help incident chips, safe allowlisted HTTPS link rendering, and scroll-to-top answer positioning.
- **State & API:** Centralized Axios client with automatic JWT header attachment and safe unauthorized-session handling (`AuthContext.jsx`, `authSession.js`).

---

## API Endpoints

### Health
| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/health` | Public | Service health check |
| `GET` | `/health/database` | Public | MongoDB connectivity check |

### Authentication
| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | Public | Register a new user account |
| `POST` | `/api/v1/auth/login` | Public | Authenticate and receive JWT Bearer token |
| `GET` | `/api/v1/auth/me` | Bearer JWT | Fetch current user profile |
| `PATCH` | `/api/v1/auth/me` | Bearer JWT | Update allowed profile field (Full Name) |

### Detection, Dashboard & History
| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/detect/email` | Bearer JWT | Classify email phishing and compute risk score |
| `POST` | `/api/v1/detect/message` | Bearer JWT | Classify scam message and compute risk score |
| `POST` | `/api/v1/detect/url` | Bearer JWT | Classify URL via 16 static features (zero-visit) |
| `GET` | `/api/v1/dashboard/summary` | Bearer JWT | User-scoped dashboard aggregate statistics |
| `GET` | `/api/v1/dashboard/recent` | Bearer JWT | Recent analyses for the authenticated user |
| `GET` | `/api/v1/history` | Bearer JWT | Paginated user-scoped analysis history |
| `GET` | `/api/v1/history/{analysis_id}` | Bearer JWT | Retrieve a single saved analysis record |

### Cybersecurity Assistant
| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/assistant/context` | Bearer JWT | Privacy-minimal user context & provider status |
| `POST` | `/api/v1/assistant/chat` | Bearer JWT | Rate-limited, grounded assistant chat |
| `GET` | `/api/v1/assistant/knowledge/coverage` | Bearer JWT | Validated knowledge-base coverage summary |

---

## Installation & Setup Instructions

### Prerequisites
- Python **3.10.11**
- Node.js and npm
- Git
- Local MongoDB instance (or compatible MongoDB URI configured via `.env`)

### 1. Clone the Repository
```bash
git clone https://github.com/Adiveppa-git/ScamShield-AI.git
cd ScamShield-AI
```

### 2. Backend Setup (FastAPI)
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Copy `backend/.env.example` to `backend/.env` and configure environment variables locally. **Never commit `.env`, real JWT secrets, or database credentials.**

Start the backend:
```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 3. Frontend Setup (React + Vite)
In a separate terminal:
```bash
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite (commonly `http://localhost:5173/`).

---

## Testing & Evaluation

### Verified Local Test Runs
| Test Suite / Benchmark | Result | Notes |
|---|---|---|
| Backend Assistant, KB, RAG & Educational Suites (`test_assistant.py`, `test_knowledge_base.py`, `test_rag_evaluation.py`, `test_educational_composer.py`, `RUN_LIVE_MONGO_TESTS=1`) | **37 / 37 passed** (`7.686s`) | Functional behavior, safety playbooks, mode separation, redaction, prompt injection, multi-turn context, and API validation. |
| Educational Quality Evaluation (`[EDU_QUALITY_EVAL]`, `n=12` unrelated categories) | **12 / 12** across 7 dimensions | *Synthetic/curated checks:* `relevance`, `completeness`, `factual_grounding`, `technical_accuracy`, `actionability`, `no_repetition`, `mode_preserved`. |
| KB Subcategory Retrieval (`[KB_EVAL]`, `n=171` subcategories) | **171 / 171 (100.0%)** Top-1/Top-3 · mean score **`0.725`** | *Synthetic prompts derived from KB entries* (verifies indexing consistency, not real-world accuracy). |
| Paraphrase & OOD Queries (`[PARAPHRASE_EVAL]` / `[OOD_EVAL]`) | Paraphrase: **13/14 (92.9%)** Top-1, **14/14 (100.0%)** Top-3 · OOD rejected: **8/8 (100.0%)** | *Curated queries* testing paraphrased retrieval and unrelated query rejection. |
| Held-Out Generalization RAG Eval (`[HELD_OUT_RAG_EVAL]`, `n=16`, `k=3`) | `P@3=0.396` · `R@3=0.802` · `MRR=0.906` · `NDCG@3=0.809` · `OOD=6/6 (100.0%)` | *Curated unseen conversational, typo, indirect & multi-incident queries — not real-world accuracy.* |
| Hybrid Retrieval Latency (CPU, cached) | `p50=11.234 ms` · `p95=15.362 ms` | Local single-machine measurement during test execution. |
| Frontend Unit Tests (`node --test src/utils/authSession.test.js`) | **8 / 8 passed** (`219.22ms`) | Session-expired alert gating, router-state stripping, and open-redirect protection. |
| Frontend Lint & Build (`npm run lint` / `npm run build`) | **0 warnings, 0 errors** (50 files) · build **passed** (`1.02s`) | Verified via `oxlint` and `vite build`. |
| Live MongoDB User Isolation | **Passed** | Confirms User A cannot access User B's analysis history. |
| ML Artifact Integrity | **7 / 7 SHA-256 hashes unchanged** | Models, vectorizers, feature schema, and inventory verified intact. |
| MongoDB Baseline | **Intact** (`users=1`, `analysis_history=8`) | Confirms tests preserved existing local records. |
| Browser End-to-End Visual Testing | **Not Verified (Blocked)** | Chrome `DevToolsActivePort` was unavailable in this environment. |

---

## Security & Privacy

- **Password & Token Security:** Argon2id password hashing and signed JWT Bearer tokens loaded from environment variables.
- **Per-User Data Isolation:** All protected history, dashboard, and assistant queries enforce authenticated `user_id` scoping in MongoDB.
- **Zero-Visit URL Inspection:** Submitted URLs are parsed statically for 16 features without HTTP fetching, DNS resolution, or previewing.
- **Privacy-Minimal Storage:** Raw email bodies, full message contents, and URL query strings/tokens are not retained in `analysis_history`.
- **Assistant Safeguards:** Automatic sensitive-data redaction (OTPs, UPI/ATM PINs, CVVs, card numbers, expiry dates, passwords, PAN/Aadhaar/account numbers, JWTs, API keys, URL query strings), prompt-injection blocking, untrusted KB tag sanitization, HTTPS-only KB URL validation, and per-user rate limiting.
- **Safe Logging:** Structured assistant logs emit metadata only (intent, mode, urgency, region, category, confidence, latency) — never raw messages, credentials, tokens, or emails.
- **Non-Guarantee Principle:** ScamShield AI does not claim to block accounts, contact banks, remove online content, or guarantee fund recovery.

---

## Known Limitations

- **No live LLM configured:** Assistant runs in deterministic `guided_local` mode (`ASSISTANT_LLM_PROVIDER=none`) without unrestricted generative AI reasoning.
- **No dense embedding / vector store:** Optional `SemanticRetriever` currently falls back to lexical hybrid retrieval (`sentence_transformers` and `torch` are not installed).
- **Dataset domain limits:** The email classifier excludes sender headers (`CEAS_08` baseline); the message classifier is trained on English SMS data; the URL classifier relies solely on 16 static features without live threat intelligence.
- **English-first knowledge base:** Schema supports a `language` field, but the current 171 records are in English.
- **Browser E2E checks:** Automated browser screenshot and viewport verification remains pending in an environment with Chrome DevTools enabled.
- **Cloud deployment:** Production hosting is not yet deployed.

---

## Future Enhancements

- Optional local CPU embedding model (`SemanticRetriever`) and configurable LLM provider (`LLMComposerInterface`).
- Email header parsing and SPF/DKIM/DMARC authentication checks.
- Multi-class scam category prediction integrated into message detection.
- External URL/domain/IP reputation lookups (e.g., VirusTotal, Google Safe Browsing) with SSRF protection.
- SHAP feature-contribution explanations across trained ML models.
- Downloadable PDF investigation reports and expanded investigation filtering/search.
- Cloud deployment with HTTPS, production CORS, secret management, and smoke testing.

---

## Development Roadmap

The project follows a 20-milestone roadmap organized into three phases.

**Status legend:** `Completed` · `Implemented` · `Partially Implemented` · `In Progress` · `Planned` · `Deferred`

### Phase 1 – Core Platform Development
| Milestone | Title | Status | Scope |
|---|---|---|---|
| **1** | Project Initialization | Completed | Project folders, Python venv, dependencies, Git/GitHub setup. |
| **2** | System Architecture & Database Design | Completed | Architecture, MongoDB collections, API & folder specs. |
| **3** | Dataset Collection | Completed | Email, SMS/scam message, and URL datasets collected & inspected. |
| **4** | Data Cleaning & Preprocessing | Completed | Cleaning, deduplication, normalization, feature prep, splits. |
| **5** | Machine Learning Model Development | Completed | Trained, compared, evaluated & saved 3 ML classifiers. |
| **6** | Backend Development | Completed | FastAPI app, MongoDB, JWT/Argon2id auth, detection/risk/history APIs. |
| **7** | Frontend Development | Implemented | React + Tailwind UI (auth, dashboard, detection, results, history, profile). Browser visual verification pending. |
| **8** | Frontend & Backend Integration | Implemented | Auth, dashboard, detection, results, history & chart integration. Full browser E2E re-verification pending. |
| **9** | Core Testing & Security | In Progress | ML, auth, DB, regression & security testing ongoing against full scope. |

### Phase 2 – RAG and Advanced AI/ML Development
| Milestone | Title | Status | Scope |
|---|---|---|---|
| **10** | Retrieval-Augmented Generation (RAG) | Partially Implemented | Structured KB, lexical hybrid TF-IDF/BM25/char/RRF retrieval, attribution & eval done; embeddings, vector store & live LLM pending. |
| **11** | Advanced Email Header Analysis | Planned | Header parsing, mismatches, SPF/DKIM/DMARC analysis. |
| **12** | Advanced Scam Message Categorization | Planned | Multi-class scam category model and UI integration. |
| **13** | Threat Intelligence Integration | Planned | External URL/domain/IP reputation with SSRF protection. |
| **14** | Explainable AI Using SHAP | Planned | Feature-contribution explanations for all three models. |
| **15** | Unified Risk Assessment Engine | Planned | Calibrated multi-signal scoring combining ML, headers & threat intel (baseline rule scoring exists). |
| **16** | Investigation Reports & PDF Generation | Planned | Structured downloadable PDF investigation reports. |
| **17** | Generative AI Investigation Assistant | Partially Implemented | Authenticated `guided_local` assistant UI/API, RAG, multi-turn context & safety done; live LLM provider pending. |
| **18** | Advanced Dashboard & Investigation Mgmt | Planned | Extended analytics, filtering/search, SHAP, threat intel & report downloads. |
| **19** | Advanced Security & Integration Testing | Planned | End-to-end testing across all advanced modules prior to release. |

### Phase 3 – Final Release
| Milestone | Title | Status | Scope |
|---|---|---|---|
| **20** | Deployment & Final Documentation | Deferred | Cloud deployment, HTTPS/CORS, smoke tests & final docs pending completion of preceding milestones. |

---

## Project Structure

```text
ScamShield-AI/
├── backend/
│   ├── app/
│   │   ├── api/                 # Versioned FastAPI routers (auth, detect, history, dashboard, assistant)
│   │   ├── core/                # Config, Argon2id/JWT security
│   │   ├── database/            # AsyncMongoClient connection & indexes
│   │   ├── knowledge/
│   │   │   └── cyber_fraud/     # 10 JSON files (42 categories, 171 subcategories, 11 sources)
│   │   ├── ml/                  # Preprocessing, training scripts & saved models
│   │   ├── schemas/             # Pydantic v2 schemas
│   │   └── services/            # Detection, risk, history, dashboard, assistant, RAG & evaluation
│   ├── datasets/                # Raw & processed email, message, and URL datasets
│   ├── tests/                   # Unit, API, regression, KB, RAG, educational & live MongoDB tests
│   └── requirements.txt
├── docs/                        # Architecture, database, API, structure specs & reports
│   ├── ai-assistant/            # AI Assistant, RAG, Gemini, evaluation & fix documentation
│   └── reports/
│       └── milestone-11/        # Milestone 11 Email Header Analysis reports (Tasks 11.1–11.8 & final)
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/          # Shared UI, detection cards & ScamShieldAssistant
│   │   ├── context/             # AuthContext & session state
│   │   ├── hooks/               # useAuth
│   │   ├── layouts/             # AppLayout & AuthLayout
│   │   ├── pages/               # Login, Register, Dashboard, Detection, Results, History, Profile
│   │   ├── services/            # Axios client & API services
│   │   ├── themes/              # SOC console theme tokens
│   │   └── utils/               # Validation, formatting, auth-session helpers & unit tests
│   ├── package.json
│   └── vite.config.js
├── .gitignore
├── README.md
└── Weekly_Review_Report.md
```

---

## Technical Documentation

- [docs/architecture.md](docs/architecture.md) — System architecture
- [docs/database-design.md](docs/database-design.md) — MongoDB collections and index design
- [docs/api-design.md](docs/api-design.md) — API endpoint specifications
- [docs/project-structure.md](docs/project-structure.md) — Folder structure and module responsibilities
- [docs/ai-assistant/ai-assistant-educational-response-composer.md](docs/ai-assistant/ai-assistant-educational-response-composer.md) — Generalized educational RAG composer report & verification metrics
- [docs/reports/milestone-11/final-completion-report.md](docs/reports/milestone-11/final-completion-report.md) — Milestone 11 Advanced Email Header Analysis final completion report
- [docs/documentation_organization_report.md](docs/documentation_organization_report.md) — Documentation cleanup, rename mapping, and verification audit
- [Weekly_Review_Report.md](Weekly_Review_Report.md) — Project weekly review progress report (Reviews 1–4)
- [backend/README.md](backend/README.md) · [frontend/README.md](frontend/README.md) · [backend/datasets/README.md](backend/datasets/README.md)
- [backend/datasets/processed/quality/data_quality_report.md](backend/datasets/processed/quality/data_quality_report.md)
- [backend/datasets/processed/normalization_report.md](backend/datasets/processed/normalization_report.md)
- [backend/datasets/processed/final/final_preprocessing_report.md](backend/datasets/processed/final/final_preprocessing_report.md)
- [backend/app/ml/saved_models/model_inventory.json](backend/app/ml/saved_models/model_inventory.json)
- [backend/app/ml/saved_models/model_comparison_report.md](backend/app/ml/saved_models/model_comparison_report.md)
- [backend/app/ml/saved_models/comprehensive_evaluation_report.md](backend/app/ml/saved_models/comprehensive_evaluation_report.md)
- [backend/app/ml/saved_models/email/email_model_evaluation_report.md](backend/app/ml/saved_models/email/email_model_evaluation_report.md)
- [backend/app/ml/saved_models/message/message_model_evaluation_report.md](backend/app/ml/saved_models/message/message_model_evaluation_report.md)
- [backend/app/ml/saved_models/url/url_model_evaluation_report.md](backend/app/ml/saved_models/url/url_model_evaluation_report.md)

---

## Deployment Status

- **Local Development:** Supported (`http://127.0.0.1:8000` backend, `http://localhost:5173/` frontend).
- **Cloud Deployment:** **Pending** — not yet completed and deferred until the remaining milestones, browser verification, and final security checks are finished. No production URL is currently active.

---

## Project Information & Repositories

- **Project Name:** ScamShield AI
- **Domain:** Artificial Intelligence, Machine Learning, and Cybersecurity
- **Developer:** Adiveppa Dundappa Mamadapur

**GitHub Repositories:**
- Personal Repository: https://github.com/Adiveppa-git/ScamShield-AI
- SURE Trust Repository: https://github.com/sure-trust/adiveppa-dundappa-mamadapur-ai-ml-g41
