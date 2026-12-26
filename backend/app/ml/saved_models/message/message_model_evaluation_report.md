# ScamShield AI — Scam Message Detection Model Report (Task 5.2)

**Generated:** 2026-12-26T04:38:53Z  
**Selected Model:** `mnb_alpha_0.01` (`MultinomialNB`)  
**Model Artifact:** `backend/app/ml/saved_models/message/message_scam_model.joblib` (`304,855` bytes)  
**Vectorizer Reused (Unchanged):** `backend/datasets/processed/final/message/message_vectorizer.joblib` (MD5 `04371053DBFD690280FD9122950D748D`)

> **Selection Rule (Validation-Only):** Candidates ranked strictly on `tfidf_validation.npz` by:
> 1. Spam/Scam (`1`) **F1-score** (descending)
> 2. Spam/Scam (`1`) **Recall** (descending)
> 3. **PR-AUC** (descending)
> 4. **Inference time** (ascending)
>
> Held-out test set (`tfidf_test.npz`, `774` rows) evaluated **once** after selection, with zero retuning.

---

## 1. Validation Comparison Table (`775` rows)

| Model | Family | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Fit (s) | Infer (ms) | Free RAM Before (MB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mnb_alpha_0.01` **★** | `MultinomialNB` | 0.9961 | 0.9902 | 0.9806 | 0.9854 | 0.9999 | 0.9992 | 0.015 | 1.06 | 657.2 |
| `logreg_C5.0_cw_none` | `LogisticRegression` | 0.9948 | 0.9901 | 0.9709 | 0.9804 | 0.9996 | 0.9978 | 0.011 | 0.53 | 657.1 |
| `mnb_alpha_0.1` | `MultinomialNB` | 0.9935 | 0.9900 | 0.9612 | 0.9754 | 0.9998 | 0.9990 | 0.003 | 0.26 | 657.2 |
| `logreg_C1.0_cw_balanced` | `LogisticRegression` | 0.9897 | 0.9358 | 0.9903 | 0.9623 | 0.9997 | 0.9983 | 0.010 | 0.24 | 657.0 |
| `logreg_C5.0_cw_balanced` | `LogisticRegression` | 0.9897 | 0.9358 | 0.9903 | 0.9623 | 0.9996 | 0.9979 | 0.014 | 0.25 | 657.2 |
| `logreg_C0.1_cw_balanced` | `LogisticRegression` | 0.9845 | 0.9027 | 0.9903 | 0.9444 | 0.9995 | 0.9971 | 0.008 | 0.26 | 657.0 |
| `mnb_alpha_0.5` | `MultinomialNB` | 0.9806 | 1.0000 | 0.8544 | 0.9215 | 0.9996 | 0.9974 | 0.002 | 0.38 | 657.2 |
| `logreg_C1.0_cw_none` | `LogisticRegression` | 0.9768 | 1.0000 | 0.8252 | 0.9043 | 0.9997 | 0.9979 | 0.010 | 0.50 | 657.0 |
| `mnb_alpha_1.0` | `MultinomialNB` | 0.9652 | 1.0000 | 0.7379 | 0.8492 | 0.9983 | 0.9902 | 0.002 | 0.23 | 657.2 |
| `rf_est100_depth20_njobs1` | `RandomForestClassifier` | 0.9510 | 1.0000 | 0.6311 | 0.7738 | 0.9940 | 0.9772 | 0.320 | 10.47 | 657.3 |
| `logreg_C0.1_cw_none` | `LogisticRegression` | 0.8671 | 0.0000 | 0.0000 | 0.0000 | 0.9993 | 0.9957 | 0.017 | 3.75 | 656.3 |

---

## 2. Final Test Evaluation (`774` rows — Single Evaluation)

| Metric | Value |
|---|---:|
| **Accuracy** | `0.9806` |
| **Precision (Spam/Scam = 1)** | `0.9884` |
| **Recall (Spam/Scam = 1)** | `0.8586` |
| **F1-score (Spam/Scam = 1)** | `0.9189` |
| **ROC-AUC** | `0.9734` |
| **PR-AUC** | `0.9406` |
| **Inference Time (total / per message)** | `0.45 ms` / `0.00058 ms` |

### Confusion Matrix (`0` = Legitimate/Ham, `1` = Spam/Scam)

|  | Predicted `0` (Ham) | Predicted `1` (Spam/Scam) |
|---|---:|---:|
| **Actual `0` (Ham)** | TN = **`674`** | FP = **`1`** |
| **Actual `1` (Spam/Scam)** | FN = **`14`** | TP = **`85`** |

---

## 3. Skipped Experiments

- None. All planned candidate experiments completed safely.

---

## 4. Saved Artifact & Runtime Validation

- Model & vectorizer loaded cleanly: **`True` / `True`**
- Input feature count: **`9502`**
- Predictions strictly `{0, 1}`, deterministic, no `NaN`/`inf`: **`True`**
- Probabilities valid (max row-sum error `0.0`): **`True`**
- Single-sample & raw-text vectorizer pipeline checks: **`PASS`**

## 5. Environment

- Python: `3.10.11`
- scikit-learn: `1.7.2` · numpy: `2.2.6` · scipy: `1.15.3` · pandas: `2.3.3` · joblib: `1.6.0`
- Total RAM: `7832.5 MB`
