# ScamShield AI — M13 Live MongoDB Integration Test Preparation

**Date:** 2027-01-02  
**Repository:** `C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI`  
**Source Report:** `docs/reports/milestone-13/final-remediation-verification.md`  
**Mode:** **Preparation Only** *(zero connections to or modifications of `scamshield_ai`; zero changes to `.env`, credentials, reviewer accounts, annotation records, or Git state; zero live tests executed)*

---

## 1. Current MongoDB Test Configuration

| Setting / Check | Observed State | Notes |
|---|---|---|
| `backend/.env` keys | `MONGODB_URL`, `MONGODB_DATABASE`, `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `ASSISTANT_LLM_PROVIDER`, `GEMINI_ENABLED`, `GEMINI_API_KEY`, `GEMINI_MODEL` | Values never printed or modified. |
| `MONGODB_URL` scheme & locality | `mongodb://` (`MONGODB_URL_IS_LOCAL=True`) | Local MongoDB server (no Atlas/SRV remote host). |
| Development database name | `scamshield_ai` | **Protected — do NOT target with live tests.** |
| Local Windows `MongoDB` service | **`Running`** (`StartType: Automatic`) | Local `mongod` is available to host an isolated test DB. |
| Process env `RUN_LIVE_MONGO_TESTS` | `None` (unset) | Cause of all 7 skipped tests. |
| Process env `MONGODB_URL` / `MONGODB_DATABASE` | Unset (`False` / `None`) | Defaults to `backend/.env` unless overridden in shell. |
| `Settings` precedence (`backend/app/core/config.py`) | `pydantic-settings` `BaseSettings` | Process env vars override `backend/.env` cleanly — setting `$env:MONGODB_DATABASE` isolates all 7 tests **without editing `.env`**. |

### Why All Seven Live MongoDB Tests Were Skipped
Every one of the 7 live integration test classes is guarded with `@unittest.skipUnless(os.getenv("RUN_LIVE_MONGO_TESTS") == "1", ...)` so routine offline test runs never connect to or write into a real database.

---

## 2. All Seven Skipped Live MongoDB Integration Tests

| # | File & Test Method | Purpose | Settings Source | Cleanup Mechanism | Safety Note |
|---|---|---|---|---|---|
| 1 | `tests/test_database.py:396` — `LiveMongoDBIntegrationTests.test_live_connect_indexes_health_and_shutdown` | Live ping, `/health` & `/health/database`, verifies `users` & `analysis_history` collections and index definitions, clean shutdown. | `Settings()` | Read/index-only (inserts zero user docs) | Safe; creates configured DB collections/indexes only. *(Does not yet assert the 4 M13 `annotation_*` collections live.)* |
| 2 | `tests/test_auth.py:429` — `AuthLiveMongoDBIntegrationTests.test_live_register_duplicate_login_me_inactive_and_cleanup` | Live register, Argon2id hashing check, duplicate `409` via unique index, concurrent race check, login, `/me`, inactive user block. | `Settings()` | `delete_many({"email": {"$regex": r"^task63_(test|race)_.*@example\.com$"}})` in `finally` | Safe in isolated DB. |
| 3 | `tests/test_profile_update.py:79` — `LiveProfileUpdateTests.test_patch_me_validation_security_and_isolation` | Live `PATCH /api/v1/auth/me` auth (`401`), validation (`422`), profile update, and cross-user isolation. | `get_settings()` | `delete_many({"_id": {"$in": created_oids}})` on `users` in `finally` | Safe in isolated DB. |
| 4 | `tests/test_account_reference_id.py:98` — `LiveAccountReferenceIdTests.test_backfill_idempotence_uniqueness_and_non_auth` | Live backfill of missing `account_reference_id`, idempotence, uniqueness, and non-auth check. | `get_settings()` | `delete_many` on `created_oids` in `analysis_history` & `users` in `finally` | **Runs `backfill_missing_account_reference_ids(db)` across all `users` in the target DB — MUST use an isolated DB, never `scamshield_ai`.** |
| 5 | `tests/test_dashboard.py:452` — `LiveMongoDashboardTests.test_live_dashboard_aggregation_and_isolation` | Live dashboard summary/recent MongoDB aggregation and cross-user isolation. | `get_settings()` | `delete_many` on `created_user_oids` in `analysis_history` & `users` in `finally` | Safe in isolated DB. |
| 6 | `tests/test_risk_and_history.py:476` — `RiskAndHistoryLiveIntegrationTests.test_live_detection_persistence_and_user_isolation` | Live detection persistence into `analysis_history`, risk scoring, and cross-user `404` isolation. | `Settings()` | `delete_many` on test `oids` (`analysis_history`) & `[email_a, email_b]` (`users`) in `finally` | Safe in isolated DB. |
| 7 | `tests/test_assistant.py:1163` — `AssistantLiveMongoTests.test_live_mongo_user_isolation` | Live assistant context isolation between two synthetic users and their history records. | `get_settings()` | `delete_many` on `[rec_a, rec_b]` & `[user_a, user_b]` in `finally` | Set `ASSISTANT_LLM_PROVIDER=none` & `GEMINI_ENABLED=false` to prevent accidental live Gemini calls. |

