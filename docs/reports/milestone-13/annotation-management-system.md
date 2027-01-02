# ScamShield AI — Milestone 13, Task 13.1: Two-Reviewer Web-Based Human Annotation Management System Report

**Date:** 2026-12-31  
**Repository:** `C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI`  
**Status:** **`WEB_ANNOTATION_SYSTEM_READY_AWAITING_HUMAN_REVIEWERS`**  
**Training Dataset Exported:** **`NO`** (`final/category_training_dataset.csv` does not exist)  
**Model Trained:** **`NO`** (`REAL_CAT_ARTIFACTS_EXIST=False`)

---

## 1. Architecture & Implementation Summary

A secure, web-based, two-reviewer (`reviewer_a`, `reviewer_b`, plus `adjudicator`) human annotation management dashboard was built inside the existing FastAPI + MongoDB + React/Tailwind application for the `7,147`-message taxonomy v2 annotation queue (`category_annotation_queue.csv`).

### Backend Files
| File | Action | Purpose |
|---|---|---|
| `backend/app/database/mongodb.py` | Edited (additive) | Added indexes for 4 new isolated collections only (`annotation_reviewers`, `annotation_tasks`, `annotation_submissions`, `annotation_audit_log`). Zero changes to `users` or `analysis_history`. |
| `backend/app/schemas/annotation.py` | Created | Strict Pydantic v2 schemas (`extra="forbid"`, `confidence: int 1..5`, required `evidence_reason`, `is_uncertain`, `OwnSubmissionView`, `AnonymousSlotDecision`, overview/quality/export responses). |
| `backend/app/services/annotation_service.py` | Created | RBAC, idempotent read-only queue import (strips `legacy_*` fields, skips synthetic rows), strict blind task listing & detail views, duplicate/single-reviewer prevention, status transitions, adjudicator conflict resolution, Cohen's $\kappa$ monitoring, privacy-safe audit logging, and fail-closed Task 12.4 training export. |
| `backend/app/api/v1/annotations.py` | Created | FastAPI router mounted at `/api/v1/annotations` reusing `get_current_active_user` Bearer JWT auth. |
| `backend/app/api/v1/__init__.py` | Edited (additive) | Registered `annotations_router`. |
| `backend/scripts/setup_annotation_reviewers.py` | Created | Non-destructive operator CLI (`--import-queue`, `--assign-email --role`) with zero hardcoded passwords; never runs automatically. |
| `backend/tests/test_annotation_api.py` | Created | Isolated `unittest.IsolatedAsyncioTestCase` covering RBAC, blindness, PII scrubbing, extra-field/category validation, duplicates, `AGREED` vs `APPROVED`, self-adjudication block, `UNCERTAIN`, audit privacy, $\kappa$ suppression/math, fail-closed export refusal, and positive-gate `tmp_path` fixture export. |

### Frontend Files
| File | Action | Purpose |
|---|---|---|
| `frontend/src/services/apiConfig.js` | Edited | Added `ENDPOINTS.ANNOTATIONS.*`. |
| `frontend/src/services/annotationService.js` | Created | Axios API wrappers reusing `apiClient` (automatic Bearer JWT). |
| `frontend/src/utils/constants.js` | Edited | Added `ROUTES.ANNOTATIONS: '/annotations'` and page title. |
| `frontend/src/utils/annotationHelpers.js` | Created | Exact `10` taxonomy v2 training categories, separate `UNCERTAIN` state, confidence `1–5` scale, form validation, role formatting, and $\kappa$ display helpers. |
| `frontend/src/pages/Annotations/AnnotationDashboardPage.jsx` | Created | 4-tab protected dashboard (`Overview`, `My Tasks`, `Annotate`, `Quality Monitor`) with adjudicator anonymized conflict view and fail-closed export button. Zero `dangerouslySetInnerHTML`, `innerHTML`, `localStorage`, or `sessionStorage`. |
| `frontend/src/App.jsx` | Edited | Mounted protected `/annotations` route inside `AppLayout`. |
| `frontend/src/components/layout/Topbar.jsx` | Edited | Added `Annotations` navigation link (`ClipboardCheck`). |
| `frontend/src/utils/annotationHelpers.test.js` | Created | `node --test` unit & static-safety suite. |

> **Note:** The earlier standalone local Streamlit annotation tool in `backend/datasets/processed/message_v3/category_dataset/annotation_system/` (`9/9 pytest` passed previously) is retained intact and was not removed.

---

