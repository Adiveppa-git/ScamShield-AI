# ScamShield AI — Comprehensive Classification Evaluation Report (Task 5.5)

**Generated:** 2026-12-26T04:48:47Z  
**Scope:** Read-only verification, exact metric reproduction, SVG visualizations (confusion matrices, ROC curves, PR curves), and error/risk analysis for the three selected detection models.

> **Positive Class Convention:** Email: `Phishing = 1` · Message: `Spam/Scam = 1` · URL: `Phishing = 1` (`0` = Legitimate across all three channels).

---

## 1. Selected Model Configuration & Split Sizes

| Channel | Selected Model | Algorithm | Features | Train / Val / Test | Model Size |
|---|---|---|---:|---|---:|
| **Email** | `logreg_C5.0_cw_none` | `LogisticRegression` | 20,000 | `27,273` / `5,844` / `5,847` | 157.1 KB |
| **Message** | `mnb_alpha_0.01` | `MultinomialNB` | 9,502 | `3,611` / `775` / `774` | 297.7 KB |
| **Url** | `rf_est100_depth20_bal_njobs1` | `RandomForestClassifier` | 16 | `164,756` / `35,307` / `35,307` | 4.47 MB |

---

## 2. Validation vs. Held-Out Test Metrics (Re-Verified Identical)

| Channel | Split | Accuracy | Precision | Recall | F1-score | ROC-AUC | PR-AUC | TN | FP | FN | TP |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Email** | Validation | 0.9961 | 0.9966 | 0.9963 | 0.9965 | 0.9999 | 0.9999 | 2,549 | 11 | 12 | 3,272 |
| **Email** | **Test** | **0.9978** | **0.9978** | **0.9982** | **0.9980** | **1.0000** | **1.0000** | **2,592** | **7** | **6** | **3,242** |
| **Message** | Validation | 0.9961 | 0.9902 | 0.9806 | 0.9854 | 0.9999 | 0.9992 | 671 | 1 | 2 | 101 |
| **Message** | **Test** | **0.9806** | **0.9884** | **0.8586** | **0.9189** | **0.9734** | **0.9406** | **674** | **1** | **14** | **85** |
| **Url** | Validation | 0.9953 | 0.9990 | 0.9899 | 0.9945 | 0.9972 | 0.9978 | 20,173 | 15 | 152 | 14,967 |
| **Url** | **Test** | **0.9948** | **0.9984** | **0.9895** | **0.9940** | **0.9977** | **0.9981** | **20,171** | **24** | **158** | **14,954** |

> **Exact Reproduction Proof:** All 3 models were reloaded from disk and scored on their held-out test splits; every single metric and confusion-matrix cell matched Tasks 5.1–5.3 **identically** (`matches_recorded_metrics_exactly = True`).

---

## 3. Model Verification Checklist

| Channel | Loaded OK | Preprocessing Compatible | Feature Count | Only `{0,1}` | Valid Proba (`max err`) | Deterministic | No `NaN`/`inf` |
|---|---|---|---|---|---|---|---|
| **Email** | `PASS` | `PASS` | `20,000` | `PASS` | `PASS` (`0.0`) | `PASS` | `PASS` |
| **Message** | `PASS` | `PASS` | `9,502` | `PASS` | `PASS` (`0.0`) | `PASS` | `PASS` |
| **Url** | `PASS` | `PASS` | `16` | `PASS` | `PASS` (`0.0`) | `PASS` | `PASS` |

---

## 4. Visual Evaluation Outputs (`backend/app/ml/saved_models/evaluation_plots/`)

Generated as crisp vector SVGs from genuine held-out test predictions and probability scores (no `matplotlib` installation needed):

| Channel | Confusion Matrix | ROC Curve | Precision-Recall Curve |
|---|---|---|---|
| **Email** | `email_confusion_matrix.svg` | `email_roc_curve.svg` | `email_pr_curve.svg` |
| **Message** | `message_confusion_matrix.svg` | `message_roc_curve.svg` | `message_pr_curve.svg` |
| **URL** | `url_confusion_matrix.svg` | `url_roc_curve.svg` | `url_pr_curve.svg` |

---

## 5. Error Cost, Strengths, Weaknesses & Generalization Analysis

