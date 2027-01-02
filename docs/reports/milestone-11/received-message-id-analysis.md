# ScamShield AI — Milestone 11, Task 11.3 Report
# Analyse `Received` and `Message-ID` Email Headers

**Status:** `COMPLETED_AND_VERIFIED`  
**Scope:** Task 11.3 ONLY — additive offline extraction and conservative structural analysis of `Received` and `Message-ID` headers inside `email_header_service.py`.  
**Out of Scope (Not Started):** Task 11.4+ (no SPF, DKIM, DMARC, sender/reply mismatch detection, phishing risk scoring, route wiring, or UI changes).

---

## 1. Implementation Summary (`backend/app/services/email_header_service.py`)

Extended `EmailSenderHeadersResult` **additively** (preserving 100% of Task 11.2 fields and behavior):

### A. `Received` Header Analysis (`_parse_received_headers`)
- Extracts all `Received` occurrences preserving **exact original order** (`index: 0, 1, 2, ...`).
- Tracks total `received_count` and parses at most **`MAX_RECEIVED_HEADERS = 20`** entries (emitting `received_headers_truncated` if exceeded).
- Parses `from`, `by`, `with`, `id`, and `for` components via a **bounded linear-time keyword scan** (comment-stripped, zero backtracking regexes; components capped at `253` chars).
- Extracts timestamps after the last `;` using stdlib `email.utils.parsedate_to_datetime`, requiring timezone awareness and plausible year (`1970–2100`); emits symbolic warnings for missing, invalid, ambiguous-timezone, or out-of-range timestamps.
- Reports `missing_components` conservatively (`from`, `by`, `with`, `id`, `timestamp`; optional `for` is never flagged missing).
- Detects exact duplicate hops via SHA-256 of normalized text (`is_duplicate: true` + `received_duplicate_entries_detected`).
- Explicitly marks every hop **`trust_status: "unverified"`** and attaches **`received_trust_note`**:
  > *"Received headers can be forged or altered before trusted infrastructure receives the message. Do not treat unverified Received hops as authoritative."*

### B. `Message-ID` Header Analysis (`_parse_message_id_header`)
- Extracts `message_id`, normalized `message_id_domain`, `message_id_present`, `message_id_valid`, and symbolic `message_id_warnings`.
- Validates basic RFC 5322 `<local@domain>` structure (bracketed, single `@`, no whitespace/control chars, bounded `MAX_MESSAGE_ID_LENGTH = 320`, `local <= 128`, valid domain).
- Handles missing (`message_id_missing`), empty (`message_id_empty`), duplicated (`message_id_duplicate`), and malformed (`message_id_malformed`) values safely.
- Flags unusual domain structure (`[IP]` literal, numeric labels, or `>= 5` labels) with neutral code `message_id_unusual_domain_structure` — **never** treating it as proof of phishing.
- Attaches **`message_id_identity_note`**:
  > *"The Message-ID domain does not prove sender identity, and an unusual domain alone is not evidence of phishing."*

### Additive Output Fields
- `received_count`, `received_entries`, `received_parse_warnings`, `received_trust_note`
- `message_id`, `message_id_domain`, `message_id_present`, `message_id_valid`, `message_id_warnings`, `message_id_identity_note`

---

## 2. Security & Privacy Protections
- **100% offline, stdlib-only:** AST check confirms zero `socket`, `urllib`, `http`, `requests`, `httpx`, `dns`, `dnspython`, `aiohttp`, or `smtplib` imports.
- **Zero IP/server reputation claims:** No IP or hostname is labeled malicious.
- **Zero PII leakage in diagnostics:** All warnings are fixed symbolic codes (never raw headers, addresses, or hostnames).
- **Existing input guards preserved:** `25,000`-char cap, null-byte rejection, empty/whitespace rejection, embedded blank-line header-block isolation, and malformed line skipping.
- **Zero persistence & zero logging:** Nothing written to MongoDB or logs.

---

## 3. Files Created & Modified
- **Modified:** `backend/app/services/email_header_service.py` (additive extension only).
- **Created:** `backend/tests/test_email_header_received_msgid.py` (`20` test methods covering all 21 requested scenarios + `to_dict()`).
- **Created:** `milestone_11_task_11_3_report.md`.
- **Untouched:** `backend/app/services/detection_service.py`, `backend/app/api/v1/detection.py`, `backend/app/schemas/detection.py`, `backend/app/services/history_service.py`, `backend/.env`, MongoDB, frontend, Message V2/V3, RAG modules, and Git state.

---

## 4. Verification Results

Command executed from `backend/`:
```powershell
.\venv\Scripts\python.exe -m py_compile app/services/email_header_service.py tests/test_email_header_received_msgid.py
.\venv\Scripts\python.exe -m unittest tests/test_email_header_received_msgid.py tests/test_email_header_service.py tests/test_email_header_input.py tests/test_detection.py tests/test_risk_and_history.py -v
```

- **Overall:** **`Ran 59 tests in 3.620s — OK (skipped=1)`**
  - `tests/test_email_header_received_msgid.py` (Task 11.3): **`20 / 20 passed`**
  - `tests/test_email_header_service.py` (Task 11.2): **`19 / 19 passed`**
  - `tests/test_email_header_input.py` (Task 11.1): **`9 / 9 passed`**
  - `tests/test_detection.py` + `tests/test_risk_and_history.py`: **`10 / 10 passed`**, `1 skipped` *(live MongoDB test requires `RUN_LIVE_MONGO_TESTS=1`)*
- **Python compilation (`py_compile`):** Passed cleanly.
- **Protected ML artifact integrity:** **`7 / 7` SHA-256 hashes MATCH** (`email_phishing_model.joblib`, `message_scam_model.joblib`, `message_scam_model_v2.joblib`, `url_phishing_model.joblib`, `email_vectorizer.joblib`, `message_vectorizer.joblib`, `url_feature_columns.json`).

---

## 5. Known Limitations
- **Comment-stripped clause scan:** Complex nested RFC 5322 comments inside `Received` headers are stripped prior to tokenizing `from`/`by`/`with`/`id`/`for`, so IP literals stored exclusively inside parenthetical comments (e.g., `(host [198.51.100.10])`) are intentionally omitted rather than parsed aggressively.
- **No route/UI/risk integration yet:** `parse_sender_headers` remains a standalone service pending later Milestone 11 tasks.
- **No sender/reply mismatch, SPF/DKIM/DMARC, or spoofing scoring:** Intentionally excluded per Task 11.3 scope.
