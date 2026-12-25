# ScamShield AI — Email Dataset Cleaning Report (Task 4.1)

**Source Dataset:** `backend/datasets/raw/email/CEAS_08.csv` (Zenodo record 8339691)  
**Cleaned Output:** `backend/datasets/processed/email/email_cleaned.csv`  
**Cleaning Script:** `backend/app/ml/email_detection/preprocess.py`  
**Raw MD5 Before:** `1F0D59191EEC892A709995D48CD8DECB`  
**Raw MD5 After:** `1F0D59191EEC892A709995D48CD8DECB` (**UNCHANGED**)  
**Cleaned Output MD5:** `2A07947AF2070E2C833490D87AEFB86E` (`65,283,912` bytes, UTF-8, LF line endings)

> **Scope Note:** This step performs **data cleaning only**. No train/test split, TF-IDF vectorization, ML model training, or modifications to message/URL datasets were performed.

---

## 1. Before vs. After Summary

| Metric | Raw (`CEAS_08.csv`) | Cleaned (`email_cleaned.csv`) | Change / Notes |
|---|---:|---:|---|
| **Rows** | `39,154` | `39,154` | `0` rows removed |
| **Columns** | `7` | `7` | Original schema preserved |
| **File Size (bytes)** | `67,902,056` | `65,283,912` | `-2,618,144` B (`-3.86%`, whitespace & control chars only) |
| **Missing Cells (`NaN` via default read)** | `490` | `490` *(empty strings)* | See Section 2 (`keep_default_na=False` reports `0` nulls) |
| **Missing `body` / empty `body`** | `0` | `0` | Required text field fully populated |
| **Exact Full-Row Duplicates** | `0` | `0` | None present |
| **Normalized `(subject, body)` Duplicates** | `0` *(raw)* | `171` *(extra rows)* | Retained & flagged for Milestone 5 (Section 3) |
| **Control Characters (excl. `\n`, `\r`, `\t`)** | `56` cells | `0` cells | All removed safely |
| **Non-breaking spaces (`\xa0`) in `body`** | `1,045` rows | `0` rows | Normalized to ASCII space `' '` |
| **Carriage returns (`\r`) in `body`** | `100` rows | `0` rows | Normalized to `\n` |
| **Rows containing `http(s)://` or `www.`** | `26,696` | `26,696` | `100.0%` preserved |
| **Total URL-prefix occurrences in `body`** | `218,164` | `218,164` | `100.0%` preserved |
| **Min / Max `body` length (chars)** | `14` / `143,996` | `11` / `140,553` | Slight reduction from whitespace trimming |

### Schema and Data Types

All 7 original columns are preserved in order:

| Column | Raw Dtype | Cleaned Dtype (`keep_default_na=False`) | Notes |
|---|---|---|---|
| `sender` | `object` | `object` (string) | Single-line whitespace & control-char cleanup |
| `receiver` | `object` | `object` (string) | Single-line cleanup; missing filled with `""` |
| `date` | `object` | `object` (string) | Single-line cleanup |
| `subject` | `object` | `object` (string) | Single-line cleanup; missing filled with `""` |
| `body` | `object` | `object` (string) | Conservative multiline cleanup; URLs & punctuation preserved |
| `label` | `int64` | `int64` | Preserved: `0` = Legitimate, `1` = Phishing |
| `urls` | `int64` | `int64` | Original binary flag preserved (`0` / `1`) |

---

## 2. Missing-Value Analysis & Handling

| Column | Raw Missing (`NaN`) | Empty Strings After Cleaning | Label Split of Missing Rows | Handling Decision |
|---|---:|---:|---|---|
| `sender` | `0` | `0` | — | No action needed |
| `receiver` | `462` | `462` (`""`) | `0` (Legitimate): `459` · `1` (Phishing): `3` | Filled with `""` to preserve `462` valid records without introducing synthetic tokens |
| `date` | `0` | `0` | — | No action needed |
| `subject` | `28` | `28` (`""`) | `0` (Legitimate): `15` · `1` (Phishing): `13` | Filled with `""` to preserve `28` valid email bodies without polluting text with fake tokens like `"unknown"` |
| `body` | `0` | `0` | — | All records contain non-empty body text |
| `label` | `0` | `0` | — | Strict validation passed (`{0, 1}` only) |
| `urls` | `0` | `0` | — | Strict validation passed (`{0, 1}` only) |
| **Total** | **`490`** | **`490`** | — | **0 rows dropped** |

> **Important CSV Round-Trip Note:** Because `receiver` and `subject` missing values are stored as empty strings `""`, reading `email_cleaned.csv` with default `pd.read_csv()` re-interprets empty cells as `NaN` (`462` in `receiver`, `28` in `subject`). Reading with `pd.read_csv(..., keep_default_na=False)` confirms **`0` nulls** and `462`/`28` intentional empty strings.

> **Bias Warning for Milestone 5:** Missing `receiver` is heavily skewed toward legitimate mail (`459` legitimate vs `3` phishing). Do **not** blindly include `receiver` (or its missingness) as a predictive feature in the email phishing classifier.

---

## 3. Duplicate Analysis & Deduplication Decision

| Duplicate Check | Raw Count | Cleaned Count | Label Conflicts | Decision |
|---|---:|---:|---:|---|
| Exact full-row duplicates | `0` | `0` | `0` | No rows removed |
| Raw `(subject, body)` duplicates | `0` | — | — | Whitespace differences hid duplicates in raw form |
| Normalized `(subject, body)` duplicates | — | **`171` extra rows** (`234` rows total) | **`0`** | **Retained in `email_cleaned.csv`** |

