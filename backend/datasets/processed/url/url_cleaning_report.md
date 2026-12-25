# ScamShield AI — URL Dataset Cleaning Report (Task 4.3)

**Source Dataset:** `backend/datasets/raw/url/extracted/PhiUSIIL_Phishing_URL_Dataset.csv` (UCI ML Repository ID 967)  
**Cleaned Output:** `backend/datasets/processed/url/urls_cleaned.csv` (`235,795 × 18`, `17,116,901` bytes, MD5 `91BF2F5F9150D370B72EC3AF8CBD8401`)  
**Deduplicated Candidate Output:** `backend/datasets/processed/url/urls_dedup_candidate.csv` (`235,370 × 18`, `17,079,466` bytes, MD5 `C2A8D576DF283F03410B312CFC836D88`)  
**Cleaning Script:** `backend/app/ml/url_detection/preprocess.py`  
**Raw MD5 Before:** `769BA530B3629C4C2F9896ABF642AEFA`  
**Raw MD5 After:** `769BA530B3629C4C2F9896ABF642AEFA` (**UNCHANGED**)

> **Scope & Safety Note:** All feature extraction uses **Python standard-library local string parsing only** (`urllib.parse`, `ipaddress`, `re`). **Zero** URLs were opened, fetched, or resolved over the network. No TF-IDF, train/test split, model training, or modifications to email/message datasets were performed.

---

## 1. Original vs. Cleaned Summary

| Metric | Raw (`PhiUSIIL`) | Cleaned (`urls_cleaned.csv`) | Dedup Candidate (`urls_dedup_candidate.csv`) |
|---|---:|---:|---:|
| **Rows** | `235,795` | `235,795` (`0` removed) | `235,370` (`-425` duplicate phishing rows) |
| **Columns** | `56` | `18` (`URL`, `label`, `16` static features) | `18` |
| **File size (bytes)** | `56,854,345` | `17,116,901` (`-69.9%`) | `17,079,466` |
| **Missing values** | `0` | `0` | `0` |
| **Full-row duplicates** | `0` | `0` | `0` |
| **Duplicate `URL` values (extra)** | `425` | `425` *(retained)* | `0` |
| **Conflicting labels across dup URLs** | `0` | `0` | `0` |
| **Empty / malformed URLs / parse errors** | `0` | `0` | `0` |

---

## 2. Label Distribution (Preserved As-Is)

| Label | Meaning (per UCI 967) | Count (`urls_cleaned.csv`) | % | Count (`urls_dedup_candidate.csv`) |
|---:|---|---:|---:|---:|
| `0` | Phishing | `100,945` | `42.81%` | `100,520` |
| `1` | Legitimate | `134,850` | `57.19%` | `134,850` |
| **Total** | | **`235,795`** | **`100.00%`** | **`235,370`** |

- Labels contain only `{0, 1}` — no unexpected values and no re-encoding required.

---

## 3. Missing, Invalid & Malformed URL Audit

- Empty or whitespace-only URLs: **`0`**
- Leading, trailing, or internal whitespace in `URL`: **`0`**
- Control characters in `URL`: **`0`**
- `urlsplit()` parse errors: **`0`**
- Empty hostnames: **`0`**
- Non-`http`/`https` schemes: **`0`**
- Records deleted: **`0`**
- Malformed-URL safety: `extract_static_url_features()` catches `ValueError` from `urlsplit()` (e.g., invalid IPv6 brackets like `http://[invalid-ipv6/path`) and safely returns default zeroed parsed fields instead of crashing.

---

## 4. Duplicate URL Analysis

| Check | Extra Rows | Total Rows Involved | Groups | Breakdown by Label | Conflicting Labels |
|---|---:|---:|---:|---|---:|
| Exact full-row duplicates | `0` | `0` | `0` | — | `0` |
| Exact duplicate `URL` strings | `425` | `850` | `425` (all size `2`) | `0` (Phishing): **`425`** · `1` (Legitimate): `0` | **`0`** |
| Case + trim normalized (`strip().lower()`) | `425` | `850` | `425` | `0` (Phishing): **`425`** · `1` (Legitimate): `0` | **`0`** |

- Path, query string, fragment, and trailing slashes were **never** stripped during duplicate checks.
- **Decision:** All `235,795` original rows are retained in `urls_cleaned.csv`. Because there are **zero conflicting labels**, a separate `urls_dedup_candidate.csv` (`235,370` rows, `keep="first"`) was safely generated for Task 4.6 final deduplication decision prior to train/test splitting.

---

## 5. HTTP / HTTPS Scheme & Bias Investigation

| Label | Original `IsHTTPS = 0` | Original `IsHTTPS = 1` | Recomputed `http://` | Recomputed `https://` | Mismatches |
|---|---:|---:|---:|---:|---:|
| `0` (Phishing) | `51,256` | `49,689` | **`51,749`** (`51.26%`) | **`49,196`** (`48.74%`) | **`493`** |
| `1` (Legitimate) | `0` | `134,850` | **`0`** (`0.00%`) | **`134,850`** (`100.00%`) | `0` |
| **Total** | `51,256` | `184,539` | **`51,749`** (`21.95%`) | **`184,046`** (`78.05%`) | **`493`** |

