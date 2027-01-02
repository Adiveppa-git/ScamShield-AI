# ScamShield AI — Local `pilot_50` Operator Setup Runbook

**Date:** 2027-01-02  
**Repository:** `C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI`  
**Scenario:** Same-PC Local Pilot (`Reviewer A`, `Reviewer B`, and a distinct 3rd `Adjudicator`)  
**Mode:** **Documentation Only** *(zero commands executed, zero accounts created, zero queue imports, zero modifications to MongoDB, `.env`, or existing project files)*

---

## 1. Pre-Flight Verification Summary (From Completed Read-Only Inspections)

| Item | Verified Value / Behavior |
|---|---|
| **Effective MongoDB database** | `scamshield_ai` *(from `backend/.env` `MONGODB_DATABASE`; local `mongodb://`; Windows `MongoDB` service `Running`/`Automatic`; no process-level override set)* |
| **Queue source file (read-only)** | `backend/datasets/processed/message_v3/category_dataset/review/category_annotation_queue.csv` (`7,147` non-synthetic rows, `0` filled, `0` synthetic, SHA-256 unchanged) |
| **Import idempotency** | `import_queue_readonly()` checks `find_one({"record_id": ...})` before every insert and is backed by unique index `uq_ann_tasks_record_id`. Re-running reports `inserted: 0, skipped_existing: 7147` with zero duplicates. |
| **Legacy label stripping** | All 6 `legacy_*` columns (`legacy_binary_label_ref`, `legacy_phase5c_*`) are dropped in memory before insertion. |
| **`pilot_50` exactness** | Deterministic `select_pilot_record_ids()` (`seed=20270102`) selects **exact `50` unique records** across **`50` distinct `group_key` clusters** with zero label reading. Both Reviewer A and Reviewer B receive the **exact same 50 `record_id`s** in **independent orders** (`source_order` vs `shuffled_order`). |
| **Distinct 3rd Adjudicator** | `assign_reviewer_role()` blocks assigning one user account to two roles and blocks assigning two user accounts to the same role slot (`reviewer_a`, `reviewer_b`, `adjudicator`). Runtime `submit_adjudication()` also blocks self-adjudication (`403`). |
| **Existing `users` & `analysis_history` safety** | `setup_annotation_reviewers.py` performs **read-only lookups** on `users` (`find_one({"email": ...}, {"_id": 1, "is_active": 1})`) and **never writes to or deletes from `users` or `analysis_history`**. `ensure_collections_and_indexes()` is strictly idempotent (`users` 3 indexes, `analysis_history` 3 indexes). |

---

## 2. Expected MongoDB Collection Changes (`scamshield_ai`)

| Collection | Before Setup | After Step 4 (Import) & Step 6 (Assign Roles) | Indexes Ensured |
|---|---|---|---|
| `users` | Existing user docs | **Unchanged** *(only +3 normal accounts created manually in Step 5 via `/register`)* | `3` (unchanged) |
| `analysis_history` | Existing history docs | **Unchanged** (`0` writes) | `3` (unchanged) |
| `annotation_tasks` | Empty / absent | **`+7,147` docs** (`50` with `batch_id="pilot_50"`, `7,097` with `batch_id="main_queue"`, all `status="PENDING"`, `is_synthetic=false`, zero `legacy_*` keys) | `5` (`uq_ann_tasks_record_id`, `idx_ann_tasks_batch_id`, `idx_ann_tasks_status`, `idx_ann_tasks_source_order`, `idx_ann_tasks_shuffled_order`) |
| `annotation_reviewers` | Empty / absent | **`+3` docs** (`1` `reviewer_a`, `1` `reviewer_b`, `1` `adjudicator`, 3 unique `user_id`s, all `active=true`) | `2` (`uq_ann_reviewers_user_id`, `idx_ann_reviewers_role`) |
| `annotation_submissions` | Empty / absent | **`0` docs** *(populated only as humans submit)* | `3` (`uq_ann_sub_record_role`, `uq_ann_sub_record_user`, `idx_ann_sub_user_id`) |
| `annotation_audit_log` | Empty / absent | **`0` docs** *(populated only as humans submit/skip/adjudicate)* | `1` (`idx_ann_audit_rec_ts`) |

---

## 3. Exact Windows PowerShell Commands (Execution Order)

> **Important:** Use Windows PowerShell 5.1. Never paste real passwords into scripts or chat logs. Do **not** run these until ready to activate the real local pilot.