## 2. MongoDB Collections & Indexes (Isolated)

| Collection | Indexes |
|---|---|
| `annotation_reviewers` | Unique `uq_ann_reviewers_user_id` (`user_id`); `idx_ann_reviewers_role` (`role`) |
| `annotation_tasks` | Unique `uq_ann_tasks_record_id` (`record_id`); `status`, `source_order`, `shuffled_order` |
| `annotation_submissions` | Unique `uq_ann_sub_record_role` (`record_id`, `reviewer_role`); unique `uq_ann_sub_record_user` (`record_id`, `reviewer_user_id`); `reviewer_user_id` |
| `annotation_audit_log` | Compound `idx_ann_audit_rec_ts` (`record_id`, `timestamp_utc` desc) |

---

## 3. Authenticated API Routes (`/api/v1/annotations`)

All routes require a valid Bearer JWT (`401` if unauthenticated) and an active assignment in `annotation_reviewers` (`403` otherwise):

| Method & Route | Allowed Roles | Behavior |
|---|---|---|
| `GET /me` | `reviewer_a`, `reviewer_b`, `adjudicator` | Returns caller's role, taxonomy version, `10` training classes, and review-only states. |
| `GET /taxonomy` | All annotation roles | Returns taxonomy v2 definitions, inclusion/exclusion criteria, and boundary rules. |
| `GET /overview` | All annotation roles | Queue & status aggregate counts (no partner labels or identities). |
| `GET /tasks` | All annotation roles | Paginated task list. Reviewer A sees source order; Reviewer B sees shuffled order (`seed=20261231`). Only caller's own `personal_status` is returned. |
| `GET /tasks/{record_id}` | All annotation roles | Blind detail view with defense-in-depth PII scrubbing. Reviewers receive only `my_submission` (`adjudication_context: null`). Adjudicators receive anonymized `slot_a`/`slot_b` decisions only on `DISAGREED`/`ADJUDICATION_REQUIRED` records (no user IDs or emails). |
| `POST /tasks/{record_id}/submit` | `reviewer_a`, `reviewer_b` | Submits or skips with strict validation (`extra="forbid"`, exact taxonomy v2, confidence `1–5`, required `evidence_reason`). Blocks duplicates (`409`) and same-user dual review (`403`). |
| `POST /tasks/{record_id}/adjudicate` | `adjudicator` | Resolves `DISAGREED`/`ADJUDICATION_REQUIRED` conflicts (`403` for reviewers or self-adjudication). Sets `APPROVED` (valid training class) or `UNCERTAIN`. |
| `GET /quality` | All annotation roles | Independent overlap count, agreement %, per-class counts, pilot/release progress (`50` / `200`), and Cohen's $\kappa$ (suppressed when overlap `< 50`). |
| `POST /export` | `adjudicator` | Fail-closed export trigger (`403` for reviewers, `409` when gates unmet). |

---

## 4. Reviewer Separation, Security & Privacy Enforcement

- **Backend-Enforced Blindness:** MongoDB queries filter submissions strictly by `reviewer_role` and `reviewer_user_id` for reviewers. Partner labels, confidence, evidence, notes, identities, and legacy binary spam/ham labels are never stored in `annotation_tasks` or returned by the API.
- **No Auto-Approval:** Matching independent submissions transition from `REVIEWED_ONCE` to `AGREED` — they are **never** automatically promoted to `APPROVED`. Mismatches route to `ADJUDICATION_REQUIRED`.
- **Single-Reviewer & Duplicate Blocks:** Enforced both in service logic and via MongoDB unique indexes on `(record_id, reviewer_role)` and `(record_id, reviewer_user_id)`.
- **No Self-Adjudication:** `submit_adjudication` rejects any adjudicator who has an existing submission on that `record_id`.
- **Defense-in-Depth PII Masking:** Re-masks stray emails (`<EMAIL>`) and Indian 10-digit phone numbers (`<PHONE>`) before serving task text without altering existing placeholders.
- **Privacy-Safe Audit Trail:** `annotation_audit_log` stores SHA-256 hashed actor IDs, event types, `record_id`, `status_before`, `status_after`, and timestamps — zero raw message text and zero plaintext emails.
- **No Hardcoded Secrets & XSS Safety:** Zero hardcoded passwords/tokens; React renders all message text safely with no `dangerouslySetInnerHTML`, `innerHTML`, or browser storage writes.

---

## 5. Quality Monitoring & Fail-Closed Export Gates

