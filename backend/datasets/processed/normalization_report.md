# ScamShield AI — Text Normalization & URL Feature Preparation Report (Task 4.5)

**Scope:** Build reusable, deterministic normalization modules for email and messages, define un-fitted `TfidfVectorizer` factory configurations (`scikit-learn 1.7.2`), validate all 16 static URL features across **100% of rows**, and generate normalized/validated outputs for both cleaned and deduplicated-candidate variants.

> **Strict Rules Observed:** Zero modifications to raw datasets or Task 4.1–4.4 scripts/outputs. **No `fit()` or `fit_transform()` calls**, no TF-IDF matrices generated, no label encoding, no train/test split, no ML model training, no API endpoints, and no network requests.

---

## 1. Reusable Modules Created

| Module Path | Key Functions / Constants | Role (Training + Inference) |
|---|---|---|
| `backend/app/ml/common/text_preprocessing.py` | `to_safe_str()`, `normalize_unicode_nfc()`, `normalize_single_line()`, `normalize_multiline()` | Shared deterministic Unicode **NFC** + control-char + whitespace policy |
| `backend/app/ml/email_detection/normalize.py` | `normalize_email_subject()`, `normalize_email_body()`, `combine_email_text()`, `build_email_tfidf_vectorizer(mode)` | Email normalization, combined TF-IDF text builder, un-fitted TF-IDF factory |
| `backend/app/ml/message_detection/normalize.py` | `normalize_message_text()`, `build_message_tfidf_vectorizer(mode)` | Message normalization preserving casing/scam cues, un-fitted TF-IDF factory |
| `backend/app/ml/url_detection/feature_extraction.py` | `STATIC_FEATURE_COLUMNS`, `BINARY_FEATURE_COLUMNS`, `is_valid_ip_host()`, `count_subdomains()`, `extract_static_url_features()`, `validate_url_feature_dataframe()` | Standalone local-only static URL parser & validator |

---

## 2. Normalization Rules & Training/Inference Consistency

### Unicode & Text Policy
- **Unicode normalization:** `unicodedata.normalize("NFC", text)` — canonical composition ensures equivalent sequences (e.g., `"cafe\u0301"` → `"caf\u00e9"`) behave identically across training and live user inputs without destroying accents, currency symbols (`$`, `£`, `%`), punctuation, URLs, email addresses, HTML entities, or `U+FFFD` replacement markers.
- **Control characters:** Strips `[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]`.
- **Whitespace:** Replaces `\xa0` with `' '`, normalizes line endings (`\r\n`/`\r` → `\n` for multiline body; `→ ' '` for single-line subject/message), collapses `[ \t]+` → `' '`, trims per-line/outer spaces, and collapses `3+` newlines → `\n\n` in email bodies.
- **Preservation:** Original text columns remain untouched; **no** stop-word removal, stemming, lemmatization, URL stripping, lowercasing of stored text, or `U+FFFD` guessing.
- **Missing/invalid input handling:** `None` and `NaN` safely convert to `""` via `to_safe_str()`.

### Email Combined-Text Representation
- Format produced by `combine_email_text(subject, body)`:
  - Both non-empty: `"Subject: <subject_normalized>\n\n<body_normalized>"`
  - Subject empty: `"<body_normalized>"`
  - Body empty (defensive inference edge case): `"Subject: <subject_normalized>"`
  - Both empty: `""`
- **Bias prevention:** `receiver` is intentionally **excluded** from classification text due to the `459` legitimate vs `3` phishing missingness skew.

---

## 3. Output Datasets & Before/After Statistics

| Channel | Variant | Output File | Rows | Cols (In → Out) | Size (Bytes) | MD5 | Avg Text Len |
|---|---|---|---:|---|---:|---|---:|
| **Email** | Cleaned | `email/email_normalized.csv` | `39,154` | `7 → 10` | `187,143,183` *(178.47 MB)* | `793082F8FA334A3471B6540785BEEE7A` | `1,554.72` chars |
| **Email** | Dedup | `email/email_dedup_normalized.csv` | `38,964` | `7 → 10` | `186,750,187` *(178.10 MB)* | `8306815EF02AD086C3C9B26CF58EECF5` | `1,559.12` chars |
| **Message** | Cleaned | `message/messages_normalized.csv` | `5,574` | `3 → 4` | `1,395,938` | `59DC7FA2913A19A0EAB0C274F1592CD0` | `80.37` chars |
| **Message** | Dedup | `message/messages_dedup_normalized.csv` | `5,160` | `3 → 4` | `1,271,638` | `482F0D70EE97C5A24FD196122966A44C` | `79.06` chars |
| **URL** | Cleaned | `url/urls_features_validated.csv` | `235,795` | `18 → 18` | `17,116,901` | `91BF2F5F9150D370B72EC3AF8CBD8401` | — |
| **URL** | Dedup | `url/urls_dedup_features_validated.csv` | `235,370` | `18 → 18` | `17,079,466` | `C2A8D576DF283F03410B312CFC836D88` | — |

