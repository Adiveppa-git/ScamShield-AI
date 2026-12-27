# ScamShield AI — Backend API

FastAPI backend application for **ScamShield AI – Multi-Channel Cyber Fraud Detection and Investigation Platform**.

> **Current Implementation Scope:** **Milestone 6 COMPLETE (Tasks 6.1–6.5)** + **Milestone 8, Tasks 8.1–8.3** — FastAPI application shell, environment config, CORS, error handling, `GET /health`, async PyMongo MongoDB integration, `GET /health/database`, Argon2id/JWT `/api/v1/auth/*`, startup-loaded ML detection APIs `/api/v1/detect/{email,message,url}`, explainable risk scoring & recommendations, user-isolated analysis history APIs `/api/v1/history` (now persisting optional `model_name` for consistent reload display), and exact server-side aggregated dashboard endpoints `/api/v1/dashboard/{summary,recent}`.

---

## 1. Architecture Overview

```text
backend/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI factory, lifespan (MongoDB), CORS, error handlers, health checks
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py        # Pydantic Settings env configuration
│   │   └── security.py      # Argon2id password hashing & strict JWT utilities (Task 6.3)
│   ├── api/
│   │   ├── __init__.py
│   │   ├── dependencies.py  # Reusable Bearer JWT & active-user dependencies (Task 6.3)
│   │   ├── endpoints/       # Reserved for Tasks 6.4–6.5 endpoint modules
│   │   └── v1/
│   │       ├── __init__.py  # api_v1_router mounted at /api/v1
│   │       ├── auth.py      # /api/v1/auth/{register,login,me} router (Task 6.3)
│   │       ├── dashboard.py # /api/v1/dashboard/{summary,recent} router (Task 8.1)
│   │       ├── detection.py # /api/v1/detect/{email,message,url} router (Tasks 6.4–6.5)
│   │       └── history.py   # /api/v1/history & /{analysis_id} router (Task 6.5)
│   ├── database/
│   │   ├── __init__.py
│   │   └── mongodb.py       # Async PyMongo client, ping, collection & index init (Task 6.2)
│   ├── models/              # Reserved for future ODM/model helpers
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── auth.py          # UserRegister, UserLogin, UserResponse, TokenResponse (Task 6.3)
│   │   ├── dashboard.py     # DashboardSummaryResponse & DashboardRecentResponse (Task 8.1)
│   │   ├── detection.py     # Email/Message/URL request & DetectionResponse schemas (Tasks 6.4–6.5)
│   │   └── history.py       # AnalysisHistoryItem & PaginatedHistoryResponse (Task 6.5)
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth_service.py         # Async register/login/current-user MongoDB logic (Task 6.3)
│   │   ├── dashboard_service.py    # Exact MongoDB $facet summary & recent query service (Task 8.1)
│   │   ├── detection_service.py    # Independent email/message/URL inference & risk integration (Tasks 6.4–6.5)
│   │   ├── history_service.py      # Privacy-minimal user-scoped MongoDB history service (Task 6.5)
│   │   ├── model_loader.py         # One-time startup loader for M5 models & preprocessors (Task 6.4)
│   │   └── risk_scoring_service.py # Explainable 0–100 risk scoring & safety recommendations (Task 6.5)
│   ├── ml/                  # Completed Milestones 4–5 pipelines & saved models
│   ├── utils/
│   └── tests/
├── datasets/                # Raw & processed datasets (Milestones 3–4)
├── tests/
│   ├── test_auth.py                         # Task 6.3 unit + optional live MongoDB auth tests
│   ├── test_dashboard.py                    # Task 8.1 dashboard aggregation & isolation tests
│   ├── test_database.py                     # Task 6.2 unit + optional live MongoDB integration tests
│   ├── test_detection.py                    # Task 6.4 model loading, inference & API tests
│   ├── test_risk_and_history.py             # Task 6.5 risk scoring, explanations & history isolation tests
│   └── test_whatsapp_task_scam_regression.py # Phase A WhatsApp task-scam regression tests
├── venv/                    # Python 3.10.11 virtual environment (gitignored)
├── .env.example             # Safe placeholder env configuration
└── requirements.txt
```

---

## 2. Environment Setup (Windows PowerShell)

From `backend/`:

