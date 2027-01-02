# ScamShield AI — Milestone 12, Task 12.4: Classification Model Development Report

**Date:** 2026-12-31  
**Repository:** `C:\Users\ADIVEPPA D MAMADAPUR\Downloads\ScamShield-AI`  
**Taxonomy Version:** `scam_category_taxonomy_v2` (`10` training classes + review-only `UNCERTAIN`)  
**Completion Status:** **`ARCHITECTURE_AND_PIPELINE_COMPLETE_REAL_MODEL_NOT_TRAINED`**

---

## Clear Status Distinction

1. **Architecture Developed:** **YES** — modular, isolated multi-class package at `backend/app/ml/message_categorization/`.
2. **Pipeline Implemented:** **YES** — fail-closed validation, leakage checks, grouped splits, 3-candidate comparison, evaluation metrics, CLI guard, and overwrite protection.
3. **Tests Passed:** **YES** — `10/10` categorization tests (`pytest`) + `6/6` Message V1/V2 regression tests (`unittest`).
4. **Model Actually Trained (Real Data):** **NO** — **intentionally refused** because `0 / 7,147` records have completed dual human annotation under `scam_category_taxonomy_v2`. No real model artifact exists (`backend/app/ml/saved_models/message_categorization/` was never created).

---

## 1. Existing Architecture Findings

Inspected prior to implementation:
- `docs/reports/milestone-12/dataset-source-assessment.md`
- `docs/reports/milestone-12/category-dataset-preparation.md`
- `docs/reports/milestone-12/scam-category-taxonomy-finalization.md`
- `backend/datasets/processed/message_v3/category_dataset/taxonomy/scam_category_taxonomy_v2.json`
- `backend/datasets/processed/message_v3/category_dataset/review/category_annotation_guidelines_v2.md`
- `backend/app/services/model_loader.py` (`load_all_models` defaults strictly to `"v1"`; `"v2"` shadow-loads isolated `v2/` directory; validates `9,502` message features and `[0, 1]` binary classes)
- `backend/app/services/detection_service.py` (independent binary inference; zero network calls)
- `backend/app/ml/message_detection/normalize.py` and `backend/app/ml/common/text_preprocessing.py`

### Reusable Components Identified (Reused Without Duplication)
- `normalize_message_text()` — deterministic Unicode NFC single-line normalization
- `MESSAGE_TFIDF_WORD_CONFIG` — `word (1, 2)`, `min_df=2`, `max_df=0.95`, `max_features=10000`, `sublinear_tf=True`, `float32`
- `MESSAGE_TFIDF_CHAR_CONFIG` — `char_wb (3, 5)`, `min_df=2`, `max_df=0.95`, `max_features=15000`, `sublinear_tf=True`, `float32`

### Safest Isolated Location
- Code: `backend/app/ml/message_categorization/`
- Tests: `backend/tests/test_message_categorization.py`
- Future saved artifacts: `backend/app/ml/saved_models/message_categorization/` (explicitly blocked from writing into `message/`, `message/v2/`, `email/`, or `url/`)

---

## 2. New Classifier Architecture

- **Feature Extraction (`classifier.py`):** `FeatureUnion` combining word `(1, 2)` and character `char_wb (3, 5)` TF-IDF matrices (reusing project configs). Also supports `"word"` mode for ablation.
- **Model Candidates Supported:**
  1. `logistic_regression`: `LogisticRegression(C=5.0, max_iter=1000, class_weight="balanced", random_state=42)` (native `predict_proba`)
  2. `multinomial_nb`: `MultinomialNB(alpha=0.1)` (native `predict_proba`)
  3. `linear_svc_calibrated`: `CalibratedClassifierCV(LinearSVC(C=0.5, class_weight="balanced", random_state=42), method="sigmoid", cv=3)` (calibrated `predict_proba`)
- **Output Contract (`CategoryPredictionResult` in `contracts.py`):**
  - `predicted_category`: one of the `10` training classes (never `UNCERTAIN`)
  - `confidence`: finite float in `[0, 1]` (or `None` if unavailable)
  - `category_probabilities`: validated dict summing to `~1.0` (or `None`)
  - `taxonomy_version`: `"scam_category_taxonomy_v2"`
  - `model_version`: version identifier (e.g., `"cat_v1"`)
  - `requires_review`: `True` whenever `confidence < 0.60` (configurable), probability unavailable, or empty input
  - `review_reasons`: explicit list explaining why human review is flagged
- **Future Detection Integration Boundary:** `CategoryModelBundle` is completely decoupled from `LoadedModels` and FastAPI routes so it can later be attached optionally (additive field) after passing evaluation in Task 12.5+.

---

## 3. Files Created or Modified

### Created (All Isolated)
1. `backend/app/ml/message_categorization/__init__.py`
2. `backend/app/ml/message_categorization/contracts.py`
3. `backend/app/ml/message_categorization/validation.py`
4. `backend/app/ml/message_categorization/classifier.py`
5. `backend/app/ml/message_categorization/evaluate.py`
6. `backend/app/ml/message_categorization/train_category_model.py`
7. `backend/tests/test_message_categorization.py`
8. `docs/reports/milestone-12/classification-model-development.md` *(this report)*
9. `docs/reports/milestone-12/scam-category-model-architecture.md` *(companion architecture note created in the earlier Task 12.4 pass)*

### Modified
- **None.** Zero existing source files, configs, datasets, taxonomies, annotations, models, `.env`, or frontend files were modified.

---

## 4. Training Pipeline Design (`train_category_model.py`)

