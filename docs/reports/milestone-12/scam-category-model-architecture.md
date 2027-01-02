# ScamShield AI — Milestone 12, Task 12.4: Multi-Class Scam Message Categorization Architecture & Pipeline Report

**Date:** 2026-12-31  
**Status:** **`ARCHITECTURE_AND_FAIL_CLOSED_PIPELINE_IMPLEMENTED_MODEL_NOT_TRAINED`**  
**Taxonomy Version:** `scam_category_taxonomy_v2` (`10` training classes + review-only `UNCERTAIN`)  
**Real Trained Model Status:** **`NOT TRAINED`** *(safely blocked — `0 / 7,147` records dual-annotated under taxonomy v2; zero real model artifacts created)*

---

## 1. Architecture & Isolation Design

New isolated package created at `backend/app/ml/message_categorization/` — **zero changes** to `message_detection/`, `model_loader.py`, `detection_service.py`, `config.py`, FastAPI routes, frontend, or any saved V1/V2 model.

### Existing Components Reused (Zero Duplication)
- `app.ml.message_detection.normalize.normalize_message_text` (Unicode NFC, single-line normalization)
- `app.ml.message_detection.normalize.MESSAGE_TFIDF_WORD_CONFIG` (`word (1, 2)`, `sublinear_tf=True`, `max_features=10000`)
- `app.ml.message_detection.normalize.MESSAGE_TFIDF_CHAR_CONFIG` (`char_wb (3, 5)`, `sublinear_tf=True`, `max_features=15000`)

### New Modules Created

| File | Responsibility |
|---|---|
| `backend/app/ml/message_categorization/__init__.py` | Public package exports |
| `backend/app/ml/message_categorization/contracts.py` | Immutable `TaxonomySpec` loader (reads `scam_category_taxonomy_v2.json`), strict label validation, `CategoryPredictionResult` output contract, and error types (`TaxonomyValidationError`, `DatasetNotReadyError`, `LeakageDetectedError`) |
| `backend/app/ml/message_categorization/validation.py` | Fail-closed dataset readiness validator (`REQUIRED_COLUMNS`, rejects missing files, `UNCERTAIN`, unknown labels, synthetic records, unreviewed rows, exact duplicates, insufficient class/group coverage, cross-split leakage, and sealed benchmark overlaps) |
| `backend/app/ml/message_categorization/classifier.py` | Modular `FeatureUnion(word + char_wb)` TF-IDF extractor, 3 candidate estimator builders (`logistic_regression`, `multinomial_nb`, `linear_svc_calibrated`), and `CategoryModelBundle.predict_one()` |
| `backend/app/ml/message_categorization/evaluate.py` | `grouped_stratified_split()` (`StratifiedGroupKFold` by `group_key`, `70/15/15` default) + full evaluation metrics (`accuracy`, macro/weighted P/R/F1, per-class report, confusion matrix, confidence analysis) |
| `backend/app/ml/message_categorization/train_category_model.py` | Fail-closed CLI/runner refusing training with exit code `2` whenever gates fail; protects V1/V2/Email/URL model dirs against accidental overwrite |
| `backend/tests/test_message_categorization.py` | `10` automated unit, refusal, leakage, contract, and V1/V2 compatibility tests (isolated `tmp_path` fixtures only) |

---

## 2. Model Candidates Supported (Not Yet Trained on Real Data)

| Candidate ID | Estimator | Key Configuration | Probabilities |
|---|---|---|---|
| `logistic_regression` | `LogisticRegression` | `C=5.0, max_iter=1000, class_weight="balanced"` | Native `predict_proba` |
| `multinomial_nb` | `MultinomialNB` | `alpha=0.1` | Native `predict_proba` |
| `linear_svc_calibrated` | `CalibratedClassifierCV(LinearSVC)` | `C=0.5, class_weight="balanced", method="sigmoid", cv=3` | Calibrated `predict_proba` |

*(None of these candidates are claimed trained or evaluated on real ScamShield AI data. Training was executed strictly on an isolated `tmp_path` unit-test fixture inside pytest to verify pipeline mechanics only.)*