```powershell
# Activate existing Python 3.10.11 virtual environment
.\venv\Scripts\Activate.ps1

# Optional: copy safe example env file (never commit .env)
Copy-Item .env.example .env
```

---

## 3. Dependency Installation

Dependencies are already installed in `backend/venv/`. On a fresh environment:

```powershell
pip install -r requirements.txt
```

---

## 4. MongoDB Setup (Task 6.2)

ScamShield AI uses the official asynchronous PyMongo driver (`pymongo==4.18.3`, `from pymongo import AsyncMongoClient`).

### Prerequisites
- Either a running **local MongoDB** server (`mongodb://localhost:27017/`) or a **MongoDB Atlas** cluster (`mongodb+srv://...`).
- Driver already installed in `backend/venv/` (`pymongo==4.18.3`).

### Environment Variables

Configure these values in `backend/.env` (copy from `.env.example`; never commit `.env` or real credentials):

```env
MONGODB_URL=mongodb://localhost:27017/
MONGODB_DATABASE=scamshield_ai
MONGODB_SERVER_SELECTION_TIMEOUT_MS=5000
```

- **Local MongoDB:** `MONGODB_URL=mongodb://localhost:27017/`
- **MongoDB Atlas:** `MONGODB_URL=mongodb+srv://<username>:<password>@<cluster-url>/?retryWrites=true&w=majority`

If `MONGODB_URL` is missing or unreachable, FastAPI startup fails clearly without logging credentials or connection strings.

*(Note: `docs/database-design.md` previously referenced `MONGODB_URI` / `MONGODB_DB_NAME` as Milestone 2 placeholders; the implemented variable names are `MONGODB_URL` and `MONGODB_DATABASE`.)*

### Database, Collections, and Indexes

Created safely and idempotently on FastAPI startup inside database **`scamshield_ai`**:

| Collection | Indexes Created |
|---|---|
| `users` | `uq_users_email` (`email` ASC, `unique=True`), `idx_users_created_at` (`created_at` ASC) |
| `analysis_history` | `idx_history_user_id` (`user_id` ASC), `idx_history_created_at_desc` (`created_at` DESC), `idx_history_user_created_desc` (`user_id` ASC, `created_at` DESC) |

### Running Tests

From `backend/`:

```powershell
# Unit tests only (no live MongoDB required)
.\venv\Scripts\python.exe -m unittest tests/test_database.py -v

# Unit + live MongoDB integration tests
$env:MONGODB_URL="mongodb://localhost:27017/"
$env:MONGODB_DATABASE="scamshield_ai"
$env:RUN_LIVE_MONGO_TESTS="1"
.\venv\Scripts\python.exe -m unittest tests/test_database.py -v
```

---

## 5. Authentication & JWT (Task 6.3)

ScamShield AI uses **Argon2id** (`pwdlib[argon2]==0.3.1`) for password hashing and **PyJWT** (`PyJWT[crypto]==2.15.1`) for signed Bearer access tokens.

### Configuration (`backend/.env` — never commit)

```env
JWT_SECRET_KEY=<strong-random-secret-min-32-chars>
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
```

Generate a strong local secret with:

```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

- `JWT_ALGORITHM` is allowlisted (`HS256`, `HS384`, `HS512`); tokens carrying `alg: "none"` or mismatched header algorithms are rejected.
- Weak secrets (`< 32` chars) or placeholder markers fail validation clearly; production (`APP_ENV=production`) requires `JWT_SECRET_KEY`.
- Passwords are never stored in plaintext or returned by any API schema.

### Password Hashing
- Uses `Argon2Hasher` (`$argon2id$...`) via `pwdlib[argon2]`.
- Enforces password length `8–128` characters without null bytes or whitespace-only values.
- Login uses a dummy Argon2 verification on unknown emails to reduce timing side-channels and returns a generic `401` message.

### Authentication Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | Public | Register a new account (`201 Created`, `409 Conflict` on duplicate email) |
| `POST` | `/api/v1/auth/login` | Public | Authenticate credentials and issue Bearer JWT (`200 OK`, `401 Unauthorized` on failure) |
| `GET` | `/api/v1/auth/me` | Bearer JWT | Return authenticated active user profile (`200 OK`, `401` invalid/missing, `403` inactive) |

#### Example Register Request & Response (`201 Created`)
```json
{
  "name": "Test User",
  "email": "test@example.com",
  "password": "A-strong-password"
}
```
```json
{
  "id": "676ba10f4c8e2a1b9d001122",
  "name": "Test User",
  "email": "test@example.com",
  "is_active": true,
  "created_at": "2026-12-26T05:30:00Z",
  "updated_at": "2026-12-26T05:30:00Z"
}
```

#### Example Login Response (`200 OK`)
```json
{
  "access_token": "<signed-jwt-token>",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "676ba10f4c8e2a1b9d001122",
    "name": "Test User",
    "email": "test@example.com",
    "is_active": true,
    "created_at": "2026-12-26T05:30:00Z",
    "updated_at": "2026-12-26T05:30:00Z"
  }
}
```

### Testing in Swagger UI
1. Open `http://127.0.0.1:8000/docs`.
2. Execute `POST /api/v1/auth/register` with a test account.
3. Execute `POST /api/v1/auth/login` and copy `access_token`.
4. Click **Authorize** (top right), paste `<access_token>` into **BearerAuth**, and click **Authorize**.
5. Execute `GET /api/v1/auth/me` to verify authenticated access.

