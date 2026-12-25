# ScamShield AI — Project Folder Structure and Module Responsibilities

> **Status:** DESIGNED — PACKAGE SKELETON INITIALIZED (Milestone 2 Deliverable)  
> **Note:** Empty backend package folders and `__init__.py` files establish the approved structure. Application modules (`.py`), ML models, API routes, and database connections are **not yet implemented**.

---

## 1. Approved Backend Structure

```text
backend/
├── app/
│   ├── __init__.py                     [CREATED - empty package marker]
│   ├── main.py                         [PLANNED - Milestone 6]
│   │
│   ├── core/
│   │   ├── __init__.py                 [CREATED - empty package marker]
│   │   ├── config.py                   [PLANNED - Milestone 6]
│   │   ├── security.py                 [PLANNED - Milestone 6]
│   │   └── dependencies.py             [PLANNED - Milestone 6]
│   │
│   ├── database/
│   │   ├── __init__.py                 [CREATED - empty package marker]
│   │   ├── connection.py               [PLANNED - Milestone 6]
│   │   └── collections.py              [PLANNED - Milestone 6]
│   │
│   ├── models/
│   │   ├── __init__.py                 [CREATED - empty package marker]
│   │   ├── user.py                     [PLANNED - Milestone 6]
│   │   └── analysis.py                 [PLANNED - Milestone 6]
│   │
│   ├── schemas/
│   │   ├── __init__.py                 [CREATED - empty package marker]
│   │   ├── auth.py                     [PLANNED - Milestone 6]
│   │   ├── user.py                     [PLANNED - Milestone 6]
│   │   ├── detection.py                [PLANNED - Milestone 6]
│   │   └── analysis.py                 [PLANNED - Milestone 6]
│   │
│   ├── api/
│   │   ├── __init__.py                 [CREATED - empty package marker]
│   │   ├── router.py                   [PLANNED - Milestone 6]
│   │   └── endpoints/
│   │       ├── __init__.py             [CREATED - empty package marker]
│   │       ├── auth.py                 [PLANNED - Milestone 6]
│   │       ├── email.py                [PLANNED - Milestone 6]
│   │       ├── message.py              [PLANNED - Milestone 6]
│   │       ├── url.py                  [PLANNED - Milestone 6]
│   │       ├── history.py              [PLANNED - Milestone 6]
│   │       ├── dashboard.py            [PLANNED - Milestone 6]
│   │       └── profile.py              [PLANNED - Milestone 6]
│   │
│   ├── services/
│   │   ├── __init__.py                 [CREATED - empty package marker]
│   │   ├── auth_service.py             [PLANNED - Milestone 6]
│   │   ├── email_service.py            [PLANNED - Milestone 6]
│   │   ├── message_service.py          [PLANNED - Milestone 6]
│   │   ├── url_service.py              [PLANNED - Milestone 6]
│   │   ├── risk_service.py             [PLANNED - Milestone 6]
│   │   └── history_service.py          [PLANNED - Milestone 6]
│   │
│   ├── ml/
│   │   ├── common/
│   │   │   └── text_preprocessing.py   [PLANNED - Milestone 4/5]
│   │   ├── email_detection/
│   │   │   ├── preprocess.py           [PLANNED - Milestone 4]
│   │   │   ├── train.py                [PLANNED - Milestone 5]
│   │   │   └── predict.py              [PLANNED - Milestone 5/6]
│   │   ├── message_detection/
│   │   │   ├── preprocess.py           [PLANNED - Milestone 4]
│   │   │   ├── train.py                [PLANNED - Milestone 5]
│   │   │   └── predict.py              [PLANNED - Milestone 5/6]
│   │   ├── url_detection/
│   │   │   ├── feature_extraction.py   [PLANNED - Milestone 4/5]
│   │   │   ├── train.py                [PLANNED - Milestone 5]
│   │   │   └── predict.py              [PLANNED - Milestone 5/6]
│   │   └── saved_models/               [EMPTY - Joblib artifacts ignored by Git]
│   │
│   ├── utils/
│   │   ├── file_handler.py             [PLANNED - Milestone 6]
│   │   └── validators.py               [PLANNED - Milestone 6]
│   │
│   └── tests/
│       ├── test_auth.py                [PLANNED - Milestone 9]
│       ├── test_email.py               [PLANNED - Milestone 9]
│       ├── test_message.py             [PLANNED - Milestone 9]
│       └── test_url.py                 [PLANNED - Milestone 9]
│
├── datasets/
│   ├── raw/                            [EXISTING - unmodified originals]
│   │   ├── email/                      (CEAS_08.csv)
│   │   ├── message/                    (sms_spam_collection.zip, extracted/)
│   │   └── url/                        (phiusiil_phishing_url_dataset.zip, extracted/)
│   ├── processed/                      [EXISTING - empty directories for Milestone 4]
│   │   ├── email/
│   │   ├── message/
│   │   └── url/
│   ├── README.md                       [EXISTING]
│   ├── dataset_inventory.csv           [EXISTING]
│   └── verify_datasets.py              [EXISTING]
│
├── venv/                               [EXISTING - ignored by Git]
├── requirements.txt                    [EXISTING]
└── .env.example                        [PLANNED - Milestone 6]
```