### A. Email Phishing Detection (`LogisticRegression`, `C=5.0`)
- **What metrics mean:** Caught **`3,242 / 3,248`** phishing emails (`99.82%` recall) with only **`7`** legitimate emails falsely flagged (`99.78%` precision) — **`13` total errors** out of `5,847`.
- **FP vs. FN:** **False negatives (`6`)** are more dangerous (letting a phishing email reach the user), while **false positives (`7`)** cause mild friction (user inspects a flagged legitimate email).
- **Strengths:** Near-perfect ranking (`ROC-AUC=0.999957`, `PR-AUC=0.999966`), tiny artifact (`157.1 KB`), sub-millisecond inference, interpretable linear weights.
- **Weaknesses & dataset limitations:** `CEAS_08` dates from **2008**, so modern AI-generated phishing, QR/image lures, and modern brand impersonation are absent. Additionally, **`604` rows share identical body text** across distinct subjects, creating mild intra-dataset stylistic homogeneity. `receiver` missingness skew (`459` legit vs `3` phish) was excluded from modeling.
- **Generalization risk:** Moderate on modern real-world corporate/personal emails; high accuracy on 2008-style phishing may not transfer directly to modern spear-phishing.

### B. Scam Message Detection (`MultinomialNB`, `alpha=0.01`)
- **What metrics mean:** Extremely clean precision (`98.84%`, only **`1` FP** out of `675` ham), but **missed `14 / 99` spam messages (`85.86%` recall)** on held-out test (`F1=0.9189`).
- **FP vs. FN:** **False negatives (`14`)** are the primary concern — letting 14.1% of spam/scam messages pass unflagged weakens user protection.
- **Strengths:** Ultra-fast (`0.015s` fit, `0.45 ms` batch inference), tiny artifact (`297.7 KB`), strong precision (almost zero false alarms).
- **Weaknesses & dataset limitations:** **Validation vs. test recall gap (`98.06%` val vs. `85.86%` test — a `-12.20` pp drop)**. Low Laplace smoothing (`alpha=0.01`) strongly penalizes rare unseen tokens in short SMS test texts. Also, the UCI corpus contains **English SMS only** (`12.44%` spam) — WhatsApp, Instagram, and Facebook scams (crypto, job scams, Hinglish/multilingual text, shortened links) differ significantly.
- **Generalization risk:** High recall volatility on short unseen spam phrasing and non-SMS platforms.

### C. Malicious URL Detection (`RandomForestClassifier`, `100` trees, `max_depth=20`)
- **What metrics mean:** Caught **`14,954 / 15,112`** phishing URLs (`98.95%` recall) with **`24` FP** and **`158` FN** on PhiUSIIL (`F1=0.9940`, `ROC-AUC=0.9977`).
- **FP vs. FN:** On the benchmark, **false negatives (`158`)** dominate; **in real-world deployment, false positives on benign deep links are a major operational risk** (see below).
- **Strengths:** Captures non-linear interactions across 16 static URL features without ever visiting the destination URL (`0` network calls).
- **Weaknesses & dataset limitations:** **CRITICAL PhiUSIIL root-HTTPS bias** — **`100.00%` of legitimate training URLs (`94,467 / 94,467`)** follow `https://www.<domain>` (`is_https=1`, `path_length=0`, `num_query_params=0`). Even dropping `is_https`/`is_http` only reduces validation F1 by `0.0012`. **Verified real-world false positive:** `https://github.com/python/cpython` → predicted **`1` (Phishing)** with probability `[0.0, 1.0]`.
- **Generalization risk:** **High on real-world benign URLs containing paths, query parameters, subdomains, or `http://`.** Must be explicitly surfaced with user-friendly caveats (e.g., showing indicators rather than absolute truth).

---

## 6. Cross-Channel Summary & Recommendations

- **Why different algorithms fit each channel:** Linear `LogisticRegression` excels on `20,000`-dim sparse email TF-IDF; `MultinomialNB` excels on compact `9,502`-dim short SMS TF-IDF; `RandomForestClassifier` captures non-linear thresholds on `16` dense mixed tabular URL features.
- **Priority future improvements (post-Milestone 5 / production hardening):**
  1. **URL:** Retrain with diverse benign deep-link URLs (paths, queries, non-`www`, legitimate `http://`) and benchmark `HistGradientBoostingClassifier` (`2.3×` faster inference).
  2. **Message:** Evaluate `char_wb` TF-IDF n-grams, higher smoothing / calibrated probability thresholds (on validation only!), and modern WhatsApp/social-media scam samples to close the recall gap.
  3. **Email:** Supplement `CEAS_08` with newer phishing corpora and continue monitoring false negatives on subtle BEC/spear-phishing text.
  4. **Application Layer (Milestone 6):** Map probabilities + static indicators to transparent, explainable proposed risk scores (`0–29` Low, `30–69` Medium, `70–100` High) — never present raw model outputs as infallible guarantees.
