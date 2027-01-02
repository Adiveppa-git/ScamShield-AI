# ScamShield AI — Milestone 12, Task 12.6: Multi-Class Performance Evaluation Report

**Date:** 2026-12-31  
**Repository:** `C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI`  
**Taxonomy Version:** `scam_category_taxonomy_v2` (`10` training classes + review-only `UNCERTAIN`)  
**Evaluation Status:** **`EVALUATION_REFUSED_DATA_NOT_READY`** *(evaluation suite fully implemented & tested; real model evaluation blocked pending approved trained model & dual-annotated test set)*

---

## Clear Distinction: Implemented Capabilities vs. Real Measured Performance

- **Evaluation Capabilities Implemented:** **YES** — isolated `evaluation_suite.py` covering overall metrics, 10-class per-class metrics, labeled `10×10` confusion matrix (JSON + CSV), confidence/calibration/Brier/log-loss/ECE, PII-safe error analysis, Task 12.5 comparison integration, dashboard-ready exports, and fail-closed refusal gates.
- **Real Model Evaluated:** **NO** — `backend/app/ml/saved_models/message_categorization/` does not exist (`False`).
- **Real Performance Metrics Obtained:** **`NOT AVAILABLE`** *(explicitly returned as `NOT AVAILABLE`, never zero or fabricated)*.

---

## 1. Live Dataset & Model Readiness Findings (Checked Directly on Disk)

| Item | Live Verified Status |
|---|---|
| `category_annotation_queue.csv` | **`7,147` rows**, `status={'pending': 7147}`, **`primary_category` filled = `0`**, `reviewer_id` filled = `0` |
| Phase 5C `reviewer_a_annotation_completed.csv` | `9 / 780` completed (`8 uncertain`, `1 legitimate`, `0 scam`) — legacy taxonomy, single reviewer |
| Phase 5C `reviewer_b_annotation.csv` | `0 / 780` completed |
| Dual-reviewed independent overlap | **`0`** |
| `category_dataset/final/` | Does **not** exist (`False`) |
| Trained `CategoryModelBundle` artifact | Does **not** exist (`False`) |

---

## 2. Evaluation Architecture (`backend/app/ml/message_categorization/evaluation_suite.py`)

### A. Overall Metrics
- `accuracy`
- `precision_macro`, `recall_macro`, `f1_macro`
- `precision_weighted`, `recall_weighted`, `f1_weighted`
- `missing_classes_in_test` list (explicit zero-support visibility)

### B. Per-Class Metrics (All 10 Taxonomy v2 Training Classes)
Evaluated strictly in `scam_category_taxonomy_v2.json` order:
`OTP_VERIFICATION`, `PAYMENT_UPI`, `LOTTERY_PRIZE`, `JOB_RECRUITMENT`, `BANKING_FINANCIAL`, `IMPERSONATION`, `ACCOUNT_SUSPENSION`, `OTHER_SCAM`, `PROMOTIONAL_SPAM`, `LEGITIMATE`  
Reports `precision`, `recall`, `f1_score`, `support`, and `missing_in_test` (`true` when `support == 0`).

### C. Labeled `10 × 10` Confusion Matrix
- Rows = `true_label`, columns = `predicted_label`, ordered strictly by `taxonomy.training_classes`.
- Exported as JSON (`confusion_matrix.json`) and readable CSV (`confusion_matrix.csv`) **only when valid test predictions exist**.

### D. Confidence & Calibration Analysis
- Confidence distribution (`mean`, `median`, `std`, `p10`, `p25`, `p75`, `p90`)
- Correct vs. incorrect prediction confidence (`mean` / `median` / counts)
- Low-confidence counts & rate (`< 0.60` default, configurable)
- Multi-class Brier score & **lexicographically aligned `log_loss`** *(caught & fixed a subtle sklearn `UserWarning` where non-alphabetical label order would have miscomputed `log_loss` on real data!)*
- Reliability / calibration bins & `top_class_ece` (only when `n ≥ min_calibration_samples`, default `30`)

### E. PII-Safe Error Analysis
- `pii_safe: true`, `contains_raw_message_text: false`
- `false_positives_by_class`, `false_negatives_by_class`
- `frequently_confused_pairs` (top 15 `(true_class, predicted_class, count)`)
- `per_class_weaknesses_ranked` (ascending F1 / recall among classes with `support > 0`)
- `low_confidence_record_ids` (IDs only — zero raw message content or PII)

