# ScamShield AI — Frontend

React + Vite + Tailwind CSS v4 frontend for **ScamShield AI – Multi-Channel Cyber Fraud Detection and Investigation Platform**.

> **Current Implementation Scope:** **Milestone 7 (Tasks 7.1–7.5)** + **Milestone 8 (Tasks 8.1–8.3 Completed)** — React/Vite/Tailwind v4 design system (active **Emerald Security White** theme; dark theme preserved in `src/themes/emerald-dark.css`), centralized Axios API layer, full JWT authentication (`Register`, `Login`, `/auth/me`, route guards, logout), live **Security Dashboard** powered by server-side MongoDB aggregation (`GET /api/v1/dashboard/summary` & `/recent`) with **Detection Outcome**, **Risk Distribution**, and **Detection Type** charts, **Email, Message & URL Detection Modules** with strict ObjectId navigation validation, **Results** (live handoff + direct-URL reload with persisted `model_name`), **Analysis History** (server-side pagination & filtering + current-page search), and read-only **Profile** page.

---

## 1. Tech Stack

- **React 19** (`19.3.1`) & **React DOM**
- **Vite 8** (`8.4.6`)
- **Tailwind CSS v4** (`4.3.5` with `@tailwindcss/vite`)
- **React Router DOM** (`7.18.8`)
- **Axios** (`1.23.0`)
- **Lucide React** (`1.96.0`)
- **Oxlint** (`1.99.0`)

---

## 2. Installation

From `frontend/`:

```powershell
npm install
```

---

## 3. Environment Configuration

Copy the safe example file to `.env` if you need to override the backend API target:

```powershell
Copy-Item .env.example .env
```

Variables in `.env.example`:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_API_PREFIX=/api/v1
```

- No JWT tokens or secrets are ever hardcoded or stored in `.env`.
- The centralized Axios client reads `Authorization: Bearer <token>` dynamically from browser storage after login (Task 7.2).

---

## 4. Development & Build Commands

From `frontend/`:

```powershell
# Start local development server (http://127.0.0.1:5173/)
npm run dev

# Lint JavaScript / JSX with Oxlint
npm run lint

# Build production bundle into dist/
npm run build

# Preview production build locally
npm run preview
```

---

## 5. Folder Structure

```text
frontend/src/
├── assets/                   # Static images & SVGs
├── components/
│   ├── common/               # Button, Card, Input, PasswordInput, Badge, LoadingState, ErrorState, EmptyState, PagePlaceholder, RouteGuards
│   ├── dashboard/            # DashboardSkeleton, StatCard
│   ├── detection/            # DetectionPageHeader, DetectionResultCard
│   └── layout/               # Sidebar, Topbar
├── context/                  # authContextObject.js, AuthContext.jsx
├── hooks/                    # useAuth.js
├── layouts/                  # AppLayout.jsx, AuthLayout.jsx
├── pages/
│   ├── Dashboard/            # /dashboard
│   ├── EmailDetection/       # /detect/email
│   ├── MessageDetection/     # /detect/message
│   ├── URLDetection/         # /detect/url
│   ├── Results/              # /results/:analysisId
│   ├── History/              # /history
│   ├── Profile/              # /profile
│   ├── Login/                # /login
│   ├── Register/             # /register
│   └── NotFoundPage.jsx      # 404 fallback
├── services/                 # apiConfig.js, apiClient.js, authService.js, dashboardService.js, detectionService.js, historyService.js
├── utils/                    # constants.js, dashboardStats.js, detectionValidation.js, historyHelpers.js, tokenStorage.js, validation.js
├── App.jsx                   # BrowserRouter & route table
├── main.jsx                  # React entry point
└── index.css                 # Tailwind v4 @import + @theme tokens & component styles
```

---

## 6. Authentication Flow (Task 7.2)

- **Registration (`/register`):** Collects `name` (2–100 chars), normalized `email`, `password` (8–128 chars), and frontend-only `confirmPassword`. Calls `POST /api/v1/auth/register` (`201 Created` returns `UserResponse`, **no JWT**), then redirects to `/login` with a success banner and pre-filled email.
- **Login (`/login`):** Calls `POST /api/v1/auth/login`, saves `access_token` via `tokenStorage.js`, sets verified user state, and redirects to the requested protected route or `/dashboard`.
- **Session Verification on Reload:** If a token exists in storage, `AuthContext` calls `GET /api/v1/auth/me` before rendering protected routes (`ProtectedRoute` shows a loading screen while verifying). Invalid/expired (`401`) or inactive (`403`) tokens clear storage and redirect to `/login`.
- **Protected & Guest Routes:**
  - Protected: `/`, `/dashboard`, `/detect/email`, `/detect/message`, `/detect/url`, `/results/:analysisId`, `/history`, `/profile`.
  - Guest-only: `/login`, `/register` (redirects authenticated users to `/dashboard`).
- **Logout:** Clears stored token and user state client-side and redirects to `/login` (the backend does not implement a token-revocation logout endpoint).
- **Security:** Passwords are never stored or logged; JWT tokens are never displayed in the UI or console; Axios dynamically attaches `Authorization: Bearer <token>` and handles mid-session `401` events globally.

---

## 7. Security Dashboard (Tasks 7.3, 8.1 & 8.3)

- **Data source:** Uses authenticated server-side MongoDB aggregation endpoints via `src/services/dashboardService.js`:
  - `GET /api/v1/dashboard/summary` — exact counts (`total_analyses`, `by_type`, `by_risk_level`, `phishing_count`, `scam_count`, `flagged_count`, `legitimate_count`) scoped strictly to the authenticated user via `$match: { user_id }`.
  - `GET /api/v1/dashboard/recent?limit=5` — newest analysis records ordered descending by `created_at`.
- **Calculations (`src/utils/dashboardStats.js`):** `mapSummaryToDashboardView()` maps the exact backend counts directly into percentages (with safe zero-division handling) for:
  - **Key Stat Cards:** Total Analyses, Phishing Detected, Scams Detected, Legitimate, High-Risk Analyses.
  - **Detection Outcome Chart:** Legitimate versus Phishing / Scam (`legitimate_count + flagged_count === total_analyses`, with phishing/scam sub-counts).
  - **Risk Distribution Chart:** Low (`emerald`), Medium (`amber`), High (`rose`) counts & percentages.
  - **Detection Type Breakdown Chart:** Email, Message, and URL counts & percentages.
  - **Recent Analyses:** latest 5 records linking to `/results/:analysisId`.
- **States:** Skeleton loading (`DashboardSkeleton`), empty states across all three charts (no broken bars or `NaN%`), API error + retry button, and manual refresh button.

---

## 8. Detection Modules (Tasks 7.4 & 8.2)

- **Email Phishing Detection (`/detect/email` → `POST /api/v1/detect/email`):** Accepts `subject` (max `500`) and `body` (max `50,000`); at least one non-empty. Sender address is intentionally not collected. Uses TF-IDF + Logistic Regression.
- **Scam Message Detection (`/detect/message` → `POST /api/v1/detect/message`):** Accepts `text` (max `10,000`) and optional `channel` (`Unspecified`/omitted, `SMS`, `WhatsApp`, `Instagram`, `Facebook`, `Other`). Uses TF-IDF + Multinomial Naive Bayes (held-out English SMS recall: `85.86%`).
- **Malicious URL Detection (`/detect/url` → `POST /api/v1/detect/url`):** Accepts `url` (max `2,048`, `http://` or `https://`, no whitespace/control chars). Parsed strictly statically — **zero network calls, no previews, never opens the submitted URL**. Uses Random Forest (`16` static features).
- **Result Navigation & Guarding (Task 8.2):** All three pages guard against duplicate submissions (`submittingRef` + disabled controls), handle empty/validation (`422`), `401` session expiry, and network (`status === 0`) errors, validate `analysis_id` with `isValidObjectId()` (never constructs fake fallback IDs like `'latest'`), and navigate to `/results/:analysisId` with the exact backend response in React Router state. `ResultsPage.jsx` requires a matching valid ObjectId for handoff and fetches persisted records from `GET /api/v1/history/:analysisId` on direct navigation/refresh.

