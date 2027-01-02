"""Automated tests for Milestone 12 Task 12.6 evaluation suite.

ALL fixtures in this module are strictly synthetic unit-test fixtures (`tmp_path`)
for verifying metric math, matrix ordering, safety gates, and PII safety ONLY.
They are NEVER used as real-world model evaluation evidence.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from app.ml.message_categorization.compare_algorithms import NOT_AVAILABLE, run_algorithm_comparison
from app.ml.message_categorization.contracts import (
    BACKEND_DIR,
    TaxonomyValidationError,
    load_taxonomy_spec,
)
from app.ml.message_categorization.evaluation_suite import (
    REFUSAL_STATUS,
    evaluate_predictions_detailed,
    evaluate_saved_model,
    main as eval_cli_main,
    summarize_algorithm_comparison,
    write_evaluation_exports,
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


def _write_csv(path: Path, rows: list[dict]) -> Path:
    cols = [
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


def _fixture_row(idx: int, label: str, grp: str, text: str, **kw) -> dict:
    r = {
        "record_id": f"evfx_{idx:04d}",
        "sanitized_message": text,
        "primary_category": label,
        "group_key": grp,
        "is_synthetic": "false",
        "review_status": "reviewed",
        "reviewer_id": "REV_FX_01",
        "source_dataset": "unit_test_fixture_only",
    }
    r.update(kw)
    return r


def test_1_overall_metrics_calculation():
    tax = load_taxonomy_spec()
    y_true = ["OTP_VERIFICATION", "OTP_VERIFICATION", "PAYMENT_UPI", "LEGITIMATE"]
    y_pred = ["OTP_VERIFICATION", "PAYMENT_UPI", "PAYMENT_UPI", "LEGITIMATE"]
    rep = evaluate_predictions_detailed(y_true, y_pred, tax)
    assert rep["overall_metrics"]["accuracy"] == pytest.approx(0.75)
    assert rep["overall_metrics"]["n_samples"] == 4
    assert 0.0 <= rep["overall_metrics"]["f1_macro"] <= 1.0
    assert 0.0 <= rep["overall_metrics"]["f1_weighted"] <= 1.0


def test_2_per_class_metrics_all_ten_classes():
    tax = load_taxonomy_spec()
    y_true = ["OTP_VERIFICATION", "OTP_VERIFICATION", "PAYMENT_UPI"]
    y_pred = ["OTP_VERIFICATION", "PAYMENT_UPI", "PAYMENT_UPI"]
    rep = evaluate_predictions_detailed(y_true, y_pred, tax)
    assert len(rep["per_class_metrics"]) == 10
    by_cls = {row["class_name"]: row for row in rep["per_class_metrics"]}
    assert by_cls["OTP_VERIFICATION"]["precision"] == pytest.approx(1.0)
    assert by_cls["OTP_VERIFICATION"]["recall"] == pytest.approx(0.5)
    assert by_cls["OTP_VERIFICATION"]["support"] == 2
    assert by_cls["PAYMENT_UPI"]["precision"] == pytest.approx(0.5)
    assert by_cls["PAYMENT_UPI"]["recall"] == pytest.approx(1.0)
    assert by_cls["PAYMENT_UPI"]["support"] == 1


def test_3_confusion_matrix_ordering_10x10():
    tax = load_taxonomy_spec()
    y_true = ["OTP_VERIFICATION", "LEGITIMATE"]
    y_pred = ["PAYMENT_UPI", "LEGITIMATE"]
    rep = evaluate_predictions_detailed(y_true, y_pred, tax)
    cm = rep["confusion_matrix"]
    assert cm["classes"] == list(tax.training_classes)
    mat = np.array(cm["matrix"])
    assert mat.shape == (10, 10)
    i_otp = cm["classes"].index("OTP_VERIFICATION")
    i_upi = cm["classes"].index("PAYMENT_UPI")
    i_leg = cm["classes"].index("LEGITIMATE")
    assert mat[i_otp, i_upi] == 1
    assert mat[i_leg, i_leg] == 1
    assert int(mat.sum()) == 2


def test_4_missing_class_handling():
    tax = load_taxonomy_spec()
    rep = evaluate_predictions_detailed(["LEGITIMATE", "LEGITIMATE"], ["LEGITIMATE", "LEGITIMATE"], tax)
    assert len(rep["overall_metrics"]["missing_classes_in_test"]) == 9
    assert "LEGITIMATE" not in rep["overall_metrics"]["missing_classes_in_test"]
    by_cls = {r["class_name"]: r for r in rep["per_class_metrics"]}
    assert by_cls["LOTTERY_PRIZE"]["missing_in_test"] is True
    assert by_cls["LOTTERY_PRIZE"]["support"] == 0


def test_5_confidence_and_calibration_evaluation():
    tax = load_taxonomy_spec()
    n = 30
    classes = list(tax.training_classes)
    y_true = [classes[0]] * 15 + [classes[9]] * 15
    y_pred = [classes[0]] * 14 + [classes[9]] + [classes[9]] * 15
    probas = np.zeros((n, 10), dtype=float)
    for i in range(n):
        if i == 14:
            probas[i, 9] = 0.52
            probas[i, 0] = 0.48
        else:
            lbl_idx = classes.index(y_pred[i])
            probas[i, lbl_idx] = 0.90
            probas[i, (lbl_idx + 1) % 10] = 0.10
    rep = evaluate_predictions_detailed(y_true, y_pred, tax, probas=probas, confidence_threshold=0.60)
    ca = rep["confidence_analysis"]
    assert ca["available"] is True
    assert ca["low_confidence_count"] == 1
    assert ca["correct_vs_incorrect"]["correct_mean_confidence"] > ca["correct_vs_incorrect"]["incorrect_mean_confidence"]
    assert 0.0 <= ca["brier_score_multiclass"] <= 2.0
    assert ca["log_loss_multiclass"] >= 0.0
    assert ca["calibration"]["available"] is True
    assert 0.0 <= ca["calibration"]["top_class_ece"] <= 1.0


def test_6_invalid_prediction_and_proba_rejection():
    tax = load_taxonomy_spec()
    with pytest.raises(TaxonomyValidationError, match="Invalid predicted"):
        evaluate_predictions_detailed(["LEGITIMATE"], ["UNCERTAIN"], tax)
    with pytest.raises(TaxonomyValidationError, match="Invalid true"):
        evaluate_predictions_detailed(["FAKE_CLASS"], ["LEGITIMATE"], tax)
    bad_p = np.full((1, 10), 0.5)
    with pytest.raises(ValueError, match="sum to approximately 1.0"):
        evaluate_predictions_detailed(["LEGITIMATE"], ["LEGITIMATE"], tax, probas=bad_p)


def test_7_synthetic_test_data_rejection(tmp_path: Path):
    fake_model = tmp_path / "dummy.joblib"
    fake_model.write_bytes(b"placeholder")
    synth_csv = _write_csv(tmp_path / "synth_test.csv", [
        _fixture_row(1, "OTP_VERIFICATION", "g1", "Synthetic test row.", is_synthetic="true")
    ])
    res = evaluate_saved_model(model_path=fake_model, test_dataset_path=synth_csv, sealed_benchmarks={})
    assert res["status"] == REFUSAL_STATUS
    assert "synthetic" in res["refusal_reason"].lower()
    assert res["metrics_status"] == NOT_AVAILABLE
    assert res["artifacts_written"] is False


def test_8_template_group_leakage_detection(tmp_path: Path):
    fake_model = tmp_path / "dummy.joblib"
    fake_model.write_bytes(b"placeholder")
    test_csv = _write_csv(tmp_path / "test.csv", [
        _fixture_row(1, "OTP_VERIFICATION", "grp_leaked", "Unique message text alpha one.")
    ])
    res = evaluate_saved_model(
        model_path=fake_model,
        test_dataset_path=test_csv,
        train_group_keys={"grp_leaked"},
        sealed_benchmarks={},
    )
    assert res["status"] == REFUSAL_STATUS
    assert "leakage" in res["refusal_reason"].lower()
    assert res["artifacts_written"] is False


def test_9_pii_safe_error_reporting_and_exports(tmp_path: Path):
    tax = load_taxonomy_spec()
    rep = evaluate_predictions_detailed(
        ["OTP_VERIFICATION", "PAYMENT_UPI"],
        ["PAYMENT_UPI", "PAYMENT_UPI"],
        tax,
        record_ids=["rec_001", "rec_002"],
    )
    err = rep["error_analysis"]
    assert err["pii_safe"] is True
    assert err["contains_raw_message_text"] is False
    assert err["total_errors"] == 1
    assert err["frequently_confused_pairs"] == [
        {"true_class": "OTP_VERIFICATION", "predicted_class": "PAYMENT_UPI", "count": 1}
    ]
    out_dir = tmp_path / "exports"
    exported = write_evaluation_exports(rep, out_dir)
    assert set(exported.keys()) == {
        "overall_metrics_json",
        "per_class_metrics_json",
        "per_class_metrics_csv",
        "confusion_matrix_json",
        "confusion_matrix_csv",
        "error_analysis_json",
        "confidence_analysis_json",
    }
    for p_str in exported.values():
        assert Path(p_str).is_file()
    cm_parsed = json.loads((out_dir / "confusion_matrix.json").read_text(encoding="utf-8"))
    assert len(cm_parsed["matrix"]) == 10


def test_10_refusal_when_approved_data_or_model_unavailable(tmp_path: Path):
    res_none = evaluate_saved_model(model_path=None, test_dataset_path=QUEUE_CSV, output_dir=tmp_path / "no_out")
    assert res_none["status"] == REFUSAL_STATUS
    assert res_none["metrics_status"] == NOT_AVAILABLE
    assert res_none["overall_metrics"]["accuracy"] == NOT_AVAILABLE
    assert res_none["confusion_matrix"] == NOT_AVAILABLE
    assert res_none["artifacts_written"] is False

    # Task 12.5 comparison refusal integration
    cmp_ref = summarize_algorithm_comparison(run_algorithm_comparison(dataset_path=QUEUE_CSV))
    assert cmp_ref["status"] == REFUSAL_STATUS
    assert cmp_ref["metrics_status"] == NOT_AVAILABLE
    assert cmp_ref["winning_algorithm"] is None


def test_11_no_artifact_creation_after_cli_refusal(tmp_path: Path):
    out_dir = tmp_path / "must_not_exist"
    rc = eval_cli_main(["--output-dir", str(out_dir)])
    assert rc == 2
    assert not out_dir.exists()


def test_12_existing_message_v1_v2_compatibility():
    v1 = load_all_models(message_model_version="v1")
    v2 = load_all_models(message_model_version="v2")
    assert "MultinomialNB" in v1.message_model_name
    assert "LogisticRegression" in v2.message_model_name
    assert not (BACKEND_DIR / "app" / "ml" / "saved_models" / "message_categorization").exists()
