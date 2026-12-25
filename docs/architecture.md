# ScamShield AI — System Architecture

> **Status:** DESIGNED — NOT YET IMPLEMENTED (Milestone 2 Deliverable)  
> **Project:** ScamShield AI – Multi-Channel Cyber Fraud Detection and Investigation Platform  
> **Database:** `scamshield_ai` (MongoDB)  
> **API Prefix:** `/api/v1` (plus `GET /health`)

This document defines the finalized, approved technical architecture for ScamShield AI prior to Milestone 4 (Data Cleaning and Preprocessing), Milestone 5 (ML Model Training and Evaluation), Milestone 6 (Backend Development), and Milestone 7 (Frontend Development).

---

## 1. Architectural Objectives

- Provide a modular, web-based platform for detecting cyber fraud across **three independent channels**:
  1. **Email Phishing Detection**
  2. **Scam Message Detection** (SMS, WhatsApp, Instagram, and Facebook text submitted by the user)
  3. **Malicious URL Detection**
- Guarantee **safe static URL analysis** — submitted URLs are parsed and analyzed purely as text and must **never** be opened, fetched, resolved via DNS, or crawled by the backend.
- Produce understandable, **explainable detection results** (prediction label, proposed risk score, risk level, and suspicious indicators).
- Enforce **strict authentication and user isolation** so every user can access only their own profile and analysis history.
- Maintain clean separation between API routing, business/detection services, ML pipelines, and MongoDB persistence.

---

## 2. Technology Stack

| Layer | Technology | Role | Current Status |
|---|---|---|---|
| **Frontend** | React.js (`19.x`) | Single-page application UI | Scaffold initialized |
| | Vite (`8.x`) | Dev server and production bundler | Scaffold initialized & build verified |
| | Tailwind CSS v4 (`@tailwindcss/vite`) | Utility-first styling | Configured & verified |
| | Recharts | Planned dashboard charting library | Planned (not yet installed) |
| **Backend** | Python `3.10.11` | Backend runtime | Virtual environment verified |
| | FastAPI | REST API framework & OpenAPI generation | Installed (app not yet implemented) |
| | Uvicorn | ASGI server | Installed |
| | Pydantic & Pydantic Settings | Request/response validation & env config | Installed |
| | PyJWT (`[crypto]`) & `pwdlib[argon2]` | JWT auth & Argon2 password hashing | Installed |
| **Database** | MongoDB | Document database (`scamshield_ai`) | Planned (no live connection yet) |
| | PyMongo | Python MongoDB driver | Installed |
| **Machine Learning** | Scikit-learn | Training, evaluation, pipelines | Installed (no models trained yet) |
| | Pandas & NumPy | Data loading, cleaning, feature matrices | Installed |
| | Joblib | Model & vectorizer serialization | Installed |
| | TF-IDF | NLP feature extraction for email/message text | Planned |
| | Logistic Regression, Multinomial Naive Bayes, Random Forest | Candidate classification algorithms | Planned (selection after evaluation) |

> **Important:** No ML model has been trained or selected yet. Final classifier selection for each detection module will be made only after Milestone 5 evaluation using accuracy, precision, recall, F1-score, and confusion matrices.

---

## 3. High-Level Architecture Flow

```text
React Frontend
    ↓
FastAPI Backend
    ↓
API Routers (/api/v1/* and /health)
    ↓
Authentication and Authorization (JWT + Argon2)
    ↓
Detection Services (email_service, message_service, url_service, risk_service, history_service)
    ↓
Three Independent ML Pipelines (Email Phishing | Scam Message | Malicious URL)
    ↓
Risk Assessment and Explanation
    ↓
MongoDB Analysis History (scamshield_ai.analysis_history)
```

### Mermaid Diagram 1 — High-Level System Architecture