### Running Auth & Database Tests

```powershell
# Unit tests only (no live MongoDB required)
.\venv\Scripts\python.exe -m unittest tests/test_database.py tests/test_auth.py -v

# Unit + live MongoDB integration tests (synthetic records auto-cleaned)
$env:RUN_LIVE_MONGO_TESTS="1"
.\venv\Scripts\python.exe -m unittest tests/test_database.py tests/test_auth.py -v
```

---

## 6. ML Detection APIs (Task 6.4)

All three finalized Milestone 5 models, both fitted TF-IDF vectorizers, and the 16-feature static URL schema are loaded **once at FastAPI startup** by `app/services/model_loader.py` (paths resolved relative to `backend/`) and reused safely across requests with thread-safe locking. No models are retrained or refitted, and raw user inputs are never logged.

### Protected Endpoints (Bearer JWT Required)

| Method | Path | Model & Preprocessing | Labels (`0` / `1`) |
|---|---|---|---|
| `POST` | `/api/v1/detect/email` | `LogisticRegression` + `email_vectorizer.joblib` (`20,000` sparse features) | `legitimate` / `phishing` |
| `POST` | `/api/v1/detect/message` | `MultinomialNB` + `message_vectorizer.joblib` (`9,502` sparse features) | `legitimate` / `scam` |
| `POST` | `/api/v1/detect/url` | `RandomForestClassifier` + `extract_static_url_features()` (`16` static features) | `legitimate` / `phishing` |

All endpoints reject missing/invalid/expired tokens (`401 Unauthorized`) and inactive accounts (`403 Forbidden`).

### Example Requests & Responses

#### `POST /api/v1/detect/email`
```json
{
  "subject": "URGENT: Verify your account",
  "body": "Your account will be suspended today. Confirm your password at http://198.51.100.42/login/verify"
}
```
```json
{
  "detection_type": "email",
  "prediction": "phishing",
  "predicted_class": 1,
  "confidence": 0.869416,
  "probabilities": { "legitimate": 0.130584, "phishing": 0.869416 },
  "suspicious_indicators": [
    "Uses urgency or deadline-pressure phrasing.",
    "References credentials, account verification, or sensitive personal/financial information.",
    "Mentions account suspension, locking, deactivation, or unauthorized activity.",
    "Contains an embedded link using a raw IP address instead of a domain name.",
    "Contains an unencrypted HTTP link.",
    "Contains an embedded link with account/login/verification keywords."
  ],
  "model_name": "LogisticRegression (email_phishing_detection)",
  "channel": null,
  "limitations_note": "Model trained on the CEAS_08 (2008) corpus; confidence is a model output, not a guarantee."
}
```