---

## 3. Prediction Output Contract (`CategoryPredictionResult`)

```json
{
  "predicted_category": "OTP_VERIFICATION",
  "confidence": 0.55,
  "category_probabilities": { "...all 10 training classes...": 0.0 },
  "taxonomy_version": "scam_category_taxonomy_v2",
  "model_version": "cat_v1",
  "requires_review": true,
  "review_reasons": ["low_confidence_below_0.60"]
}
```

- Low-confidence predictions (`confidence < 0.60` default, configurable) automatically set `requires_review: true` with explicit `review_reasons`.
- Empty inputs return `confidence: 0.0, requires_review: true`.
- Probability vectors are validated finite, in `[0, 1]`, summing to `~1.0`.

---

## 4. Fail-Closed Safety Gates Verified

1. **No approved dataset path provided:** CLI exits `2` (`TRAINING_REFUSED_DATA_NOT_READY`, `artifacts_written: false`).
2. **Real unreviewed queue passed (`category_annotation_queue.csv`):** Refused cleanly (`exit_code == 2`, zero artifacts written).
3. **`UNCERTAIN` or unknown labels:** Rejected with `DatasetNotReadyError` / `TaxonomyValidationError`.
4. **Synthetic records (`is_synthetic != false`):** Rejected from both training and evaluation.
5. **Unreviewed status (`review_status != "reviewed"` or missing `reviewer_id`):** Rejected.
6. **Insufficient class/group coverage (`< 150` rows or `< 120` unique `group_key` clusters per class):** Rejected.
7. **Exact duplicate / `group_key` cross-split leakage / sealed benchmark overlap (`uci_test`, `canary_v1`):** Rejected with `LeakageDetectedError`.
8. **Protected directory overwrite guard:** Explicitly refuses writing into `saved_models/{message,message/v2,email,url}`.

---

## 5. Verification Results

- **CLI refusal check (no args):** `TRAINING_REFUSED_DATA_NOT_READY`, **`CLI_EXIT_CODE=2`**, `artifacts_written: false`.
- **Categorization test suite (`pytest -v backend/tests/test_message_categorization.py`):** **`10 passed in 20.65s`**:
  - `test_taxonomy_loading_and_label_validation`
  - `test_missing_dataset_and_none_refused`
  - `test_real_unreviewed_queue_is_safely_refused`
  - `test_uncertain_unknown_and_synthetic_rows_rejected`
  - `test_insufficient_class_coverage_rejected`
  - `test_exact_duplicate_and_template_group_leakage_detected`
  - `test_sealed_benchmark_overlap_rejected`
  - `test_prediction_output_contract_and_low_confidence_flag`
  - `test_pipeline_candidates_and_end_to_end_fixture_contract`
  - `test_existing_message_v1_and_v2_compatibility`
- **Message V1/V2 regression (`unittest tests.test_message_model_v2`):** **`Ran 6 tests in 1.253s — OK`**.
- **Protected baseline hashes:** **`30/30` UNCHANGED (`CHANGED=[]`)**.
- **Real category model artifacts written:** **`False`** (`backend/app/ml/saved_models/message_categorization/` does not exist).

---

## 6. Next Steps Before Actual Training

1. Complete independent dual human annotation under `scam_category_taxonomy_v2` (including targeted primary real data collection for sparse Indian scam categories such as `PAYMENT_UPI`, `OTP_VERIFICATION`, `ACCOUNT_SUSPENSION`, `BANKING_FINANCIAL`, and `IMPERSONATION`).
2. Verify Cohen's $\kappa \ge 0.85$ and verify each training class meets the `≥ 150` examples / `≥ 120` unique template groups prototype floor (`300–500` preferred).
3. Run: `python -m app.ml.message_categorization.train_category_model --approved-dataset <path-to-approved-csv>`.
4. Keep existing Message V1/V2 production routes untouched until an evaluated, approved `cat_v1` artifact passes all acceptance criteria.
