# ScamShield AI — Consolidated Data Quality Report (Task 4.4)

**Scope:** Read-only audit of the three Task 4.1–4.3 cleaned datasets and creation of safe, conflict-free deduplicated candidate CSVs for later review before Task 4.6 train/test splitting.  
**Inputs (UNCHANGED):**
- `backend/datasets/processed/email/email_cleaned.csv` (`39,154 × 7`, MD5 `2A07947AF2070E2C833490D87AEFB86E`)
- `backend/datasets/processed/message/messages_cleaned.csv` (`5,574 × 3`, MD5 `EF50ADB5C712297BD01B0C1E57A5CD59`)
- `backend/datasets/processed/url/urls_cleaned.csv` (`235,795 × 18`, MD5 `91BF2F5F9150D370B72EC3AF8CBD8401`)

**Outputs (`backend/datasets/processed/quality/`):**
1. `data_quality_report.md` (this file)
2. `email_dedup_candidate.csv` (`38,964 × 7`, `65,140,672` B, MD5 `324987F7FE5490FF944E53031BC2947A`)
3. `messages_dedup_candidate.csv` (`5,160 × 3`, `855,047` B, MD5 `731EDFC1A9FFF7919E888A0DA79BDF2B`)
4. `urls_dedup_candidate.csv` (`235,370 × 18`, `17,079,466` B, MD5 `C2A8D576DF283F03410B312CFC836D88`)

> **Important:** No raw files, no Task 4.1–4.3 outputs/scripts, and no labels were modified. No TF-IDF, label encoding, train/test splitting, model training, or network requests were performed.

---

## 1. Before / After Row Count Summary

| Dataset | Source Cleaned Rows | Grouping Key (Dedup Candidate) | Extra Duplicates | Label Conflicts | Candidate Rows | Reconciles? |
|---|---:|---|---:|---:|---:|---|
| **Email** | `39,154` | Whitespace-collapsed `(subject, body)` | `190` | `0` | **`38,964`** | `38,964 + 190 = 39,154` (**PASS**) |
| **Message** | `5,574` | Whitespace-collapsed `message` | `414` | `0` | **`5,160`** | `5,160 + 414 = 5,574` (**PASS**) |
| **URL** | `235,795` | Exact `URL` string | `425` | `0` | **`235,370`** | `235,370 + 425 = 235,795` (**PASS**) |
| **Total** | **`280,523`** | — | **`1,029`** | **`0`** | **`279,494`** | **PASS** |

---

## 2. Missing, Empty, Whitespace-Only & Invalid Value Audit

| Dataset | Column | `NaN` (default read) | `NaN` (`keep_default_na=False`) | Empty Strings (`""`) | Whitespace-Only | Numeric `NaN` / `inf` | Invalid Values | Required? |
|---|---|---:|---:|---:|---:|---|---|---|
| **Email** | `sender` | 0 | 0 | 0 | 0 | — | 0 | Optional/Header |
| | `receiver` | 462 | 0 | 462 | 0 | — | 0 | Optional (kept as `""`) |
| | `date` | 0 | 0 | 0 | 0 | — | 0 | Optional/Header |
| | `subject` | 28 | 0 | 28 | 0 | — | 0 | Optional (kept as `""`) |
| | `body` | 0 | 0 | 0 | 0 | — | 0 | **Required** |
| | `label` | 0 | 0 | 0 | 0 | `0 / 0` | 0 (`{0, 1}` only) | **Required** |
| | `urls` | 0 | 0 | 0 | 0 | `0 / 0` | 0 (`{0, 1}` only) | Original flag |
| **Message** | `label` | 0 | 0 | 0 | 0 | — | 0 (`{"ham", "spam"}` only) | **Required** |
| | `message_original` | 0 | 0 | 0 | 0 | — | 0 | Preserved source |
| | `message` | 0 | 0 | 0 | 0 | — | 0 | **Required** |
| **URL** | `URL` | 0 | 0 | 0 | 0 | — | 0 | **Required** |
| | `label` | 0 | 0 | 0 | 0 | `0 / 0` | 0 (`{0, 1}` only) | **Required** |
| | `16` static numeric cols | 0 | 0 | 0 | 0 | `0 / 0` | 0 negatives; binary strictly `{0,1}`; `is_https + is_http == 1` | **Valid** |

- **Records missing required fields across all 3 datasets:** **`0`**.
- **Records removed or quarantined for invalid/missing required values:** **`0`**.

---

## 3. Duplicate Group & Label-Conflict Analysis

### 3.1 Email (`email_cleaned.csv`, `39,154` rows)

