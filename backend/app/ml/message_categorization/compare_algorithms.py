"""Leakage-safe multi-algorithm comparison runner (Milestone 12 Task 12.5).

Compares Algorithm A (Logistic Regression), Algorithm B (Multinomial Naive Bayes),
and Algorithm C (Group-Calibrated Linear SVM) under identical preprocessing,
identical TF-IDF features, and identical StratifiedGroupKFold splits.

Fails closed whenever approved dual-annotated real data is unavailable or fails
any readiness/leakage gate — returning NOT AVAILABLE metrics and never writing
model artifacts or fabricating scores.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC

from app.ml.message_categorization.classifier import (
    SUPPORTED_CANDIDATES,
    CandidateName,
    build_feature_extractor,
)
from app.ml.message_categorization.contracts import (
    BACKEND_DIR,
    DEFAULT_REVIEW_CONFIDENCE_THRESHOLD,
    DEFAULT_TAXONOMY_PATH,
    DatasetNotReadyError,
    LeakageDetectedError,
    load_taxonomy_spec,
)
from app.ml.message_categorization.evaluate import evaluate_predictions, grouped_stratified_split
from app.ml.message_categorization.train_category_model import (
    DEFAULT_SEALED_BENCHMARKS,
    _guard_output_dir,
)
from app.ml.message_categorization.validation import validate_approved_dataset

NOT_AVAILABLE = "NOT AVAILABLE"
SELECTION_POLICY: dict[str, Any] = {
    "primary_metric": "validation.f1_macro",
    "tie_breakers_in_order": [
        "validation.min_per_class_recall",
        "validation.calibration_brier_multiclass (lower is better)",
        "validation.log_loss_multiclass (lower is better)",
        "inference_p95_ms_per_sample (lower is better)",
    ],
    "rule": "A winning algorithm is selected ONLY after all candidates complete valid experiments on approved real human-annotated data.",
}


def build_group_calibration_splits(
    y_train: Sequence[str],
    train_groups: Sequence[str],
    *,
    n_splits: int = 3,
    random_state: int = 42,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Build group-disjoint CV folds for CalibratedClassifierCV to prevent template leakage."""
    if n_splits < 2:
        raise ValueError("calibration n_splits must be >= 2.")
    y_arr = np.array(list(y_train))
    g_arr = np.array(list(train_groups))
    sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    splits = list(sgkf.split(np.zeros(len(y_arr)), y_arr, g_arr))

    # Assert zero group_key overlap between every calibration fit/cal fold
    for fold_i, (tr_idx, cal_idx) in enumerate(splits):
        overlap = set(g_arr[tr_idx]) & set(g_arr[cal_idx])
        if overlap:
            raise LeakageDetectedError(
                f"Calibration fold {fold_i} has {len(overlap)} overlapping group_key(s)."
            )
    return splits


def _build_algorithm_estimator(
    candidate: CandidateName,
    *,
    calibration_cv_splits: list[tuple[np.ndarray, np.ndarray]] | None = None,
    random_state: int = 42,
) -> Any:
    """Build estimator for Algorithm A, B, or C with group-safe calibration for C."""
    if candidate == "logistic_regression":
        return LogisticRegression(
            C=5.0,
            max_iter=1000,
            class_weight="balanced",
            random_state=random_state,
        )
    if candidate == "multinomial_nb":
        return MultinomialNB(alpha=0.1)
    if candidate == "linear_svc_calibrated":
        if calibration_cv_splits is None:
            raise ValueError(
                "linear_svc_calibrated requires explicit group-disjoint calibration_cv_splits."
            )
        base_svc = LinearSVC(
            C=0.5,
            class_weight="balanced",
            random_state=random_state,
        )
        return CalibratedClassifierCV(
            estimator=base_svc,
            method="sigmoid",
            cv=calibration_cv_splits,
        )
    raise ValueError(
        f"Unsupported candidate={candidate!r} (expected one of {SUPPORTED_CANDIDATES})."
    )


def _multiclass_brier(y_true: Sequence[str], probas: np.ndarray, classes: Sequence[str]) -> float:
    """Multi-class Brier score: mean over samples of sum_k (p_k - y_k)^2."""
    class_to_idx = {c: i for i, c in enumerate(classes)}
    y_oh = np.zeros((len(y_true), len(classes)), dtype=float)
    for r_idx, lbl in enumerate(y_true):
        y_oh[r_idx, class_to_idx[lbl]] = 1.0
    return float(np.mean(np.sum((probas - y_oh) ** 2, axis=1)))


