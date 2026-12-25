# ScamShield AI — API Endpoint Design

> **Status:** DESIGNED — NOT YET IMPLEMENTED (Milestone 2 Deliverable)  
> **Base Prefix:** `/api/v1` (except `GET /health` at root)  
> **Content Type:** `application/json` (except `POST /api/v1/detect/message/upload`, which accepts `multipart/form-data`)  
> **Authentication:** Bearer JWT (`Authorization: Bearer <access_token>`)

All 15 endpoints below are **DESIGNED — NOT YET IMPLEMENTED** and have **not** been tested yet. Implementation is scheduled for Milestone 6 (Backend Development).

---

## 1. Endpoint Overview

| # | Method | Path | Purpose | Auth Required | Status |
|---:|---|---|---|---|---|
| 1 | `POST` | `/api/v1/auth/register` | Register a new user account | No | DESIGNED — NOT YET IMPLEMENTED |
| 2 | `POST` | `/api/v1/auth/login` | Authenticate user and issue JWT | No | DESIGNED — NOT YET IMPLEMENTED |
| 3 | `GET` | `/api/v1/auth/me` | Return authenticated user summary | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 4 | `POST` | `/api/v1/detect/email` | Analyze email subject and body for phishing | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 5 | `POST` | `/api/v1/detect/message` | Analyze SMS/social-media message text | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 6 | `POST` | `/api/v1/detect/message/upload` | Analyze message text from uploaded file | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 7 | `POST` | `/api/v1/detect/url` | Analyze URL string statically (never visits URL) | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 8 | `GET` | `/api/v1/history` | List authenticated user's analysis history (paginated) | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 9 | `GET` | `/api/v1/history/{analysis_id}` | Fetch one user-scoped analysis record | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 10 | `DELETE` | `/api/v1/history/{analysis_id}` | Delete one user-scoped analysis record | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 11 | `GET` | `/api/v1/dashboard/summary` | Retrieve aggregated detection counts for user | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 12 | `GET` | `/api/v1/dashboard/recent` | Retrieve recent analyses for user dashboard | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 13 | `GET` | `/api/v1/users/me` | View authenticated user's profile | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 14 | `PATCH` | `/api/v1/users/me` | Update permitted profile fields for user | Yes (Bearer JWT) | DESIGNED — NOT YET IMPLEMENTED |
| 15 | `GET` | `/health` | Service health check | No | DESIGNED — NOT YET IMPLEMENTED |

---

## 2. Cross-Cutting Conventions

### 2.1 JWT Authentication Flow
1. User registers via `POST /api/v1/auth/register` (email normalized to trimmed lowercase; password hashed with Argon2).
2. User logs in via `POST /api/v1/auth/login` and receives a signed JWT (`access_token`) with `token_type: "bearer"`.
3. JWT payload contains `sub` (stringified `users._id`), `iat` (issued-at timestamp), and `exp` (expiration timestamp).
4. Client sends `Authorization: Bearer <access_token>` on all protected requests.
5. Backend validates signature, expiry, and user existence, returning `401 Unauthorized` if missing, malformed, expired, or invalid.
6. Client-supplied `user_id` values are never trusted; all scoped database operations use the authenticated `user_id` from the JWT.