---

## 3. Isolation & Cleanup Safeguards

1. **Database-level isolation (mandatory):** Set `$env:MONGODB_DATABASE = "scamshield_ai_test_m13"` in the PowerShell session **before** invoking Python. Because `pydantic-settings` prioritizes process env vars over `backend/.env`, `scamshield_ai` is never opened or modified.
2. **Double-guard abort before running:** Confirm `$env:MONGODB_DATABASE -ne "scamshield_ai"` and `$env:MONGODB_DATABASE -match "_test"` inside the command before running tests.
3. **LLM isolation:** Set `$env:ASSISTANT_LLM_PROVIDER = "none"` and `$env:GEMINI_ENABLED = "false"` so `test_assistant.py` cannot trigger live Gemini API requests.
4. **No `.env` changes:** All overrides are ephemeral shell-session variables; clear them when finished (`Remove-Item Env:...`).
5. **No annotation/reviewer mutations:** None of the 7 tests create reviewer assignments in `annotation_reviewers` or import `category_annotation_queue.csv` into `annotation_tasks`.
6. **Note on `drop_database`:** None of the 7 tests drop the database automatically; each deletes its own synthetic documents in `finally`. An explicit, name-guarded drop command for `scamshield_ai_test_m13` is provided below for complete post-run teardown.

---

## 4. Exact Execution Commands (Run Only After Explicit Operator Approval)

### Step A — Verify Isolation Target & Execute All 7 Live Tests
```powershell
Set-Location "C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI\backend"

# Session-only isolated overrides (does NOT edit backend/.env)
$env:MONGODB_DATABASE = "scamshield_ai_test_m13"
$env:RUN_LIVE_MONGO_TESTS = "1"
$env:ASSISTANT_LLM_PROVIDER = "none"
$env:GEMINI_ENABLED = "false"

# Mandatory safety abort if database name is NOT clearly a test DB
if ($env:MONGODB_DATABASE -eq "scamshield_ai" -or $env:MONGODB_DATABASE -notmatch "_test") {
    throw "ABORT: Refusing to run live tests against non-isolated database '$env:MONGODB_DATABASE'!"
}

.\venv\Scripts\python.exe -m unittest `
    tests.test_database.LiveMongoDBIntegrationTests `
    tests.test_auth.AuthLiveMongoDBIntegrationTests `
    tests.test_profile_update.LiveProfileUpdateTests `
    tests.test_account_reference_id.LiveAccountReferenceIdTests `
    tests.test_dashboard.LiveMongoDashboardTests `
    tests.test_risk_and_history.RiskAndHistoryLiveIntegrationTests `
    tests.test_assistant.AssistantLiveMongoTests -v
```

### Step B — Optional Teardown of ONLY the Isolated Test Database
```powershell
@'
import asyncio
from app.core.config import get_settings
from app.database.mongodb import close_mongo_client, create_mongo_client, verify_connection

async def cleanup():
    cfg = get_settings()
    if cfg.MONGODB_DATABASE == "scamshield_ai" or "_test" not in cfg.MONGODB_DATABASE:
        raise RuntimeError(f"ABORT: Refusing to drop non-test DB: {cfg.MONGODB_DATABASE}")
    client = create_mongo_client(cfg.MONGODB_URL)
    try:
        await verify_connection(client)
        await client.drop_database(cfg.MONGODB_DATABASE)
        print(f"DROPPED_ISOLATED_TEST_DB={cfg.MONGODB_DATABASE}")
    finally:
        await close_mongo_client(client)

asyncio.run(cleanup())
'@ | .\venv\Scripts\python.exe -
```

### Step C — Clear Ephemeral Session Environment Variables
```powershell
Remove-Item Env:RUN_LIVE_MONGO_TESTS, Env:MONGODB_DATABASE, Env:ASSISTANT_LLM_PROVIDER, Env:GEMINI_ENABLED -ErrorAction SilentlyContinue
```

---

## 5. Remaining Blockers / Follow-Ups

1. **Operator approval required to execute Step A:** Live tests were intentionally **not** run during this preparation-only step.
2. **Test coverage gap (minor, non-blocking):** `LiveMongoDBIntegrationTests` asserts `users` and `analysis_history` indexes live, but does not yet include assertions for the 4 M13 `annotation_*` collections and unique indexes live.
3. **No live annotation setup performed:** Importing `category_annotation_queue.csv` and assigning real human reviewer accounts remain separate operator-approved steps.
4. **No live Gemini test covered here:** Live Gemini verification remains disabled during Step A (`GEMINI_ENABLED=false`).