### Backend Module Responsibilities

| Path | Responsibility |
|---|---|
| `app/main.py` | FastAPI app factory, CORS middleware, exception handlers, startup index setup, root `GET /health`, and mounting `/api/v1` router |
| `app/core/config.py` | Load environment settings (`MONGODB_URI`, `MONGODB_DB_NAME=scamshield_ai`, JWT secret/expiry, CORS, size limits) via `pydantic-settings` |
| `app/core/security.py` | Argon2 password hashing/verification (`pwdlib[argon2]`), JWT creation/decoding (`PyJWT`), email normalization helper |
| `app/core/dependencies.py` | Reusable FastAPI dependencies (extract & validate Bearer JWT, resolve authenticated user, provide DB handle) |
| `app/database/connection.py` | MongoDB client lifecycle (connect, ping, close) using PyMongo |
| `app/database/collections.py` | Collection accessors (`users`, `analysis_history`) and idempotent index creation (`uq_users_email`, `idx_history_user_created_desc`) |
| `app/models/user.py` | Internal MongoDB document representation/helpers for `users` |
| `app/models/analysis.py` | Internal MongoDB document representation/helpers for `analysis_history` |
| `app/schemas/auth.py` | Pydantic schemas for register, login, and token responses |
| `app/schemas/user.py` | Pydantic schemas for profile responses and `PATCH /api/v1/users/me` |
| `app/schemas/detection.py` | Pydantic request/response schemas for email, message, and URL detection endpoints |
| `app/schemas/analysis.py` | Pydantic schemas for history items, pagination, dashboard summary, and recent activity |
| `app/api/router.py` | Aggregates all `/api/v1` endpoint routers |
| `app/api/endpoints/*.py` | Thin HTTP controllers delegating business logic to `app/services/*` (`auth`, `email`, `message`, `url`, `history`, `dashboard`, `profile`) |
| `app/services/auth_service.py` | Registration, login, credential checking, JWT issuance, profile read/update |
| `app/services/email_service.py` | Coordinates email preprocessing, email ML prediction, risk scoring, and history persistence |
| `app/services/message_service.py` | Coordinates text/uploaded message validation, message ML prediction, risk scoring, and history persistence |
| `app/services/url_service.py` | Coordinates **static** URL validation (no network calls), feature extraction, URL ML prediction, risk scoring, and history persistence |
| `app/services/risk_service.py` | Maps model outputs & indicators to standardized prediction labels, `0–100` integer `risk_score`, risk level (`Low Risk`/`Medium Risk`/`High Risk`), and explanation text |
| `app/services/history_service.py` | User-scoped `analysis_history` CRUD, pagination, dashboard summary aggregation, and recent items query |
| `app/ml/common/text_preprocessing.py` | Shared NLP cleaning helpers (normalization, whitespace, token/character cleanup) |
| `app/ml/email_detection/` | Independent CEAS_08 preprocessing, candidate model training/evaluation, and inference wrapper |
| `app/ml/message_detection/` | Independent SMSSpamCollection preprocessing (`quoting=3`), training/evaluation, and inference wrapper |
| `app/ml/url_detection/` | Independent static URL feature extraction (reproducible features only; no webpage fetching, no `URLSimilarityIndex`), training/evaluation, and inference wrapper |
| `app/ml/saved_models/` | Local storage for offline-trained `.joblib` artifacts (excluded from Git via `.gitignore`) |
| `app/utils/file_handler.py` | Safe `.txt` upload validation (extension, MIME, 1 MB cap, UTF-8 decoding, null-byte rejection) |
| `app/utils/validators.py` | Shared validators (ObjectId format, URL static syntax check, text length bounds) |
| `app/tests/` | Automated unit and integration tests for auth, email, message, and URL flows |
| `datasets/raw/` | Original unmodified benchmark datasets |
| `datasets/processed/` | Cleaned dataset outputs created only in Milestone 4 |

