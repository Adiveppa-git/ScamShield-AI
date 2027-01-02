"""Comprehensive, PII-safe multi-class evaluation suite (Milestone 12 Task 12.6).

Supports:
  - Overall metrics (accuracy, macro & weighted P/R/F1)
  - Per-class metrics across all 10 taxonomy v2 training classes (incl. missing-class flags)
  - Labeled 10x10 confusion matrix (JSON + CSV)
  - Confidence & calibration evaluation (distribution, correct vs incorrect, Brier, log-loss, ECE/bins)
  - PII-safe error analysis (FP/FN counts, top confused pairs, weaknesses, low-confidence IDs ONLY)
  - Dashboard-ready machine-readable exports (JSON & CSV)
  - Task 12.5 algorithm comparison summary integration
  - Strict fail-closed refusal (`EVALUATION_REFUSED_DATA_NOT_READY`) with `NOT AVAILABLE` metrics
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import joblib
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_recall_fscore_support,
    precision_score,
    recall_score,
)

from app.ml.message_categorization.classifier import (
    CategoryModelBundle,
    validate_taxonomy_classes_match,
)
from app.ml.message_categorization.compare_algorithms import NOT_AVAILABLE, SELECTION_POLICY
from app.ml.message_categorization.contracts import (
    DEFAULT_REVIEW_CONFIDENCE_THRESHOLD,
    DEFAULT_TAXONOMY_PATH,
    DatasetNotReadyError,
    LeakageDetectedError,
    TaxonomySpec,
    TaxonomyValidationError,
    load_taxonomy_spec,
)
from app.ml.message_categorization.train_category_model import (
    DEFAULT_SEALED_BENCHMARKS,
    _guard_output_dir,
)
from app.ml.message_categorization.validation import (
    ValidatedRecord,
    validate_approved_dataset,
)

REFUSAL_STATUS = "EVALUATION_REFUSED_DATA_NOT_READY"
COMPLETED_STATUS = "EVALUATION_COMPLETED"
DEFAULT_MIN_CALIBRATION_SAMPLES = 30
DEFAULT_CALIBRATION_BINS = 10


def _refusal_payload(reason: str, taxonomy: TaxonomySpec, model_path: Path | None, test_path: Path | None) -> dict[str, Any]:
    return {
        "status": REFUSAL_STATUS,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "taxonomy_version": taxonomy.schema_version,
        "model_path": str(model_path) if model_path is not None else "<none>",
        "test_dataset_path": str(test_path) if test_path is not None else "<none>",
        "refusal_reason": reason,
        "metrics_status": NOT_AVAILABLE,
        "overall_metrics": {
            "accuracy": NOT_AVAILABLE,
            "precision_macro": NOT_AVAILABLE,
            "recall_macro": NOT_AVAILABLE,
            "f1_macro": NOT_AVAILABLE,
            "precision_weighted": NOT_AVAILABLE,
            "recall_weighted": NOT_AVAILABLE,
            "f1_weighted": NOT_AVAILABLE,
        },
        "per_class_metrics": NOT_AVAILABLE,
        "confusion_matrix": NOT_AVAILABLE,
        "confidence_analysis": NOT_AVAILABLE,
        "error_analysis": NOT_AVAILABLE,
        "artifacts_written": False,
    }


def _validate_predictions_and_probas(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    classes: Sequence[str],
    probas: np.ndarray | None,
) -> tuple[list[str], list[str], np.ndarray | None]:
    yt = [str(v) for v in y_true]
    yp = [str(v) for v in y_pred]
    if not yt or len(yt) != len(yp):
        raise ValueError("y_true and y_pred must be non-empty and equal length.")
    allowed = set(classes)
    bad_true = sorted({v for v in yt if v not in allowed})
    bad_pred = sorted({v for v in yp if v not in allowed})
    if bad_true:
        raise TaxonomyValidationError(f"Invalid true label(s) outside training classes: {bad_true}")
    if bad_pred:
        raise TaxonomyValidationError(f"Invalid predicted label(s) outside training classes: {bad_pred}")

    arr: np.ndarray | None = None
    if probas is not None:
        arr = np.asarray(probas, dtype=float)
        if arr.shape != (len(yt), len(classes)):
            raise ValueError(
                f"probas shape {arr.shape} does not match expected ({len(yt)}, {len(classes)})."
            )
        if not np.all(np.isfinite(arr)):
            raise ValueError("probas contains non-finite values (NaN or Inf).")
        if np.any(arr < 0.0) or np.any(arr > 1.0):
            raise ValueError("probas values must lie within [0, 1].")
        row_sums = np.sum(arr, axis=1)
        if np.any(row_sums < 0.98) or np.any(row_sums > 1.02):
            raise ValueError("Each probas row must sum to approximately 1.0.")
    return yt, yp, arr


def _sorted_log_loss(y_true: Sequence[str], probas: np.ndarray, classes: Sequence[str]) -> float:
    """Compute log_loss with columns strictly reordered lexicographically as sklearn requires."""
    sorted_classes = sorted(classes)
    order = [list(classes).index(c) for c in sorted_classes]
    return float(log_loss(y_true, probas[:, order], labels=sorted_classes))


def _multiclass_brier(y_true: Sequence[str], probas: np.ndarray, classes: Sequence[str]) -> float:
    idx_map = {c: i for i, c in enumerate(classes)}
    y_oh = np.zeros((len(y_true), len(classes)), dtype=float)
    for row_i, lbl in enumerate(y_true):
        y_oh[row_i, idx_map[lbl]] = 1.0
    return float(np.mean(np.sum((probas - y_oh) ** 2, axis=1)))


def _compute_calibration_bins(
    max_conf: np.ndarray,
    correct: np.ndarray,
    *,
    n_bins: int = DEFAULT_CALIBRATION_BINS,
) -> tuple[float, list[dict[str, Any]]]:
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    total = len(max_conf)
    ece = 0.0
    bins: list[dict[str, Any]] = []
    for b in range(n_bins):
        lo, hi = float(edges[b]), float(edges[b + 1])
        if b == n_bins - 1:
            mask = (max_conf >= lo) & (max_conf <= hi)
        else:
            mask = (max_conf >= lo) & (max_conf < hi)
        count = int(np.sum(mask))
        if count == 0:
            bins.append({
                "bin_lower": round(lo, 2),
                "bin_upper": round(hi, 2),
                "count": 0,
                "mean_confidence": None,
                "empirical_accuracy": None,
                "abs_gap": None,
            })
            continue
        mc = float(np.mean(max_conf[mask]))
        acc = float(np.mean(correct[mask]))
        gap = abs(acc - mc)
        ece += (count / total) * gap
        bins.append({
            "bin_lower": round(lo, 2),
            "bin_upper": round(hi, 2),
            "count": count,
            "mean_confidence": round(mc, 6),
            "empirical_accuracy": round(acc, 6),
            "abs_gap": round(gap, 6),
        })
    return float(ece), bins


def evaluate_predictions_detailed(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    taxonomy: TaxonomySpec,
    *,
    probas: np.ndarray | None = None,
    record_ids: Sequence[str] | None = None,
    confidence_threshold: float = DEFAULT_REVIEW_CONFIDENCE_THRESHOLD,
    min_calibration_samples: int = DEFAULT_MIN_CALIBRATION_SAMPLES,
) -> dict[str, Any]:
    """Compute complete PII-safe evaluation metrics strictly ordered by taxonomy classes.

    NOTE: Never accepts or emits raw message texts.
    """
    classes = list(taxonomy.training_classes)
    yt, yp, arr = _validate_predictions_and_probas(y_true, y_pred, classes, probas)
    n = len(yt)
    ids = [str(r) for r in record_ids] if record_ids is not None else [f"sample_{i}" for i in range(n)]
    if len(ids) != n:
        raise ValueError("record_ids length must match y_true length.")

    # A. Overall metrics (macro & weighted)
    overall = {
        "n_samples": n,
        "accuracy": round(float(accuracy_score(yt, yp)), 6),
        "precision_macro": round(float(precision_score(yt, yp, labels=classes, average="macro", zero_division=0)), 6),
        "recall_macro": round(float(recall_score(yt, yp, labels=classes, average="macro", zero_division=0)), 6),
        "f1_macro": round(float(f1_score(yt, yp, labels=classes, average="macro", zero_division=0)), 6),
        "precision_weighted": round(float(precision_score(yt, yp, labels=classes, average="weighted", zero_division=0)), 6),
        "recall_weighted": round(float(recall_score(yt, yp, labels=classes, average="weighted", zero_division=0)), 6),
        "f1_weighted": round(float(f1_score(yt, yp, labels=classes, average="weighted", zero_division=0)), 6),
    }

    # B. Per-class metrics (all 10 taxonomy v2 classes)
    prec_arr, rec_arr, f1_arr, sup_arr = precision_recall_fscore_support(
        yt, yp, labels=classes, zero_division=0
    )
    per_class: list[dict[str, Any]] = []
    missing_classes: list[str] = []
    for cls, p, r, f1, sup in zip(classes, prec_arr, rec_arr, f1_arr, sup_arr):
        sup_int = int(sup)
        if sup_int == 0:
            missing_classes.append(cls)
        per_class.append({
            "class_name": cls,
            "precision": round(float(p), 6),
            "recall": round(float(r), 6),
            "f1_score": round(float(f1), 6),
            "support": sup_int,
            "missing_in_test": sup_int == 0,
        })
    overall["missing_classes_in_test"] = missing_classes

    # C. 10x10 Confusion matrix
    cm = confusion_matrix(yt, yp, labels=classes).tolist()
    cm_payload = {
        "rows_meaning": "true_label",
        "cols_meaning": "predicted_label",
        "classes": classes,
        "matrix": cm,
    }

    # D. Confidence & calibration analysis
    correct_mask = np.array([a == b for a, b in zip(yt, yp)], dtype=bool)
    low_conf_ids: list[str] = []
    if arr is not None:
        max_conf = np.max(arr, axis=1)
        low_mask = max_conf < confidence_threshold
        low_conf_ids = [ids[i] for i in range(n) if bool(low_mask[i])]
        corr_conf = max_conf[correct_mask]
        inc_conf = max_conf[~correct_mask]

        cal_available = n >= min_calibration_samples
        ece_val: float | None = None
        cal_bins: list[dict[str, Any]] | str = (
            f"INSUFFICIENT_SAMPLES (n={n} < {min_calibration_samples})"
        )
        if cal_available:
            ece_val, cal_bins = _compute_calibration_bins(max_conf, correct_mask)

        confidence_payload: dict[str, Any] = {
            "available": True,
            "review_threshold": confidence_threshold,
            "distribution": {
                "mean": round(float(np.mean(max_conf)), 6),
                "median": round(float(np.median(max_conf)), 6),
                "std": round(float(np.std(max_conf)), 6),
                "p10": round(float(np.percentile(max_conf, 10)), 6),
                "p25": round(float(np.percentile(max_conf, 25)), 6),
                "p75": round(float(np.percentile(max_conf, 75)), 6),
                "p90": round(float(np.percentile(max_conf, 90)), 6),
            },
            "correct_vs_incorrect": {
                "correct_count": int(np.sum(correct_mask)),
                "correct_mean_confidence": round(float(np.mean(corr_conf)), 6) if corr_conf.size else None,
                "correct_median_confidence": round(float(np.median(corr_conf)), 6) if corr_conf.size else None,
                "incorrect_count": int(np.sum(~correct_mask)),
                "incorrect_mean_confidence": round(float(np.mean(inc_conf)), 6) if inc_conf.size else None,
                "incorrect_median_confidence": round(float(np.median(inc_conf)), 6) if inc_conf.size else None,
            },
            "low_confidence_count": int(np.sum(low_mask)),
            "low_confidence_rate": round(float(np.mean(low_mask)), 6),
            "brier_score_multiclass": round(_multiclass_brier(yt, arr, classes), 6),
            "log_loss_multiclass": round(_sorted_log_loss(yt, arr, classes), 6),
            "calibration": {
                "available": cal_available,
                "top_class_ece": round(ece_val, 6) if ece_val is not None else None,
                "bins": cal_bins,
            },
        }
    else:
        confidence_payload = {
            "available": False,
            "reason": "Predicted probabilities were not supplied.",
        }

    # E. PII-safe error analysis (counts, pairs, IDs only — ZERO raw text!)
    fp_counts: Counter[str] = Counter()
    fn_counts: Counter[str] = Counter()
    confused_pairs: Counter[tuple[str, str]] = Counter()
    for t_lbl, p_lbl in zip(yt, yp):
        if t_lbl != p_lbl:
            fn_counts[t_lbl] += 1
            fp_counts[p_lbl] += 1
            confused_pairs[(t_lbl, p_lbl)] += 1

    weaknesses = sorted(
        [
            {"class_name": row["class_name"], "f1_score": row["f1_score"], "recall": row["recall"], "support": row["support"]}
            for row in per_class
            if row["support"] > 0
        ],
        key=lambda x: (x["f1_score"], x["recall"]),
    )
    error_payload: dict[str, Any] = {
        "pii_safe": True,
        "contains_raw_message_text": False,
        "total_errors": int(np.sum(~correct_mask)),
        "false_positives_by_class": {c: int(fp_counts.get(c, 0)) for c in classes},
        "false_negatives_by_class": {c: int(fn_counts.get(c, 0)) for c in classes},
        "frequently_confused_pairs": [
            {"true_class": a, "predicted_class": b, "count": int(cnt)}
            for (a, b), cnt in confused_pairs.most_common(15)
        ],
        "per_class_weaknesses_ranked": weaknesses,
        "low_confidence_record_ids": low_conf_ids[:100],
        "low_confidence_total_count": len(low_conf_ids),
    }

    return {
        "status": COMPLETED_STATUS,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "taxonomy_version": taxonomy.schema_version,
        "metrics_status": "MEASURED",
        "overall_metrics": overall,
        "per_class_metrics": per_class,
        "confusion_matrix": cm_payload,
        "confidence_analysis": confidence_payload,
        "error_analysis": error_payload,
        "artifacts_written": False,
    }


def write_evaluation_exports(report: dict[str, Any], output_dir: Path) -> dict[str, str]:
    """Export dashboard-ready JSON & CSV evaluation files ONLY for valid completed runs."""
    if report.get("status") != COMPLETED_STATUS or report.get("metrics_status") != "MEASURED":
        raise DatasetNotReadyError("Refusing to write evaluation exports when evaluation is not completed.")

    out = Path(output_dir)
    _guard_output_dir(out)
    out.mkdir(parents=True, exist_ok=True)

    paths: dict[str, str] = {}

    overall_p = out / "overall_metrics.json"
    overall_p.write_text(json.dumps(report["overall_metrics"], indent=2), encoding="utf-8")
    paths["overall_metrics_json"] = str(overall_p)

    per_cls_json = out / "per_class_metrics.json"
    per_cls_json.write_text(json.dumps(report["per_class_metrics"], indent=2), encoding="utf-8")
    paths["per_class_metrics_json"] = str(per_cls_json)

    per_cls_csv = out / "per_class_metrics.csv"
    with per_cls_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=["class_name", "precision", "recall", "f1_score", "support", "missing_in_test"]
        )
        w.writeheader()
        w.writerows(report["per_class_metrics"])
    paths["per_class_metrics_csv"] = str(per_cls_csv)

    cm = report["confusion_matrix"]
    cm_json = out / "confusion_matrix.json"
    cm_json.write_text(json.dumps(cm, indent=2), encoding="utf-8")
    paths["confusion_matrix_json"] = str(cm_json)

    cm_csv = out / "confusion_matrix.csv"
    with cm_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["true_label"] + list(cm["classes"]))
        for cls, row in zip(cm["classes"], cm["matrix"]):
            w.writerow([cls] + list(row))
    paths["confusion_matrix_csv"] = str(cm_csv)

    err_p = out / "error_analysis.json"
    err_p.write_text(json.dumps(report["error_analysis"], indent=2), encoding="utf-8")
    paths["error_analysis_json"] = str(err_p)

    conf_p = out / "confidence_analysis.json"
    conf_p.write_text(json.dumps(report["confidence_analysis"], indent=2), encoding="utf-8")
    paths["confidence_analysis_json"] = str(conf_p)

    return paths


def summarize_algorithm_comparison(comparison_result: dict[str, Any]) -> dict[str, Any]:
    """Consume Task 12.5 comparison output without inventing or assuming a winner."""
    if comparison_result.get("status") != "COMPARISON_COMPLETED":
        return {
            "status": REFUSAL_STATUS,
            "metrics_status": NOT_AVAILABLE,
            "winning_algorithm": None,
            "selection_status": "NOT SELECTED",
            "selection_policy": SELECTION_POLICY,
            "reason": comparison_result.get("refusal_reason", "Task 12.5 comparison not completed."),
        }

    ranked = []
    for item in comparison_result.get("comparisons", []):
        vm = item["validation_metrics"]
        ranked.append({
            "candidate": item["candidate"],
            "val_f1_macro": vm["f1_macro"],
            "val_precision_macro": vm["precision_macro"],
            "val_recall_macro": vm["recall_macro"],
            "test_f1_macro": item["test_metrics"]["f1_macro"],
            "val_brier_multiclass": item["validation_calibration_brier"],
            "val_log_loss_multiclass": item["validation_log_loss"],
        })
    return {
        "status": COMPLETED_STATUS,
        "metrics_status": "MEASURED",
        "winning_algorithm": comparison_result.get("winning_algorithm"),
        "selection_status": comparison_result.get("selection_status"),
        "selection_policy": SELECTION_POLICY,
        "ranked_candidates": ranked,
    }


def evaluate_saved_model(
    *,
    model_path: Path | None = None,
    test_dataset_path: Path | None = None,
    train_group_keys: set[str] | None = None,
    taxonomy_path: Path = DEFAULT_TAXONOMY_PATH,
    output_dir: Path | None = None,
    min_examples_per_class: int = 1,
    min_groups_per_class: int = 1,
    require_all_training_classes: bool = False,
    confidence_threshold: float = DEFAULT_REVIEW_CONFIDENCE_THRESHOLD,
    sealed_benchmarks: dict[str, tuple[Path, str]] | None = None,
) -> dict[str, Any]:
    """Fail-closed evaluation runner for a saved CategoryModelBundle & approved test CSV."""
    taxonomy = load_taxonomy_spec(taxonomy_path)

    if model_path is None or not Path(model_path).is_file():
        return _refusal_payload(
            "No trained CategoryModelBundle artifact is available for evaluation.",
            taxonomy,
            model_path,
            test_dataset_path,
        )
    if test_dataset_path is None or not Path(test_dataset_path).is_file():
        return _refusal_payload(
            "No approved human-annotated independent test dataset was provided.",
            taxonomy,
            model_path,
            test_dataset_path,
        )

    active_sealed = DEFAULT_SEALED_BENCHMARKS if sealed_benchmarks is None else sealed_benchmarks
    try:
        records: list[ValidatedRecord]
        records, _ = validate_approved_dataset(
            test_dataset_path,
            taxonomy,
            min_examples_per_class=min_examples_per_class,
            min_groups_per_class=min_groups_per_class,
            require_all_training_classes=require_all_training_classes,
            reject_duplicates=True,
            sealed_benchmarks=active_sealed,
        )
        if train_group_keys:
            leaked = {r.group_key for r in records} & set(train_group_keys)
            if leaked:
                raise LeakageDetectedError(
                    f"Template-group leakage between train and test: {len(leaked)} shared group_key(s)."
                )
    except (DatasetNotReadyError, LeakageDetectedError) as exc:
        return _refusal_payload(str(exc), taxonomy, model_path, test_dataset_path)

    bundle = joblib.load(Path(model_path))
    if not isinstance(bundle, CategoryModelBundle):
        return _refusal_payload(
            "Loaded model artifact is not a valid CategoryModelBundle.",
            taxonomy,
            model_path,
            test_dataset_path,
        )
    validate_taxonomy_classes_match(bundle, taxonomy)

    texts = [r.text for r in records]
    y_true = [r.label for r in records]
    rec_ids = [r.record_id for r in records]

    pipe = bundle.pipeline
    y_pred = [str(p) for p in pipe.predict(texts)]
    probas: np.ndarray | None = None
    if hasattr(pipe, "predict_proba"):
        raw_probs = np.asarray(pipe.predict_proba(texts), dtype=float)
        pipe_classes = [str(c) for c in pipe.classes_]
        col_map = {c: i for i, c in enumerate(pipe_classes)}
        probas = np.column_stack([raw_probs[:, col_map[c]] for c in taxonomy.training_classes])

    report = evaluate_predictions_detailed(
        y_true,
        y_pred,
        taxonomy,
        probas=probas,
        record_ids=rec_ids,
        confidence_threshold=confidence_threshold,
    )
    report["model_version"] = bundle.model_version
    report["candidate_name"] = bundle.candidate_name

    if output_dir is not None:
        exported = write_evaluation_exports(report, output_dir)
        report["artifacts_written"] = True
        report["exported_files"] = exported

    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fail-closed multi-class scam categorization evaluator (Task 12.6)."
    )
    parser.add_argument("--model-path", type=Path, default=None)
    parser.add_argument("--test-dataset", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    result = evaluate_saved_model(
        model_path=args.model_path,
        test_dataset_path=args.test_dataset,
        output_dir=args.output_dir,
    )
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == COMPLETED_STATUS else 2


if __name__ == "__main__":
    raise SystemExit(main())
