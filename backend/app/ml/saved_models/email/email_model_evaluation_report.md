# ScamShield AI — Email Phishing Detection Model Report (Task 5.1)

**Generated:** 2026-12-26T04:27:02Z  
**Selected Model:** `logreg_C5.0_cw_none` (`LogisticRegression`)  
**Model Artifact:** `backend/app/ml/saved_models/email/email_phishing_model.joblib` (`160,891` bytes)  
**Vectorizer Reused (Unchanged):** `backend/datasets/processed/final/email/email_vectorizer.joblib` (MD5 `A9D0F6ED8A8850DB4ED13E61DD83B288`)

> **Selection Rule (Validation-Only):** Candidates are ranked strictly on `tfidf_validation.npz` by:
> 1. Phishing (`1`) **F1-score** (descending)
> 2. Phishing (`1`) **Recall** (descending)
> 3. **PR-AUC** (descending)
> 4. **Inference time** (ascending)
>
> The held-out test set (`tfidf_test.npz`, `5,847` rows) was evaluated **once** after model selection, with zero retuning.

---

## 1. Validation Comparison Table (`5,844` rows)

| Model | Family | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Fit (s) | Infer (ms) | Free RAM Before (MB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `logreg_C5.0_cw_none` **★** | `LogisticRegression` | 0.9961 | 0.9966 | 0.9963 | 0.9965 | 0.9999 | 0.9999 | 1.090 | 6.66 | 909.5 |
| `logreg_C5.0_cw_balanced` | `LogisticRegression` | 0.9961 | 0.9966 | 0.9963 | 0.9965 | 0.9999 | 0.9999 | 1.228 | 6.13 | 909.6 |
| `logreg_C1.0_cw_none` | `LogisticRegression` | 0.9952 | 0.9957 | 0.9957 | 0.9957 | 0.9997 | 0.9998 | 0.832 | 5.81 | 904.2 |
| `logreg_C1.0_cw_balanced` | `LogisticRegression` | 0.9952 | 0.9960 | 0.9954 | 0.9957 | 0.9997 | 0.9998 | 0.888 | 5.52 | 906.0 |
| `logreg_C0.1_cw_none` | `LogisticRegression` | 0.9890 | 0.9921 | 0.9884 | 0.9902 | 0.9989 | 0.9990 | 0.859 | 16.67 | 786.9 |
| `logreg_C0.1_cw_balanced` | `LogisticRegression` | 0.9890 | 0.9942 | 0.9863 | 0.9902 | 0.9989 | 0.9990 | 0.627 | 5.50 | 684.1 |
| `rf_est100_depth20_njobs1` | `RandomForestClassifier` | 0.9848 | 0.9796 | 0.9936 | 0.9865 | 0.9988 | 0.9990 | 9.829 | 289.60 | 881.1 |
| `mnb_alpha_0.01` | `MultinomialNB` | 0.9764 | 0.9990 | 0.9589 | 0.9786 | 0.9992 | 0.9992 | 0.035 | 6.51 | 889.2 |
| `mnb_alpha_0.1` | `MultinomialNB` | 0.9760 | 0.9990 | 0.9583 | 0.9782 | 0.9990 | 0.9989 | 0.031 | 9.02 | 888.1 |
| `mnb_alpha_0.5` | `MultinomialNB` | 0.9755 | 0.9987 | 0.9577 | 0.9778 | 0.9988 | 0.9987 | 0.026 | 6.40 | 888.1 |
| `mnb_alpha_1.0` | `MultinomialNB` | 0.9747 | 0.9987 | 0.9562 | 0.9770 | 0.9987 | 0.9986 | 0.033 | 10.06 | 894.5 |

---

## 2. Final Test Evaluation (`5,847` rows — Single Evaluation)

| Metric | Value |
|---|---:|
| **Accuracy** | `0.9978` |
| **Precision (Phishing = 1)** | `0.9978` |
| **Recall (Phishing = 1)** | `0.9982` |
| **F1-score (Phishing = 1)** | `0.9980` |
| **ROC-AUC** | `1.0000` |
| **PR-AUC** | `1.0000` |
| **Inference Time (total / per email)** | `6.88 ms` / `0.00118 ms` |

### Confusion Matrix (`0` = Legitimate, `1` = Phishing)

|  | Predicted `0` (Legit) | Predicted `1` (Phishing) |
|---|---:|---:|
| **Actual `0` (Legit)** | TN = **`2592`** | FP = **`7`** |
| **Actual `1` (Phishing)** | FN = **`6`** | TP = **`3242`** |

---

## 3. Skipped Experiments

- None. All planned candidate experiments completed safely.

---

## 4. Saved Artifact & Runtime Validation

- Model & vectorizer loaded cleanly: **`True` / `True`**
- Input feature count: **`20000`**
- Predictions strictly `{0, 1}`, deterministic, no `NaN`/`inf`: **`True`**
- Probabilities valid (max row-sum error `0.0`): **`True`**
- Single-sample & raw-text vectorizer pipeline checks: **`PASS`**

## 5. Environment

- Python: `3.10.11`
- scikit-learn: `1.7.2`
- numpy: `2.2.6` · scipy: `1.15.3` · pandas: `2.3.3` · joblib: `1.6.0`
- Total RAM: `7832.5 MB`