- **Why `493` mismatches occurred:** All `493` mismatched phishing URLs actually start with `http://`, yet contain `https://` or `https%3a` **inside query parameters** (e.g., `http://43.134.167.94/servicelogin?...continue=https://accounts.google.com/...`). The original dataset's `IsHTTPS` appears to have used substring matching instead of URL scheme parsing.
- **Correction:** `is_https` and `is_http` are recomputed strictly from `urlsplit(url).scheme.lower()`.
- **Severe Dataset Bias Warning:** Because **100.00% of legitimate URLs (`134,850 / 134,850`)** in PhiUSIIL use `https://`, a naive model trained with `is_https`/`is_http` could falsely flag legitimate `http://` websites as phishing. In Milestone 5, evaluate models **both with and without** `is_https`/`is_http` (ablation test) before choosing the final feature set!

---

## 6. Retained Output Columns & Exact Formulas (`18` columns)

All derived features are computed **exclusively from `URL`** by `extract_static_url_features()` in `backend/app/ml/url_detection/preprocess.py`.

| # | Column | Formula / Definition | Positive Count / Range |
|---:|---|---|---|
| 1 | `URL` | Exact original URL string (preserved verbatim) | — |
| 2 | `label` | Original target label (`0` = Phishing, `1` = Legitimate) | `0`: 100,945 · `1`: 134,850 |
| 3 | `url_length` | `len(url)` | `14` – `6,097` (mean `35.37`) |
| 4 | `domain_length` | `len(urlsplit(url).hostname or "")` | `4` – `110` (mean `21.47`) |
| 5 | `num_dots` | `url.count(".")` | `1` – `99` (mean `2.26`) |
| 6 | `num_hyphens` | `url.count("-")` | `0` – `286` (mean `0.35`) |
| 7 | `num_digits` | Count of ASCII digits `'0' <= ch <= '9'` in `url` | `0` – `2,011` (mean `1.89`) |
| 8 | `num_special_chars` | Count of non-alphanumeric chars (`not ch.isalnum()`) in `url` | `4` – `775` (mean `6.28`) |
| 9 | `num_subdomains` | `0` if IP or empty; else `max(len(hostname.strip('.').split('.')) - 2, 0)` *(no external PSL)* | `0` – `10` (mean `1.16`) |
| 10 | `has_ip_address` | `1` if `ipaddress.ip_address(hostname)` succeeds (IPv4/IPv6), else `0` | `608` |
| 11 | `has_at_symbol` | `1` if `'@'` in `url`, else `0` | `1,507` |
| 12 | `has_suspicious_pattern` | `1` if `//` in `path+query`, OR `xn--` in `hostname`, OR regex `(login\|signin\|verify\|account\|update\|secure\|confirm\|password\|webscr\|suspend\|billing)` matches `path+"?"+query` (case-insensitive) | `4,615` |
| 13 | `is_https` | `1` if `urlsplit(url).scheme.lower() == "https"`, else `0` | `184,046` |
| 14 | `is_http` | `1` if `urlsplit(url).scheme.lower() == "http"`, else `0` | `51,749` |
| 15 | `path_length` | `len(urlsplit(url).path)` | `0` – `4,248` (mean `3.74`) |
| 16 | `num_query_params` | `len(parse_qs(urlsplit(url).query, keep_blank_values=True))` if `query` else `0` | `0` – `51` (mean `0.06`) |
| 17 | `has_url_encoding` | `1` if regex `%[0-9a-fA-F]{2}` matches `url`, else `0` | `887` |
| 18 | `has_punycode` | `1` if `"xn--"` in `hostname.lower()`, else `0` | `154` |

*(Limitation: `num_subdomains` uses a static dot-label rule without a Public Suffix List, so multi-part ccTLDs like `.co.uk` count an extra subdomain consistently across train and inference.)*

---

## 7. All 56 Original PhiUSIIL Columns — Retained / Recomputed / Excluded

