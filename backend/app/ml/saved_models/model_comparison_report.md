# ScamShield AI — Cross-Model Comparison Report (Task 5.4)

**Generated:** 2026-12-26T04:46:02Z  
**Scope:** Read-only consolidation of Task 5.1 (Email), Task 5.2 (Message), and Task 5.3 (URL).  
**Note:** Validation and test metrics are strictly separated below. No models were retrained, overwritten, or retuned.

> **Methodological Caution:** Do **not** rank models across domains by raw accuracy alone. The three datasets differ sharply in size, feature representation (20k sparse TF-IDF vs 9.5k sparse TF-IDF vs 16 numeric tabular features), and class balance (55.6% email phishing vs 12.4% SMS spam vs 42.7% URL phishing).

---

## 1. Best Model per Algorithm Family — Validation Metrics Only

| Domain | Algorithm | Best Candidate | Val Acc | Val Prec | Val Rec | Val F1 | ROC-AUC | PR-AUC | Fit (s) | Infer (ms) | Selected? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Email** | `LogisticRegression` | `logreg_C5.0_cw_none` | 0.9961 | 0.9966 | 0.9963 | 0.9965 | 0.9999 | 0.9999 | 1.090 | 6.66 | **YES ★** |
| **Email** | `RandomForestClassifier` | `rf_est100_depth20_njobs1` | 0.9848 | 0.9796 | 0.9936 | 0.9865 | 0.9988 | 0.9990 | 9.829 | 289.60 | No |
| **Email** | `MultinomialNB` | `mnb_alpha_0.01` | 0.9764 | 0.9990 | 0.9589 | 0.9786 | 0.9992 | 0.9992 | 0.035 | 6.51 | No |
| **Message** | `MultinomialNB` | `mnb_alpha_0.01` | 0.9961 | 0.9902 | 0.9806 | 0.9854 | 0.9999 | 0.9992 | 0.015 | 1.06 | **YES ★** |
| **Message** | `LogisticRegression` | `logreg_C5.0_cw_none` | 0.9948 | 0.9901 | 0.9709 | 0.9804 | 0.9996 | 0.9978 | 0.011 | 0.53 | No |
| **Message** | `RandomForestClassifier` | `rf_est100_depth20_njobs1` | 0.9510 | 1.0000 | 0.6311 | 0.7738 | 0.9940 | 0.9772 | 0.320 | 10.47 | No |
| **Url** | `RandomForestClassifier` | `rf_est100_depth20_bal_njobs1` | 0.9953 | 0.9990 | 0.9899 | 0.9945 | 0.9972 | 0.9978 | 5.716 | 202.90 | **YES ★** |
| **Url** | `HistGradientBoostingClassifier` | `hgb_iter200_depth8_lr0.1` | 0.9953 | 0.9991 | 0.9898 | 0.9945 | 0.9975 | 0.9980 | 1.428 | 86.94 | No |
| **Url** | `Pipeline(StandardScaler + LogisticRegression)` | `logreg_scaled_C5.0_cw_none` | 0.9929 | 0.9995 | 0.9839 | 0.9916 | 0.9962 | 0.9969 | 0.262 | 8.03 | No |

---

## 2. Selected Models — Held-Out Test Metrics (Single Final Evaluation)

| Domain | Selected Model | Algorithm | Features | Size | Test Acc | Test Prec | Test Rec | Test F1 | ROC-AUC | PR-AUC | Test Infer (ms) | ms/sample |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Email** | `logreg_C5.0_cw_none` | `LogisticRegression` | 20000 | 157.1 KB | 0.9978 | 0.9978 | 0.9982 | 0.9980 | 1.0000 | 1.0000 | 6.88 | 0.00118 |
| **Message** | `mnb_alpha_0.01` | `MultinomialNB` | 9502 | 297.7 KB | 0.9806 | 0.9884 | 0.8586 | 0.9189 | 0.9734 | 0.9406 | 0.45 | 0.00058 |
| **Url** | `rf_est100_depth20_bal_njobs1` | `RandomForestClassifier` | 16 | 4.47 MB | 0.9948 | 0.9984 | 0.9895 | 0.9940 | 0.9977 | 0.9981 | 210.40 | 0.00596 |

### Confusion Matrices (Test Splits)

| Domain | TN (Legit OK) | FP (False Alarm) | FN (Missed Fraud) | TP (Fraud Caught) |
|---|---:|---:|---:|---:|
| **Email** | `2592` | `7` | `6` | `3242` |
| **Message** | `674` | `1` | `14` | `85` |
| **Url** | `20171` | `24` | `158` | `14954` |

---

## 3. Domain-Specific Selection Rationale