### 2.2 Common Error Response Format
All error responses follow a predictable JSON structure (no raw stack traces or internal DB details):

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed.",
    "details": [
      {
        "field": "email",
        "issue": "value is not a valid email address"
      }
    ]
  }
}
```

| HTTP Status | Typical Error Code | When Used |
|---|---|---|
| `400 Bad Request` | `INVALID_INPUT` / `INVALID_FILE` | Malformed input, invalid `ObjectId`, unsupported file encoding/type |
| `401 Unauthorized` | `UNAUTHORIZED` | Missing/invalid/expired JWT, or wrong login credentials |
| `404 Not Found` | `NOT_FOUND` | Analysis record missing or owned by another user |
| `409 Conflict` | `EMAIL_ALREADY_EXISTS` | Registering with an already registered normalized email |
| `413 Payload Too Large` | `PAYLOAD_TOO_LARGE` | Uploaded file or request body exceeds configured limit |
| `422 Unprocessable Entity` | `VALIDATION_ERROR` | Pydantic schema validation failure |
| `500 Internal Server Error` | `INTERNAL_ERROR` | Unexpected server/database/model loading failure |
| `503 Service Unavailable` | `SERVICE_UNAVAILABLE` | Required ML artifact or database dependency unavailable |

### 2.3 Risk Score Ranges
All detection endpoints return an integer `risk_score` (`0–100`) and a derived `risk_level`:
- `0–29`: `"Low Risk"`
- `30–69`: `"Medium Risk"`
- `70–100`: `"High Risk"`

> **Note:** These are proposed application risk-score ranges, **not** validated probabilities or calibrated confidence scores.

### 2.4 File Upload Restrictions (`POST /api/v1/detect/message/upload`)
- **Allowed extension & MIME type:** `.txt` (`text/plain`). *(Restricting initially to UTF-8 plain text reduces parsing attack surface; `.csv`/`.pdf`/`.docx` require separate explicit security review before adding.)*
- **Maximum file size:** `1 MB` (1,048,576 bytes).
- **Encoding:** Valid UTF-8 text (reject binary payloads or null bytes with `400 Bad Request`).
- **Extracted text limit:** Must not be empty after trimming; maximum `10,000` characters.
- **Storage rule:** Process in memory (or securely delete temp buffer immediately); **never** execute or permanently store uploaded files on disk.

### 2.5 Pagination (`GET /api/v1/history`)
- `page` (integer, default `1`, min `1`).
- `limit` (integer, default `10`, min `1`, max `50`).
- Optional filter: `analysis_type` (`"email"`, `"message"`, or `"url"`).
- Results sorted newest-first (`created_at: -1`), backed by `{user_id: 1, created_at: -1}` index.

### 2.6 Request Size & Input Limits
- **Email:** `subject` max `500` chars; `body` max `50,000` chars (at least one of `subject` or `body` non-empty).
- **Message:** `message` min `1` char (trimmed), max `10,000` chars.
- **URL:** `url` min `1` char (trimmed), max `2,048` chars; parsed statically **without** visiting or resolving the URL.
- **Password:** min `8` chars, max `128` chars.
- **Name:** min `2` chars, max `100` chars (trimmed).

---

## 3. Authentication APIs

### 3.1 `POST /api/v1/auth/register` — DESIGNED
- **Purpose:** Create a new user account with normalized email and Argon2 password hash.
- **Auth Required:** No.
- **Validation Rules:**
  - `name`: required string, trimmed, 2–100 chars.
  - `email`: required valid email, normalized (`strip().lower()`), unique in `users`.
  - `password`: required string, 8–128 chars.
- **Request Body:**
```json
{
  "name": "Aarav Sharma",
  "email": "Aarav.Sharma@Example.com",
  "password": "StrongPassword123!"
}
```
- **Success Response (`201 Created`):**
```json
{
  "id": "676ba10f4c8e2a1b9d001122",
  "name": "Aarav Sharma",
  "email": "aarav.sharma@example.com",
  "created_at": "2026-12-25T07:00:00Z"
}
```
*(Never returns `password_hash`.)*
- **Error Responses:** `409 Conflict` (duplicate normalized email), `422 Unprocessable Entity` (validation failure), `500 Internal Server Error`.

---

### 3.2 `POST /api/v1/auth/login` — DESIGNED
- **Purpose:** Verify credentials against Argon2 hash and return a JWT access token.
- **Auth Required:** No.
- **Validation Rules:**
  - `email`: required valid email, normalized before lookup.
  - `password`: required non-empty string (max 128 chars).
- **Request Body:**
```json
{
  "email": "aarav.sharma@example.com",
  "password": "StrongPassword123!"
}
```
- **Success Response (`200 OK`):**
```json
{
  "access_token": "<signed_jwt_token>",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "676ba10f4c8e2a1b9d001122",
    "name": "Aarav Sharma",
    "email": "aarav.sharma@example.com"
  }
}
```
- **Error Responses:** `401 Unauthorized` (generic invalid email or password message), `422 Unprocessable Entity`, `500 Internal Server Error`.

---

### 3.3 `GET /api/v1/auth/me` — DESIGNED
- **Purpose:** Verify active JWT session and return the authenticated user's identity summary.
- **Auth Required:** Yes (Bearer JWT).
- **Request Parameters:** None.
- **Validation Rules:** Valid, unexpired Bearer JWT referencing an existing user in `users`.
- **Success Response (`200 OK`):**
```json
{
  "id": "676ba10f4c8e2a1b9d001122",
  "name": "Aarav Sharma",
  "email": "aarav.sharma@example.com",
  "created_at": "2026-12-25T07:00:00Z"
}
```
- **Error Responses:** `401 Unauthorized`, `500 Internal Server Error`.

---

## 4. Detection APIs

All detection endpoints persist the completed result in `scamshield_ai.analysis_history` scoped to the authenticated `user_id` before returning.

### 4.1 `POST /api/v1/detect/email` — DESIGNED
- **Purpose:** Classify submitted email content using the independent email phishing ML pipeline.
- **Auth Required:** Yes (Bearer JWT).
- **Validation Rules:**
  - `subject`: optional string, max `500` chars.
  - `body`: required string (or at least one of `subject`/`body` non-empty after trimming), max `50,000` chars.
- **Request Body:**
```json
{
  "subject": "Urgent: Verify your account",
  "body": "Click immediately to avoid suspension of your account."
}
```
- **Success Response (`200 OK`):**
```json
{
  "id": "676ba24a4c8e2a1b9d004401",
  "analysis_type": "email",
  "prediction": "phishing",
  "risk_score": 84,
  "risk_level": "High Risk",
  "explanation": "High-urgency language and account-suspension phrasing strongly align with phishing email indicators.",
  "created_at": "2026-12-25T07:05:12Z"
}
```
- **Error Responses:** `400 Bad Request` (both subject and body empty), `401 Unauthorized`, `413 Payload Too Large`, `422 Unprocessable Entity`, `503 Service Unavailable` (ML artifact unavailable), `500 Internal Server Error`.

---

### 4.2 `POST /api/v1/detect/message` — DESIGNED
- **Purpose:** Classify manually submitted SMS, WhatsApp, Instagram, or Facebook message text.
- **Auth Required:** Yes (Bearer JWT).
- **Validation Rules:**
  - `message`: required string, trimmed non-empty, max `10,000` chars.
- **Request Body:**
```json
{
  "message": "CONGRATS! You won a free voucher. Reply CLAIM now."
}
```
- **Success Response (`200 OK`):**
```json
{
  "id": "676ba29b4c8e2a1b9d004402",
  "analysis_type": "message",
  "prediction": "spam",
  "risk_score": 76,
  "risk_level": "High Risk",
  "explanation": "Prize-claim wording, uppercase urgency cues, and promotional trigger terms match spam message patterns.",
  "created_at": "2026-12-25T07:06:40Z"
}
```
- **Error Responses:** `401 Unauthorized`, `413 Payload Too Large`, `422 Unprocessable Entity`, `503 Service Unavailable`, `500 Internal Server Error`.

---

### 4.3 `POST /api/v1/detect/message/upload` — DESIGNED
- **Purpose:** Extract message text from an uploaded file and classify it with the scam message ML pipeline.
- **Auth Required:** Yes (Bearer JWT).
- **Request (`multipart/form-data`):**
  - `file`: required uploaded `.txt` file (`text/plain`).
- **Validation Rules:** See [Section 2.4](#24-file-upload-restrictions-post-apiv1detectmessageupload) (`.txt` only, max `1 MB`, valid UTF-8, no null bytes, non-empty extracted text max `10,000` chars).
- **Success Response (`200 OK`):**
```json
{
  "id": "676ba2df4c8e2a1b9d004409",
  "analysis_type": "message",
  "prediction": "spam",
  "risk_score": 79,
  "risk_level": "High Risk",
  "explanation": "Uploaded message text contains urgent reward-claim phrasing consistent with scam/spam indicators.",
  "created_at": "2026-12-25T07:07:15Z"
}
```
- **Error Responses:** `400 Bad Request` (unsupported extension/MIME, invalid UTF-8, empty text), `401 Unauthorized`, `413 Payload Too Large` (>1 MB), `422 Unprocessable Entity` (missing `file`), `503 Service Unavailable`, `500 Internal Server Error`.

---

### 4.4 `POST /api/v1/detect/url` — DESIGNED
- **Purpose:** Analyze a submitted URL using static parsing and reproducible URL features only. **Never opens, visits, or performs DNS/HTTP requests to the URL.**
- **Auth Required:** Yes (Bearer JWT).
- **Validation Rules:**
  - `url`: required string, trimmed non-empty, max `2,048` chars, syntactically valid URL structure with `http` or `https` scheme (or explicitly normalized without network calls). Reject non-URL control characters/whitespace.
- **Request Body:**
```json
{
  "url": "http://198.51.100.42/login/verify?account=update"
}
```
- **Success Response (`200 OK`):**
```json
{
  "id": "676ba3104c8e2a1b9d004403",
  "analysis_type": "url",
  "prediction": "phishing",
  "risk_score": 88,
  "risk_level": "High Risk",
  "explanation": "Static analysis detected an IP-based host, non-HTTPS scheme, and login/verification path keywords without visiting the URL.",
  "created_at": "2026-12-25T07:08:19Z"
}
```
- **Error Responses:** `400 Bad Request` (malformed URL syntax), `401 Unauthorized`, `413 Payload Too Large`, `422 Unprocessable Entity`, `503 Service Unavailable`, `500 Internal Server Error`.

---

## 5. History APIs

### 5.1 `GET /api/v1/history` — DESIGNED
- **Purpose:** Return paginated analysis history belonging **only** to the authenticated user.
- **Auth Required:** Yes (Bearer JWT).
- **Query Parameters:**
  - `page` (int, default `1`, min `1`).
  - `limit` (int, default `10`, min `1`, max `50`).
  - `analysis_type` (optional enum: `"email"`, `"message"`, `"url"`).
- **Validation Rules:** Reject invalid `analysis_type` values or out-of-range pagination values with `422`.
- **Success Response (`200 OK`):**
```json
{
  "items": [
    {
      "id": "676ba3104c8e2a1b9d004403",
      "analysis_type": "url",
      "submitted_content": "http://198.51.100.42/login/verify?account=update",
      "prediction": "phishing",
      "risk_score": 88,
      "risk_level": "High Risk",
      "explanation": "Static analysis detected an IP-based host, non-HTTPS scheme, and login/verification path keywords without visiting the URL.",
      "created_at": "2026-12-25T07:08:19Z"
    }
  ],
  "page": 1,
  "limit": 10,
  "total": 1,
  "total_pages": 1
}
```
- **Error Responses:** `401 Unauthorized`, `422 Unprocessable Entity`, `500 Internal Server Error`.

---

### 5.2 `GET /api/v1/history/{analysis_id}` — DESIGNED
- **Purpose:** Retrieve full details of a single analysis record owned by the authenticated user.
- **Auth Required:** Yes (Bearer JWT).
- **Path Parameters:** `analysis_id` (valid 24-hex MongoDB `ObjectId` string).
- **Validation Rules:** Query filters by both `_id` and authenticated `user_id`. Return `404` if not found or owned by another user.
- **Success Response (`200 OK`):**
```json
{
  "id": "676ba3104c8e2a1b9d004403",
  "analysis_type": "url",
  "submitted_content": "http://198.51.100.42/login/verify?account=update",
  "prediction": "phishing",
  "risk_score": 88,
  "risk_level": "High Risk",
  "explanation": "Static analysis detected an IP-based host, non-HTTPS scheme, and login/verification path keywords without visiting the URL.",
  "created_at": "2026-12-25T07:08:19Z"
}
```
- **Error Responses:** `400 Bad Request` (invalid `ObjectId` format), `401 Unauthorized`, `404 Not Found`, `500 Internal Server Error`.

---

### 5.3 `DELETE /api/v1/history/{analysis_id}` — DESIGNED
- **Purpose:** Permanently delete a single analysis record owned by the authenticated user.
- **Auth Required:** Yes (Bearer JWT).
- **Path Parameters:** `analysis_id` (valid 24-hex MongoDB `ObjectId` string).
- **Validation Rules:** Atomic `delete_one({"_id": oid, "user_id": current_user_id})`. Return `404` if `deleted_count == 0`.
- **Success Response (`200 OK`):**
```json
{
  "message": "Analysis record deleted successfully.",
  "deleted_id": "676ba3104c8e2a1b9d004403"
}
```
- **Error Responses:** `400 Bad Request` (invalid `ObjectId`), `401 Unauthorized`, `404 Not Found`, `500 Internal Server Error`.

---

## 6. Dashboard APIs

### 6.1 `GET /api/v1/dashboard/summary` — DESIGNED
- **Purpose:** Return user-scoped aggregate statistics for dashboard cards and Recharts visualizations.
- **Auth Required:** Yes (Bearer JWT).
- **Request Parameters:** None.
- **Validation Rules:** Aggregations must match `{"user_id": current_user_id}` first.
- **Success Response (`200 OK`):**
```json
{
  "total_analyses": 12,
  "by_type": {
    "email": 4,
    "message": 5,
    "url": 3
  },
  "by_risk_level": {
    "low": 5,
    "medium": 3,
    "high": 4
  },
  "flagged_count": 7,
  "legitimate_count": 5
}
```
- **Error Responses:** `401 Unauthorized`, `500 Internal Server Error`.

---

### 6.2 `GET /api/v1/dashboard/recent` — DESIGNED
- **Purpose:** Return the authenticated user's most recent analysis records for dashboard activity feed.
- **Auth Required:** Yes (Bearer JWT).
- **Query Parameters:** `limit` (optional int, default `5`, min `1`, max `20`).
- **Validation Rules:** Scoped to authenticated `user_id`, sorted `created_at: -1`.
- **Success Response (`200 OK`):**
```json
{
  "items": [
    {
      "id": "676ba3104c8e2a1b9d004403",
      "analysis_type": "url",
      "prediction": "phishing",
      "risk_score": 88,
      "risk_level": "High Risk",
      "created_at": "2026-12-25T07:08:19Z"
    }
  ]
}
```
- **Error Responses:** `401 Unauthorized`, `422 Unprocessable Entity`, `500 Internal Server Error`.

---

## 7. Profile APIs

### 7.1 `GET /api/v1/users/me` — DESIGNED
- **Purpose:** Retrieve the authenticated user's full profile view (excluding `password_hash`).
- **Auth Required:** Yes (Bearer JWT).
- **Request Parameters:** None.
- **Validation Rules:** Authenticated user loaded from MongoDB with projection excluding `password_hash`.
- **Success Response (`200 OK`):**
```json
{
  "id": "676ba10f4c8e2a1b9d001122",
  "name": "Aarav Sharma",
  "email": "aarav.sharma@example.com",
  "created_at": "2026-12-25T07:00:00Z"
}
```
- **Error Responses:** `401 Unauthorized`, `500 Internal Server Error`.

---

### 7.2 `PATCH /api/v1/users/me` — DESIGNED
- **Purpose:** Update permitted profile fields for the authenticated user.
- **Auth Required:** Yes (Bearer JWT).
- **Validation Rules:**
  - Initially permits updating `name` only (trimmed, 2–100 chars).
  - Disallow updating `_id`, `created_at`, or `password_hash` via this endpoint. *(Password change or email change workflows are deferred unless explicitly added later.)*
- **Request Body:**
```json
{
  "name": "Aarav D. Sharma"
}
```
- **Success Response (`200 OK`):**
```json
{
  "id": "676ba10f4c8e2a1b9d001122",
  "name": "Aarav D. Sharma",
  "email": "aarav.sharma@example.com",
  "created_at": "2026-12-25T07:00:00Z"
}
```
- **Error Responses:** `401 Unauthorized`, `422 Unprocessable Entity`, `500 Internal Server Error`.

---

## 8. Health API

### 8.1 `GET /health` — DESIGNED
- **Purpose:** Lightweight liveness check for local verification and deployment monitoring.
- **Auth Required:** No.
- **Request Parameters:** None.
- **Validation Rules:** None. Must not expose secrets, database URIs, or stack traces.
- **Success Response (`200 OK`):**
```json
{
  "status": "ok",
  "service": "scamshield-ai-backend"
}
```
- **Error Responses:** `503 Service Unavailable` (if future readiness probe fails).

---

## 9. Related Documentation

- [System Architecture](architecture.md)
- [Database Design](database-design.md)
- [Project Folder Structure](project-structure.md)