*(Email outputs add `subject_normalized`, `body_normalized`, `email_combined_text`; message outputs add `message_normalized`.)*

### Determinism & Indicator Preservation

- **Email (cleaned / dedup):**
  - Idempotent (`f(f(x)) == f(x)`): **`True` / `True`**; `all_nfc`: **`True` / `True`**.
  - Empty `body_normalized` / `email_combined_text`: **`0` / `0`** (`empty_subject_normalized`: `28` / `28`, expected).
  - Rows changed by NFC (beyond Task 4.1 cleaning): `0` subject / `0` body (already NFC-equivalent).
  - Indicators 100% preserved (before → after):
    - URLs (`http`/`www`): `26,696 → 26,696` (cleaned) · `26,628 → 26,628` (dedup)
    - Email addresses: `12,818 → 12,818` (cleaned) · `12,801 → 12,801` (dedup)
    - Phishing keywords: `4,632 → 4,632` (cleaned) · `4,628 → 4,628` (dedup)
    - `U+FFFD` markers: `536 → 536` (cleaned) · `492 → 492` (dedup)
- **Message (cleaned / dedup):**
  - Idempotent: **`True` / `True`**; `all_nfc`: **`True` / `True`**; empty: **`0` / `0`**.
  - Rows changed by NFC (beyond Task 4.2 cleaning): `0` / `0`.
  - Indicators 100% preserved:
    - URLs: `108 → 108` (cleaned) · `89 → 89` (dedup)
    - Scam keywords: `493 → 493` (cleaned) · `420 → 420` (dedup)
    - Digits: `1,464 → 1,464` (cleaned) · `1,318 → 1,318` (dedup)
    - HTML entities (`&lt;`/`&gt;`/`&amp;`): `309 → 309` (cleaned) · `270 → 270` (dedup)

---

## 4. Un-Fitted TF-IDF Configurations (`scikit-learn 1.7.2`)

All four vectorizers were verified **un-fitted** (`hasattr(vec, "vocabulary_") == False`). Actual `.fit()` / `.fit_transform()` must run **only on training splits** after Task 4.6.

| Parameter | Email Word (Default) | Email `char_wb` (Candidate) | Message Word (Default) | Message `char_wb` (Candidate) |
|---|---|---|---|---|
| `analyzer` | `"word"` | `"char_wb"` | `"word"` | `"char_wb"` |
| `ngram_range` | `(1, 2)` | `(3, 5)` | `(1, 2)` | `(3, 5)` |
| `min_df` | `2` | `3` | `2` | `2` |
| `max_df` | `0.95` | `0.95` | `0.95` | `0.95` |
| `max_features` | `20,000` | `30,000` | `10,000` | `15,000` |
| `lowercase` | `True` *(tokenizer only)* | `True` | `True` *(tokenizer only)* | `True` |
| `stop_words` | `None` | `None` | `None` | `None` |
| `token_pattern` | `r"(?u)\b\w+\b"` | *(N/A for char)* | `r"(?u)\b\w+\b"` | *(N/A for char)* |
| `sublinear_tf` | `True` | `True` | `True` | `True` |
| `norm` / `use_idf` / `smooth_idf` | `"l2"` / `True` / `True` | `"l2"` / `True` / `True` | `"l2"` / `True` / `True` | `"l2"` / `True` / `True` |
| `dtype` | `np.float32` | `np.float32` | `np.float32` | `np.float32` |

- **Sparse expectations:** Outputs will be SciPy CSR matrices (`float32`), memory-efficient for `~39k × 20k` (email) and `~5k × 10k` (message). Exact vocabulary sizes and sparsity densities will be recorded during Milestone 5 training.
- **Why both word and `char_wb`?** `word (1,2)` captures standard phishing phrases; `char_wb (3,5)` provides a Milestone 5 candidate resilient to SMS slang/typos/obfuscation (`fr33`, `p@ypal`, `rply`). Final choice is deferred to Milestone 5 evaluation.

---

## 5. URL Numerical Feature Validation (100% Full-Dataset Check)