- **Email:** LogisticRegression (`logreg_C5.0_cw_none`) achieved the highest validation F1 (0.996498), recall (0.996346), and PR-AUC (0.999935) on 20,000-dim sparse TF-IDF email vectors. Linear L2 models excel on high-dimensional bag-of-words text and run ~43x faster at inference than Random Forest (6.66 ms vs 289.60 ms).
- **Message:** MultinomialNB (`mnb_alpha_0.01`) achieved the highest validation F1 (0.985366), recall (0.980583), ROC-AUC (0.999870), and PR-AUC (0.999159) on 9,502-dim sparse short-text SMS TF-IDF vectors, with minimal training time (0.015s) and fast inference (1.06 ms).
- **Url:** RandomForestClassifier (`rf_est100_depth20_bal_njobs1`) achieved the top validation F1 (0.994452) and recall (0.989946) on 16 mixed tabular URL features, edging out HistGradientBoostingClassifier by 0.000001 F1 (2 fewer validation FN). Tree ensembles capture non-linear thresholds across length/count/binary features better than linear Logistic Regression (0.9945 vs 0.9916 F1).

---

## 4. Latency & Recall Highlights

- **Lowest per-sample test latency:** **`message`** (`mnb_alpha_0.01` at `0.00058 ms/sample`). *(Note: email/message latency covers classifier scoring on pre-vectorized sparse input; live requests also include cheap single-text TF-IDF transform.)*
- **Highest validation recall (fraud/spam class `1`):** **`email`** (`0.996346`).
- **Highest test recall (fraud/spam class `1`):** **`email`** (`0.998153`).
- **Model footprints:** Email `157.1 KB` · Message `297.7 KB` · URL `4.47 MB` (all easily fit in low-RAM environments).
- **Runner-up note (URL):** `HistGradientBoostingClassifier` (`hgb_iter200_depth8_lr0.1`) trailed `RandomForestClassifier` by just `0.000001` validation F1 (`0.994451` vs `0.994452`) while fitting `4×` faster (`1.43s` vs `5.72s`) and predicting `2.3×` faster (`86.94 ms` vs `202.90 ms`).

---

## 5. Critical Dataset & Model Limitations

- **Email:** CEAS_08 is a 2008 benchmark corpus; 604 rows share identical body text with distinct subjects, and receiver missingness skew (459 legit vs 3 phish) was excluded from modeling.
- **Message (Recall Gap — 98.06% Val vs 85.86% Test):** Validation spam recall (98.06%) dropped to 85.86% on the held-out test split (14 FN / 99 spam, 1 FP / 675 ham). Small alpha=0.01 reacts sharply to unseen rare tokens in short SMS messages. Corpus is English SMS only (WhatsApp/Instagram/Facebook styles may differ).
- **URL (PhiUSIIL Root-HTTPS Bias):** PhiUSIIL legitimate URLs are **100.00% bare root-level `https://www.<domain>` homepages** (`is_https=1`, `path_length=0`, `num_query_params=0`). Even dropping `is_https`/`is_http` only shifts validation F1 from `0.9945` → `0.9933`. **Verified false positive:** `https://github.com/python/cpython` is predicted **`1` (Phishing)** with probability `[0.0, 1.0]`. Supplement with diverse benign deep-link URLs before production use.

---

## 6. Conclusion — Why Three Different Algorithms Were Selected

Each detection channel has a fundamentally different input representation, sparsity profile, and class balance, so **no single algorithm dominates all three**:

1. **Email → Logistic Regression (`C=5.0`):** Best fit for large, high-dimensional (`27,273 × 20,000`) sparse TF-IDF email bodies with a moderately balanced split (`55.6%` phishing), combining top F1/recall with tiny footprint (`157 KB`) and sub-millisecond inference.
2. **Message → Multinomial Naive Bayes (`alpha=0.01`):** Best fit for compact (`3,611 × 9,502`) very sparse short-text SMS vectors, achieving the top validation F1/ROC-AUC/PR-AUC in `0.015s` — with an explicit documented caveat to monitor rare-word recall sensitivity (`85.86%` test recall).
3. **URL → Random Forest (`100` trees, `max_depth=20`, `class_weight='balanced'`):** Best fit for dense low-dimensional (`164,756 × 16`) mixed numerical/binary static URL features where non-linear interactions outperform linear boundaries — with an explicit warning regarding PhiUSIIL's bare-HTTPS-homepage construction bias.

---

## 7. Source Evaluation Integrity (MD5 Read-Only Inputs)

| Source File | MD5 |
|---|---|
| `email_eval` | `C496958C489D7DA3E0BE1E356ADAED7B` |
| `email_meta` | `1A730CC6FE13B5F5E0E5DCD763F0E89A` |
| `message_eval` | `28D39A8FF66FB1DC5204242393367FF8` |
| `message_meta` | `2CA39941E1B7EBA7C65B458F2C3F0DC6` |
| `url_eval` | `95D0660D002058F4C498CEA864422870` |
| `url_meta` | `48F2042E7F2E23E83A5C2705DC4789EE` |