#### `POST /api/v1/detect/message`
```json
{
  "text": "FREE PRIZE!! Win £1000 cash now, call 08001234567 to CLAIM!",
  "channel": "SMS"
}
```
*(Optional `channel` accepts `SMS`, `WhatsApp`, `Instagram`, `Facebook`, or `Other` as metadata only — it does not alter the trained model's feature vector.)*

#### `POST /api/v1/detect/url`
```json
{
  "url": "http://198.51.100.42/login/verify?account=update"
}
```

### Safe URL Analysis & Known Model Limitations
- **Zero network activity:** URLs are parsed locally with Python's standard library (`urllib.parse.urlsplit` and `ipaddress`). The backend never opens, visits, fetches, or resolves submitted URLs.
- **Confidence disclaimer:** `confidence` and `probabilities` are statistical model outputs, not certainty guarantees.
- **Email limitation:** Trained on the `CEAS_08` (2008) benchmark corpus.
- **Message limitation:** Held-out test spam recall was **`85.86%`** on English SMS data; social-media scams may differ.
- **URL limitation:** In `PhiUSIIL`, legitimate training URLs were predominantly root-level `https://www.<domain>` homepages without paths or query parameters, so legitimate deep links may produce false phishing predictions.

### Running Full Backend Test Suite

From `backend/`:

```powershell
# Unit & API tests (no live MongoDB required)
.\venv\Scripts\python.exe -m unittest tests/test_database.py tests/test_auth.py tests/test_detection.py tests/test_risk_and_history.py tests/test_whatsapp_task_scam_regression.py tests/test_dashboard.py -v

# Full suite including live MongoDB integration tests (44 tests, auto-cleans synthetic records)
$env:RUN_LIVE_MONGO_TESTS="1"
.\venv\Scripts\python.exe -m unittest tests/test_database.py tests/test_auth.py tests/test_detection.py tests/test_risk_and_history.py tests/test_whatsapp_task_scam_regression.py tests/test_dashboard.py -v
```

---

## 7. Risk Scoring, Explanations & Analysis History (Task 6.5)

### Risk Scoring Methodology (Updated — Phase A)
`app/services/risk_scoring_service.py` computes an explainable integer `risk_score` (`0–100`) **strictly separate** from `model_confidence` (it does **not** multiply confidence by `100`) and deduplicates indicators to prevent double-counting:

- **Flagged (`phishing` / `scam`):** Base `30` + `round(model_confidence * 34)` + grounded indicator score (high-severity `+12`, standard `+6`, plus multi-indicator corroboration bonus up to `+12`, capped at `36`).
- **Legitimate:** `round((1 - model_confidence) * 24)` + grounded indicator score (capped at `50`), hard-capped at **`59`** so legitimate ML predictions are never escalated to High risk without cause.
- **Phase A message/email indicators added:** Requests for bank/financial account details (removed from general payment regex to prevent double-counting), personal identity information (name/phone/address/Aadhaar/PAN), unusually high daily/weekly/guaranteed earnings (`₹`/`Rs.`/`INR`/`$`/`£`/`€`), and social-media task-based promotional scams.
- **Cautious recommendations:** Low-risk responses never claim *"No strong indicators were detected"* when any rule indicator fired or `model_confidence < 0.70`.
- **Thresholds (matching `docs/architecture.md`):**
  - `0–29`: **`Low`**
  - `30–69`: **`Medium`**
  - `70–100`: **`High`**

Every detection response includes `model_confidence`, `risk_score`, `risk_level`, `reasons` (distinguishing ML prediction from rule-based indicators), `suspicious_indicators`, `explanation`, `recommended_action`, `limitations_note`, and `analysis_id` (plus backward-compatible `confidence`).

### Privacy-Minimal History Storage
Completed detections are persisted in `scamshield_ai.analysis_history` scoped to the authenticated `user_id` (`ObjectId`), with UTC timestamps. Raw email bodies, raw message text, and URL query strings/tokens are **not** stored; only privacy-minimal `input_summary` metadata is saved (e.g., `"Message (SMS, 59 chars)"`, `"URL (http://198.51.100.42)"`).

### History Endpoints (Bearer JWT Required)

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/history` | Paginated user-scoped history (`page`, `limit` `1–50`, optional `detection_type`), sorted newest-first |
| `GET` | `/api/v1/history/{analysis_id}` | Fetch one record owned by the authenticated user (`400` invalid ObjectId, `404` missing or other user's record) |

#### Example `GET /api/v1/history?page=1&limit=2` Response
```json
{
  "items": [
    {
      "id": "6b2f52934ead9552d0a85d46",
      "detection_type": "url",
      "prediction": "phishing",
      "model_confidence": 1.0,
      "risk_score": 96,
      "risk_level": "High",
      "suspicious_indicators": [
        "Uses unencrypted HTTP instead of HTTPS.",
        "Uses an IP address directly as the hostname.",
        "Contains suspicious path/query keywords (e.g., login, verify, account, update) or extra '//'.",
        "High number of digits in the URL (10)."
      ],
      "reasons": [
        "ML model classified this URL as 'phishing' (model confidence: 100.0%).",
        "Uses unencrypted HTTP instead of HTTPS.",
        "Uses an IP address directly as the hostname.",
        "Contains suspicious path/query keywords (e.g., login, verify, account, update) or extra '//'.",
        "High number of digits in the URL (10)."
      ],
      "explanation": "Risk assessed as High (96/100). The ML model predicted 'phishing' (confidence 100.0%), supported by 4 rule-based suspicious indicator(s). Automated results are not a guarantee.",
      "recommended_action": "Do not open the link or enter credentials on this website. Navigate directly to the official domain by typing it yourself or using a trusted bookmark.",
      "input_summary": "URL (http://198.51.100.42)",
      "channel": null,
      "limitations_note": "Analyzed statically with zero network requests. Known dataset bias: legitimate training URLs were predominantly root-level HTTPS homepages without paths or query parameters, so legitimate deep URLs may trigger false phishing predictions.",
      "created_at": "2026-12-26T05:37:23.566000"
    }
  ],
  "page": 1,
  "limit": 2,
  "total": 3,
  "total_pages": 2
}
```

---

## 8. Running the Server

From `backend/` (ensure `MONGODB_URL` and `JWT_SECRET_KEY` are set in `.env` or your shell environment):

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify health endpoints:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/health/database
```

---

## 9. Available Endpoints (Milestone 6 + Task 8.1 Dashboard APIs — 12 Routes)

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Returns HTTP `200` liveness response (independent of MongoDB, auth, and ML models) |
| `GET` | `/health/database` | Pings MongoDB; returns HTTP `200` when connected or HTTP `503` when unavailable |
| `POST` | `/api/v1/auth/register` | Creates a new user account with normalized email and Argon2id hash |
| `POST` | `/api/v1/auth/login` | Verifies credentials and returns a Bearer JWT access token |
| `GET` | `/api/v1/auth/me` | Returns authenticated active user profile (Bearer JWT required) |
| `POST` | `/api/v1/detect/email` | Classifies email, scores risk, explains, and persists history (Bearer JWT required) |
| `POST` | `/api/v1/detect/message` | Classifies message, scores risk, explains, and persists history (Bearer JWT required) |
| `POST` | `/api/v1/detect/url` | Statically classifies URL, scores risk, explains, and persists history (Bearer JWT required) |
| `GET` | `/api/v1/history` | Lists paginated history owned by the authenticated user (Bearer JWT required) |
| `GET` | `/api/v1/history/{analysis_id}` | Returns one analysis record owned by the authenticated user (Bearer JWT required) |
| `GET` | `/api/v1/dashboard/summary` | Returns exact MongoDB `$facet` totals by channel, risk level, and prediction for the authenticated user (Bearer JWT required) |
| `GET` | `/api/v1/dashboard/recent` | Returns the authenticated user's newest analysis records (`limit` default `5`, range `1–20`; Bearer JWT required) |
| `GET` | `/docs` | Interactive Swagger UI API documentation |
| `GET` | `/openapi.json` | Generated OpenAPI JSON schema (no secrets or credentials exposed) |

### Example `GET /health` Response

```json
{
  "status": "healthy",
  "application": "ScamShield AI",
  "version": "0.1.0"
}
```

### Example `GET /health/database` Responses

Connected (`200 OK`):

```json
{
  "status": "healthy",
  "database": "connected"
}
```

Unavailable (`503 Service Unavailable`):

```json
{
  "status": "unavailable",
  "database": "disconnected",
  "message": "Database connection is unavailable."
}
```

### Error Response Envelope

HTTP, request validation (`422`), and unexpected internal errors (`500`) return a consistent JSON structure without exposing stack traces, credentials, or internal filesystem paths:

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Not Found",
    "details": []
  }
}
```

---

## 10. Next Steps (Not Yet Implemented)

- **Milestone 9:** Dedicated end-to-end testing, security hardening audit, and interactive browser verification.
- **Optional Future Backend Endpoints (per `docs/api-design.md`):** File upload (`POST /api/v1/detect/message/upload`), history delete (`DELETE /api/v1/history/{analysis_id}`), and profile update (`PATCH /api/v1/users/me`).
