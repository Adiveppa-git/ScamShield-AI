"""Automated tests for Milestone 12 Task 12.5 algorithm comparison framework.

Uses isolated temporary fixtures (`tmp_path`) only. Never trains real models,
never fabricates production metrics, and never touches Message V1/V2 artifacts.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from app.ml.message_categorization.classifier import (
    SUPPORTED_CANDIDATES,
    build_category_pipeline,
    build_feature_extractor,
)
from app.ml.message_categorization.compare_algorithms import (
    NOT_AVAILABLE,
    build_group_calibration_splits,
    main as compare_cli_main,
    run_algorithm_comparison,
)
from app.ml.message_categorization.contracts import BACKEND_DIR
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


def _row(idx: int, label: str, grp: str, text: str, **kw) -> dict:
    r = {
        "record_id": f"cmp_{idx:04d}",
        "sanitized_message": text,
        "primary_category": label,
        "group_key": grp,
        "is_synthetic": "false",
        "review_status": "reviewed",
        "reviewer_id": "REV_FX_01",
        "source_dataset": "unit_test_fixture",
    }
    r.update(kw)
    return r


def test_refusal_on_missing_and_unreviewed_queue_reports_not_available(tmp_path: Path):
    out_dir = tmp_path / "exp_should_not_exist"
    rc_none = compare_cli_main(["--experimental-output-dir", str(out_dir)])
    assert rc_none == 2
    assert not out_dir.exists()

    res_q = run_algorithm_comparison(dataset_path=QUEUE_CSV, experimental_output_dir=out_dir)
    assert res_q["status"] == "COMPARISON_REFUSED_DATA_NOT_READY"
    assert res_q["metrics_status"] == NOT_AVAILABLE
    assert res_q["algorithms_trained"] == []
    assert set(res_q["algorithms_blocked"]) == set(SUPPORTED_CANDIDATES)
    assert res_q["winning_algorithm"] is None
    assert res_q["selection_status"] == "NOT SELECTED"
    assert res_q["artifacts_written"] is False
    for cand in SUPPORTED_CANDIDATES:
        assert res_q["candidate_results"][cand]["f1_macro"] == NOT_AVAILABLE
        assert res_q["candidate_results"][cand]["accuracy"] == NOT_AVAILABLE
        assert res_q["candidate_results"][cand]["trained"] is False
    assert not out_dir.exists()


def test_refusal_on_invalid_label_synthetic_and_insufficient_coverage(tmp_path: Path):
    bad = _write_csv(tmp_path / "bad.csv", [
        _row(1, "UNKNOWN_CAT", "g1", "Some text alpha"),
        _row(2, "UNCERTAIN", "g2", "Some text beta"),
        _row(3, "OTP_VERIFICATION", "g3", "Some text gamma", is_synthetic="true"),
    ])
    res = run_algorithm_comparison(
        dataset_path=bad,
        min_examples_per_class=10,
        min_groups_per_class=10,
        require_all_training_classes=False,
        sealed_benchmarks={},
    )
    assert res["status"] == "COMPARISON_REFUSED_DATA_NOT_READY"
    assert res["artifacts_written"] is False
    assert res["winning_algorithm"] is None


def test_group_calibration_splits_have_zero_group_overlap():
    y = ["OTP_VERIFICATION"] * 9 + ["PAYMENT_UPI"] * 9
    groups = [f"g_{i // 3}" for i in range(18)]  # 6 distinct groups of 3 messages each
    splits = build_group_calibration_splits(y, groups, n_splits=3, random_state=42)
    assert len(splits) == 3
    for tr_idx, cal_idx in splits:
        assert not (set(groups[i] for i in tr_idx) & set(groups[i] for i in cal_idx))


def test_consistent_preprocessing_across_all_three_algorithms():
    f_ref = build_feature_extractor("word_char").get_params()
    for cand in SUPPORTED_CANDIDATES:
        pipe = build_category_pipeline(cand, feature_mode="word_char")
        feats = pipe.named_steps["features"].get_params()
        assert feats["word_tfidf__ngram_range"] == f_ref["word_tfidf__ngram_range"]
        assert feats["word_tfidf__max_features"] == f_ref["word_tfidf__max_features"]
        assert feats["char_tfidf__ngram_range"] == f_ref["char_tfidf__ngram_range"]
        assert feats["char_tfidf__max_features"] == f_ref["char_tfidf__max_features"]


def test_comparison_runner_fixture_contract_and_protected_dir_guard(tmp_path: Path):
    """Temporary unit-test fixture ONLY — verifies runner schema, calibration & timing."""
    hints = {
        "OTP_VERIFICATION": "share verification code otp immediately six digit",
        "PAYMENT_UPI": "scan qr code approve upi collect mandate pin",
        "LEGITIMATE": "meeting library coffee lunch schedule reminder tomorrow",
    }
    rows = []
    idx = 1
    for lbl, hint in hints.items():
        for k in range(15):
            rows.append(_row(idx, lbl, f"grp_{lbl}_{k}", f"{hint} tok{k} id{idx}"))
            idx += 1

    fx = _write_csv(tmp_path / "fx.csv", rows)
    exp_out = tmp_path / "exp_out"
    res = run_algorithm_comparison(
        dataset_path=fx,
        experimental_output_dir=exp_out,
        min_examples_per_class=10,
        min_groups_per_class=10,
        require_all_training_classes=False,
        n_splits=5,
        val_folds=1,
        test_folds=1,
        calibration_n_splits=2,
        sealed_benchmarks={},
    )
    assert res["status"] == "COMPARISON_COMPLETED"
    assert res["calibration_leakage_free"] is True
    assert res["metrics_status"] == "MEASURED"
    assert res["winning_algorithm"] in SUPPORTED_CANDIDATES
    assert len(res["comparisons"]) == 3
    assert res["artifacts_written"] is True
    assert (exp_out / "algorithm_comparison_summary.json").is_file()
    for comp in res["comparisons"]:
        assert comp["trained"] is True
        assert comp["fit_seconds"] >= 0.0
        assert comp["inference_ms_per_sample"] >= 0.0
        assert comp["validation_calibration_brier"] >= 0.0
        assert comp["test_calibration_brier"] >= 0.0
        assert "f1_macro" in comp["test_metrics"]
        assert "confusion_matrix" in comp["test_metrics"]

    # Protected V1/V2 directory must be rejected
    with pytest.raises(ValueError, match="protected V1/V2 directory"):
        run_algorithm_comparison(
            dataset_path=fx,
            experimental_output_dir=BACKEND_DIR / "app" / "ml" / "saved_models" / "message",
            min_examples_per_class=10,
            min_groups_per_class=10,
            require_all_training_classes=False,
            n_splits=5,
            val_folds=1,
            test_folds=1,
            calibration_n_splits=2,
            sealed_benchmarks={},
        )


def test_existing_v1_v2_models_untouched_and_loadable():
    v1 = load_all_models(message_model_version="v1")
    v2 = load_all_models(message_model_version="v2")
    assert "MultinomialNB" in v1.message_model_name
    assert "LogisticRegression" in v2.message_model_name
    assert not (BACKEND_DIR / "app" / "ml" / "saved_models" / "message_categorization").exists()
