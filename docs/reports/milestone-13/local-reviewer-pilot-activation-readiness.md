# ScamShield AI — Local Reviewer B Pilot Activation Readiness (Same Windows PC)

**Date:** 2027-01-02  
**Repository:** `C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI`  
**Scenario:** Reviewer A and Reviewer B share the **same Windows PC** (local `127.0.0.1` / `localhost` execution — no external HTTPS hosting needed).  
**Overall Verdict:** **`READY_FOR_LOCAL_PILOT_AFTER_OPERATOR_SETUP`** *(Zero code blockers remain for local same-PC `pilot_50` review; only operator-approved live setup and separate human registration remain.)*

> **Strict Protections Observed:** Zero accounts created; zero queue imports performed; zero edits to MongoDB, `backend/.env`, ML models, datasets, taxonomy, or Git state; no servers launched.

---

## 1. Ten-Point Local Same-PC Readiness Matrix

| # | Check | Status | Verified Evidence |
|---|---|---|---|
| 1 | Frontend & backend local startup instructions | **PASS** | Backend default: `127.0.0.1:8000` (`config.py`); Frontend Vite default: `localhost:5173`; `CORS_ORIGINS` allows `http://localhost:5173,http://127.0.0.1:5173`; `apiConfig.js` defaults to `http://127.0.0.1:8000/api/v1`; local Windows `MongoDB` service is `Running` (`Automatic`). |
| 2 | Separate login support for Reviewer A & B | **PASS** | Standard email + Argon2id password registration & login (`POST /api/v1/auth/register` & `/login`) with independent JWTs mapped to distinct `annotation_reviewers` role slots (`reviewer_a`, `reviewer_b`). CLI blocks duplicate role slots, inactive accounts, and accidental role reassignment. |
| 3 | Strict reviewer isolation | **PASS** | Backend queries `annotation_submissions` strictly by `(reviewer_role, reviewer_user_id)` and returns `adjudication_context: null` for reviewers. Partner labels, confidence, evidence, notes, identities, and legacy binary labels never leave the server. |
| 4 | Shared `pilot_50` contains exact `50` records | **PASS** | `select_pilot_record_ids()` verified read-only on `category_annotation_queue.csv`: `PILOT_SIZE=50`, `EXPECTED=50`, `DETERMINISTIC=True`, `UNIQUE_GROUP_KEYS=50` (label-blind, 50 distinct template clusters). |
| 5 | Both reviewers receive identical records | **PASS** | Confirmed in `test_shared_pilot_50_batch_overlap_and_legacy_isolation`: exact `50/50` `record_id` set match between Reviewer A and B (`?batch_id=pilot_50` and default first 50 rows), presented in **independent** orderings. |
| 6 | Independent submissions & duplicate prevention | **PASS** | `extra="forbid"` blocks spoofed roles/IDs; `submit_annotation` + MongoDB unique indexes `uq_ann_sub_record_role` and `uq_ann_sub_record_user` prevent duplicate submissions (`409`) and single-user dual review (`403`). |
| 7 | Adjudicator role requirements | **PASS** | Only `role == "adjudicator"` can view anonymized conflicted `slot_a`/`slot_b` decisions, resolve disagreements (`POST /adjudicate`), view agreement/κ metrics, or trigger `POST /export`. Self-adjudication by Reviewer A or B is blocked (`403`). A **distinct 3rd person/account** is required for adjudication. |
| 8 | Dashboard logout & account switching | **PASS** | `Topbar.jsx` `handleLogout()` calls `clearSession(null)` → removes `scamshield_access_token` from `window.localStorage`, sets `token=null` and `user=null`, and navigates to `/login` (`replace`). `ProtectedRoute` immediately unmounts `<Outlet />` (`AnnotationDashboardPage` and all React state: `selectedTask`, `form`, `tasksData`, `overview`, `quality`, `profile`). Annotation data is never written to `localStorage` or `sessionStorage`. *(Use a separate browser profile or Incognito/InPrivate window for Reviewer B to avoid password-manager autofill.)* |
| 9 | Reviewer agreement information hidden | **PASS** | `GET /overview` sets `agreed_count`, `disagreed_count`, `adjudication_required_count`, `uncertain_count` to `null` (`agreement_metrics_hidden: true`) for reviewers. `GET /quality` sets `matching_labels_count`, `disagreements_count`, `agreement_percentage`, `cohens_kappa`, `meets_release_agreement` to `null`, `per_class_counts` to `{}`, and `cohens_kappa_status` to `"RESTRICTED_TO_ADJUDICATOR"`. Adjudicator κ remains suppressed below `50` overlapping decisions. |
| 10 | Zero real queue records exposed before authorization | **PASS** | Every `/api/v1/annotations/*` route requires `_require_annotation_role` (`401` without valid JWT; `403` without active `annotation_reviewers` assignment). `/annotations` is inside `<ProtectedRoute />`. Zero real queue CSV files exist under `frontend/` or are bundled by Vite. |

