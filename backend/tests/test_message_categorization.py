"""Automated unit & safety tests for Milestone 12 Task 12.4.

Uses strictly controlled temporary fixtures (`tmp_path`) to test validation,
leakage detection, refusal gates, and prediction contracts. Never trains or
saves real model artifacts and never touches Message V1/V2 production files.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from app.ml.message_categorization.classifier import (
    SUPPORTED_CANDIDATES,
    CategoryModelBundle,
    build_category_pipeline,
)
from app.ml.message_categorization.contracts import (
    BACKEND_DIR,
    CategoryPredictionResult,
    DatasetNotReadyError,
    LeakageDetectedError,
    TaxonomyValidationError,
    load_taxonomy_spec,
)
from app.ml.message_categorization.train_category_model import (
    main as cli_main,
    run_training_pipeline,
)
from app.ml.message_categorization.validation import (
    ValidatedRecord,
    check_split_leakage,
    validate_approved_dataset,
)
from app.services.model_loader import load_all_models

QUEUE_CSV = (
    BACKEND_DIR
    / "datasets"
    / "processed"
    / "message_v3"
    / "category_dataset"
    / "review"
    / "category_annotation_queue.csv"
)


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> Path:
    cols = fieldnames or [
        "record_id",
        "sanitized_message",
        "primary_category",
        "group_key",
        "is_synthetic",
        "review_status",
        "reviewer_id",
        "source_dataset",
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return path


def _make_valid_row(idx: int, label: str, grp: str | None = None, **overrides) -> dict:
    row = {
        "record_id": f"fx_{idx:04d}",
        "sanitized_message": f"Fixture test message number {idx} covering distinct tokens alpha{idx} beta{idx}.",
        "primary_category": label,
        "group_key": grp or f"grp_{idx:04d}",
        "is_synthetic": "false",
        "review_status": "reviewed",
        "reviewer_id": "REV_FIXTURE_01",
        "source_dataset": "unit_test_fixture",
    }
    row.update(overrides)
    return row


def test_taxonomy_loading_and_label_validation():
    tax = load_taxonomy_spec()
    assert tax.schema_version == "scam_category_taxonomy_v2"
    assert len(tax.training_classes) == 10
    assert "UNCERTAIN" not in tax.training_classes
    assert tax.validate_training_label("OTP_VERIFICATION") == "OTP_VERIFICATION"

    with pytest.raises(TaxonomyValidationError, match="review-only"):
        tax.validate_training_label("UNCERTAIN")
    with pytest.raises(TaxonomyValidationError, match="Unknown category"):
        tax.validate_training_label("NOT_A_REAL_CATEGORY")
    with pytest.raises(TaxonomyValidationError, match="empty"):
        tax.validate_training_label("   ")


def test_missing_dataset_and_none_refused(tmp_path: Path):
    tax = load_taxonomy_spec()
    with pytest.raises(DatasetNotReadyError, match="No approved human-annotated dataset"):
        validate_approved_dataset(None, tax)
    with pytest.raises(DatasetNotReadyError, match="does not exist"):
        validate_approved_dataset(tmp_path / "does_not_exist.csv", tax)


def test_real_unreviewed_queue_is_safely_refused(tmp_path: Path):
    """CLI must exit with code 2 and write zero artifacts on the unreviewed queue."""
    out_dir = tmp_path / "should_remain_empty"
    rc = cli_main([
        "--approved-dataset", str(QUEUE_CSV),
        "--output-dir", str(out_dir),
    ])
    assert rc == 2
    assert not out_dir.exists()


def test_uncertain_unknown_and_synthetic_rows_rejected(tmp_path: Path):
    tax = load_taxonomy_spec()
    csv_path = _write_csv(
        tmp_path / "bad_rows.csv",
        [
            _make_valid_row(1, "OTP_VERIFICATION"),
            _make_valid_row(2, "UNCERTAIN"),
            _make_valid_row(3, "MADE_UP_LABEL"),
            _make_valid_row(4, "LEGITIMATE", is_synthetic="true"),
            _make_valid_row(5, "PAYMENT_UPI", review_status="pending"),
        ],
    )
    with pytest.raises(DatasetNotReadyError) as exc_info:
        validate_approved_dataset(
            csv_path,
            tax,
            min_examples_per_class=1,
            min_groups_per_class=1,
            require_all_training_classes=False,
        )
    msg = str(exc_info.value)
    assert "UNCERTAIN" in msg
    assert "unknown/invalid" in msg
    assert "synthetic" in msg
    assert "unreviewed" in msg


def test_insufficient_class_coverage_rejected(tmp_path: Path):
    tax = load_taxonomy_spec()
    rows = [_make_valid_row(i, "OTP_VERIFICATION") for i in range(3)]
    csv_path = _write_csv(tmp_path / "tiny.csv", rows)
    with pytest.raises(DatasetNotReadyError, match="Insufficient class coverage"):
        validate_approved_dataset(csv_path, tax, min_examples_per_class=150, min_groups_per_class=120)


def test_exact_duplicate_and_template_group_leakage_detected():
    r_train = ValidatedRecord("1", "Unique message one about account.", "LEGITIMATE", "grp_shared", "fx", "REV_1")
    r_val_grp = ValidatedRecord("2", "Different text sharing group key.", "LEGITIMATE", "grp_shared", "fx", "REV_1")
    r_test = ValidatedRecord("3", "Completely separate test message.", "LEGITIMATE", "grp_other", "fx", "REV_1")
    with pytest.raises(LeakageDetectedError, match="Template-group leakage"):
        check_split_leakage([r_train], [r_val_grp], [r_test])

    r_val_dup = ValidatedRecord("2", "Unique message one about account.", "LEGITIMATE", "grp_diff", "fx", "REV_1")
    with pytest.raises(LeakageDetectedError, match="Exact-text leakage"):
        check_split_leakage([r_train], [r_val_dup], [r_test])


def test_sealed_benchmark_overlap_rejected(tmp_path: Path):
    tax = load_taxonomy_spec()
    sealed = _write_csv(
        tmp_path / "sealed.csv",
        [{"text": "Sealed evaluation text that must never enter training."}],
        fieldnames=["text"],
    )
    bad_train = _write_csv(
        tmp_path / "train.csv",
        [_make_valid_row(1, "LEGITIMATE", sanitized_message="Sealed evaluation text that must never enter training.")],
    )
    with pytest.raises(LeakageDetectedError, match="Sealed benchmark leakage"):
        validate_approved_dataset(
            bad_train,
            tax,
            min_examples_per_class=1,
            min_groups_per_class=1,
            require_all_training_classes=False,
            sealed_benchmarks={"sealed_test": (sealed, "text")},
        )


def test_prediction_output_contract_and_low_confidence_flag():
    probs = {"LEGITIMATE": 0.45, "PROMOTIONAL_SPAM": 0.55}
    res = CategoryPredictionResult(
        predicted_category="PROMOTIONAL_SPAM",
        confidence=0.55,
        category_probabilities=probs,
        taxonomy_version="scam_category_taxonomy_v2",
        model_version="cat_v1",
        requires_review=True,
        review_reasons=("low_confidence_below_0.60",),
    )
    d = res.to_dict()
    assert set(d.keys()) >= {
        "predicted_category",
        "confidence",
        "category_probabilities",
        "taxonomy_version",
        "model_version",
        "requires_review",
    }
    assert d["requires_review"] is True

    with pytest.raises(ValueError, match="sum to ~1.0"):
        CategoryPredictionResult(
            predicted_category="LEGITIMATE",
            confidence=0.9,
            category_probabilities={"LEGITIMATE": 0.9, "OTHER_SCAM": 0.5},
            taxonomy_version="scam_category_taxonomy_v2",
            model_version="cat_v1",
            requires_review=False,
        )


def test_pipeline_candidates_and_end_to_end_fixture_contract(tmp_path: Path):
    """Verifies modular pipeline mechanics on an isolated tmp_path fixture ONLY."""
    vocab_hints = {
        "OTP_VERIFICATION": "share six digit verification code otp immediately",
        "PAYMENT_UPI": "scan qr code approve upi collect request pin",
        "LEGITIMATE": "meeting at library coffee lunch schedule reminder tomorrow",
    }
    rows = []
    idx = 1
    for label, hint in vocab_hints.items():
        for k in range(12):
            rows.append(_make_valid_row(
                idx,
                label,
                grp=f"grp_{label}_{k}",
                sanitized_message=f"{hint} item{k} variant{idx}",
            ))
            idx += 1

    fx_csv = _write_csv(tmp_path / "fixture.csv", rows)
    out_dir = tmp_path / "fixture_out"
    summary = run_training_pipeline(
        dataset_path=fx_csv,
        output_dir=out_dir,
        candidates=SUPPORTED_CANDIDATES,
        min_examples_per_class=10,
        min_groups_per_class=10,
        require_all_training_classes=False,
        n_splits=5,
        val_folds=1,
        test_folds=1,
        calibration_cv=2,
        sealed_benchmarks={},
    )
    assert summary["status"] == "TRAINED_AND_EVALUATED"
    assert len(summary["leaderboard"]) == 3
    assert set(summary["test_metrics"].keys()) >= {
        "accuracy", "precision_macro", "recall_macro", "f1_macro",
        "precision_weighted", "recall_weighted", "f1_weighted",
        "per_class_report", "confusion_matrix", "confidence_analysis",
    }
    # Verify protected dir guard
    with pytest.raises(ValueError, match="protected V1/V2 directory"):
        run_training_pipeline(
            dataset_path=fx_csv,
            output_dir=BACKEND_DIR / "app" / "ml" / "saved_models" / "message",
            min_examples_per_class=10,
            min_groups_per_class=10,
            require_all_training_classes=False,
            n_splits=5,
            val_folds=1,
            test_folds=1,
            calibration_cv=2,
            sealed_benchmarks={},
        )

    # Confirm predict_one contract works with low-confidence review threshold
    pipe = build_category_pipeline("logistic_regression", feature_mode="word_char")
    pipe.fit([r["sanitized_message"] for r in rows], [r["primary_category"] for r in rows])
    bundle = CategoryModelBundle(
        pipeline=pipe,
        taxonomy_version="scam_category_taxonomy_v2",
        model_version="fixture_only",
        training_classes=tuple(str(c) for c in pipe.classes_),
        candidate_name="logistic_regression",
        review_confidence_threshold=0.99,  # force review flag
    )
    pred = bundle.predict_one("Please share the verification code otp")
    assert pred.requires_review is True
    assert pred.category_probabilities is not None
    assert pred.taxonomy_version == "scam_category_taxonomy_v2"


def test_existing_message_v1_and_v2_compatibility():
    """Message V1 (default) and V2 (shadow) remain completely intact and loadable."""
    v1 = load_all_models(message_model_version="v1")
    v2 = load_all_models(message_model_version="v2")
    assert "MultinomialNB" in v1.message_model_name
    assert "v2" not in v1.message_model_name
    assert "LogisticRegression" in v2.message_model_name
    assert "v2" in v2.message_model_name
    assert v1.message_n_features == 9502
    assert v2.message_n_features == 9502
