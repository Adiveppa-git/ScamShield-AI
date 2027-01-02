"""Leakage-safe evaluation helpers for multi-class scam categorization (Task 12.4)."""

from __future__ import annotations

from typing import Sequence

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedGroupKFold

from app.ml.message_categorization.contracts import DEFAULT_REVIEW_CONFIDENCE_THRESHOLD
from app.ml.message_categorization.validation import ValidatedRecord, check_split_leakage


def grouped_stratified_split(
    records: Sequence[ValidatedRecord],
    *,
    n_splits: int = 20,
    val_folds: int = 3,
    test_folds: int = 3,
    random_state: int = 42,
) -> tuple[list[ValidatedRecord], list[ValidatedRecord], list[ValidatedRecord]]:
    """Split records by `group_key` so related templates never cross splits.

    Default `n_splits=20, val_folds=3, test_folds=3` yields ~70% train / 15% val / 15% test.
    """
    if len(records) < n_splits:
        raise ValueError(f"Need at least {n_splits} records for {n_splits}-fold grouped split.")
    labels = np.array([r.label for r in records])
    groups = np.array([r.group_key for r in records])

    sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    folds = [test_idx for _, test_idx in sgkf.split(np.zeros(len(records)), labels, groups)]

    test_idx = np.concatenate(folds[:test_folds])
    val_idx = np.concatenate(folds[test_folds:test_folds + val_folds])
    train_idx = np.concatenate(folds[test_folds + val_folds:])

    train_recs = [records[int(i)] for i in train_idx]
    val_recs = [records[int(i)] for i in val_idx]
    test_recs = [records[int(i)] for i in test_idx]
    check_split_leakage(train_recs, val_recs, test_recs)
    return train_recs, val_recs, test_recs


def evaluate_predictions(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    classes: Sequence[str],
    *,
    probas: np.ndarray | None = None,
    confidence_threshold: float = DEFAULT_REVIEW_CONFIDENCE_THRESHOLD,
) -> dict:
    """Compute full multi-class evaluation metrics and confidence analysis."""
    labels = list(classes)
    y_t = list(y_true)
    y_p = list(y_pred)

    result: dict = {
        "n_samples": len(y_t),
        "classes": labels,
        "accuracy": float(accuracy_score(y_t, y_p)),
        "precision_macro": float(precision_score(y_t, y_p, labels=labels, average="macro", zero_division=0)),
        "recall_macro": float(recall_score(y_t, y_p, labels=labels, average="macro", zero_division=0)),
        "f1_macro": float(f1_score(y_t, y_p, labels=labels, average="macro", zero_division=0)),
        "precision_weighted": float(precision_score(y_t, y_p, labels=labels, average="weighted", zero_division=0)),
        "recall_weighted": float(recall_score(y_t, y_p, labels=labels, average="weighted", zero_division=0)),
        "f1_weighted": float(f1_score(y_t, y_p, labels=labels, average="weighted", zero_division=0)),
        "per_class_report": classification_report(
            y_t, y_p, labels=labels, output_dict=True, zero_division=0
        ),
        "confusion_matrix": confusion_matrix(y_t, y_p, labels=labels).tolist(),
        "confidence_analysis": None,
    }

    if probas is not None and len(probas) == len(y_t):
        max_conf = np.max(probas, axis=1)
        correct = np.array([a == b for a, b in zip(y_t, y_p)], dtype=bool)
        low_mask = max_conf < confidence_threshold
        high_mask = ~low_mask
        result["confidence_analysis"] = {
            "review_threshold": confidence_threshold,
            "mean_confidence": float(np.mean(max_conf)),
            "median_confidence": float(np.median(max_conf)),
            "p10_confidence": float(np.percentile(max_conf, 10)),
            "p90_confidence": float(np.percentile(max_conf, 90)),
            "low_confidence_count": int(np.sum(low_mask)),
            "low_confidence_rate": float(np.mean(low_mask)),
            "accuracy_on_high_confidence": (
                float(np.mean(correct[high_mask])) if np.any(high_mask) else None
            ),
            "accuracy_on_low_confidence": (
                float(np.mean(correct[low_mask])) if np.any(low_mask) else None
            ),
        }

    return result