| Original Column(s) | Count | Disposition | Reason |
|---|---:|---|---|
| `URL`, `label` | 2 | **Retained verbatim** | Primary raw input string and target label |
| `URLLength`, `DomainLength`, `IsDomainIP`, `NoOfSubDomain`, `NoOfDegitsInURL`, `NoOfOtherSpecialCharsInURL`, `IsHTTPS` | 7 | **Excluded & recomputed cleanly** | Replaced with transparent stdlib formulas (`url_length`, `domain_length`, `has_ip_address`, `num_subdomains`, `num_digits`, `num_special_chars`, `is_https`/`is_http`) — fixes `493` `IsHTTPS` bugs and avoids relying on undocumented upstream parsing/typos |
| `FILENAME` | 1 | **Excluded** | Dataset row ID / metadata (`235,795` unique filenames) |
| `Domain`, `TLD` | 2 | **Excluded** | High-cardinality raw strings (`220,086` / `695` unique); risk of overfitting/memorization — can be derived statically if ever justified later |
| `URLSimilarityIndex` | 1 | **Excluded (CRITICAL LEAKAGE)** | Corpus-derived (`100.0` for 100% of legitimate rows vs `0.78%` of phishing rows); not reproducible on standalone URL |
| `TLDLegitimateProb`, `URLCharProb` | 2 | **Excluded (Corpus-dependent)** | Require external reference probability tables; not self-contained on a single submitted URL |
| `CharContinuationRate`, `HasObfuscation`, `NoOfObfuscatedChar`, `ObfuscationRatio`, `TLDLength`, `NoOfLettersInURL`, `LetterRatioInURL`, `DegitRatioInURL`, `NoOfEqualsInURL`, `NoOfQMarkInURL`, `NoOfAmpersandInURL`, `SpacialCharRatioInURL` | 12 | **Excluded (Uncertain/redundant upstream formula)** | Upstream PhiUSIIL formulas not bundled with CSV; replaced by explicit, verifiable static features (`has_url_encoding`, `has_punycode`, `num_special_chars`, etc.) rather than guessing extraction definitions |
| `LineOfCode`, `LargestLineLength`, `HasTitle`, `Title`, `DomainTitleMatchScore`, `URLTitleMatchScore`, `HasFavicon`, `Robots`, `IsResponsive`, `NoOfURLRedirect`, `NoOfSelfRedirect`, `HasDescription`, `NoOfPopup`, `NoOfiFrame`, `HasExternalFormSubmit`, `HasSocialNet`, `HasSubmitButton`, `HasHiddenFields`, `HasPasswordField`, `HasCopyrightInfo`, `NoOfImage`, `NoOfCSS`, `NoOfJS`, `NoOfSelfRef`, `NoOfEmptyRef`, `NoOfExternalRef` | 26 | **Excluded (Webpage/HTTP/HTML)** | Require visiting the URL, fetching HTML/resources/`robots.txt`, or following redirects — strictly forbidden |
| `Bank`, `Pay`, `Crypto` | 3 | **Excluded (Webpage content)** | Empirically verified as page-body indicators (`28,844/29,967` `Bank=1`, `55,149/55,885` `Pay=1`, and `5,343/5,535` `Crypto=1` lack those terms in both `URL` and `Title`) |
| **Total** | **56** | **2 retained · 54 excluded (7 replaced cleanly)** | **100% accounted for** |

---

## 8. Final Validation Results

| Check | Result | Evidence |
|---|---|---|
| Output CSV exists & reloads cleanly | **PASS** | `17,116,901` B; default `pd.read_csv()` returns `(235795, 18)` with `0` nulls |
| Dedup candidate CSV reloads cleanly | **PASS** | `17,079,466` B; `(235370, 18)`, `0` duplicate URLs, `0` label conflicts |
| Original `URL` & `label` preserved verbatim | **PASS** | Exact equality verified vs raw CSV |
| Labels contain only `0` and `1` | **PASS** | `0`: `100,945` · `1`: `134,850` |
| `is_https + is_http == 1` for all rows | **PASS** | `True` across all `235,795` rows |
| Reproducibility check (`500` sampled rows) | **PASS** | `0` mismatches |
| Edge-case parsing tests (query `https://`, IPv6, `@`, `%xx`, punycode, malformed bracket, empty) | **PASS** | All `7/7` behave safely and accurately |
| Zero network requests made | **PASS** | Only stdlib `urllib.parse`, `ipaddress`, `re`, `hashlib`, `pathlib`, `pandas` imported |
| Zero webpage-dependent / leaky features remain | **PASS** | Only `URL`, `label`, and `16` pure static URL features present |
| Raw dataset MD5 unchanged | **PASS** | Before: `769BA530B3629C4C2F9896ABF642AEFA` · After: `769BA530B3629C4C2F9896ABF642AEFA` |

---

## 9. Unresolved Observations (Carried Forward to Task 4.6 & Milestone 5)

1. **`is_https` / `is_http` 100%-HTTPS legitimate bias:** Run ablation tests in Milestone 5 (with vs. without scheme indicators) so legitimate `http://` sites are not misclassified.
2. **Duplicate URLs (`425` extra phishing rows):** Retained in `urls_cleaned.csv`; `urls_dedup_candidate.csv` (`235,370` rows) prepared for final pre-split decision in Task 4.6.
3. **HTML-escaped `&amp;` in raw URLs:** **`1,161` URLs** contain literal `&amp;` (e.g., inside query strings). Original `URL` strings were preserved verbatim; note that `parse_qs()` treats `&amp;` as parameter separator `&` plus key prefix `amp;` — evaluate whether URL-entity unescaping is desired only for feature parsing (not mutating raw input) in Milestone 5.
4. **Static `num_subdomains` without PSL:** Multi-part TLDs like `.co.uk` yield one extra subdomain level consistently between training and inference.
5. **Note on `has_suspicious_pattern`:** Combines path/query keyword matching, `//` redirect markers, and `xn--` punycode; evaluate whether splitting keyword vs structural signals improves ML performance in Milestone 5.
