# ScamShield AI — Message Dataset Cleaning Report (Task 4.2)

**Source Dataset:** `backend/datasets/raw/message/extracted/SMSSpamCollection` (UCI ML Repository ID 228)  
**Cleaned Output:** `backend/datasets/processed/message/messages_cleaned.csv`  
**Cleaning Script:** `backend/app/ml/message_detection/preprocess.py`  
**Raw MD5 Before:** `1949B64A224790D01335C2BF8A0E48B2`  
**Raw MD5 After:** `1949B64A224790D01335C2BF8A0E48B2` (**UNCHANGED**)  
**Cleaned Output MD5:** `EF50ADB5C712297BD01B0C1E57A5CD59` (`938,513` bytes, UTF-8, LF line endings, RFC 4180 `QUOTE_MINIMAL`)

> **Scope Note:** This step performs **conservative message cleaning only**. Labels remain string values (`ham` / `spam`). No numeric label encoding (Task 4.6), deduplication removal, train/test split, TF-IDF vectorization, ML model training, or modifications to email/URL datasets were performed.

---

## 1. Parsing Fix (`csv.QUOTE_NONE`)

The raw TSV file contains **145 messages** with literal unescaped double-quote characters (`"`). Default `pandas.read_csv(..., sep="\t", header=None)` incorrectly treats those quotes as field delimiters and merges 3 rows into 1 (returning `5,572` rows instead of `5,574`).

Using:
```python
pd.read_csv(
    raw_path,
    sep="\t",
    header=None,
    names=["label", "message"],
    quoting=csv.QUOTE_NONE,
    encoding="utf-8",
)
```
correctly loads all **5,574 records** (`4,827` ham, `747` spam), matching the dataset's official `readme`. The output CSV (`messages_cleaned.csv`) is written with standard RFC 4180 quoting so even default `pd.read_csv()` safely loads all `5,574` rows with zero nulls.

---

## 2. Before vs. After Summary

| Metric | Raw (`SMSSpamCollection`) | Cleaned (`messages_cleaned.csv`) | Notes |
|---|---:|---:|---|
| **Rows** | `5,574` | `5,574` | `0` rows removed |
| **Columns** | `2` (`label`, `message`) | `3` (`label`, `message_original`, `message`) | Original message preserved alongside cleaned text |
| **Missing values** | `0` | `0` | Verified with both default and `keep_default_na=False` reads |
| **Empty / whitespace-only messages** | `0` | `0` | Min length: `2` chars (legitimate short replies e.g. `"Ok"`) |
| **Rows modified by whitespace cleanup** | — | `424` | Leading/trailing trim (`187`) and/or multi-space collapse (`260`) |
| **Control characters (excl. `\n`, `\r`, `\t`)** | `0` | `0` | None present |
| **`\r`, `\n`, `\t`, `\xa0`, `U+FFFD` in message** | `0` | `0` | None present |
| **Repeated spaces (`  +`)** | `260` rows | `0` rows | Collapsed to single space |
| **Leading / trailing whitespace** | `187` rows | `0` rows | Trimmed |
| **Min / Max message length (chars)** | `2` / `910` | `2` / `910` | Short rows inspected (`29` rows `<= 5` chars; all valid SMS replies) |
| **Messages with URL prefix (`http`/`www`)** | `108` | `108` | `100.0%` preserved |
| **Messages with scam keywords** | `1,013` | `1,013` | `100.0%` preserved |
| **Messages with digits / phone numbers** | `1,464` | `1,464` | `100.0%` preserved |
| **Uppercase `"FREE"` occurrences (rows)** | `113` | `113` | Original casing preserved |
| **HTML entities (`&lt;`, `&gt;`, `&amp;`)** | `309` rows | `309` rows | Preserved (UCI corpus redactions such as `&lt;#&gt;`) |

### Output Schema

| Column | Dtype | Description |
|---|---|---|
| `label` | `object` (string) | Original class label (`"ham"` or `"spam"`); **not** numerically encoded |
| `message_original` | `object` (string) | Exact raw message string parsed via `csv.QUOTE_NONE` |
| `message` | `object` (string) | Conservatively cleaned message string |

---

## 3. Label Distribution Before & After Cleaning

| Label | Meaning | Raw Count | Raw % | Cleaned Count | Cleaned % |
|---|---|---:|---:|---:|---:|
| `ham` | Legitimate | `4,827` | `86.60%` | `4,827` | `86.60%` |
| `spam` | Spam / Scam | `747` | `13.40%` | `747` | `13.40%` |
| **Total** | | **`5,574`** | **`100.00%`** | **`5,574`** | **`100.00%`** |

