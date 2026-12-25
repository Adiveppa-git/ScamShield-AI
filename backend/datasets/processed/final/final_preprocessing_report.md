# ScamShield AI — Final Preprocessing Report (Milestone 4, Task 4.6)

**Script:** `backend/app/ml/prepare_final_datasets.py`  
**Metadata:** `backend/datasets/processed/final/dataset_metadata.json`  
**Output Directory:** `backend/datasets/processed/final/`  
**Random Seed:** `42`  
**Split Method:** `StratifiedGroupKFold(n_splits=20, shuffle=True, random_state=42)`  
- **Train:** Folds `6..19` (`14/20 ≈ 70%`)  
- **Validation:** Folds `3..5` (`3/20 ≈ 15%`)  
- **Test:** Folds `0..2` (`3/20 ≈ 15%`)

> **Scope Note:** No classification models (Logistic Regression, Naive Bayes, Random Forest, etc.) were trained or evaluated. No `.gitignore` edits, Git commits/pushes, or network requests were performed.

---

## 1. Selected Input Datasets & Checksums (ALL UNCHANGED)

| Channel | Selected Input Variant | Rows | MD5 Before = After | Raw Source MD5 (Before = After) |
|---|---|---:|---|---|
| **Email** | `email/email_dedup_normalized.csv` | `38,964` | `8306815EF02AD086C3C9B26CF58EECF5` | `CEAS_08.csv`: `1F0D59191EEC892A709995D48CD8DECB` |
| **Message** | `message/messages_dedup_normalized.csv` | `5,160` | `482F0D70EE97C5A24FD196122966A44C` | `SMSSpamCollection`: `1949B64A224790D01335C2BF8A0E48B2` |
| **URL** | `url/urls_dedup_features_validated.csv` | `235,370` | `C2A8D576DF283F03410B312CFC836D88` | `PhiUSIIL`: `769BA530B3629C4C2F9896ABF642AEFA` |

*(Task 4.5 modules `normalize.py` and `feature_extraction.py` also verified byte-for-byte unchanged.)*

---

## 2. Unified Label Encoding (`0` = Legitimate, `1` = Phishing/Spam)

Every final CSV preserves `original_label` alongside the unified numeric target `label`.

| Channel | Original Label → Final Label | Verified Counts |
|---|---|---|
| **Email** | `0 → 0` (Legitimate) · `1 → 1` (Phishing) | `0`: `17,290` (`44.37%`) · `1`: `21,674` (`55.63%`) |
| **Message** | `ham → 0` (Legitimate) · `spam → 1` (Spam/Scam) | `0`: `4,518` (`87.56%`) · `1`: `642` (`12.44%`) |
| **URL** *(REVERSED!)* | **`1 → 0` (Legitimate) · `0 → 1` (Phishing)** | **`0`: `134,850` (`57.29%`) · `1`: `100,520` (`42.71%`)** |

---

## 3. Split Counts, Class Distributions & Group Leakage Validation

| Channel | Split | Rows | % Total | Groups | Class `0` (Legit) | Class `1` (Fraud/Spam) | Group Overlap |
|---|---|---:|---:|---:|---|---|---|
| **Email** | Train | `27,273` | `70.00%` | `27,273` | `12,131` (`44.48%`) | `15,142` (`55.52%`) | Train∩Val: **`0`** |
| | Validation | `5,844` | `15.00%` | `5,844` | `2,560` (`43.81%`) | `3,284` (`56.19%`) | Train∩Test: **`0`** |
| | Test | `5,847` | `15.01%` | `5,847` | `2,599` (`44.45%`) | `3,248` (`55.55%`) | Val∩Test: **`0`** |
| **Message** | Train | `3,611` | `69.98%` | `3,611` | `3,171` (`87.82%`) | `440` (`12.18%`) | Train∩Val: **`0`** |
| | Validation | `775` | `15.02%` | `774` | `672` (`86.71%`) | `103` (`13.29%`) | Train∩Test: **`0`** |
| | Test | `774` | `15.00%` | `774` | `675` (`87.21%`) | `99` (`12.79%`) | Val∩Test: **`0`** |
| **URL** | Train | `164,756` | `70.00%` | `164,756` | `94,467` (`57.34%`) | `70,289` (`42.66%`) | Train∩Val: **`0`** |
| | Validation | `35,307` | `15.00%` | `35,307` | `20,188` (`57.18%`) | `15,119` (`42.82%`) | Train∩Test: **`0`** |
| | Test | `35,307` | `15.00%` | `35,307` | `20,195` (`57.20%`) | `15,112` (`42.80%`) | Val∩Test: **`0`** |

### Grouping Key Details (Target Labels Never Used)
- **Email:** SHA-256 of whitespace-collapsed `(subject_normalized, body_normalized)` (`38,964` unique groups, max size `1`, `0` case-insensitive dupes). *(Audit note: `604` rows share identical `body_normalized` with different subjects; not merged into speculative campaign groups.)*
- **Message:** SHA-256 of case-insensitive whitespace-collapsed `message_normalized` (`5,159` unique groups, max size `2` — keeps the 1 case-insensitive `ham` duplicate pair together inside **Validation**!).
- **URL:** SHA-256 of exact `URL` string (`235,370` unique groups, max size `1`, `0` case+trim dupes).

---

## 4. Training-Only TF-IDF Vectorization (Word-Level Default)