def _empty_refusal_report(reason: str, taxonomy_version: str, dataset_path: Path | None) -> dict[str, Any]:
    return {
        "status": "COMPARISON_REFUSED_DATA_NOT_READY",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "taxonomy_version": taxonomy_version,
        "dataset_path": str(dataset_path) if dataset_path is not None else "<none>",
        "refusal_reason": reason,
        "algorithms_trained": [],
        "algorithms_blocked": list(SUPPORTED_CANDIDATES),
        "metrics_status": NOT_AVAILABLE,
        "candidate_results": {
            cand: {
                "trained": False,
                "accuracy": NOT_AVAILABLE,
                "precision_macro": NOT_AVAILABLE,
                "recall_macro": NOT_AVAILABLE,
                "f1_macro": NOT_AVAILABLE,
                "precision_weighted": NOT_AVAILABLE,
                "recall_weighted": NOT_AVAILABLE,
                "f1_weighted": NOT_AVAILABLE,
                "calibration_brier_multiclass": NOT_AVAILABLE,
                "log_loss_multiclass": NOT_AVAILABLE,
                "fit_seconds": NOT_AVAILABLE,
                "inference_ms_per_sample": NOT_AVAILABLE,
                "inference_p95_ms": NOT_AVAILABLE,
                "confusion_matrix": NOT_AVAILABLE,
                "per_class_report": NOT_AVAILABLE,
            }
            for cand in SUPPORTED_CANDIDATES
        },
        "winning_algorithm": None,
        "selection_status": "NOT SELECTED",
        "selection_policy": SELECTION_POLICY,
        "artifacts_written": False,
    }


def _selection_key(item: dict[str, Any]) -> tuple:
    val = item["validation_metrics"]
    per_cls = val["per_class_report"]
    recalls = [per_cls[c]["recall"] for c in val["classes"] if c in per_cls]
    min_recall = min(recalls) if recalls else 0.0
    brier = item["validation_calibration_brier"]
    ll = item["validation_log_loss"]
    p95 = item["inference_p95_ms"]
    return (
        val["f1_macro"],
        min_recall,
        -(brier if brier is not None else 999.0),
        -(ll if ll is not None else 999.0),
        -(p95 if p95 is not None else 999999.0),
    )