- Unexpected or invalid labels found: **`0`**.
- Note: Dataset has a notable **class imbalance** (`86.60%` ham vs `13.40%` spam); account for this during Milestone 5 evaluation (precision, recall, F1-score, class weighting).

---

## 4. Duplicate Analysis

| Metric | Raw (`QUOTE_NONE`) | After Whitespace Cleaning |
|---|---:|---:|
| **Total rows** | `5,574` | `5,574` |
| **Exact duplicate rows (extra)** | `403` | **`414`** (`+11` revealed by whitespace cleanup) |
| **Duplicate breakdown by label (extra)** | `ham`: `309` · `spam`: `94` | `ham`: `309` · `spam`: `105` |
| **Total rows involved in raw duplicates (`keep=False`)** | `684` | — |
| **Unique messages** | `5,171` | **`5,160`** |
| **Duplicate messages with conflicting labels** | **`0`** | **`0`** |

- The **11 extra spam duplicates** revealed after whitespace normalization were trailing-space/multi-space variants of identical spam broadcasts (e.g., indices `492`, `564`, `2070`, `2311`, `2808`, `4579`, `4845`, `5018`, `5198`, `5271`, `5368`).
- **Decision:** All `5,574` rows are **retained** in `messages_cleaned.csv`. Deduplication/grouping on cleaned `message` must be performed **before train/test splitting** in Milestone 5 to prevent train/test data leakage.

---

## 5. Cleaning Operations Performed

Implemented in `backend/app/ml/message_detection/preprocess.py`:
1. Parsed raw TSV with `quoting=csv.QUOTE_NONE` and UTF-8 encoding; asserted exact count `5,574`.
2. Validated zero nulls and restricted labels strictly to `{"ham", "spam"}` (trimmed whitespace only).
3. Normalized `\r\n`, `\r`, `\n`, and `\xa0` to regular space `' '`.
4. Stripped non-printable ASCII control characters matching `[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]`.
5. Collapsed repeated horizontal spaces/tabs (`[ \t]+`) to a single space and trimmed leading/trailing whitespace.
6. Preserved original text in `message_original`, original string labels in `label`, casing, punctuation (`!`, `?`, `$`, `£`, `%`, `+`, `*`, `:`, `"`), numbers, phone numbers, URLs, HTML redaction entities, and scam trigger keywords.
7. Saved with UTF-8 encoding, LF line endings, and RFC 4180 `csv.QUOTE_MINIMAL` quoting.

---

## 6. Final Validation Results

| Check | Result | Evidence |
|---|---|---|
| Raw input loaded with `QUOTE_NONE` | **PASS** | Exactly `5,574` rows (`4,827` ham, `747` spam) |
| Output CSV exists & reloads cleanly | **PASS** | `938,513` B; both default `pd.read_csv()` and `keep_default_na=False` return `(5574, 3)` with `0` nulls |
| Cell-by-cell round-trip integrity | **PASS** | `label`, `message_original`, and `message` match identically after reload |
| Valid labels only (`ham`, `spam`) | **PASS** | Zero unexpected labels; not numerically encoded |
| Empty/whitespace-only messages remaining | **PASS** | `0` |
| Control chars / multi-spaces / leading-trailing ws remaining | **PASS** | `0` / `0` / `0` |
| Scam indicator & punctuation preservation | **PASS** | URLs (`108`), keywords (`1,013`), digits (`1,464`), `"FREE"` (`113`), HTML entities (`309`), and all 9 tracked punctuation chars (`!`, `?`, `$`, `£`, `%`, `+`, `*`, `:`, `"`) match 100% |
| Raw source checksum unchanged | **PASS** | Before: `1949B64A224790D01335C2BF8A0E48B2` · After: `1949B64A224790D01335C2BF8A0E48B2` |

---

## 7. Unresolved Observations (Carried Forward)

1. **Duplicate messages (`403` raw / `414` normalized):** Retained here; **must be deduplicated or grouped before train/test splitting** to avoid leakage.
2. **Class imbalance (`86.60%` ham vs `13.40%` spam):** Address during Milestone 5 model training and evaluation (do not rely solely on accuracy).
3. **HTML redaction entities (`309` rows):** Tokens such as `&lt;#&gt;` are original UCI SMS corpus redactions and were preserved unchanged.
4. **Domain gap note:** `SMSSpamCollection` covers English SMS messages; future social-media scam messages (WhatsApp/Instagram/Facebook) may differ in length/style and should be evaluated carefully during testing.
5. **Existing audit script note:** `backend/datasets/verify_datasets.py` still uses default pandas quoting (`5,572` rows) and was intentionally not modified in this task.
