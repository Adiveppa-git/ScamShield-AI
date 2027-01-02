"""Fail-closed training pipeline for multi-class scam message categorization (Task 12.4).

Refuses to train when no explicitly approved, human-annotated dataset exists or when
any taxonomy, synthetic-exclusion, duplicate, leakage, or class-coverage gate fails.
Never falls back to the unreviewed annotation queue and never touches V1/V2 artifacts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import joblib

from app.ml.message_categorization.classifier import (
    SUPPORTED_CANDIDATES,
    CandidateName,
    CategoryModelBundle,
    build_category_pipeline,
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
from app.ml.message_categorization.validation import validate_approved_dataset

DEFAULT_SEALED_BENCHMARKS: dict[str, tuple[Path, str]] = {
    "uci_sms_test": (
        BACKEND_DIR / "datasets" / "processed" / "final" / "message" / "test.csv",
        "message_original",
    ),
    "message_modern_canary_v1": (
        BACKEND_DIR / "datasets" / "evaluation" / "message_modern_canary_v1.csv",
        "text",
    ),
}
FORBIDDEN_V1_V2_DIRS = (
    (BACKEND_DIR / "app" / "ml" / "saved_models" / "message").resolve(),
    (BACKEND_DIR / "app" / "ml" / "saved_models" / "message" / "v2").resolve(),
    (BACKEND_DIR / "app" / "ml" / "saved_models" / "email").resolve(),
    (BACKEND_DIR / "app" / "ml" / "saved_models" / "url").resolve(),
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _guard_output_dir(output_dir: Path) -> None:
    resolved = output_dir.resolve()
    for protected in FORBIDDEN_V1_V2_DIRS:
        if resolved == protected:
            raise ValueError(
                f"Refusing to write category model artifacts into protected V1/V2 directory: {resolved}"
            )


def run_training_pipeline(
    *,
    dataset_path: Path | None = None,
    taxonomy_path: Path = DEFAULT_TAXONOMY_PATH,
    output_dir: Path | None = None,
    candidates: Sequence[CandidateName] = SUPPORTED_CANDIDATES,
    feature_mode: str = "word_char",
    model_version: str = "cat_v1",
    min_examples_per_class: int = 150,
    min_groups_per_class: int = 120,
    require_all_training_classes: bool = True,
    n_splits: int = 20,
    val_folds: int = 3,
    test_folds: int = 3,
    calibration_cv: int = 3,
    review_confidence_threshold: float = DEFAULT_REVIEW_CONFIDENCE_THRESHOLD,
    random_state: int = 42,
    sealed_benchmarks: dict[str, tuple[Path, str]] | None = None,
) -> dict[str, Any]:
    """Validate approved dataset, compare candidates, evaluate, and save isolated bundle.

    Raises DatasetNotReadyError or LeakageDetectedError immediately if data gates fail.
    """
    taxonomy = load_taxonomy_spec(taxonomy_path)
    active_sealed = DEFAULT_SEALED_BENCHMARKS if sealed_benchmarks is None else sealed_benchmarks

    records, val_report = validate_approved_dataset(
        dataset_path,
        taxonomy,
        min_examples_per_class=min_examples_per_class,
        min_groups_per_class=min_groups_per_class,
        require_all_training_classes=require_all_training_classes,
        reject_duplicates=True,
        sealed_benchmarks=active_sealed,
    )

    train_recs, val_recs, test_recs = grouped_stratified_split(
        records,
        n_splits=n_splits,
        val_folds=val_folds,
        test_folds=test_folds,
        random_state=random_state,
    )

    X_train = [r.text for r in train_recs]
    y_train = [r.label for r in train_recs]
    X_val = [r.text for r in val_recs]
    y_val = [r.label for r in val_recs]
    X_test = [r.text for r in test_recs]
    y_test = [r.label for r in test_recs]

    eval_classes = sorted(set(y_train) | set(y_val) | set(y_test))
    leaderboard: list[dict[str, Any]] = []
    fitted_pipelines: dict[str, Any] = {}

    for cand in candidates:
        pipe = build_category_pipeline(
            cand,
            feature_mode=feature_mode,  # type: ignore[arg-type]
            random_state=random_state,
            calibration_cv=calibration_cv,
        )
        pipe.fit(X_train, y_train)
        val_pred = pipe.predict(X_val)
        val_proba = pipe.predict_proba(X_val) if hasattr(pipe, "predict_proba") else None
        val_metrics = evaluate_predictions(
            y_val,
            val_pred,
            eval_classes,
            probas=val_proba,
            confidence_threshold=review_confidence_threshold,
        )
        leaderboard.append({
            "candidate": cand,
            "val_f1_macro": val_metrics["f1_macro"],
            "val_f1_weighted": val_metrics["f1_weighted"],
            "val_accuracy": val_metrics["accuracy"],
            "val_metrics": val_metrics,
        })
        fitted_pipelines[cand] = pipe

    leaderboard.sort(key=lambda item: (item["val_f1_macro"], item["val_f1_weighted"]), reverse=True)
    winner_name = leaderboard[0]["candidate"]
    winner_pipe = fitted_pipelines[winner_name]

    test_pred = winner_pipe.predict(X_test)
    test_proba = winner_pipe.predict_proba(X_test) if hasattr(winner_pipe, "predict_proba") else None
    test_metrics = evaluate_predictions(
        y_test,
        test_pred,
        eval_classes,
        probas=test_proba,
        confidence_threshold=review_confidence_threshold,
    )

    summary: dict[str, Any] = {
        "status": "TRAINED_AND_EVALUATED",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "taxonomy_version": taxonomy.schema_version,
        "model_version": model_version,
        "winner_candidate": winner_name,
        "feature_mode": feature_mode,
        "split_sizes": {
            "train": len(train_recs),
            "validation": len(val_recs),
            "test": len(test_recs),
        },
        "validation_report": val_report.to_dict(),
        "leaderboard": [
            {
                "candidate": item["candidate"],
                "val_f1_macro": item["val_f1_macro"],
                "val_f1_weighted": item["val_f1_weighted"],
                "val_accuracy": item["val_accuracy"],
            }
            for item in leaderboard
        ],
        "test_metrics": test_metrics,
    }

    if output_dir is not None:
        out = Path(output_dir)
        _guard_output_dir(out)
        out.mkdir(parents=True, exist_ok=True)
        bundle = CategoryModelBundle(
            pipeline=winner_pipe,
            taxonomy_version=taxonomy.schema_version,
            model_version=model_version,
            training_classes=tuple(str(c) for c in winner_pipe.classes_),
            candidate_name=winner_name,
            review_confidence_threshold=review_confidence_threshold,
        )
        model_path = out / f"message_category_model_{model_version}.joblib"
        meta_path = out / f"message_category_metadata_{model_version}.json"
        eval_path = out / f"message_category_evaluation_{model_version}.json"
        joblib.dump(bundle, model_path)
        meta_path.write_text(
            json.dumps(
                {
                    "model_version": model_version,
                    "taxonomy_version": taxonomy.schema_version,
                    "candidate_name": winner_name,
                    "feature_mode": feature_mode,
                    "training_classes": list(bundle.training_classes),
                    "review_confidence_threshold": review_confidence_threshold,
                    "artifact_sha256": _sha256_file(model_path),
                    "created_utc": summary["created_utc"],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        eval_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        summary["artifacts"] = {
            "model": str(model_path),
            "metadata": str(meta_path),
            "evaluation": str(eval_path),
        }

    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fail-closed multi-class scam message categorization trainer (Task 12.4)."
    )
    parser.add_argument(
        "--approved-dataset",
        type=Path,
        default=None,
        help="Path to explicitly approved, human-annotated CSV matching taxonomy v2.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=BACKEND_DIR / "app" / "ml" / "saved_models" / "message_categorization",
        help="Isolated output directory for category model artifacts (never V1/V2 dirs).",
    )
    args = parser.parse_args(argv)

    try:
        result = run_training_pipeline(
            dataset_path=args.approved_dataset,
            output_dir=args.output_dir,
        )
        print(json.dumps(result, indent=2))
        return 0
    except (DatasetNotReadyError, LeakageDetectedError) as exc:
        print(json.dumps({
            "status": "TRAINING_REFUSED_DATA_NOT_READY",
            "reason": str(exc),
            "artifacts_written": False,
        }, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