### Step 1 — Pre-Flight Database Name & Service Check (Read-Only)
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"
Get-Service -Name "*mongo*" | Select-Object Name, Status, StartType

@'
from app.core.config import get_settings
cfg = get_settings()
print("EFFECTIVE_DB:", cfg.MONGODB_DATABASE)
print("LOCAL_URL:", ("localhost" in cfg.MONGODB_URL.lower() or "127.0.0.1" in cfg.MONGODB_URL))
print("API_V1_PREFIX:", cfg.API_V1_PREFIX)
'@ | .\venv\Scripts\python.exe -
```
Expected: `Status: Running`, `EFFECTIVE_DB: scamshield_ai`, `LOCAL_URL: True`, `API_V1_PREFIX: /api/v1`.

### Step 2 — Record Pre-Setup Baseline Counts for `users` & `analysis_history` (Read-Only)
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"
@'
import asyncio
from app.core.config import get_settings
from app.database.mongodb import ANALYSIS_HISTORY_COLLECTION, USERS_COLLECTION, close_mongo_client, create_mongo_client, verify_connection

async def snap():
    cfg = get_settings()
    c = create_mongo_client(cfg.MONGODB_URL)
    try:
        await verify_connection(c)
        db = c[cfg.MONGODB_DATABASE]
        print("BEFORE_USERS:", await db[USERS_COLLECTION].count_documents({}))
        print("BEFORE_HISTORY:", await db[ANALYSIS_HISTORY_COLLECTION].count_documents({}))
    finally:
        await close_mongo_client(c)

asyncio.run(snap())
'@ | .\venv\Scripts\python.exe -
```

### Step 3 — Start Backend & Frontend (Two Separate PowerShell Windows)

**Window 1 (Backend):**
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Window 2 (Frontend):**
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\frontend"
npm run dev
```

Confirm in Window 3:
```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/health/database
```

### Step 4 — One-Time Read-Only Queue Import (Idempotent)
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"
.\venv\Scripts\python.exe scripts\setup_annotation_reviewers.py --import-queue
```
Expected JSON output:
```json
{
  "action": "import_queue",
  "inserted": 7147,
  "skipped_existing": 0,
  "pilot_batch_size": 50,
  "total_source_non_synthetic": 7147
}
```
*(If re-run, expect `"inserted": 0, "skipped_existing": 7147` — safe and idempotent.)*

### Step 5 — Register Three Separate Human Accounts (UI)
Open `http://localhost:5173/register` and have each distinct person register their own account with a strong password:
1. **Reviewer A** (normal browser profile)
2. **Reviewer B** (separate browser profile or Incognito/InPrivate window — avoids autofill)
3. **Adjudicator** (distinct 3rd person; separate browser profile/session)

### Step 6 — Assign Unique Role Slots (Replace Placeholder Emails)
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"
.\venv\Scripts\python.exe scripts\setup_annotation_reviewers.py --assign-email "<reviewer_a_email>" --role reviewer_a
.\venv\Scripts\python.exe scripts\setup_annotation_reviewers.py --assign-email "<reviewer_b_email>" --role reviewer_b
.\venv\Scripts\python.exe scripts\setup_annotation_reviewers.py --assign-email "<adjudicator_email>" --role adjudicator
```
Expected output for each: `"action": "assign_role"` (or `"unchanged"` if re-run with the exact same email & role).

---

## 4. Post-Import & Post-Assignment Verification Commands (Read-Only)

```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"
@'
import asyncio
from app.core.config import get_settings
from app.database.mongodb import (
    ANALYSIS_HISTORY_COLLECTION,
    ANNOTATION_AUDIT_COLLECTION,
    ANNOTATION_REVIEWERS_COLLECTION,
    ANNOTATION_SUBMISSIONS_COLLECTION,
    ANNOTATION_TASKS_COLLECTION,
    USERS_COLLECTION,
    close_mongo_client,
    create_mongo_client,
    verify_connection,
)