Vectorizers were instantiated from the reusable Task 4.5 factories (`normalize.py`), fitted with `fit_transform()` **exclusively on `train.csv`**, and applied via `transform()` to `validation.csv` and `test.csv`.

| Channel | Config (`scikit-learn 1.7.2`) | Vocab Size | Matrix | Shape | Non-Zero (`nnz`) | File Size | Vectorizer File |
|---|---|---:|---|---|---:|---:|---|
| **Email** | `word (1,2)`, `min_df=2`, `max_df=0.95`, `max_features=20000`, `sublinear_tf=True`, `float32` | `20,000` | Train | `(27273, 20000)` | `5,100,143` | `19.01 MB` | `email/email_vectorizer.joblib` (`0.66 MB`) |
| | | | Val | `(5844, 20000)` | `1,122,478` | `3.97 MB` | |
| | | | Test | `(5847, 20000)` | `1,104,025` | `4.08 MB` | |
| **Message** | `word (1,2)`, `min_df=2`, `max_df=0.95`, `max_features=10000`, `sublinear_tf=True`, `float32` | `9,502` | Train | `(3611, 9502)` | `75,632` | `0.36 MB` | `message/message_vectorizer.joblib` (`0.30 MB`) |
| | | | Val | `(775, 9502)` | `14,925` | `0.07 MB` | |
| | | | Test | `(774, 9502)` | `14,418` | `0.07 MB` | |

### Direct Leakage Proof (True Unseen-in-Training Tokens)
- **Email:** Out of **`24,664`** tokens appearing in `>= 2` validation/test rows and **`0`** training rows (e.g., `'isnt he'`, `'formula stop'`, `'preternaturally silent'`), **`0` leaked into `email_vectorizer.joblib`**.
- **Message:** Out of **`638`** tokens appearing in `>= 2` validation/test rows and **`0`** training rows (e.g., `'only joking'`, `'then when'`, `'lar then'`), **`0` leaked into `message_vectorizer.joblib`**.
- **Retransform check:** Re-running `vec.transform(validation_text)` matched saved `tfidf_validation.npz` with **`0` differing non-zero entries** for both channels.

*(Note: Optional `char_wb` vectorizers were not pre-computed to keep disk footprint lean; Milestone 5 can fit them on `train.csv` directly via `build_*_tfidf_vectorizer("char_wb")`.)*

---

## 5. URL Static Feature Matrices (`16` Columns)

Column order saved in `backend/datasets/processed/final/url/url_feature_columns.json`:

1. `url_length`  
2. `domain_length`  
3. `num_dots`  
4. `num_hyphens`  
5. `num_digits`  
6. `num_special_chars`  
7. `num_subdomains`  
8. `has_ip_address` *(binary)*  
9. `has_at_symbol` *(binary)*  
10. `has_suspicious_pattern` *(binary)*  
11. `is_https` *(binary)*  
12. `is_http` *(binary)*  
13. `path_length`  
14. `num_query_params`  
15. `has_url_encoding` *(binary)*  
16. `has_punycode` *(binary)*

- Excluded non-feature columns: `row_id`, `URL`, `original_label`, `label` (preserved in CSVs for traceability).
- Validation: `0` `NaN`, `0` `inf`, `0` negative values, binary cols strictly `{0, 1}`, reversed label mapping verified across all 3 splits.
- **No scaler fitted here:** When training linear models (e.g., Logistic Regression) in Milestone 5, wrap `StandardScaler()` fitted **on `url/train.csv` only** inside a scikit-learn `Pipeline`.

---

## 6. Storage Considerations & Regeneration Procedure

| Artifact | Size | GitHub Compatibility |
|---|---:|---|
| `email/train.csv` | `80.82 MB` | >50 MB warning (under 100 MB limit) |
| `email/tfidf_train.npz` | `19.01 MB` | OK locally |
| `email/validation.csv` / `test.csv` | `18.12 MB` / `17.47 MB` | OK locally |
| `url/train.csv` | `12.73 MB` | OK locally |
| All other `final/` files | `< 4.1 MB` each | OK locally |
| *(Task 4.5 `email_*normalized.csv`)* | *`178.47 MB` / `178.10 MB`* | **EXCEEDS 100 MB HARD LIMIT — do NOT push** |

- **Regeneration:** With the raw datasets and scripts in place, run from `backend/`:
  ```powershell
  .\venv\Scripts\python.exe app\ml\prepare_final_datasets.py
  ```
  Produces deterministic identical splits and artifacts with seed `42`.
- Keep large generated CSVs, `.npz` matrices, and `.joblib` artifacts local (note root `.gitignore` already excludes `*.joblib`).

---

## 7. Unresolved Limitations (Carried to Milestone 5)

1. **Email `body`-only repeats (`604` rows):** Distinct `(subject, body)` pairs share identical body text; monitor for potential subtle overlap during Milestone 5 error analysis.
2. **Email `email_normalized.csv` omits `sender`/`receiver`/`date` from `final/email/*.csv`:** Original metadata stays traceable via `row_id` in `email_cleaned.csv` / `email_dedup_candidate.csv` (and `receiver` missingness skew is safely excluded from modeling).
3. **URL `100%`-HTTPS legitimate bias:** Run Milestone 5 ablation tests **with and without** `is_https` / `is_http`.
4. **SMS class imbalance (`12.44%` spam):** Prioritize precision, recall, F1-score, and class weighting over accuracy alone in Milestone 5.
5. **No `StandardScaler` saved yet for URLs:** Fit only on `url/train.csv` inside a `Pipeline` for linear models.
