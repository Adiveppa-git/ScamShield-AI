# ScamShield AI — Milestone 11, Task 11.7 Report
# Offline DMARC Authentication Result Extraction & Analysis

**Status:** `COMPLETED_AND_VERIFIED`  
**Scope:** Task 11.7 ONLY — additive, offline DMARC claim extraction (plus separate unverified ARC handling) with fail-closed evidence trust classification inside `email_header_service.py`.  
**Out of Scope (Not Started):** Tasks 11.8–11.9 (no final phishing risk scoring, DNS/policy evaluation, route wiring, MongoDB persistence, or frontend changes).

---

## 1. DMARC Parsing Design (`backend/app/services/email_header_service.py`)

Added `dmarc_analysis` additively to `EmailSenderHeadersResult` (and `.to_dict()`), reusing Task 11.5–11.6 helpers (`_extract_domain_only_token`, `_clean_dkim_tag_token`, `_append_unique`, `_coerce_header_str`, `MAX_AUTH_HEADERS_PER_FIELD`, and `trusted_authserv_ids`):

- **Sources parsed:**
  - `Authentication-Results` (`authentication_results`)
  - `ARC-Authentication-Results` (`arc_authentication_results`) — supports optional leading `i=<hop>` prefix and is **strictly separated** from ordinary `Authentication-Results`.
- **Both real-world formats supported:** Parenthetical RFC 8601 format (`dmarc=pass (p=REJECT sp=QUARANTINE dis=NONE) header.from=...`) AND unparenthesized `key=value` tokens (`p=`, `sp=`, `dis=`, `disposition=`, `spf=`/`aspf=`, `dkim=`/`adkim=`, `header.from=`).
- **Recognized statuses:** `pass`, `fail`, `bestguesspass`, `none`, `temperror`, `permerror`, `unknown`.
- **Additive `dmarc_analysis` fields:**
  - `status`, `evidence_trust`, `evidence_sources`, `header_from_domain`, `disposition`, `published_policy`, `subdomain_policy`, `spf_alignment`, `dkim_alignment`, `alignment_source`, `authentication_service_ids`, `conflicting_results`, `observed_statuses`, `warnings`, `explanation`.

---

## 2. Result vs. Policy & Alignment Reporting Distinction

- **Result vs. published policy:** `published_policy` (`p=`) and `subdomain_policy` (`sp=`) are stored strictly separately from `status`. A reported `p=reject` never implies `dmarc=pass` (verified explicitly in `test_02_dmarc_fail_distinct_from_policy`).
- **Reported vs. calculated alignment:** `spf_alignment` and `dkim_alignment` reflect **only** values explicitly reported inside the DMARC header segment (`alignment_source: "reported_header_claim"` or `"not_reported"`). This service never independently asserts DMARC alignment from incomplete or untrusted evidence.

---

## 3. ARC Evidence Handling & Fail-Closed Trust Model

| Condition | `evidence_trust` | `status` |
|---|---|---|
| No DMARC claim in `Authentication-Results` or `ARC-Authentication-Results` | `unavailable` | `none` |
| `> 1` distinct DMARC statuses across claims (including AR vs. ARC) | `conflicting` (`conflicting_results: true`) | `unknown` *(never silently selects one)* |
| `ARC-Authentication-Results` only — **even when `authserv_id` matches `trusted_authserv_ids`** | `unverified` (`arc_evidence_unverified`) | observed status |
| Ordinary `Authentication-Results`, no `trusted_authserv_ids` match *(default)* | `unverified` | observed status |
| Ordinary `Authentication-Results` matching caller's explicit `trusted_authserv_ids` | `trusted` | observed status *(still notes no independent DNS check)* |

- **Zero hardcoded trusted providers:** `mx.google.com`, `protection.outlook.com`, `mta.yahoo.com`, etc. remain `unverified` without explicit configuration.

---

## 4. Security & Privacy Protections
- **100% offline, stdlib-only:** AST test confirms zero `socket`, `urllib`, `http`, `requests`, `httpx`, `dns`, `dnspython`, `aiohttp`, `smtplib`, `dkim`, `dkimpy`, `dmarc`, `checkdmarc`, or `cryptography` imports.
- **Zero raw PII leakage:** `header.from` extracts domain only; warnings are symbolic codes only; `explanation` never echoes raw email addresses.
- **Bounded work:** `MAX_AUTH_HEADERS_PER_FIELD = 10`, `MAX_DKIM_TOKEN_LENGTH = 64`, `25,000`-char cap, null-byte rejection, linear-time scanning (no unsafe regexes).
- **Existing outputs unchanged:** `spf_analysis`, `dkim_analysis`, and `sender_mismatch_analysis` verified untouched.

---

## 5. Files Created & Modified
- **Modified:** `backend/app/services/email_header_service.py` (additive DMARC + separate ARC analysis).
- **Created:** `backend/tests/test_email_header_dmarc.py` (`14` test methods covering all `25` requested scenarios).
- **Created:** `milestone_11_task_11_7_report.md`.
- **Untouched:** Routes, schemas, Email V1 ML inference, `risk_scoring_service.py`, `history_service.py`, MongoDB, `backend/.env`, frontend, Message V2/V3, RAG modules, and Git state.

---

## 6. Verification Results
```powershell
.\venv\Scripts\python.exe -m py_compile app/services/email_header_service.py tests/test_email_header_dmarc.py
.\venv\Scripts\python.exe -m unittest tests/test_email_header_dmarc.py tests/test_email_header_dkim.py tests/test_email_header_spf.py tests/test_email_header_mismatch.py tests/test_email_header_received_msgid.py tests/test_email_header_service.py tests/test_email_header_input.py tests/test_detection.py tests/test_risk_and_history.py -q
```
- **Overall:** **`Ran 125 tests in 3.714s — OK (skipped=1)`**
  - `tests/test_email_header_dmarc.py` (Task 11.7): **`14 / 14` methods passed** (all 25 scenarios covered)
  - `tests/test_email_header_dkim.py` (Task 11.6): **`15 / 15` passed**
  - `tests/test_email_header_spf.py` (Task 11.5): **`17 / 17` passed**
  - `tests/test_email_header_mismatch.py` (Task 11.4): **`20 / 20` passed**
  - `tests/test_email_header_received_msgid.py` (Task 11.3): **`20 / 20` passed**
  - `tests/test_email_header_service.py` (Task 11.2): **`19 / 19` passed**
  - `tests/test_email_header_input.py` (Task 11.1): **`9 / 9` passed**
  - `tests/test_detection.py` + `tests/test_risk_and_history.py`: **`10 / 10` passed`**, `1 skipped` *(live MongoDB test requires `RUN_LIVE_MONGO_TESTS=1`)*
- **Protected ML artifacts:** **`7 / 7` SHA-256 hashes MATCH**.

---

## 7. Known Limitations
- **No independent DNS DMARC policy lookup or ARC chain validation:** Submitted headers remain untrusted without an explicitly configured `trusted_authserv_ids` policy, and ARC chains are never cryptographically verified or elevated to `trusted`.
- **No phishing risk scoring, route wiring, MongoDB summary persistence, or UI integration yet:** Intentionally excluded until Tasks 11.8–11.9.