- Breakdown of the `171` extra normalized `(subject, body)` rows: **`159` phishing (`1`)**, **`12` legitimate (`0`)**.
- Inspection confirmed these are **distinct email deliveries** (different `sender`, `receiver`, and `date` headers) belonging to repeated spam/phishing campaigns (e.g., identical subject/body delivered to multiple `gvc.ceas-challenge.cc` recipients).
- **Decision:** Keep all `39,154` records in `email_cleaned.csv` because there are zero exact full-row duplicates and no silent data loss occurs.
- **Leakage Warning for Milestone 5:** When training a text classifier using only `(subject, body)`, **deduplicate or group by normalized `(subject, body)` before train/test splitting** so identical campaign emails do not appear in both training and test sets.

---

## 4. Invalid Records Removed

- **Empty/missing `body` records:** `0` found, `0` removed (minimum cleaned body length is `11` characters; minimum raw body length was `14` characters).
- **Invalid/unexpected `label` values:** `0` found (only `0` and `1`).
- **Invalid/unexpected `urls` flag values:** `0` found (only `0` and `1`).
- **Very short bodies (`<= 10` chars raw):** `0` found.

---

## 5. Label Distribution Before & After Cleaning

| Label | Meaning (per Zenodo 8339691) | Raw Count | Raw % | Cleaned Count | Cleaned % |
|---:|---|---:|---:|---:|---:|
| `0` | Legitimate | `17,312` | `44.22%` | `17,312` | `44.22%` |
| `1` | Phishing | `21,842` | `55.78%` | `21,842` | `55.78%` |
| **Total** | | **`39,154`** | **`100.00%`** | **`39,154`** | **`100.00%`** |

---

## 6. Cleaning Operations Performed

All cleaning operations are conservative and implemented in `backend/app/ml/email_detection/preprocess.py`:

1. **Missing-value handling:** Converted `NaN` in `receiver` (`462`) and `subject` (`28`) to `""` without deleting records.
2. **Line-ending normalization:**
   - Single-line header fields (`sender`, `receiver`, `date`, `subject`): replaced `\r\n`, `\r`, `\n` with a single space.
   - Multiline `body`: normalized `\r\n` and `\r` to `\n`.
3. **Non-breaking space normalization:** Replaced `\xa0` (present in `1,045` bodies) with regular ASCII space `' '`.
4. **Control character removal:** Stripped non-printable ASCII control characters matching `[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]` (removed from `1` `receiver`, `1` `subject`, and `54` `body` cells, including `0x01`, `0x02`, `0x03`, `0x06`, `0x07`, `0x0b`, `0x0c`, `0x0e–0x1f`, `0x7f`).
5. **Whitespace normalization:** Collapsed repeated horizontal spaces/tabs (`[ \t]+`) to a single space, trimmed leading/trailing whitespace on each line and field, and collapsed `3+` consecutive newlines in `body` to `\n\n`.
6. **Preservation rules strictly followed:**
   - No lowercasing, stemming, stop-word removal, or aggressive text rewriting.
   - No URLs removed or opened.
   - No phishing-relevant punctuation removed.
   - Saved as UTF-8 CSV with LF line endings.

---

## 7. Final Validation Results

| Check | Result | Evidence |
|---|---|---|
| Output CSV exists & loads cleanly | **PASS** | `65,283,912` B; reloads cleanly to `(39154, 7)` |
| Expected columns & dtypes | **PASS** | `['sender', 'receiver', 'date', 'subject', 'body', 'label', 'urls']`; `label` & `urls` are `int64` |
| Valid labels only (`{0, 1}`) | **PASS** | `0`: `17,312` · `1`: `21,842` |
| No unintended missing values in required fields | **PASS** | `0` nulls in `sender`, `date`, `body`, `label`, `urls` (`keep_default_na=False` shows `0` nulls across all columns) |
| Control characters remaining | **PASS** | `0` in every text column |
| Remaining `\r`, `\xa0`, `3+` newlines, double spaces, leading/trailing whitespace | **PASS** | All `0` |
| URL preservation | **PASS** | Rows with `http(s)://`/`www.`: `26,696 → 26,696`; total URL prefixes: `218,164 → 218,164` |
| Punctuation preservation (`!`, `?`, `$`, `%`, `:`, `/`) | **PASS** | Exact counts match 100% (`!`: 36,365; `?`: 84,273; `$`: 22,918; `%`: 16,563; `:`: 442,453; `/`: 1,002,403) |
| Raw dataset unchanged (MD5 comparison) | **PASS** | Before: `1F0D59191EEC892A709995D48CD8DECB` · After: `1F0D59191EEC892A709995D48CD8DECB` |

---

## 8. Unresolved Observations (Documented for Milestones 4–5)

1. **Normalized `(subject, body)` duplicates (`171` extra rows):** Retained here; must be deduplicated or grouped before Milestone 5 train/test split to avoid campaign leakage.
2. **Replacement character `U+FFFD` (`536` bodies):** Pre-existing decoding artifact from the upstream Zenodo CSV; preserved untouched rather than guessing original characters.
3. **`urls` flag vs. body URL regex discrepancy:** `474` rows have `urls=0` despite containing `http(s)://` or `www.` substrings in `body`; `10` rows have `urls=1` without matching that regex. The original `urls` column was preserved unchanged.
4. **Missing `receiver` class skew (`459` legitimate vs `3` phishing):** Do not rely on `receiver` as a model feature.
