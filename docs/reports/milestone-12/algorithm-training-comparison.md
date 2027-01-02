# ScamShield AI — Milestone 12, Task 12.5: Algorithm Training & Comparison Report

**Date:** 2026-12-31  
**Repository:** `C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI`  
**Taxonomy Version:** `scam_category_taxonomy_v2` (`10` training classes + review-only `UNCERTAIN`)  
**Comparison Status:** **`COMPARISON_REFUSED_DATA_NOT_READY`** *(framework complete; real training blocked pending approved dual-annotated dataset)*

---

## Clear Four-Part Status Distinction

1. **Comparison Framework Implemented:** **YES** — `backend/app/ml/message_categorization/compare_algorithms.py` with consistent TF-IDF preprocessing, group-disjoint calibration splits for Linear SVM, timing, multi-class Brier/log-loss, and selection policy.
2. **Actual Algorithms Trained (Real Data):** **NO (`0 / 3`)** — `logistic_regression`, `multinomial_nb`, and `linear_svc_calibrated` are all **BLOCKED** pending approved dual-annotated real data.
3. **Actual Performance Metrics Obtained:** **`NOT AVAILABLE`** *(explicitly reported as `NOT AVAILABLE`, never zero or invented)*.
4. **Winning Algorithm Selected:** **`NOT SELECTED` (`null`)** — selection is strictly deferred until valid experiments finish on approved real human-annotated data.

---

## 1. Live Dataset Readiness Verification (Checked Directly on Disk)

| File / Source | Live Verified Status |
|---|---|
| `category_annotation_queue.csv` | **`7,147` rows**, `review_status={'pending': 7147}`, **`primary_category` filled = `0`**, `reviewer_id` filled = `0`, `is_synthetic!='false'` = `0` |
| Phase 5C `reviewer_a_annotation_completed.csv` | `780` total, `9` completed (`uncertain=8`, `legitimate=1`, `scam=0`) — legacy taxonomy, single reviewer |
| Phase 5C `reviewer_b_annotation.csv` | `780` total, **`0` completed** |
| Independent Dual-Reviewed Overlap | **`0`** |
| `category_dataset/final/` | Does **not** exist (`False`) |
| `saved_models/message_categorization/` | Does **not** exist (`False`) |

### Training Refusal Reason
- No approved, human-annotated, dual-reviewed dataset exists under `scam_category_taxonomy_v2`.
- Passing no dataset or passing `category_annotation_queue.csv` causes `compare_algorithms` to exit safely with code **`2`** (`COMPARISON_REFUSED_DATA_NOT_READY`, `artifacts_written: false`).

---

## 2. Algorithm Comparison Design (`compare_algorithms.py`)

All three algorithms share:
- Identical text preprocessing: `normalize_message_text()` (Unicode NFC, single-line).
- Identical TF-IDF feature extractor: `FeatureUnion(word (1,2) + char_wb (3,5))` fitted **strictly on the training split** (`vectorizer.fit_transform(X_train_raw)` → `transform(X_val_raw)` / `transform(X_test_raw)`).
- Identical `StratifiedGroupKFold` (`n_splits=20, val_folds=3, test_folds=3`, `~70/15/15`) grouped by `group_key` with `check_split_leakage()` asserting zero template-group and zero exact-text overlap across splits.
- Sealed benchmark exclusion (`uci_test.csv`, `message_modern_canary_v1.csv`).

| Algorithm | Estimator | Probability / Calibration Method | Leakage Prevention |
|---|---|---|---|
| **A — Logistic Regression** | `LogisticRegression(C=5.0, max_iter=1000, class_weight="balanced")` | Native `predict_proba` | Fit on `X_train` only |
| **B — Multinomial Naive Bayes** | `MultinomialNB(alpha=0.1)` | Native `predict_proba` | Fit on `X_train` only |
| **C — Calibrated Linear SVM** | `CalibratedClassifierCV(LinearSVC(C=0.5, class_weight="balanced"), method="sigmoid")` | Calibrated `predict_proba` | **Explicit group-disjoint `StratifiedGroupKFold` CV folds inside `train` only** (`build_group_calibration_splits()` asserts zero `group_key` overlap across calibration folds!) |

---

## 3. Comparison Metrics Table (Blocked — Not Measured)