All 16 static URL features were validated across **every single row** of both datasets:

| Check | Cleaned (`235,795` rows) | Dedup (`235,370` rows) |
|---|---|---|
| Columns present (`URL`, `label`, `16` features) | **PASS** (`18` cols) | **PASS** (`18` cols) |
| `NaN` / `null` values | **`0`** | **`0`** |
| `inf` / `-inf` values | **`0`** | **`0`** |
| Negative feature values | **`0`** | **`0`** |
| Binary features (`7` cols) strictly in `{0, 1}` | **PASS** | **PASS** |
| `is_https` / `is_http` mutually exclusive & exhaustive | **PASS** (`0` both, `0` neither) | **PASS** (`0` both, `0` neither) |
| Full fresh-extraction mismatch count across all 16 cols | **`0` / `235,795`** | **`0` / `235,370`** |
| Byte-identical MD5 match to Task 4.3/4.4 source CSV | **PASS** (`91BF2F5F...`) | **PASS** (`C2A8D576...`) |

- Zero network requests, zero `URLSimilarityIndex`, zero webpage-derived features.
- Scheme uses `urlsplit(url).scheme.lower()` (never substring matching).

### Unit Edge-Case Verification (`8/8 PASS`)
- `combine_email_text(None, ...)` → drops missing subject prefix cleanly.
- `combine_email_text("Urgent alert", float("nan"))` → defensive `"Subject: Urgent alert"`.
- `combine_email_text("", None)` → `""`.
- `normalize_message_text(None)` → `""`.
- `normalize_message_text("cafe\u0301")` → `"caf\u00e9"` (NFC verified).
- `extract_static_url_features(None)` → safe zeroed dict (`url_length=0`).
- `extract_static_url_features("http://198.51.100.1/login?next=https://x.com")` → `is_https=0`.
- `extract_static_url_features("http://[bad-ip/path")` → safe fallback without crashing.

---

## 6. Source Checksum Verification (12 / 12 Unchanged)

| File | MD5 (Before = After) |
|---|---|
| `raw/email/CEAS_08.csv` | `1F0D59191EEC892A709995D48CD8DECB` |
| `raw/message/extracted/SMSSpamCollection` | `1949B64A224790D01335C2BF8A0E48B2` |
| `raw/url/extracted/PhiUSIIL_Phishing_URL_Dataset.csv` | `769BA530B3629C4C2F9896ABF642AEFA` |
| `processed/email/email_cleaned.csv` | `2A07947AF2070E2C833490D87AEFB86E` |
| `processed/message/messages_cleaned.csv` | `EF50ADB5C712297BD01B0C1E57A5CD59` |
| `processed/url/urls_cleaned.csv` | `91BF2F5F9150D370B72EC3AF8CBD8401` |
| `processed/quality/email_dedup_candidate.csv` | `324987F7FE5490FF944E53031BC2947A` |
| `processed/quality/messages_dedup_candidate.csv` | `731EDFC1A9FFF7919E888A0DA79BDF2B` |
| `processed/quality/urls_dedup_candidate.csv` | `C2A8D576DF283F03410B312CFC836D88` |
| `app/ml/email_detection/preprocess.py` | `042D0A657EA0611494410E1F95DB60C4` |
| `app/ml/message_detection/preprocess.py` | `96C7381E3B188722E080C9DD85F0DD84` |
| `app/ml/url_detection/preprocess.py` | `C86D914E4C5209F743BB566D639A8F90` |

---

## 7. Known Limitations & Recommendations

1. **GitHub 100 MB hard limit warning:** `email_normalized.csv` (`178.47 MB`) and `email_dedup_normalized.csv` (`178.10 MB`) exceed GitHub's **100 MB single-file hard limit** because they store both original cleaned and normalized/combined text columns. **Do NOT commit those two CSVs directly to GitHub** without Git LFS (or exclude derived normalized CSVs via `.gitignore` and regenerate locally from `normalize.py`).
2. **Duplicate URL/email/message variants:** Both cleaned and dedup-normalized variants are ready; final selection belongs to **Task 4.6** before train/test splitting.
3. **URL `is_https` / `is_http` bias:** 100% of legitimate PhiUSIIL URLs use `https://`; run ablation tests in Milestone 5 with and without scheme features.
4. **URL `&amp;` query encoding (`1,161` URLs) & static `num_subdomains` (no PSL):** Documented and consistent between training and inference.
5. **Email `U+FFFD` (`536` / `492` bodies) & SMS HTML entities (`309` / `270` rows):** Preserved untouched rather than guessing missing text.
