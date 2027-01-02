# ScamShield AI — Milestone 11, Task 11.4 Report
# Sender & Reply-Address Mismatch Analysis

**Status:** `COMPLETED_AND_VERIFIED`  
**Scope:** Task 11.4 ONLY — additive, deterministic, offline sender/reply-address mismatch comparisons inside `email_header_service.py`.  
**Out of Scope (Not Started):** Task 11.5+ (no SPF, DKIM, DMARC, final phishing risk scoring, route wiring, MongoDB persistence, or frontend changes).

---

## 1. Implementation Details (`backend/app/services/email_header_service.py`)

Added `sender_mismatch_analysis` additively to `EmailSenderHeadersResult` (and `.to_dict()`), reusing Task 11.2 normalized addresses and duplicate/warning metadata with **zero duplicate header parsing**:

- **`from_reply_to`** comparison:
  - Missing/unparsed `From` or `Reply-To` → `status: "unavailable"`, `severity: "informational"`.
  - Multiple addresses or duplicate `From`/`Reply-To` headers → `status: "ambiguous"`, `severity: "informational"` *(never picks an arbitrary identity)*.
  - Exact normalized address match → `status: "match"`, `domain_mismatch: false`, `address_mismatch: false`, `severity: "informational"` (`from_reply_to_exact_match`).
  - Same domain, different local part → `status: "mismatch"`, `domain_mismatch: false`, `address_mismatch: true`, `severity: "low"` (`from_reply_to_local_part_mismatch`).
  - Different domain → `status: "mismatch"`, `domain_mismatch: true`, `address_mismatch: true`, `severity: "medium"` (`from_reply_to_domain_mismatch`).
- **`from_return_path`** comparison:
  - Missing/unparsed `From` or `Return-Path` (incl. RFC 5321 `<>` null bounce) → `status: "unavailable"`, `severity: "informational"` (`return_path_null_bounce` / `return_path_missing_or_unparsed`).
  - Multiple or duplicate headers → `status: "ambiguous"`, `severity: "informational"`.
  - Exact normalized domain match → `status: "match"`, `domain_mismatch: false`, `severity: "informational"` (`from_return_path_domain_match`).
  - Parent/subdomain relationship (guarded offline against multi-part ccTLD suffixes like `co.in` / `co.uk`) → `status: "mismatch"`, `domain_mismatch: true`, `severity: "informational"` (`from_return_path_subdomain_difference`).
  - Different domain → `status: "mismatch"`, `domain_mismatch: true`; detects neutral third-party ESP suffixes (`sendgrid.net`, `amazonses.com`, `mailgun.org`, etc.) and forwarding/bounce cues (`+caf_=`, `srs0=`, `srs1=`, `bounce`, `forward`, `list`) as `severity: "informational"` with explicit codes (`possible_third_party_mail_service`, `possible_forwarding_or_bounce_pattern`), otherwise `severity: "low"`.
- **`overall_note` (`SENDER_MISMATCH_NOTE`):** Explicitly clarifies that mismatches do **not** prove phishing and that submitted headers are untrusted.
- **Controlled enums:**
  - Statuses: `match`, `mismatch`, `unavailable`, `ambiguous`
  - Severities: `informational`, `low`, `medium`
- **Bug fixed during Task 11.4 testing:** Added `_coerce_header_str()` to safely handle `email.header.Header` objects returned by Python's `compat32` parser for non-ASCII internationalized domains (e.g., `alice@exämple.de`), preventing `AttributeError` across sender, `Received`, and `Message-ID` extraction.

---

## 2. Security & Privacy Protections
- **100% offline, stdlib-only:** AST check confirms zero `socket`, `urllib`, `http`, `requests`, `httpx`, `dns`, `dnspython`, `aiohttp`, or `smtplib` imports.
- **No phishing score or identity claim:** Display-name differences never trigger mismatch; display names are never trusted as verified identities.
- **Zero raw PII in `reason_codes` or `explanation`:** Diagnostic strings use fixed symbolic codes and neutral templates only.
- **Preserves existing bounds:** `25,000`-char cap, null-byte rejection, duplicate/address caps, and zero logging/persistence.

---

## 3. Files Created & Modified
- **Modified:** `backend/app/services/email_header_service.py` (additive mismatch analysis + `_coerce_header_str()` fix).
- **Created:** `backend/tests/test_email_header_mismatch.py` (`20` tests covering all 20 requested scenarios).
- **Created:** `milestone_11_task_11_4_report.md`.
- **Untouched:** Routes, schemas, Email V1 ML inference, `risk_scoring_service.py`, `history_service.py`, MongoDB, `backend/.env`, frontend, Message V2/V3, RAG modules, and Git state.

---

## 4. Verification Results
```powershell
.\venv\Scripts\python.exe -m py_compile app/services/email_header_service.py tests/test_email_header_mismatch.py
.\venv\Scripts\python.exe -m unittest tests/test_email_header_mismatch.py tests/test_email_header_received_msgid.py tests/test_email_header_service.py tests/test_email_header_input.py tests/test_detection.py tests/test_risk_and_history.py -q
```
- **Initial run:** `78 / 79 passed`, `1` error (`test_14_internationalized_domain_handling` exposed `email.header.Header` under `compat32`).
- **Post-fix rerun:** **`Ran 79 tests in 3.580s — OK (skipped=1)`**
  - `test_email_header_mismatch.py` (Task 11.4): **`20 / 20 passed`**
  - `test_email_header_received_msgid.py` (Task 11.3): **`20 / 20 passed`**
  - `test_email_header_service.py` (Task 11.2): **`19 / 19 passed`**
  - `test_email_header_input.py` (Task 11.1): **`9 / 9 passed`**
  - `test_detection.py` + `test_risk_and_history.py`: **`10 / 10 passed`**, `1 skipped` *(live MongoDB test requires `RUN_LIVE_MONGO_TESTS=1`)*
- **Protected ML artifacts:** **`7 / 7` SHA-256 hashes MATCH**.

---

## 5. Known Limitations
- **Offline public-suffix list:** `_MULTIPART_PUBLIC_SUFFIXES` covers common multi-part ccTLDs offline; obscure registries are not queried over DNS.
- **Third-party ESP hints are informational only:** Matching a bounce domain suffix never verifies authenticity (attackers can also abuse ESPs or forge `Return-Path`).
- **Standalone service:** Not yet wired to `POST /api/v1/detect/email`, risk scoring, MongoDB summary persistence, or frontend UI (later Milestone 11 tasks).