```mermaid
flowchart TD
    User["User (Web Browser)"] --> FE["React Frontend (Vite + Tailwind CSS v4 + Recharts*)"]
    FE -->|"HTTPS / JSON + Bearer JWT"| API["FastAPI Backend (Uvicorn)"]

    subgraph Backend["FastAPI Application Layer"]
        Routers["API Routers (/api/v1/*, /health)"]
        Auth["Auth & Authorization (JWT, Argon2, User Scope)"]
        Services["Service Layer (auth, email, message, url, risk, history)"]
    end

    API --> Routers
    Routers --> Auth
    Auth --> Services

    subgraph ML["Three Independent ML Pipelines (Offline-Trained Joblib Artifacts)"]
        EmailML["Email Phishing Detection (Text Preprocessing + TF-IDF + Classifier)"]
        MsgML["Scam Message Detection (Text Cleaning + TF-IDF + Classifier)"]
        UrlML["Malicious URL Detection (Static URL Parsing + Feature Extraction + Classifier)"]
    end

    Services --> EmailML
    Services --> MsgML
    Services --> UrlML

    EmailML --> Risk["Risk Assessment & Explanation (risk_service)"]
    MsgML --> Risk
    UrlML --> Risk

    Services --> DB["MongoDB (scamshield_ai)"]
    Risk --> DB

    subgraph Collections["MongoDB Collections"]
        UsersCol[("users")]
        HistoryCol[("analysis_history")]
    end

    DB --- UsersCol
    DB --- HistoryCol
```

*\*Recharts is planned for dashboard visualizations and has not yet been installed.*

---

## 4. Three Independent Detection Modules

Each channel owns its own preprocessing, training, saved artifacts, and prediction code under `backend/app/ml/`. Pipelines do **not** share trained models or target label mappings (note that CEAS_08 and PhiUSIIL use opposite numeric label polarities — see [Dataset Documentation](../backend/datasets/README.md)).

### A. Email Phishing Detection
- **Input:** Email `subject` and `body` text (submitted via `POST /api/v1/detect/email`).
- **Dataset:** `CEAS_08.csv` (`39,154` records; `0` = Legitimate, `1` = Phishing).
- **Pipeline:**
  1. Validate and normalize subject and body input.
  2. Apply text preprocessing (`app/ml/common/text_preprocessing.py` and `app/ml/email_detection/preprocess.py`).
  3. Transform cleaned text with the fitted email TF-IDF vectorizer.
  4. Run the selected Scikit-learn classifier (candidate models: Logistic Regression, Multinomial Naive Bayes, Random Forest).
  5. Map output to standardized prediction (`phishing` / `legitimate`), proposed risk score (`0–100`), risk level, and suspicious indicator explanation.

### B. Scam Message Detection
- **Input:** SMS, WhatsApp, Instagram, or Facebook message text via:
  - Manual text submission (`POST /api/v1/detect/message`), or
  - Supported text file upload (`POST /api/v1/detect/message/upload`, validated by `utils/file_handler.py`).
- **Dataset:** `SMSSpamCollection` (`ham` = Legitimate, `spam` = Spam; note raw file contains `5,574` lines — `4,827` ham, `747` spam — requiring `quoting=3` during Milestone 4 parsing to avoid losing 2 rows).
- **Pipeline:**
  1. Validate message text (or extract and validate text from an uploaded file).
  2. Apply text cleaning (`app/ml/common/text_preprocessing.py` and `app/ml/message_detection/preprocess.py`).
  3. Transform cleaned text with the fitted message TF-IDF vectorizer.
  4. Run the selected Scikit-learn classifier (candidate models: Logistic Regression, Multinomial Naive Bayes, Random Forest).
  5. Map output to standardized prediction (`spam` / `legitimate`), proposed risk score (`0–100`), risk level, and explanation.