---

## 2. Approved Frontend Structure

```text
frontend/
├── public/                             [EXISTING]
├── src/
│   ├── assets/                         [EXISTING]
│   ├── components/                     [PLANNED - reusable UI components]
│   ├── pages/
│   │   ├── Login/                      [PLANNED]
│   │   ├── Register/                   [PLANNED]
│   │   ├── Dashboard/                  [PLANNED]
│   │   ├── EmailDetection/             [PLANNED]
│   │   ├── MessageDetection/           [PLANNED]
│   │   ├── URLDetection/               [PLANNED]
│   │   ├── History/                    [PLANNED]
│   │   └── Profile/                    [PLANNED]
│   ├── services/
│   │   ├── api.js                      [PLANNED - Milestone 8]
│   │   ├── authService.js              [PLANNED - Milestone 8]
│   │   ├── detectionService.js         [PLANNED - Milestone 8]
│   │   └── historyService.js           [PLANNED - Milestone 8]
│   ├── context/
│   │   └── AuthContext.jsx             [PLANNED - Milestone 7/8]
│   ├── hooks/                          [PLANNED]
│   ├── layouts/                        [PLANNED]
│   ├── utils/                          [PLANNED]
│   ├── App.css                         [EXISTING - preserved]
│   ├── App.jsx                         [EXISTING - preserved]
│   ├── index.css                       [EXISTING - preserved]
│   └── main.jsx                        [EXISTING - preserved]
├── .gitignore                          [EXISTING]
├── .oxlintrc.json                      [EXISTING]
├── index.html                          [EXISTING]
├── package.json                        [EXISTING]
├── package-lock.json                   [EXISTING]
└── vite.config.js                      [EXISTING]
```

> **Note:** Git does not track empty directories. Empty frontend directories (and empty backend directories without `__init__.py`) exist locally as structural scaffolds and will be tracked by Git once Milestone 4–9 source files are created.

### Frontend Module Responsibilities

| Path | Responsibility |
|---|---|
| `src/components/` | Reusable cards, badges, risk-level indicators, form inputs, modals, tables, navigation bars, loading/error states |
| `src/pages/Login/` | User login page calling `authService.login` |
| `src/pages/Register/` | User registration page calling `authService.register` |
| `src/pages/Dashboard/` | Summary metrics, Recharts visualizations, and recent activity feed |
| `src/pages/EmailDetection/` | Email subject/body submission form and explainable result display |
| `src/pages/MessageDetection/` | Manual message input and `.txt` file upload form with explainable results |
| `src/pages/URLDetection/` | URL string submission form with static indicator explanation (note: warns users not to visit suspicious links) |
| `src/pages/History/` | Paginated, filterable analysis history table with detail view and delete action |
| `src/pages/Profile/` | Authenticated user profile view and `name` update form |
| `src/services/api.js` | Shared HTTP client configured with base API URL (`/api/v1`), Bearer JWT header attachment, and error parsing |
| `src/services/authService.js` | Register, login, `/auth/me`, and `/users/me` API wrappers |
| `src/services/detectionService.js` | Wrappers for email, message, message upload, and URL detection endpoints |
| `src/services/historyService.js` | Wrappers for history list/detail/delete and dashboard summary/recent endpoints |
| `src/context/AuthContext.jsx` | Global auth state (JWT session handling, current user profile, login/logout helpers) |
| `src/hooks/` | Reusable custom React hooks (e.g., auth access, pagination, debouncing) |
| `src/layouts/` | Shared authenticated app shell (sidebar/header) and public auth layout |
| `src/utils/` | Display formatters (UTC-to-local date formatting, risk-level styling helpers, validation helpers) |

---

## 3. Root Documentation Layout

```text
ScamShield-AI/
├── docs/
│   ├── architecture.md                 [Milestone 2 - Task 2.1]
│   ├── database-design.md              [Milestone 2 - Task 2.2]
│   ├── api-design.md                   [Milestone 2 - Task 2.3]
│   └── project-structure.md            [Milestone 2 - Task 2.4]
├── backend/
├── frontend/
├── .gitignore
└── README.md
```

---

## 4. Related Documentation

- [System Architecture](architecture.md)
- [Database Design](database-design.md)
- [API Endpoint Design](api-design.md)
- [Dataset Documentation](../backend/datasets/README.md)
