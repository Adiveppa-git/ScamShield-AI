# ScamShield AI — Reviewer Onboarding Readiness Check (External Reviewer B)

**Date:** 2027-01-02  
**Repository:** `C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI`  
**Audit Type:** Read-Only Readiness Inspection (Milestone 13 — Task 13.1)  
**Overall Verdict:** **`READY_WITH_OPERATIONAL_BLOCKERS`** (Security, blindness, κ suppression, export gating, and queue integrity **PASS**; pilot-batch overlap routing and live deployment/import must be resolved before inviting an external Reviewer B to start.)

> **Strict Protections Observed:** Zero fake accounts or annotations created; zero changes to `category_annotation_queue.csv`, taxonomy `v1`/`v2`, ML models, `backend/.env`, or live MongoDB; `setup_annotation_reviewers.py` was **NOT** executed.

---

## 1. Ten-Point Readiness Matrix

| # | Requirement | Status | Evidence / Finding |
|---|---|---|---|
| 1 | Reviewer A & B role setup process verified | **PASS** | `backend/scripts/setup_annotation_reviewers.py` supports `--import-queue` and `--assign-email <email> --role {reviewer_a,reviewer_b,adjudicator}`, calls `ensure_indexes(db)`, enforces `VALID_ROLES`, and upserts `{user_id, role, active: true, assigned_at}` into `annotation_reviewers`. *(Minor gap: script does not block assigning two different user accounts to the same role `reviewer_a` or `reviewer_b`; operator must assign one account per slot.)* |
| 2 | Assignable to existing authorized application users | **PASS** | Looks up existing users in `users` by lowercased/trimmed email matching `normalize_email()` in `auth_service.py`. Does not create users or bypass login. Runtime auth (`get_current_active_user` + `_require_annotation_role`) rejects inactive users and unassigned accounts with `403`. *(Minor gap: CLI does not check `is_active: true` at assignment time.)* |
| 3 | No hardcoded credentials or passwords | **PASS** | Regex scan across all 9 Milestone 13 backend/frontend/script/Streamlit files returned **`HARDCODED_CRED_HITS=[]`**. Web dashboard reuses Bearer JWT auth; retained Streamlit tool uses `SCAMSHIELD_ANNOTATION_CREDS_JSON` (`PBKDF2-HMAC-SHA256`). |
| 4 | Mutual blindness (`Reviewer A` ↔ `Reviewer B`) | **PASS** | `list_my_tasks` and `get_task_detail` filter `annotation_submissions` strictly by `reviewer_role` + `reviewer_user_id` and return `adjudication_context: null` for reviewers. `submit_annotation` uses `extra="forbid"`, blocks duplicates (`409`), and blocks same-user dual review (`403`), backed by unique indexes `uq_ann_sub_record_role` and `uq_ann_sub_record_user`. *(Minor note: `get_overview_metrics` exposes global `agreed_count`/`disagreed_count` aggregates, which on a tiny 1–2-row start could indirectly hint agreement; safe once reviewing batches.)* |
| 5 | Both reviewers can independently access the same pilot records | **BLOCKER (Operational)** | Both reviewers see the same `7,147` `record_id`s in MongoDB and can fetch any `record_id` via `GET /api/v1/annotations/tasks/{record_id}`. **However, `list_my_tasks` sorts Reviewer A by `source_order` and Reviewer B by `shuffled_order` (`seed=20261231`) with NO `pilot` / `batch_id` filter and NO `record_id` search/jump input in the UI.** Read-only simulation confirms: if A takes rows `1–50` and B takes rows `1–50` in `My Tasks`, their overlap is **`0 / 50`**. |
| 6 | Dashboard displays taxonomy v2 categories & guidelines | **PARTIAL** | The `Annotate` tab fetches `GET /api/v1/annotations/taxonomy` and displays all `10` training classes + `UNCERTAIN` with `definition` and `distinction_from_similar_categories`. **Gaps:** `inclusion_criteria`, `exclusion_criteria`, `category_boundary_rules`, and `multi_intent_policy` / `primary_precedence_order` are **not rendered** in `AnnotationDashboardPage.jsx`; guidelines appear only inside the `Annotate` tab (no standalone Guidelines tab); no `secondary_category` input exists (workaround: use `Optional Notes` + share `category_annotation_guidelines_v2.md`). |
| 7 | Original annotation queue remains unchanged | **PASS** | `category_annotation_queue.csv` SHA-256 = `ad1ba3676040272ae7629cf3e9026635edd95ac5e2da785bb35c67c5473ae192` (exact match). `7,147` rows, `0` synthetic, `0` filled, `7,147` `pending`. All **`30 / 30`** protected baseline SHA-256 hashes unchanged (`CHANGED=[]`, `MISSING=[]`). |
| 8 | Pilot records can be sampled without exposing legacy labels | **PASS (Isolation) / PARTIAL (Sampling)** | Queue CSV has `6` legacy columns (`legacy_binary_label_ref`, `legacy_phase5c_id`, `legacy_phase5c_label`, `legacy_phase5c_subcategory`, `legacy_phase5c_reviewer_id`, `legacy_phase5c_reason`). `import_queue_readonly` strips **all 6** before insertion, and zero API schemas include legacy fields. There is no built-in pilot-sampling CLI flag/filter yet (tied to #5). |
| 9 | Cohen's κ unavailable until `50` genuine overlapping decisions | **PASS** | `PILOT_OVERLAP_TARGET = 50`. `compute_quality_metrics` pairs only distinct-user `reviewer_a` + `reviewer_b` submissions (`action == "submit"`) and returns `cohens_kappa: null`, `cohens_kappa_status: "INSUFFICIENT_OVERLAP"` below `50`. UI displays `"Insufficient overlap"`. Confirmed in `test_annotation_api.py` (3-row test suppressed; 20-row export attempt blocked with `actual=None`). |
| 10 | Training export blocked until all validation gates pass | **PASS** | `POST /api/v1/annotations/export` requires `adjudicator` (`403` otherwise). `export_training_dataset` refuses (`409`, writes zero files) unless `overlap >= 200`, `κ >= 0.85`, only valid non-synthetic `AGREED`/`APPROVED` training classes exist (never `UNCERTAIN`), and Task 12.4 `validate_approved_dataset()` passes. Confirmed: `FINAL_TRAINING_CSV_EXISTS=False`, `REAL_CAT_ARTIFACTS=[]`. |

---

## 2. Verified Integrity Snapshot (Read-Only)

| Artifact | Value |
|---|---|
| `category_annotation_queue.csv` SHA-256 | `ad1ba3676040272ae7629cf3e9026635edd95ac5e2da785bb35c67c5473ae192` (**MATCH**) |
| Queue rows / synthetic / filled / status | `7,147` / `0` / `0` / `7,147 pending` |
| `scam_category_taxonomy_v1.json` SHA-256 | `64d93a7b088b0183ab537b918e762604eb596352c75fc92768c199ad906972da` |
| `scam_category_taxonomy_v2.json` SHA-256 | `88f5521e6ad95c5146fb9b289d1d0a4c7bf409ad0678fd9c759f62fb8881df47` |
| `category_annotation_guidelines_v2.md` | Present (`True`) |
| Protected baseline ledger | **`30 / 30 UNCHANGED`** (`CHANGED=[]`, `MISSING=[]`) |
| Hardcoded credential hits | **`0`** (`[]`) |
| Naive first-50 overlap (`source_order` vs `shuffled_order`, `seed=20261231`) | **`0 / 50`** |
| `final/category_training_dataset.csv` exists | **`False`** |
| Real category model artifacts | **`[]` (none)** |

---

## 3. Blockers & Recommended Fixes Before Starting Pilot Review

### Blocker 1 — Shared Pilot Batch Routing (High for Pilot Workflow)
Without a shared batch tag or `record_id` filter, Reviewer A (source order) and Reviewer B (globally shuffled order) reviewing their first 50 tasks in `My Tasks` will have **`0 / 50` overlap**, preventing Cohen's κ from ever computing after a 50-message pilot.

**Recommended minimal fix (requires approval before editing code):**
- Add a non-sensitive `batch_id` (e.g., `pilot_50` stratified/selected without reading legacy labels, or a deterministic first-50 shared subset ordered with **independent per-reviewer random seeds**) plus a `?batch=` filter on `GET /api/v1/annotations/tasks` and a batch dropdown / `record_id` search box in `My Tasks`.

### Blocker 2 — External Network Access for Reviewer B (Operational)
The app currently runs locally (`localhost`). An external Reviewer B cannot reach a local dev server until the backend and frontend are securely exposed over HTTPS (with appropriate CORS origin and `VITE_API_BASE_URL` configuration, keeping `backend/.env` secrets private and never sending credentials or DB URIs to reviewers).

### Blocker 3 — Live MongoDB Import & Role Assignment Pending (Approval Required)
Neither the `7,147`-row queue import nor any `annotation_reviewers` assignment has been run against live MongoDB yet.

### Minor Non-Blocking Improvements
1. Render `inclusion_criteria`, `exclusion_criteria`, `category_boundary_rules`, and a standalone Guidelines tab in `AnnotationDashboardPage.jsx` (until then, send `category_annotation_guidelines_v2.md` to Reviewer B directly).
2. Add a `secondary_category` field if you want structured multi-intent tracking beyond `Optional Notes`.
3. Guard `setup_annotation_reviewers.py` against assigning multiple user IDs to the same `reviewer_a`/`reviewer_b` role and verify `is_active: true` at assignment time.
4. Optionally restrict `agreed_count`/`disagreed_count` on `GET /overview` to `adjudicator` only (prevents indirect hints during very small pilots).

---

## 4. Exact Steps to Activate Reviewer B (Execute Only After Approval)

1. **Resolve pilot overlap routing** (recommended: add `pilot_50` batch filter / `record_id` search before importing or starting review).
2. **Ensure Reviewer B can reach the app securely** (HTTPS URL with proper CORS and `VITE_API_BASE_URL`; no shared passwords).
3. **Import the sanitized queue into MongoDB (one-time, idempotent, read-only on CSV):**
   ```powershell
   backend\venv\Scripts\python.exe backend\scripts\setup_annotation_reviewers.py --import-queue
   ```
   Expected result: `inserted: 7147`, `skipped_existing: 0`, `total_source_non_synthetic: 7147` (zero legacy columns imported).
4. **Have each real human register their own account** via the normal Registration page (or `POST /api/v1/auth/register`) with their own email and strong password — never share passwords.
5. **Assign roles to existing registered accounts (one unique person per role):**
   ```powershell
   backend\venv\Scripts\python.exe backend\scripts\setup_annotation_reviewers.py --assign-email <reviewer_a_email> --role reviewer_a
   backend\venv\Scripts\python.exe backend\scripts\setup_annotation_reviewers.py --assign-email <reviewer_b_email> --role reviewer_b
   backend\venv\Scripts\python.exe backend\scripts\setup_annotation_reviewers.py --assign-email <adjudicator_email> --role adjudicator
   ```
   *(Assign a distinct 3rd person as `adjudicator` — Reviewer A and B cannot adjudicate their own disagreements.)*
6. **Send Reviewer B the onboarding package:**
   - Dashboard URL (`/annotations` after login)
   - [category_annotation_guidelines_v2.md](file:///c:/Users/ADIVEPPA%20D%20MAMADAPUR/Downloads/ScamShield-AI/backend/datasets/processed/message_v3/category_dataset/review/category_annotation_guidelines_v2.md)
   - Reminder **not** to discuss labels with Reviewer A, **not** to visit URLs inside messages, and to use `UNCERTAIN` when ambiguous.
7. **Run the 50-message pilot first:** Verify `independently_reviewed_count == 50` in `Quality Monitor` so Cohen's κ unlocks; review disagreements and align guidelines before scaling to `200+` overlapping records (`κ ≥ 0.85`).