---

## 9. Results, Analysis History & Profile (Task 7.5)

- **Results Page (`/results/:analysisId`):** Immediately renders `DetectionResultCard` from navigation state after a live scan, and fetches persisted records from `GET /api/v1/history/:analysisId` on direct URL navigation or browser refresh. Handles loading, invalid ObjectId (`400`), missing/cross-user (`404`), unauthorized (`401`), and network errors with retry.
- **Analysis History (`/history`):** Uses server-side pagination (`page`, `limit=10`) and server-side `detection_type` filtering (`All Types`, `Email`, `Message`, `URL`) via `GET /api/v1/history`. Includes a safe client-side filter for the currently loaded page (`Filter current page…`), manual refresh, loading skeleton, empty/error states, and `View Details` links to `/results/:analysisId`. No delete button is rendered because the backend does not expose a delete endpoint.
- **Profile Page (`/profile`):** Read-only view displaying authenticated `name`, `email`, `id`, account status, and session timestamps from `AuthContext` (`GET /api/v1/auth/me`) plus a working `Sign Out` button. Never displays the JWT token.
- **Known ML limitations preserved:** PhiUSIIL root-HTTPS bias can cause false-positive phishing predictions on legitimate deep URLs (e.g., Wikipedia/GitHub links); English SMS message model recall was `85.86%` on held-out test data; `CEAS_08` email corpus dates from 2008.

---

## 10. Backend Connection Details

- **Backend base URL:** `http://127.0.0.1:8000`
- **API prefix:** `/api/v1`
- **Configured service modules:**
  - `authService.js` → `POST /auth/register`, `POST /auth/login`, `GET /auth/me`
  - `dashboardService.js` → `GET /dashboard/summary`, `GET /dashboard/recent`
  - `detectionService.js` → `POST /detect/email`, `POST /detect/message`, `POST /detect/url`
  - `historyService.js` → `GET /history`, `GET /history/:analysisId`
  - `healthService` (in `historyService.js`) → `GET /health`, `GET /health/database`

Ensure the FastAPI backend is running on `http://127.0.0.1:8000` (with CORS allowing `http://localhost:5173` and `http://127.0.0.1:5173`) when integrating live API calls in Tasks 7.2–7.5.