### C. Malicious URL Detection
- **Input:** A website URL string submitted as text (`POST /api/v1/detect/url`).
- **Dataset:** `PhiUSIIL_Phishing_URL_Dataset.csv` (`235,795` records; `0` = Phishing, `1` = Legitimate).
- **Hard Security Rule:** The URL module **must never** open, visit, issue HTTP/HTTPS requests to, or perform DNS lookups against any submitted URL.
- **Pipeline:**
  1. Validate URL format and length without making any network call.
  2. Parse the URL string statically (scheme, host/domain, TLD, subdomains, path, query, special characters, obfuscation indicators).
  3. Extract only **reproducible static URL features** (`app/ml/url_detection/feature_extraction.py`). Webpage-fetched features (e.g., HTML line counts, images, scripts, redirects, `Bank`/`Pay`/`Crypto` page-body flags) and corpus-leakage features (`URLSimilarityIndex`) are excluded from static inference.
  4. Apply the trained URL Scikit-learn classifier (evaluated after Milestone 4 cleaning, URL deduplication, and `IsHTTPS` scheme verification).
  5. Map output to standardized prediction (`phishing` / `legitimate`), proposed risk score (`0–100`), risk level, and static indicator explanation.

### Mermaid Diagram 2 — Independent Detection Workflow

```mermaid
flowchart LR
    subgraph Input["Validated User Input"]
        EIn["Email (subject + body)"]
        MIn["Message (text or uploaded file)"]
        UIn["URL (plain text string)"]
    end

    subgraph EmailPipe["Email Phishing Pipeline"]
        EP["Text Preprocessing"] --> EV["TF-IDF Vectorizer"] --> EM["Selected Classifier"]
    end

    subgraph MsgPipe["Scam Message Pipeline"]
        MP["Text Cleaning"] --> MV["TF-IDF Vectorizer"] --> MM["Selected Classifier"]
    end

    subgraph UrlPipe["Malicious URL Pipeline (No Network Calls)"]
        UP["Static URL Parsing"] --> UF["Static Feature Extraction"] --> UM["Selected Classifier"]
    end

    EIn --> EP
    MIn --> MP
    UIn --> UP

    EM --> Risk["Risk Assessment Service (0-100 Score, Level, Indicators)"]
    MM --> Risk
    UM --> Risk

    Risk --> Save["Persist to analysis_history (scoped to user_id)"]
    Save --> Resp["JSON Explanation Response"]
```

---

## 5. Risk Assessment Design

Each detection pipeline passes its raw model output and channel-specific indicators to `risk_service.py`, which produces a consistent user-facing result:

| Risk Score Range | Risk Level | Intended Interpretation |
|---|---|---|
| `0–29` | **Low Risk** | Few or no suspicious indicators detected relative to the model's baseline |
| `30–69` | **Medium Risk** | Mixed or ambiguous indicators; recommend manual caution and verification |
| `70–100` | **High Risk** | Strong indicators consistent with phishing, spam, or malicious patterns |

> **Important Disclaimer:** These score bands (`0–29`, `30–69`, `70–100`) are **proposed application-level risk-score ranges**, **not** statistically validated probabilities or calibrated model confidence scores. Calibration and threshold tuning will be evaluated empirically during Milestone 5.

**Explainability outputs** include:
- Channel (`email`, `message`, `url`)
- Prediction label (e.g., `phishing`, `spam`, `legitimate`)
- Integer risk score (`0–100`)
- Risk level (`Low Risk`, `Medium Risk`, `High Risk`)
- Human-readable `explanation` string summarizing key contributing static or lexical indicators (persisted in `analysis_history.explanation`)

---

## 6. Authentication and User Workflow

1. **Registration (`POST /api/v1/auth/register`):** Normalize email (trim + lowercase), check uniqueness, hash password with **Argon2** via `pwdlib[argon2]`, insert document into `users`, return public user profile (never `password_hash`).
2. **Login (`POST /api/v1/auth/login`):** Normalize email, fetch user record, verify password against `password_hash` via Argon2, issue signed **JWT** containing subject (`sub` = `user_id`), issued-at (`iat`), and expiration (`exp`) using `PyJWT` and secret loaded from environment variables.
3. **Protected Requests:** Client sends `Authorization: Bearer <token>`. FastAPI dependency (`core/dependencies.py`) verifies signature and expiry, loads user from MongoDB, and supplies the authenticated `user_id` to downstream services.
4. **User-Specific Isolation:**
   - Detection endpoints automatically store the resulting record with the authenticated `user_id` (never trusting any client-supplied `user_id`).
   - History (`GET /api/v1/history`, `GET /api/v1/history/{analysis_id}`, `DELETE /api/v1/history/{analysis_id}`) and dashboard (`GET /api/v1/dashboard/summary`, `GET /api/v1/dashboard/recent`) queries always filter by the authenticated `user_id`.