def run_algorithm_comparison(
    *,
    dataset_path: Path | None = None,
    taxonomy_path: Path = DEFAULT_TAXONOMY_PATH,
    experimental_output_dir: Path | None = None,
    feature_mode: str = "word_char",
    min_examples_per_class: int = 150,
    min_groups_per_class: int = 120,
    require_all_training_classes: bool = True,
    n_splits: int = 20,
    val_folds: int = 3,
    test_folds: int = 3,
    calibration_n_splits: int = 3,
    review_confidence_threshold: float = DEFAULT_REVIEW_CONFIDENCE_THRESHOLD,
    random_state: int = 42,
    sealed_benchmarks: dict[str, tuple[Path, str]] | None = None,
) -> dict[str, Any]:
    """Compare Algorithms A, B, and C safely on an explicitly approved dataset."""
    taxonomy = load_taxonomy_spec(taxonomy_path)
    active_sealed = DEFAULT_SEALED_BENCHMARKS if sealed_benchmarks is None else sealed_benchmarks

    try:
        records, val_report = validate_approved_dataset(
            dataset_path,
            taxonomy,
            min_examples_per_class=min_examples_per_class,
            min_groups_per_class=min_groups_per_class,
            require_all_training_classes=require_all_training_classes,
            reject_duplicates=True,
            sealed_benchmarks=active_sealed,
        )
    except (DatasetNotReadyError, LeakageDetectedError) as exc:
        return _empty_refusal_report(str(exc), taxonomy.schema_version, dataset_path)

    train_recs, val_recs, test_recs = grouped_stratified_split(
        records,
        n_splits=n_splits,
        val_folds=val_folds,
        test_folds=test_folds,
        random_state=random_state,
    )

    X_train_raw = [r.text for r in train_recs]
    y_train = [r.label for r in train_recs]
    g_train = [r.group_key for r in train_recs]
    X_val_raw = [r.text for r in val_recs]
    y_val = [r.label for r in val_recs]
    X_test_raw = [r.text for r in test_recs]
    y_test = [r.label for r in test_recs]

    # Shared feature extractor fitted STRICTLY on train split (zero val/test leakage!)
    vectorizer = build_feature_extractor(mode=feature_mode)  # type: ignore[arg-type]
    X_train = vectorizer.fit_transform(X_train_raw)
    X_val = vectorizer.transform(X_val_raw)
    X_test = vectorizer.transform(X_test_raw)

    # Group-disjoint calibration splits inside train ONLY (prevents calibration leakage!)
    cal_splits = build_group_calibration_splits(
        y_train,
        g_train,
        n_splits=calibration_n_splits,
        random_state=random_state,
    )

    eval_classes = sorted(set(y_train) | set(y_val) | set(y_test))
    comparisons: list[dict[str, Any]] = []

    for cand in SUPPORTED_CANDIDATES:
        est = _build_algorithm_estimator(
            cand,
            calibration_cv_splits=cal_splits if cand == "linear_svc_calibrated" else None,
            random_state=random_state,
        )
        t0 = time.perf_counter()
        est.fit(X_train, y_train)
        fit_seconds = time.perf_counter() - t0

        est_classes = [str(c) for c in est.classes_]

        # Validation evaluation
        val_pred = [str(p) for p in est.predict(X_val)]
        val_proba = np.asarray(est.predict_proba(X_val), dtype=float)
        val_metrics = evaluate_predictions(
            y_val,
            val_pred,
            eval_classes,
            probas=val_proba,
            confidence_threshold=review_confidence_threshold,
        )
        val_brier = _multiclass_brier(y_val, val_proba, est_classes)
        val_ll = float(log_loss(y_val, val_proba, labels=est_classes))

        # Test evaluation (measured cleanly after validation)
        t_inf_start = time.perf_counter()
        test_pred = [str(p) for p in est.predict(X_test)]
        test_proba = np.asarray(est.predict_proba(X_test), dtype=float)
        batch_inf_ms = ((time.perf_counter() - t_inf_start) * 1000.0) / max(1, len(X_test_raw))

        # Single-sample latency timing (capped at 25 samples for speed)
        sample_times_ms: list[float] = []
        for s_idx in range(min(25, len(X_test_raw))):
            row_vec = X_test[s_idx]
            ts = time.perf_counter()
            est.predict(row_vec)
            est.predict_proba(row_vec)
            sample_times_ms.append((time.perf_counter() - ts) * 1000.0)
        p95_ms = float(np.percentile(sample_times_ms, 95)) if sample_times_ms else 0.0

        test_metrics = evaluate_predictions(
            y_test,
            test_pred,
            eval_classes,
            probas=test_proba,
            confidence_threshold=review_confidence_threshold,
        )
        test_brier = _multiclass_brier(y_test, test_proba, est_classes)
        test_ll = float(log_loss(y_test, test_proba, labels=est_classes))

        comparisons.append({
            "candidate": cand,
            "trained": True,
            "fit_seconds": round(fit_seconds, 6),
            "inference_ms_per_sample": round(batch_inf_ms, 6),
            "inference_p95_ms": round(p95_ms, 6),
            "validation_metrics": val_metrics,
            "validation_calibration_brier": round(val_brier, 6),
            "validation_log_loss": round(val_ll, 6),
            "test_metrics": test_metrics,
            "test_calibration_brier": round(test_brier, 6),
            "test_log_loss": round(test_ll, 6),
        })

    comparisons.sort(key=_selection_key, reverse=True)
    winner = comparisons[0]["candidate"]

    summary: dict[str, Any] = {
        "status": "COMPARISON_COMPLETED",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "taxonomy_version": taxonomy.schema_version,
        "dataset_path": str(dataset_path),
        "feature_mode": feature_mode,
        "shared_feature_count": int(X_train.shape[1]),
        "split_sizes": {
            "train": len(train_recs),
            "validation": len(val_recs),
            "test": len(test_recs),
        },
        "calibration_leakage_free": True,
        "calibration_n_splits": calibration_n_splits,
        "validation_report": val_report.to_dict(),
        "algorithms_trained": list(SUPPORTED_CANDIDATES),
        "algorithms_blocked": [],
        "metrics_status": "MEASURED",
        "comparisons": comparisons,
        "winning_algorithm": winner,
        "selection_status": "SELECTED_BY_POLICY",
        "selection_policy": SELECTION_POLICY,
        "artifacts_written": False,
    }

    if experimental_output_dir is not None:
        out = Path(experimental_output_dir)
        _guard_output_dir(out)
        out.mkdir(parents=True, exist_ok=True)
        out_file = out / "algorithm_comparison_summary.json"
        out_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        summary["artifacts_written"] = True
        summary["comparison_report_path"] = str(out_file)

    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Leakage-safe scam categorization algorithm comparator (Task 12.5)."
    )
    parser.add_argument(
        "--approved-dataset",
        type=Path,
        default=None,
        help="Path to explicitly approved, dual-annotated real CSV matching taxonomy v2.",
    )
    parser.add_argument(
        "--experimental-output-dir",
        type=Path,
        default=None,
        help="Optional isolated experimental output dir (NEVER V1/V2/Email/URL dirs).",
    )
    args = parser.parse_args(argv)

    result = run_algorithm_comparison(
        dataset_path=args.approved_dataset,
        experimental_output_dir=args.experimental_output_dir,
    )
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "COMPARISON_COMPLETED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