---

## 2. Same-PC Operating Safeguards (Human Factors)

Because both reviewers share one Windows PC, technical isolation must be paired with three simple procedural rules:

1. **Separate Browser Profile or Incognito Window:** Have Reviewer A use the normal browser profile and Reviewer B use a **second Chrome/Edge profile or Incognito/InPrivate window** (prevents browser autofill of Reviewer A's email/password or form history).
2. **Always Log Out Between Sessions:** Click **Sign Out** in the top bar before handing over the PC, and verify the browser returns to `/login`.
3. **Zero Observation / Zero Discussion:** Reviewer A should step away while Reviewer B annotates and must not watch, advise, or discuss specific messages until both complete `pilot_50`.
4. **Never Share Passwords:** Reviewer A, Reviewer B, and the Adjudicator each register with their own email and strong password. *(Never run `setup_annotation_reviewers.py` under Reviewer B's browser session or show them terminal/DB files.)*

---

## 3. Exact Safe Local Activation Steps (Manual — Execute Only When Ready)

### Step 1 — Start Backend & Frontend (Two Separate PowerShell Terminals)

**Terminal 1 (Backend — FastAPI on `127.0.0.1:8000`):**
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Confirm `GET http://127.0.0.1:8000/health` returns `{"status":"healthy",...}` and `http://127.0.0.1:8000/health/database` returns `{"status":"healthy","database":"connected"}`.

**Terminal 2 (Frontend — Vite on `http://localhost:5173`):**
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\frontend"
npm run dev
```

### Step 2 — One-Time Operator Queue Import (Read-Only on CSV; Idempotent)
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"
.\venv\Scripts\python.exe scripts\setup_annotation_reviewers.py --import-queue
```
Expected JSON output:
- `inserted: 7147`
- `skipped_existing: 0`
- `pilot_batch_size: 50`
- `total_source_non_synthetic: 7147` *(zero legacy columns imported)*

### Step 3 — Each Human Registers Their Own Account
Open `http://localhost:5173/register`:
1. Reviewer A registers with their own email & strong password.
2. Reviewer B registers (in a separate browser profile / Incognito window) with their own email & strong password.
3. A distinct 3rd Adjudicator registers with their own email & strong password *(required only once you want to inspect agreement/κ or resolve disagreements).*

### Step 4 — Operator Assigns Unique Role Slots
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"
.\venv\Scripts\python.exe scripts\setup_annotation_reviewers.py --assign-email <reviewer_a_email> --role reviewer_a
.\venv\Scripts\python.exe scripts\setup_annotation_reviewers.py --assign-email <reviewer_b_email> --role reviewer_b
.\venv\Scripts\python.exe scripts\setup_annotation_reviewers.py --assign-email <adjudicator_email> --role adjudicator
```
*(Each command enforces single-account-per-role, active user check, and blocks accidental reassignment.)*

### Step 5 — Execute the `pilot_50` Pilot
1. Share [reviewer-b-orientation-guide.md](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/docs/reports/milestone-13/reviewer-b-orientation-guide.md) with Reviewer B before they begin.
2. Each reviewer logs in separately, clicks **`Annotations` → `My Tasks` → `pilot_50 (Shared Pilot)`** (`50 total`), completes all **50** messages independently, and logs out.
3. **Stop before `main_queue`** — have the distinct Adjudicator log in and check **`Quality Monitor`** (Cohen's κ unlocks automatically once `independently_reviewed_count == 50`).

---

## 4. Remaining Blockers (Non-Code Only)

1. **Operator-approved live execution of Steps 1–4** has not yet been performed (no accounts created, no live queue imported into `scamshield_ai`).
2. **Adjudicator account required** (distinct 3rd person) to unlock agreement/κ visibility and resolve disagreements after `pilot_50` completes.
3. **M12 model training remains blocked** until validated dual-human review completes (`pilot_50` → `200+` release gate at `κ ≥ 0.85`).
4. **Minor hygiene note (non-blocking):** `backend/tests/` contains 3 M12 `pytest`-only files (`pytest` is installed on system Python, not inside `backend/venv`); `LiveMongoDBIntegrationTests` already passed `7/7` on isolated `scamshield_ai_test_m13`.