1. Loads immutable `TaxonomySpec` directly from `scam_category_taxonomy_v2.json`.
2. Calls `validate_approved_dataset()` (fail-closed — exits `2` on failure with JSON diagnostics and `artifacts_written: false`).
3. Runs `grouped_stratified_split()` (`StratifiedGroupKFold`, `n_splits=20, val_folds=3, test_folds=3` → `~70/15/15` grouped by `group_key`) and asserts zero cross-split `group_key` or exact-text leakage via `check_split_leakage()`.
4. Fits and compares all configured candidates on train → selects winner on validation macro-F1 (tie-break weighted-F1).
5. Evaluates winner on held-out test split: `accuracy`, `precision_macro`, `recall_macro`, `f1_macro`, `precision_weighted`, `recall_weighted`, `f1_weighted`, `per_class_report`, `confusion_matrix`, and `confidence_analysis` (mean/median/p10/p90 confidence, low-confidence rate, accuracy on high- vs low-confidence predictions).
6. Enforces `_guard_output_dir()` so artifacts can never overwrite `saved_models/{message,message/v2,email,url}`.

---

## 5. Data Readiness Checks Enforced (`validation.py`)

- Missing or `None` dataset path → `DatasetNotReadyError` (CLI exit `2`)
- Missing required columns (`record_id`, `sanitized_message`, `primary_category`, `group_key`, `is_synthetic`, `review_status`, `reviewer_id`) → `DatasetNotReadyError`
- Empty messages or `review_status != "reviewed"` or missing `reviewer_id` → rejected
- Synthetic/non-real rows (`is_synthetic != false`) → rejected from training and evaluation
- `UNCERTAIN` review-only labels → rejected (`TaxonomyValidationError` / `DatasetNotReadyError`)
- Unknown labels outside `training_classes` → rejected
- Exact duplicates inside approved dataset → rejected
- Insufficient class coverage (`< 150` rows or `< 120` unique `group_key` clusters per class by default) → rejected
- Sealed benchmark overlap (`uci_test.csv`, `message_modern_canary_v1.csv`) → `LeakageDetectedError`
- Cross-split template-group or exact-text leakage → `LeakageDetectedError`

---

## 6. Test Results

- **CLI refusal check (no args):**
  - Output: `{"status": "TRAINING_REFUSED_DATA_NOT_READY", "artifacts_written": false}`
  - Exit code: **`2`**
- **Categorization suite (`pytest -v backend/tests/test_message_categorization.py`):** **`10 passed in 20.65s`**
  1. `test_taxonomy_loading_and_label_validation` — PASSED
  2. `test_missing_dataset_and_none_refused` — PASSED
  3. `test_real_unreviewed_queue_is_safely_refused` (`category_annotation_queue.csv`, exit `2`, zero artifacts) — PASSED
  4. `test_uncertain_unknown_and_synthetic_rows_rejected` — PASSED
  5. `test_insufficient_class_coverage_rejected` — PASSED
  6. `test_exact_duplicate_and_template_group_leakage_detected` — PASSED
  7. `test_sealed_benchmark_overlap_rejected` — PASSED
  8. `test_prediction_output_contract_and_low_confidence_flag` — PASSED
  9. `test_pipeline_candidates_and_end_to_end_fixture_contract` (isolated `tmp_path` fixture only) — PASSED
  10. `test_existing_message_v1_and_v2_compatibility` — PASSED
- **Existing Message V1/V2 regression (`unittest tests.test_message_model_v2`):** **`Ran 6 tests in 1.253s — OK`**

---

## 7. Model Training Status

- **Real ScamShield AI category model:** **`NOT TRAINED`**
- **Reason:** `0 / 7,147` real records in `category_annotation_queue.csv` have completed dual independent human review under `scam_category_taxonomy_v2`.
- **No fabricated labels, no pseudo-labels, no synthetic training data used.**

---

## 8. Protected Artifact Integrity Results

- **`30 / 30` protected baseline SHA-256 hashes UNCHANGED** (`CHANGED=[]`):
  - Message V1 (`message_scam_model.joblib`), Message V2 (`message_scam_model_v2.joblib`), Email, URL models, both vectorizers, URL feature schema
  - Raw UCI/Mendeley/India CSV datasets, V1/V2 splits, `message_modern_canary_v1.csv`
  - Phase 5B/5C files and human annotation records
  - `backend/.env`
  - `scam_category_taxonomy_v1.json`, `category_annotation_guidelines.md`, `category_annotation_queue.csv`, `cleaned_messages.csv`, `deduplicated_messages.csv`
- **`scam_category_taxonomy_v2.json`:** Verified intact and unchanged.
- **`backend/app/ml/saved_models/message_categorization/`:** Does **not** exist (`REAL_CAT_ARTIFACTS_EXIST=False`).
- **API, frontend, RAG, MongoDB, Git history:** Untouched (no `add`/`commit`/`push`/`reset`/cleanup).

---

## 9. Remaining Blockers for Task 12.5

1. **Completed Human Dual Annotation:** Annotate prioritized real records from `category_annotation_queue.csv` under `scam_category_taxonomy_v2` with two genuinely independent human reviewers (`κ ≥ 0.85` target).
2. **Real Indian Multi-Category Scam Volume:** Acquire & annotate primary verified real sources (e.g., `reportsmishing/Smishing-Dataset-IMC25` `CC-BY-4.0`, anonymized official cybercrime advisories, consented scrubbed SMS) so all `10` training classes meet the `≥ 150` examples / `≥ 120` unique `group_key` clusters prototype floor (`300–500` preferred).
3. **Actual Model Training & Evaluation Run:** Execute `python -m app.ml.message_categorization.train_category_model --approved-dataset <approved_csv>` once blockers 1–2 are satisfied.
4. **Shadow/API Integration Gate:** Keep Message V1/V2 untouched until the real trained `cat_v1` artifact passes all held-out evaluation and calibration checks.