| Check | Extra Rows | Rows Involved | Groups | Group Size Distribution | Extra by Label | Conflicts |
|---|---:|---:|---:|---|---|---:|
| Exact full-row duplicates | `0` | `0` | `0` | — | — | `0` |
| Exact cleaned `(subject, body)` *(keeps `\n\n`)* | `171` | `234` | — | — | `0`: `12` · `1`: `159` | `0` |
| **Whitespace-collapsed `(subject, body)`** *(primary key)* | **`190`** | **`272`** | **`82`** | `2`: 74, `3`: 3, `6`: 1, `18`: 1, `20`: 1, `23`: 1, `48`: 1 | `0`: **`22`** · `1`: **`168`** | **`0`** |
| Case-insensitive + ws-collapsed `(subject, body)` | `190` | `272` | `82` | Identical to above | `0`: `22` · `1`: `168` | `0` |

- **Key new finding:** Collapsing line breaks (`\n\n` → `' '`) revealed **`19` additional near-duplicate emails** (`10` legitimate, `9` phishing) beyond the `171` exact-cleaned `(subject, body)` duplicates noted in Task 4.1 (`171 + 19 = 190`). Zero label conflicts exist in any group.
- **Traceability:** All `190` removed rows map strictly to an earlier retained representative row (`all_removed_traced_to_rep = True`; sample pairs: `2421→2360` [`0`], `3326→2874` [`1`], `3427→3241` [`1`], `5618→5045` [`1`], `5825→3422` [`1`]).
- **Candidate (`email_dedup_candidate.csv`):** `38,964 × 7` (`0`: `17,290`, `1`: `21,674`), `0` duplicate keys after dedup; retains `459` empty `receiver` and `28` empty `subject` strings.

### 3.2 Message (`messages_cleaned.csv`, `5,574` rows)

| Check | Extra Rows | Rows Involved | Groups | Group Size Distribution | Extra by Label | Conflicts |
|---|---:|---:|---:|---|---|---:|
| Exact `message_original` duplicates | `403` | `684` | `281` | `2`: 210, `3`: 60, `4`: 8, `10`: 1, `12`: 1, `30`: 1 | `ham`: `309` · `spam`: `94` | `0` |
| **Whitespace-collapsed `message`** *(primary key)* | **`414`** | **`703`** | **`289`** | `2`: 215, `3`: 63, `4`: 8, `10`: 1, `12`: 1, `30`: 1 | `ham`: **`309`** · `spam`: **`105`** | **`0`** |
| Case-insensitive + ws-collapsed `message` | `415` | `705` | `290` | `2`: 216, `3`: 63, `4`: 8, `10`: 1, `12`: 1, `30`: 1 | `ham`: `310` · `spam`: `105` | `0` |

- **New minor finding:** Case-insensitive comparison revealed **1 additional `ham` duplicate** (index `4620`: `"Sorry, I'll call later In meeting."`), still with `0` conflicting labels.
- **Traceability:** All `414` removed rows map strictly to an earlier retained representative (`all_removed_traced_to_rep = True`; sample pairs: `103→7`, `154→7`, `207→116`, `223→80`, `326→45`, all `ham`).
- **Candidate (`messages_dedup_candidate.csv`):** `5,160 × 3` (`ham`: `4,518`, `spam`: `642`), `0` duplicate keys after dedup, `0` nulls on default `pd.read_csv()`, `message_original` and string labels preserved.

### 3.3 URL (`urls_cleaned.csv`, `235,795` rows)

| Check | Extra Rows | Rows Involved | Groups | Group Size Distribution | Extra by Label | Conflicts |
|---|---:|---:|---:|---|---|---:|
| **Exact `URL` string** *(primary key)* | **`425`** | **`850`** | **`425`** | `2`: 425 | `0`: **`425`** · `1`: `0` | **`0`** |
| Case + trim normalized `URL` *(paths/queries/fragments/slashes preserved)* | `425` | `850` | `425` | `2`: 425 | `0`: `425` · `1`: `0` | `0` |

- **Traceability:** All `425` removed rows map strictly to an earlier retained representative (`all_removed_traced_to_rep = True`; sample pairs: `17648→4181`, `22438→18986`, `23107→9644`, `28566→12341`, `32321→20240`, all label `0`).
- **Equivalence check against Task 4.3 candidate (`backend/datasets/processed/url/urls_dedup_candidate.csv`):**
  - MD5 match: **`True`** (`C2A8D576DF283F03410B312CFC836D88`)
  - Exact DataFrame equality: **`True`**
- **Candidate (`quality/urls_dedup_candidate.csv`):** `235,370 × 18` (`0`: `100,520`, `1`: `134,850`), `0` duplicate URLs after dedup.

---

## 4. Label Distributions — Source Cleaned vs. Candidate