| Metric | Algorithm A (Logistic Regression) | Algorithm B (Multinomial NB) | Algorithm C (Calibrated Linear SVM) |
|---|---|---|---|
| Trained on real data | `false` | `false` | `false` |
| Accuracy | `NOT AVAILABLE` | `NOT AVAILABLE` | `NOT AVAILABLE` |
| Macro Precision / Recall / F1 | `NOT AVAILABLE` | `NOT AVAILABLE` | `NOT AVAILABLE` |
| Weighted Precision / Recall / F1 | `NOT AVAILABLE` | `NOT AVAILABLE` | `NOT AVAILABLE` |
| Per-class P / R / F1 | `NOT AVAILABLE` | `NOT AVAILABLE` | `NOT AVAILABLE` |
| Confusion Matrix | `NOT AVAILABLE` | `NOT AVAILABLE` | `NOT AVAILABLE` |
| Multi-class Brier / Log-Loss | `NOT AVAILABLE` | `NOT AVAILABLE` | `NOT AVAILABLE` |
| Training Time (`fit_seconds`) | `NOT AVAILABLE` | `NOT AVAILABLE` | `NOT AVAILABLE` |
| Inference Latency (`ms/sample`, `p95 ms`) | `NOT AVAILABLE` | `NOT AVAILABLE` | `NOT AVAILABLE` |
| Confidence Analysis | `NOT AVAILABLE` | `NOT AVAILABLE` | `NOT AVAILABLE` |
| Class Imbalance Observations | `NOT AVAILABLE` (no approved labels) | `NOT AVAILABLE` | `NOT AVAILABLE` |

---

## 4. Documented Algorithm Selection Policy

Selection occurs **only** after all three algorithms complete valid experiments on approved real data:
1. **Primary Metric:** `validation.f1_macro` (higher is better — prevents majority classes like `LEGITIMATE` from masking weak scam classes)
2. **Tie-Breaker 1:** `validation.min_per_class_recall` (higher is better)
3. **Tie-Breaker 2:** `validation.calibration_brier_multiclass` (lower is better)
4. **Tie-Breaker 3:** `validation.log_loss_multiclass` (lower is better)
5. **Tie-Breaker 4:** `inference_p95_ms_per_sample` (lower is better)

---

## 5. Files Created (Zero Existing Files Modified)

- `backend/app/ml/message_categorization/compare_algorithms.py` — leakage-safe comparison runner, group-disjoint SVM calibration, timing, multi-class Brier/log-loss, fail-closed `NOT AVAILABLE` refusal output, protected directory guard
- `backend/tests/test_algorithm_comparison.py` — `6` automated comparison, calibration-leakage, refusal, preprocessing-consistency & V1/V2 compatibility tests (isolated `tmp_path` fixtures only)
- `docs/reports/milestone-12/algorithm-training-comparison.md` — this report

---

## 6. Verification Results

- **CLI refusal check (`python -m app.ml.message_categorization.compare_algorithms`):**
  - `status`: `"COMPARISON_REFUSED_DATA_NOT_READY"`
  - `metrics_status`: `"NOT AVAILABLE"`
  - `winning_algorithm`: `null` (`"NOT SELECTED"`)
  - `artifacts_written`: `false`
  - Exit code: **`2`**
- **Pytest (`backend/tests/test_algorithm_comparison.py` + `backend/tests/test_message_categorization.py`):** **`16 passed in 6.02s`**
  - Verified refusal on `None` and on real `category_annotation_queue.csv`
  - Verified invalid taxonomy label, `UNCERTAIN`, synthetic record, and insufficient coverage refusal
  - Verified zero `group_key` overlap inside `build_group_calibration_splits()`
  - Verified consistent `word_tfidf` + `char_tfidf` hyperparameters across all 3 candidates
  - Verified end-to-end comparison contract, Brier/log-loss, timing, and protected-dir guard on isolated `tmp_path` fixture only
  - Verified existing Message V1/V2 models untouched and loadable
- **Message V2 Regression (`unittest tests.test_message_model_v2`):** **`Ran 6 tests in 1.193s — OK`**

---

## 7. Protected SHA-256 Integrity Verification

- **`30 / 30` protected baseline SHA-256 hashes UNCHANGED (`CHANGED=[]`)** — Message V1/V2, Email & URL models, vectorizers, URL schema, raw/processed datasets, `canary_v1`, Phase 5B/5C files & annotations, `backend/.env`, taxonomy `v1`, and `7,147`-row `category_annotation_queue.csv`.
- **`REAL_CAT_ARTIFACTS_EXIST=False`** — no production or real experimental model artifacts created.
- Zero changes to RAG, frontend, API routes, MongoDB, taxonomy `v1`/`v2`, or Git state.

---

## 8. Remaining Requirements for Task 12.6

1. Complete independent dual human annotation under `scam_category_taxonomy_v2` (`n ≥ 200` overlap for release Cohen's $\kappa \ge 0.85$; `≥ 150` verified real examples & `≥ 120` unique `group_key` clusters per class minimum prototype floor, `300–500` preferred).
2. Acquire primary verified real scam SMS data (e.g., `reportsmishing/Smishing-Dataset-IMC25` `CC-BY-4.0`, anonymized official advisories, consented scrubbed SMS) to populate sparse Indian categories.
3. Run `python -m app.ml.message_categorization.compare_algorithms --approved-dataset <csv> --experimental-output-dir <isolated_dir>` to measure real metrics and select the winning algorithm under the documented policy.
4. Keep Message V1/V2 untouched in production until the selected multi-class artifact passes all held-out evaluation and calibration checks.