- **Cohen's $\kappa$ Rule:** Returns `cohens_kappa: null` and `cohens_kappa_status: "INSUFFICIENT_OVERLAP"` whenever `independently_reviewed_count < 50`.
- **Export Target:** `backend/datasets/processed/message_v3/category_dataset/final/category_training_dataset.csv`
- **Release Gates (all required before any file is written):**
  1. `independently_reviewed_count >= 200`
  2. `cohens_kappa >= 0.85`
  3. Eligible records limited to non-synthetic `AGREED` or `APPROVED` valid taxonomy v2 training-class rows (never `UNCERTAIN`, `PENDING`, `REVIEWED_ONCE`, `DISAGREED`, or `ADJUDICATION_REQUIRED`)
  4. Task 12.4 `validate_approved_dataset()` passes (`≥ 150` examples / `≥ 120` unique `group_key` clusters per class, zero duplicates, zero sealed benchmark overlaps).
  5. Writes into a temporary CSV for validation first; only copies to target path after all checks succeed.

---

## 6. Operator Setup (Manual Only — Not Auto-Executed)

```powershell
# 1. Import the 7,147-row queue read-only (idempotent; strips legacy labels)
backend\venv\Scripts\python.exe backend\scripts\setup_annotation_reviewers.py --import-queue

# 2. Assign already-registered accounts to independent roles
backend\venv\Scripts\python.exe backend\scripts\setup_annotation_reviewers.py --assign-email reviewerA@example.com --role reviewer_a
backend\venv\Scripts\python.exe backend\scripts\setup_annotation_reviewers.py --assign-email reviewerB@example.com --role reviewer_b
backend\venv\Scripts\python.exe backend\scripts\setup_annotation_reviewers.py --assign-email adjudicator@example.com --role adjudicator
```

---

## 7. Verification Results

- **Backend Tests (`backend\venv\Scripts\python.exe -m unittest`):**
  - Full batch (`test_annotation_api`, `test_message_category_integration`, `test_detection`, `test_risk_and_history`, `test_message_model_v2`): **`Ran 29 tests in 6.683s — OK (skipped=1)`** (1 live MongoDB test skipped cleanly because `RUN_LIVE_MONGO_TESTS` was not enabled).
  - Updated `test_annotation_api` (after fixing `HTTP_422_UNPROCESSABLE_ENTITY` → `HTTP_422_UNPROCESSABLE_CONTENT` deprecation warning and adding 50-row `tmp_path` positive-gate fixture export test): **`Ran 2 tests in 2.696s — OK`**, zero deprecation warnings.
  - Confirmed during test development that a 20-row fixture failed closed with `Cohen's kappa gate not satisfied (actual=None, required >= 0.85)` because $\kappa$ is suppressed below `50` overlapping records.
- **Frontend Tests (`node --test` on 5 `src/**/*.test.js` files):** **`35/35 passed, 0 failed`** (includes `annotationHelpers.test.js` — 4/4 passed).
- **Frontend Lint (`npm run lint` / `oxlint`):** **`Found 0 warnings and 0 errors`** (resolved 2 `react(set-state-in-effect)` warnings in `AnnotationDashboardPage.jsx` using cleanup-guarded async effect wrappers).
- **Frontend Production Build (`npm run build` / `vite build`):** **Passed** (`dist/assets/index-CMbAfUYe.js`, `1.06s`).
- **Protected Baseline Integrity:** **`30 / 30` SHA-256 hashes UNCHANGED** across raw datasets, V1/V2 splits, `canary_v1`, Phase 5B/5C files, 7/7 ML model/vectorizer/feature artifacts, taxonomy v1, guidelines v1, `category_annotation_queue.csv`, `cleaned_messages.csv`, `deduplicated_messages.csv`, and `backend/.env`.
- **Workspace Cleanliness:**
  - `FINAL_TRAINING_CSV_EXISTS=False`
  - `REAL_CAT_ARTIFACTS_EXIST=False`

---

## 8. Limitations & Current State

- **Zero real human annotations completed yet** (`0 / 7,147` dual-reviewed); no category model has been trained.
- **Live MongoDB migration/import was NOT executed** against the development/production database; all backend tests ran against isolated in-memory fake collections. Operators must run `setup_annotation_reviewers.py` explicitly when launching real review.
- **No Git operations performed**; `.env`, existing `users`/`analysis_history` data, ML models, taxonomy files, and original queue CSV remain untouched.
- **Stopped after Task 13.1.**