async def verify():
    cfg = get_settings()
    c = create_mongo_client(cfg.MONGODB_URL)
    try:
        await verify_connection(c)
        db = c[cfg.MONGODB_DATABASE]
        tasks = db[ANNOTATION_TASKS_COLLECTION]
        revs = db[ANNOTATION_REVIEWERS_COLLECTION]

        total = await tasks.count_documents({})
        pilot = await tasks.count_documents({"batch_id": "pilot_50"})
        main = await tasks.count_documents({"batch_id": "main_queue"})
        synth = await tasks.count_documents({"is_synthetic": True})
        pending = await tasks.count_documents({"status": "PENDING"})
        pilot_docs = await tasks.find({"batch_id": "pilot_50"}, {"group_key": 1, "record_id": 1}).to_list(length=100)
        uniq_pilot_groups = len({d["group_key"] for d in pilot_docs})
        sample_doc = await tasks.find_one({})
        legacy_keys = [k for k in (sample_doc or {}) if "legacy" in k.lower()]

        rev_docs = await revs.find({}, {"user_id": 1, "role": 1, "active": 1}).to_list(length=20)
        distinct_uids = len({d["user_id"] for d in rev_docs})
        roles = sorted(d["role"] for d in rev_docs if d.get("active"))

        print("AFTER_USERS:", await db[USERS_COLLECTION].count_documents({}), "(expect BEFORE_USERS + 3)")
        print("AFTER_HISTORY:", await db[ANALYSIS_HISTORY_COLLECTION].count_documents({}), "(expect == BEFORE_HISTORY)")
        print(f"TASKS total={total} pilot_50={pilot} main_queue={main} synth={synth} pending={pending} uniq_pilot_groups={uniq_pilot_groups}")
        print(f"LEGACY_KEYS_IN_SAMPLE={legacy_keys}")
        print(f"REVIEWERS count={len(rev_docs)} distinct_user_ids={distinct_uids} active_roles={roles}")
        print("SUBMISSIONS:", await db[ANNOTATION_SUBMISSIONS_COLLECTION].count_documents({}))
        print("AUDIT_LOG:", await db[ANNOTATION_AUDIT_COLLECTION].count_documents({}))
    finally:
        await close_mongo_client(c)

asyncio.run(verify())
'@ | .\venv\Scripts\python.exe -
```
**Pass criteria:** `total=7147`, `pilot_50=50`, `main_queue=7097`, `synth=0`, `pending=7147`, `uniq_pilot_groups=50`, `LEGACY_KEYS_IN_SAMPLE=[]`, `REVIEWERS count=3`, `distinct_user_ids=3`, `active_roles=['adjudicator', 'reviewer_a', 'reviewer_b']`, `SUBMISSIONS=0`, `AUDIT_LOG=0`, `AFTER_HISTORY == BEFORE_HISTORY`.

---

## 5. Safe Rollback Instructions (If Setup Fails BEFORE Real Review Begins)

> **NEVER run `drop_database("scamshield_ai")`!** Only remove the 4 isolated `annotation_*` collections, and **abort immediately if `annotation_submissions` contains any real human decisions.**

```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"
@'
import asyncio
from app.core.config import get_settings
from app.database.mongodb import (
    ANNOTATION_AUDIT_COLLECTION,
    ANNOTATION_REVIEWERS_COLLECTION,
    ANNOTATION_SUBMISSIONS_COLLECTION,
    ANNOTATION_TASKS_COLLECTION,
    close_mongo_client,
    create_mongo_client,
    verify_connection,
)

async def rollback():
    cfg = get_settings()
    c = create_mongo_client(cfg.MONGODB_URL)
    try:
        await verify_connection(c)
        db = c[cfg.MONGODB_DATABASE]
        sub_count = await db[ANNOTATION_SUBMISSIONS_COLLECTION].count_documents({})
        if sub_count > 0:
            raise SystemExit(f"ABORT: {sub_count} annotation submission(s) exist. Do NOT drop!")
        for name in (
            ANNOTATION_TASKS_COLLECTION,
            ANNOTATION_REVIEWERS_COLLECTION,
            ANNOTATION_SUBMISSIONS_COLLECTION,
            ANNOTATION_AUDIT_COLLECTION,
        ):
            await db.drop_collection(name)
            print(f"DROPPED_ONLY={name}")
        print("ROLLBACK_COMPLETE (users and analysis_history untouched)")
    finally:
        await close_mongo_client(c)

asyncio.run(rollback())
'@ | .\venv\Scripts\python.exe -
```
- The original `category_annotation_queue.csv` on disk is never modified by import or rollback.
- Existing `users` and `analysis_history` collections are completely untouched.
- If a single role was assigned to the wrong user before review started, dropping `annotation_reviewers` clears role slots without deleting the user accounts.