### F. Dashboard-Ready Export Files (Generated Only After Valid Evaluation)
- `overall_metrics.json`
- `per_class_metrics.json`, `per_class_metrics.csv`
- `confusion_matrix.json`, `confusion_matrix.csv`
- `error_analysis.json`
- `confidence_analysis.json`
- Protected V1/V2/Email/URL directory overwrite guard enforced via `_guard_output_dir()`.

### G. Task 12.5 Comparison Integration
- `summarize_algorithm_comparison()` consumes `run_algorithm_comparison()` output directly without inventing a winner (`EVALUATION_REFUSED_DATA_NOT_READY`, `NOT AVAILABLE`, `winning_algorithm: null` when Task 12.5 is blocked).

---

## 3. Actual Real-World Evaluation Status

| Section | Value |
|---|---|
| Status | `EVALUATION_REFUSED_DATA_NOT_READY` |
| Overall Metrics | `NOT AVAILABLE` |
| Per-Class Metrics | `NOT AVAILABLE` |
| `10 × 10` Confusion Matrix | `NOT AVAILABLE` |
| Confidence & Calibration | `NOT AVAILABLE` |
| Error Analysis | `NOT AVAILABLE` |
| Real Artifacts Written | `false` |

---

## 4. Files Created (Zero Existing Files Modified)

- `backend/app/ml/message_categorization/evaluation_suite.py`
- `backend/tests/test_multiclass_evaluation.py`
- `docs/reports/milestone-12/multiclass-performance-evaluation.md` *(this report)*

---

## 5. Automated Test Results

- **CLI refusal check (`python -m app.ml.message_categorization.evaluation_suite`):**
  - `status`: `"EVALUATION_REFUSED_DATA_NOT_READY"`
  - `metrics_status`: `"NOT AVAILABLE"`
  - `artifacts_written`: `false`
  - Exit code: **`2`**
- **Pytest (all 3 Milestone 12 suites combined — `28` tests, initial run):** **`28 passed, 1 warning in 6.50s`**
  - Caught sklearn `log_loss` lexicographical label-ordering warning in `test_5_confidence_and_calibration_evaluation` → fixed via `_sorted_log_loss()` (re-verified cleanly in follow-up run: `12/12` `test_multiclass_evaluation.py` with **`0 warnings`**).
- **All 12 Task 12.6 test cases (`tmp_path` test-only fixtures):**
  1. `test_1_overall_metrics_calculation` — PASSED
  2. `test_2_per_class_metrics_all_ten_classes` — PASSED
  3. `test_3_confusion_matrix_ordering_10x10` — PASSED
  4. `test_4_missing_class_handling` — PASSED
  5. `test_5_confidence_and_calibration_evaluation` — PASSED
  6. `test_6_invalid_prediction_and_proba_rejection` — PASSED
  7. `test_7_synthetic_test_data_rejection` — PASSED
  8. `test_8_template_group_leakage_detection` — PASSED
  9. `test_9_pii_safe_error_reporting_and_exports` — PASSED
  10. `test_10_refusal_when_approved_data_or_model_unavailable` — PASSED
  11. `test_11_no_artifact_creation_after_cli_refusal` — PASSED
  12. `test_12_existing_message_v1_v2_compatibility` — PASSED
- **Message V2 regression (`unittest tests.test_message_model_v2`):** **`Ran 6 tests in 2.334s — OK`**

---

## 6. Protected SHA-256 Verification

- **`30 / 30` protected baseline SHA-256 hashes UNCHANGED (`CHANGED=[]`)**
- **`REAL_CAT_ARTIFACTS_EXIST=False`**
- Zero fake metrics, zero model retraining, zero production artifacts created, zero changes to Message V1/V2, Email/URL models, vectorizers, schemas, `.env`, MongoDB, annotations, taxonomy `v1`/`v2`, RAG, frontend, API routes, or Git state.

---

## 7. Remaining Requirements for Task 12.7

1. Complete independent dual human annotation under `scam_category_taxonomy_v2` (`n ≥ 200` overlap, target Cohen's $\kappa \ge 0.85$; `≥ 150` examples / `≥ 120` template groups per class minimum, `300–500` preferred).
2. Acquire primary verified real scam SMS data (e.g., `reportsmishing/Smishing-Dataset-IMC25` `CC-BY-4.0`, anonymized official advisories, consented scrubbed SMS) to populate sparse Indian categories.
3. Run Task 12.5 `compare_algorithms` → select winning candidate → save versioned bundle → run Task 12.6 `evaluation_suite` against the sealed independent real test split and export dashboard-ready JSON/CSV files.
4. Keep existing Message V1/V2 production routes unchanged until the evaluated multi-class artifact passes acceptance criteria.