5. **Profile Management (`GET /api/v1/users/me`, `PATCH /api/v1/users/me`):** Allows authenticated users to view and update permitted profile fields (e.g., `name`) without exposing credentials.

### Mermaid Diagram 3 — Authentication and Analysis Workflow

```mermaid
sequenceDiagram
    actor U as User
    participant FE as React Frontend
    participant API as FastAPI Router
    participant Auth as Auth / JWT Guard
    participant Svc as Detection & Risk Services
    participant DB as MongoDB (scamshield_ai)

    U->>FE: Register (name, email, password)
    FE->>API: POST /api/v1/auth/register
    API->>DB: Insert user (normalized email, Argon2 hash)
    DB-->>API: User created (_id)
    API-->>FE: 201 Created (public profile)

    U->>FE: Login (email, password)
    FE->>API: POST /api/v1/auth/login
    API->>DB: Lookup normalized email
    API->>API: Verify Argon2 hash & sign JWT
    API-->>FE: 200 OK (access_token, token_type)

    U->>FE: Submit email / message / URL
    FE->>API: POST /api/v1/detect/{channel} (Bearer JWT)
    API->>Auth: Validate JWT & extract user_id
    Auth-->>API: Authenticated user_id
    API->>Svc: Run ML pipeline & risk assessment
    Svc->>DB: Insert analysis_history (user_id, prediction, risk_score, explanation)
    DB-->>Svc: Saved analysis _id
    Svc-->>API: Detection result payload
    API-->>FE: 200 OK (prediction, risk_score, risk_level, explanation)
```

---

## 7. Frontend-to-Backend-to-Database Data Flow

### Mermaid Diagram 4 — End-to-End Data Flow

```mermaid
flowchart LR
    UI["React Pages (Login, Register, Dashboard, EmailDetection, MessageDetection, URLDetection, History, Profile)"]
    SvcFE["Frontend Services (api.js, authService.js, detectionService.js, historyService.js)"]
    State["AuthContext.jsx (JWT & User State)"]
    Val["FastAPI + Pydantic Validation"]
    Biz["Backend Services (auth, email, message, url, risk, history)"]
    ML["Joblib ML Pipelines (app/ml/saved_models/)"]
    Mongo[("MongoDB: scamshield_ai (users, analysis_history)")]

    UI --> State
    UI --> SvcFE
    State --> SvcFE
    SvcFE -->|"JSON / Multipart + Bearer JWT"| Val
    Val --> Biz
    Biz <-->|"Predict"| ML
    Biz <-->|"Scoped CRUD Queries"| Mongo
    Biz -->|"Response Schemas (no password_hash)"| Val
    Val -->|"JSON Response"| SvcFE
    SvcFE --> UI
```

---

## 8. Key Security & Architectural Constraints

1. **No outbound network requests** from the URL detection endpoint or ML pipeline.
2. **No plaintext passwords** — Argon2 hashing only (`pwdlib[argon2]`); `password_hash` is excluded from all API responses.
3. **Secret management via environment variables** — JWT signing key, token expiry, MongoDB URI, and CORS origins are loaded via `pydantic-settings` from `.env` (never committed).
4. **Input & upload validation** — enforce request size limits, text length limits, URL format checks, and strict file type/size checks for `POST /api/v1/detect/message/upload`.
5. **Cross-user access prevention** — every `analysis_history` read, delete, and dashboard aggregation must filter by the authenticated `user_id` derived from the verified JWT.
6. **Consistent error envelope** — predictable JSON error responses without leaking internal stack traces or database internals.

---

## 9. Related Documentation

- [Database Design](database-design.md)
- [API Endpoint Design](api-design.md)
- [Project Folder Structure](project-structure.md)
- [Dataset Documentation](../backend/datasets/README.md)