| Dataset | Source Cleaned Distribution | Dedup Candidate Distribution |
|---|---|---|
| **Email** | `0`: `17,312` (`44.22%`) · `1`: `21,842` (`55.78%`) | `0`: `17,290` (`44.37%`) · `1`: `21,674` (`55.63%`) |
| **Message** | `ham`: `4,827` (`86.60%`) · `spam`: `747` (`13.40%`) | `ham`: `4,518` (`87.56%`) · `spam`: `642` (`12.44%`) |
| **URL** | `0`: `100,945` (`42.81%`) · `1`: `134,850` (`57.19%`) | `0`: `100,520` (`42.71%`) · `1`: `134,850` (`57.29%`) |

*(Deduplicating spam/phishing campaign repeats slightly shifts class balance — note that SMS `spam` drops from `13.40%` to `12.44%`.)*

---

## 5. Source Checksum Verification (Before vs. After)

All 3 raw datasets, all 3 cleaned datasets, and Task 4.3's existing URL dedup candidate remain **byte-for-byte unchanged**:

| File | MD5 Before | MD5 After | Status |
|---|---|---|---|
| `raw/email/CEAS_08.csv` | `1F0D59191EEC892A709995D48CD8DECB` | `1F0D59191EEC892A709995D48CD8DECB` | **UNCHANGED** |
| `raw/message/extracted/SMSSpamCollection` | `1949B64A224790D01335C2BF8A0E48B2` | `1949B64A224790D01335C2BF8A0E48B2` | **UNCHANGED** |
| `raw/url/extracted/PhiUSIIL_Phishing_URL_Dataset.csv` | `769BA530B3629C4C2F9896ABF642AEFA` | `769BA530B3629C4C2F9896ABF642AEFA` | **UNCHANGED** |
| `processed/email/email_cleaned.csv` | `2A07947AF2070E2C833490D87AEFB86E` | `2A07947AF2070E2C833490D87AEFB86E` | **UNCHANGED** |
| `processed/message/messages_cleaned.csv` | `EF50ADB5C712297BD01B0C1E57A5CD59` | `EF50ADB5C712297BD01B0C1E57A5CD59` | **UNCHANGED** |
| `processed/url/urls_cleaned.csv` | `91BF2F5F9150D370B72EC3AF8CBD8401` | `91BF2F5F9150D370B72EC3AF8CBD8401` | **UNCHANGED** |
| `processed/url/urls_dedup_candidate.csv` | `C2A8D576DF283F03410B312CFC836D88` | `C2A8D576DF283F03410B312CFC836D88` | **UNCHANGED** |

---

## 6. Validation Summary

- All 3 candidate CSVs reload cleanly with zero unexpected nulls or invalid values: **PASS**
- Zero duplicate grouping keys remain in any candidate under its documented key: **PASS**
- Zero conflicting labels in any duplicate group across all 3 datasets: **PASS**
- All row counts reconcile exactly: **PASS**
- All removed duplicate rows trace back to an earlier retained representative row: **PASS**
- Existing Task 4.3 `url/urls_dedup_candidate.csv` matches `quality/urls_dedup_candidate.csv` identically (MD5 + DataFrame): **PASS**
- Zero network requests made: **PASS**
- Zero raw or Task 4.1–4.3 files modified: **PASS**

---

## 7. Unresolved Data-Quality Issues (Carried Forward to Task 4.5, Task 4.6 & Milestone 5)

1. **Email `U+FFFD` replacement characters (`536` bodies):** Pre-existing upstream decoding artifact; preserved untouched.
2. **Email `urls` flag vs. regex mismatch:** `474` rows have `urls=0` with `http(s)://`/`www.` present; `10` rows have `urls=1` without matching that regex.
3. **Email `receiver` missingness skew (`459` legitimate vs `3` phishing in cleaned; same in dedup candidate):** Never use `receiver` missingness as a classification shortcut.
4. **Email near-duplicate campaign groups up to size `48`:** Use `email_dedup_candidate.csv` (or group-aware splitting) in Task 4.6 to prevent train/test leakage.
5. **Message class imbalance (`87.56%` ham vs `12.44%` spam in dedup candidate) & 1 extra case-insensitive duplicate (`idx=4620`):** Address class weighting/metrics and final dedup rule in Task 4.6 / Milestone 5.
6. **URL `100%` HTTPS legitimate bias & `1,161` HTML-escaped `&amp;` URLs:** Run Milestone 5 ablation tests with/without `is_https`/`is_http`, and confirm whether `&amp;` unescaping inside `parse_qs()` is desired for feature extraction.
7. **Duplicate URL candidate location:** Both `processed/url/urls_dedup_candidate.csv` and `processed/quality/urls_dedup_candidate.csv` exist and are byte-identical (`C2A8D576DF283F03410B312CFC836D88`). Keep only the single approved source during Task 4.6.
8. **GitHub size note:** `email_dedup_candidate.csv` (`62.12 MB`) exceeds GitHub's 50 MB warning threshold (under 100 MB limit) if committed without Git LFS.
