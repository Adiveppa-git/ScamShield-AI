# ScamShield AI — Malicious URL Detection Model Report (Task 5.3)

**Generated:** 2026-12-26T04:42:23Z  
**Selected Model:** `rf_est100_depth20_bal_njobs1` (`RandomForestClassifier`)  
**Model Artifact:** `backend/app/ml/saved_models/url/url_phishing_model.joblib` (`4,691,193` bytes)  
**Features Used:** `16` static URL features (`url_feature_columns.json`, zero network calls)

> **CRITICAL DATASET BIAS WARNING (PhiUSIIL):**  
> PhiUSIIL contains NO forbidden target/webpage leakage in these 16 static features, but exhibits strong dataset-construction bias: 100.00% of legitimate URLs in training are bare HTTPS root homepages (is_https=1, path_length=0, num_query_params=0). See validation ablation results.

---

## 1. Validation Comparison Table (`35,307` rows — sorted by selection rule)

| Model | Family | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Fit (s) | Infer (ms) | Free RAM Before (MB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `rf_est100_depth20_bal_njobs1` **★** | `RandomForestClassifier` | 0.9953 | 0.9990 | 0.9899 | 0.9945 | 0.9972 | 0.9978 | 5.716 | 202.90 | 908.9 |
| `hgb_iter200_depth8_lr0.1` | `HistGradientBoostingClassifier` | 0.9953 | 0.9991 | 0.9898 | 0.9945 | 0.9975 | 0.9980 | 1.428 | 86.94 | 785.6 |
| `logreg_scaled_C5.0_cw_none` | `Pipeline(StandardScaler + LogisticRegression)` | 0.9929 | 0.9995 | 0.9839 | 0.9916 | 0.9962 | 0.9969 | 0.262 | 8.03 | 907.1 |
| `logreg_scaled_C5.0_cw_balanced` | `Pipeline(StandardScaler + LogisticRegression)` | 0.9928 | 0.9991 | 0.9841 | 0.9916 | 0.9963 | 0.9969 | 0.301 | 6.92 | 907.7 |
| `logreg_scaled_C1.0_cw_none` | `Pipeline(StandardScaler + LogisticRegression)` | 0.9928 | 0.9995 | 0.9836 | 0.9915 | 0.9964 | 0.9970 | 0.262 | 5.71 | 883.8 |
| `logreg_scaled_C1.0_cw_balanced` | `Pipeline(StandardScaler + LogisticRegression)` | 0.9927 | 0.9991 | 0.9839 | 0.9914 | 0.9964 | 0.9970 | 0.302 | 7.22 | 908.3 |
| `logreg_scaled_C0.1_cw_none` | `Pipeline(StandardScaler + LogisticRegression)` | 0.9926 | 0.9994 | 0.9833 | 0.9913 | 0.9965 | 0.9970 | 0.536 | 6.28 | 841.7 |
| `logreg_scaled_C0.1_cw_balanced` | `Pipeline(StandardScaler + LogisticRegression)` | 0.9926 | 0.9989 | 0.9837 | 0.9912 | 0.9965 | 0.9970 | 0.466 | 7.93 | 851.0 |

---

## 2. Final Test Evaluation (`35,307` rows — Single Evaluation)

| Metric | Value |
|---|---:|
| **Accuracy** | `0.9948` |
| **Precision (Phishing = 1)** | `0.9984` |
| **Recall (Phishing = 1)** | `0.9895` |
| **F1-score (Phishing = 1)** | `0.9940` |
| **ROC-AUC** | `0.9977` |
| **PR-AUC** | `0.9981` |
| **Inference Time (total / per URL)** | `210.40 ms` / `0.00596 ms` |

### Confusion Matrix (`0` = Legitimate, `1` = Phishing)

|  | Predicted `0` (Legit) | Predicted `1` (Phishing) |
|---|---:|---:|
| **Actual `0` (Legit)** | TN = **`20171`** | FP = **`24`** |
| **Actual `1` (Phishing)** | FN = **`158`** | TP = **`14954`** |

---

## 3. Validation-Only Bias Ablation (Winner Algorithm)

| Feature Subset | Count | Dropped | Val Accuracy | Val Precision | Val Recall | Val F1 | Val ROC-AUC |
|---|---:|---|---:|---:|---:|---:|---:|
| `all_16_features` | 16 | *(none)* | 0.9953 | 0.9990 | 0.9899 | 0.9945 | 0.9972 |
| `no_scheme_14_features` | 14 | is_https, is_http | 0.9943 | 0.9974 | 0.9892 | 0.9933 | 0.9973 |
| `no_scheme_path_query_12_features` | 12 | is_https, is_http, path_length, num_query_params | 0.9942 | 0.9967 | 0.9897 | 0.9932 | 0.9973 |

## 4. Synthetic Live Static Extraction Sanity Checks

| Case | URL | Predicted | Proba `[0, 1]` |
|---|---|---:|---|
| `bare_https_root` | `https://www.example.com` | `0` | `[0.995174, 0.004826]` |
| `ip_http_login_query` | `http://198.51.100.42/login/verify?account=update` | `1` | `[0.0, 1.0]` |
| `deep_https_benign_style` | `https://github.com/python/cpython` | `1` | `[0.0, 1.0]` |
