# ScamShield AI — Milestone 11, Task 11.2 Report
# Extract `From`, `Reply-To`, and `Return-Path` Email Header Fields

**Status:** `COMPLETED_AND_VERIFIED`  
**Scope:** Task 11.2 ONLY — standalone offline parser extracting `From`, `Reply-To`, and `Return-Path` from untrusted raw email headers.  
**Out of Scope (Not Started):** Task 11.3+ (no SPF, DKIM, DMARC, `Received`, `Message-ID`, sender-mismatch detection, risk scoring, or UI integration).

---

## 1. Parser Design (`backend/app/services/email_header_service.py`)

- **Standard-library only:** `email.parser.BytesParser(policy=email.policy.compat32)`, `email.header.decode_header`, `email.utils.getaddresses`, `dataclasses`, and `typing` — zero external libraries, zero regex backtracking risk, zero DNS/network imports.
- **Why `compat32` + per-header decoding:** Preserves every raw duplicate header occurrence verbatim, prevents `policy.default` exceptions on malformed angle-bracket/charset inputs, and isolates parsing strictly to the header block (`headersonly=True`).
- **Structured Output (`EmailSenderHeadersResult`):**
  - `from_addresses`: `list[str]` (safely normalized lowercase addresses)
  - `from_display_names`: `list[str]` (untrusted, decoded, control-char-sanitized display names)
  - `reply_to_addresses`: `list[str]`
  - `reply_to_display_names`: `list[str]`
  - `return_path_addresses`: `list[str]`
  - `field_presence`: `{"from": bool, "reply_to": bool, "return_path": bool}`
  - `duplicate_fields`: `list[str]`
  - `parse_warnings`: `list[str]` *(safe symbolic warning codes only — never raw header text or PII)*
- **Neutral semantics:** Display names are **never** treated as verified identities. Missing `Reply-To` or `Return-Path` is normal and **never** flagged as malicious. `Return-Path: <>` (RFC 5321 null reverse-path bounce) is handled gracefully (`return_path_null_bounce` warning, `field_presence["return_path"] = True`).
- **Reuses Task 11.1 limit:** Imports `EMAIL_HEADERS_MAX_CHARS = 25000` directly from `app.schemas.detection`.

---

## 2. Supported Header Formats
- Standard RFC 5322 `From`, `Reply-To`, and `Return-Path` headers.
- Folded / multiline headers (space and tab continuation lines).
- RFC 2047 encoded display names (`=?UTF-8?B?...?=`, `=?UTF-8?Q?...?=`) and unknown-charset fallback.
- Quoted display names containing commas or parentheses (e.g., `"Doe, Jane (Support)"`).
- Internationalized display names and conservative Unicode domain label support.
- Multiple addresses in `From` and `Reply-To`.
- Missing fields and duplicate header occurrences.
- Malformed lines, broken angle brackets, empty header values, and RFC 5321 `Return-Path: <>`.

---

## 3. Security Protections
- **Input guards (`EmailHeaderParseError`):** Rejects non-string input, empty/whitespace-only input, null bytes (`\x00`), and strings exceeding `25,000` characters.
- **Header-block isolation:** Normalizes CRLF/CR/LF and stops at the first embedded blank line (`embedded_blank_line_stopped_header_block`), preventing injected post-blank-line headers or body lines from being parsed.
- **Resource bounds:**
  - `MAX_DUPLICATE_HEADERS_PER_FIELD = 10`
  - `MAX_ADDRESSES_PER_FIELD = 20`
  - `MAX_DISPLAY_NAME_LENGTH = 256`
  - `MAX_EMAIL_ADDRESS_LENGTH = 320` (RFC 5321)
  - `MAX_LOCAL_PART_LENGTH = 64` / `MAX_DOMAIN_LENGTH = 253`
- **No unbounded regexes:** Uses linear-time character-set checks and string slicing.
- **Privacy & offline guarantee:** Zero logging of raw headers or PII, zero HTML rendering/execution, zero MongoDB persistence, and zero DNS/network imports (AST-verified in `test_19_no_network_or_dns_dependencies`).
- **Original input immutability:** Caller's `raw_headers` string is never mutated.

---

## 4. Files Created & Modified

### Created
- `backend/app/services/email_header_service.py`
- `backend/tests/test_email_header_service.py`
- `milestone_11_task_11_2_report.md`

### Modified
- **None.** Existing routes, schemas, Email V1 ML inference, risk scoring, MongoDB logic, frontend, `.env`, Message V2/V3, RAG modules, and Git state remain untouched.

---

## 5. Test Results

Command executed from `backend/`:
```powershell
.\venv\Scripts\python.exe -m py_compile app/services/email_header_service.py tests/test_email_header_service.py
.\venv\Scripts\python.exe -m unittest tests/test_email_header_service.py tests/test_email_header_input.py tests/test_detection.py tests/test_risk_and_history.py -v
```

- **Overall:** **`Ran 39 tests in 3.763s — OK (skipped=1)`**
  - `tests/test_email_header_service.py`: **`19 / 19 passed`** (covers normal headers, missing Reply-To/Return-Path/all three, folded multiline, RFC 2047 encoded & UTF-8 display names, quoted display names, multiple `From`/`Reply-To`, duplicate `From`/`Reply-To`/`Return-Path`, malformed addresses + `<>`, empty header values, null-byte rejection, oversized/empty input rejection, header injection + malformed line skipping + zero PII in warnings, duplicate/address caps, and AST no-network/no-DNS check).
  - `tests/test_email_header_input.py` (Task 11.1): **`9 / 9 passed`** (backward compatibility confirmed).
  - `tests/test_detection.py` + `tests/test_risk_and_history.py`: **`10 / 10 passed`**, `1 skipped` *(live MongoDB integration test skipped without `RUN_LIVE_MONGO_TESTS=1`)*.
- **Backend lint/type tools:** No `ruff`/`mypy` config present in `backend/`; syntax verified via `py_compile`.

---

## 6. Backward Compatibility & Protected Artifact Integrity
- Zero changes to existing API contracts, Email V1 prediction behavior, or MongoDB persistence.
- **All `7 / 7` protected ML artifacts matched baseline SHA-256 hashes:**
  - `email_phishing_model.joblib`: **MATCH**
  - `message_scam_model.joblib` (V1): **MATCH**
  - `message_scam_model_v2.joblib` (V2): **MATCH**
  - `url_phishing_model.joblib`: **MATCH**
  - `email_vectorizer.joblib`: **MATCH**
  - `message_vectorizer.joblib`: **MATCH**
  - `url_feature_columns.json`: **MATCH**

---

## 7. Known Limitations
- **Case folding on local-part:** Both local-part and domain are lowercased for consistent downstream comparison, even though RFC 5321 technically allows case-sensitive local-parts in rare servers.
- **No route/UI wiring yet:** `parse_sender_headers` is a standalone service ready for subsequent Milestone 11 tasks (not yet called by `POST /api/v1/detect/email`).
- **No spoofing/authentication checks yet:** SPF, DKIM, DMARC, `Received`, `Message-ID`, mismatch detection, and risk integration belong to later Milestone 11 tasks and have **not** been started.
