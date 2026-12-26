"""Milestone 5, Task 5.1 — Email Phishing Detection Model Training & Evaluation.

Loads the existing Milestone 4 sparse TF-IDF matrices and labels ONLY (never
densifies matrices, never loads full text CSVs into RAM, never refits or
overwrites `email_vectorizer.joblib`). Trains candidate classifiers sequentially
with live available-RAM checks, selects the winning model strictly from
validation metrics, evaluates the single winner ONCE on the held-out test set,
and writes artifacts under:

    backend/app/ml/saved_models/email/

Candidate families compared:
    1. Logistic Regression (C in [0.1, 1.0, 5.0], class_weight in [None, "balanced"])
    2. Multinomial Naive Bayes (alpha in [0.01, 0.1, 0.5, 1.0])
    3. Random Forest (bounded sparse CSR config, n_jobs=1)
"""

from __future__ import annotations

import ctypes
import gc
import hashlib
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from scipy import sparse
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.naive_bayes import MultinomialNB

RANDOM_SEED = 42
MIN_FREE_RAM_MB_LINEAR = 150.0
MIN_FREE_RAM_MB_RF = 250.0

BACKEND_DIR = Path(__file__).resolve().parents[3]
FINAL_EMAIL_DIR = BACKEND_DIR / "datasets" / "processed" / "final" / "email"
SAVED_MODELS_DIR = BACKEND_DIR / "app" / "ml" / "saved_models" / "email"

MODEL_PATH = SAVED_MODELS_DIR / "email_phishing_model.joblib"
METADATA_PATH = SAVED_MODELS_DIR / "email_model_metadata.json"
EVAL_JSON_PATH = SAVED_MODELS_DIR / "email_model_evaluation.json"
EVAL_MD_PATH = SAVED_MODELS_DIR / "email_model_evaluation_report.md"

VECTORIZER_PATH = FINAL_EMAIL_DIR / "email_vectorizer.joblib"
EXPECTED_SHAPES = {
    "train": (27273, 20000),
    "validation": (5844, 20000),
    "test": (5847, 20000),
}
LABEL_MAPPING = {"0": "Legitimate", "1": "Phishing"}


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def get_memory_snapshot_mb() -> dict[str, float]:
    """Read current physical RAM stats via Windows GlobalMemoryStatusEx."""
    if sys.platform == "win32":
        stat = _MemoryStatusEx()
        stat.dwLength = ctypes.sizeof(_MemoryStatusEx)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        total_mb = stat.ullTotalPhys / (1024 ** 2)
        avail_mb = stat.ullAvailPhys / (1024 ** 2)
        return {
            "total_mb": round(total_mb, 1),
            "available_mb": round(avail_mb, 1),
            "used_pct": float(stat.dwMemoryLoad),
        }
    return {"total_mb": -1.0, "available_mb": -1.0, "used_pct": -1.0}


def md5_file(path: Path) -> str:
    hasher = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def load_sparse_split(
    split_name: str,
    data_dir: Path = FINAL_EMAIL_DIR,
) -> tuple[sparse.csr_matrix, np.ndarray]:
    """Load CSR TF-IDF matrix and `label` column ONLY for the given split."""
    npz_path = data_dir / f"tfidf_{split_name}.npz"
    csv_path = data_dir / f"{split_name}.csv"

    X = sparse.load_npz(npz_path).tocsr()
    y = pd.read_csv(csv_path, usecols=["label"])["label"].astype("int64").to_numpy()

    expected = EXPECTED_SHAPES[split_name]
    if X.shape != expected:
        raise ValueError(f"{split_name} matrix shape {X.shape} != expected {expected}")
    if len(y) != X.shape[0]:
        raise ValueError(f"{split_name} label length {len(y)} != matrix rows {X.shape[0]}")
    if not set(np.unique(y)).issubset({0, 1}):
        raise ValueError(f"Unexpected labels in {split_name}: {np.unique(y).tolist()}")
    if int(np.isnan(X.data).sum() + np.isinf(X.data).sum()) != 0:
        raise ValueError(f"NaN/inf found in {split_name} sparse matrix.")
    if float(X.data.min()) < 0.0:
        raise ValueError(f"Negative TF-IDF value found in {split_name}.")

    return X, y


def build_candidate_specs() -> list[dict[str, object]]:
    """Build ordered sequential experiment specifications."""
    specs: list[dict[str, object]] = []

    # A. Logistic Regression (sparse-native liblinear solver for binary L2)
    for c_val in (0.1, 1.0, 5.0):
        for cw in (None, "balanced"):
            cw_tag = "balanced" if cw == "balanced" else "none"
            specs.append(
                {
                    "name": f"logreg_C{c_val}_cw_{cw_tag}",
                    "family": "LogisticRegression",
                    "min_free_ram_mb": MIN_FREE_RAM_MB_LINEAR,
                    "params": {
                        "C": c_val,
                        "class_weight": cw,
                        "solver": "liblinear",
                        "max_iter": 1000,
                        "random_state": RANDOM_SEED,
                    },
                    "factory": lambda p: LogisticRegression(**p),
                }
            )

    # B. Multinomial Naive Bayes (requires non-negative TF-IDF inputs)
    for alpha in (0.01, 0.1, 0.5, 1.0):
        specs.append(
            {
                "name": f"mnb_alpha_{alpha}",
                "family": "MultinomialNB",
                "min_free_ram_mb": MIN_FREE_RAM_MB_LINEAR,
                "params": {"alpha": alpha, "fit_prior": True},
                "factory": lambda p: MultinomialNB(**p),
            }
        )

    # C. Random Forest (bounded sparse CSR config, n_jobs=1 for RAM safety)
    specs.append(
        {
            "name": "rf_est100_depth20_njobs1",
            "family": "RandomForestClassifier",
            "min_free_ram_mb": MIN_FREE_RAM_MB_RF,
            "params": {
                "n_estimators": 100,
                "max_depth": 20,
                "min_samples_split": 5,
                "min_samples_leaf": 2,
                "max_features": "sqrt",
                "random_state": RANDOM_SEED,
                "n_jobs": 1,
            },
            "factory": lambda p: RandomForestClassifier(**p),
        }
    )

    return specs


def evaluate_predictions(
    model,
    X: sparse.csr_matrix,
    y_true: np.ndarray,
) -> dict[str, object]:
    """Compute binary metrics treating class 1 (Phishing) as positive."""
    t0 = time.perf_counter()
    y_pred = model.predict(X)
    infer_ms = (time.perf_counter() - t0) * 1000.0

    # Probabilities / decision scores for ROC-AUC and PR-AUC
    scores = model.predict_proba(X)[:, 1]
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))

    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 6),
        "precision": round(float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)), 6),
        "recall": round(float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)), 6),
        "f1": round(float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)), 6),
        "roc_auc": round(float(roc_auc_score(y_true, scores)), 6),
        "pr_auc": round(float(average_precision_score(y_true, scores)), 6),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp, "matrix": [[tn, fp], [fn, tp]]},
        "inference_time_ms": round(float(infer_ms), 2),
        "ms_per_sample": round(float(infer_ms / X.shape[0]), 5),
    }


def selection_key(entry: dict[str, object]) -> tuple[float, float, float, float]:
    """Deterministic validation-only ranking key.

    Priority:
        1. Phishing F1-score (primary)
        2. Phishing Recall (minimize missed phishing emails)
        3. PR-AUC (ranking quality)
        4. Faster inference (negative ms)
    """
    m = entry["validation_metrics"]
    return (
        float(m["f1"]),
        float(m["recall"]),
        float(m["pr_auc"]),
        -float(m["inference_time_ms"]),
    )


def validate_saved_model(
    model_path: Path,
    vectorizer_path: Path,
    X_test: sparse.csr_matrix,
    y_test: np.ndarray,
) -> dict[str, object]:
    """Load saved model & vectorizer and verify end-to-end prediction sanity."""
    model = joblib.load(model_path)
    vec = joblib.load(vectorizer_path)

    n_features = getattr(model, "n_features_in_", None)
    assert n_features == 20000, f"Expected 20000 features, got {n_features}"
    assert len(vec.vocabulary_) == 20000

    # Batch prediction check on test matrix
    preds_1 = model.predict(X_test)
    preds_2 = model.predict(X_test)
    assert set(np.unique(preds_1)).issubset({0, 1})
    assert np.array_equal(preds_1, preds_2), "Predictions are not deterministic!"
    assert int(np.isnan(preds_1).sum() + np.isinf(preds_1).sum()) == 0

    proba_ok = False
    proba_sum_err = 0.0
    if hasattr(model, "predict_proba"):
        probs = model.predict_proba(X_test)
        assert probs.shape == (X_test.shape[0], 2)
        assert int(np.isnan(probs).sum() + np.isinf(probs).sum()) == 0
        assert float(probs.min()) >= -1e-9 and float(probs.max()) <= 1.0 + 1e-9
        proba_sum_err = float(np.abs(probs.sum(axis=1) - 1.0).max())
        assert proba_sum_err < 1e-5, f"Probabilities do not sum to 1: {proba_sum_err}"
        proba_ok = True

    # Individual single-sample checks (1 legitimate + 1 phishing from test set)
    legit_idx = int(np.where(y_test == 0)[0][0])
    phish_idx = int(np.where(y_test == 1)[0][0])
    samples_out = []
    for label_name, idx in [("legitimate_sample", legit_idx), ("phishing_sample", phish_idx)]:
        row_vec = X_test[idx]
        pred = int(model.predict(row_vec)[0])
        prob = [round(float(v), 6) for v in model.predict_proba(row_vec)[0]]
        samples_out.append(
            {
                "sample": label_name,
                "test_index": idx,
                "true_label": int(y_test[idx]),
                "predicted_label": pred,
                "probabilities_0_1": prob,
            }
        )

    # Raw text -> existing vectorizer -> model check using 2 rows loaded selectively
    test_sample_df = pd.read_csv(
        FINAL_EMAIL_DIR / "test.csv",
        usecols=["email_combined_text", "label"],
        nrows=5,
        keep_default_na=False,
    )
    vec_out = vec.transform(test_sample_df["email_combined_text"].astype(str))
    vec_preds = [int(v) for v in model.predict(vec_out)]
    assert vec_out.shape == (5, 20000)
    assert set(vec_preds).issubset({0, 1})

    return {
        "model_loaded_ok": True,
        "vectorizer_loaded_ok": True,
        "n_features_in": int(n_features),
        "vocab_size": int(len(vec.vocabulary_)),
        "predictions_only_0_1": True,
        "no_nan_or_inf": True,
        "deterministic": True,
        "probabilities_valid": proba_ok,
        "max_proba_sum_error": round(proba_sum_err, 9),
        "single_sample_checks": samples_out,
        "raw_text_vectorizer_pipeline_check": {
            "sample_rows": 5,
            "true_labels": [int(v) for v in test_sample_df["label"].tolist()],
            "predicted_labels": vec_preds,
        },
    }


def write_markdown_report(
    eval_payload: dict[str, object],
    output_path: Path = EVAL_MD_PATH,
) -> None:
    """Write human-readable Markdown evaluation report."""
    winner = eval_payload["selected_model"]
    test_m = eval_payload["test_metrics"]
    cm = test_m["confusion_matrix"]
    val_rows = eval_payload["validation_results"]
    skipped = eval_payload["skipped_experiments"]

    lines = [
        "# ScamShield AI — Email Phishing Detection Model Report (Task 5.1)",
        "",
        f"**Generated:** {eval_payload['timestamp_utc']}  ",
        f"**Selected Model:** `{winner['name']}` (`{winner['family']}`)  ",
        f"**Model Artifact:** `backend/app/ml/saved_models/email/email_phishing_model.joblib` (`{eval_payload['model_size_bytes']:,}` bytes)  ",
        f"**Vectorizer Reused (Unchanged):** `backend/datasets/processed/final/email/email_vectorizer.joblib` (MD5 `{eval_payload['vectorizer_md5']}`)",
        "",
        "> **Selection Rule (Validation-Only):** Candidates are ranked strictly on `tfidf_validation.npz` by:",
        "> 1. Phishing (`1`) **F1-score** (descending)",
        "> 2. Phishing (`1`) **Recall** (descending)",
        "> 3. **PR-AUC** (descending)",
        "> 4. **Inference time** (ascending)",
        ">",
        "> The held-out test set (`tfidf_test.npz`, `5,847` rows) was evaluated **once** after model selection, with zero retuning.",
        "",
        "---",
        "",
        "## 1. Validation Comparison Table (`5,844` rows)",
        "",
        "| Model | Family | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Fit (s) | Infer (ms) | Free RAM Before (MB) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for entry in val_rows:
        m = entry["validation_metrics"]
        mark = " **★**" if entry["name"] == winner["name"] else ""
        lines.append(
            f"| `{entry['name']}`{mark} | `{entry['family']}` | {m['accuracy']:.4f} | {m['precision']:.4f} | "
            f"{m['recall']:.4f} | {m['f1']:.4f} | {m['roc_auc']:.4f} | {m['pr_auc']:.4f} | "
            f"{entry['fit_time_s']:.3f} | {m['inference_time_ms']:.2f} | {entry['ram_before_mb']:.1f} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. Final Test Evaluation (`5,847` rows — Single Evaluation)",
            "",
            "| Metric | Value |",
            "|---|---:|",
            f"| **Accuracy** | `{test_m['accuracy']:.4f}` |",
            f"| **Precision (Phishing = 1)** | `{test_m['precision']:.4f}` |",
            f"| **Recall (Phishing = 1)** | `{test_m['recall']:.4f}` |",
            f"| **F1-score (Phishing = 1)** | `{test_m['f1']:.4f}` |",
            f"| **ROC-AUC** | `{test_m['roc_auc']:.4f}` |",
            f"| **PR-AUC** | `{test_m['pr_auc']:.4f}` |",
            f"| **Inference Time (total / per email)** | `{test_m['inference_time_ms']:.2f} ms` / `{test_m['ms_per_sample']:.5f} ms` |",
            "",
            "### Confusion Matrix (`0` = Legitimate, `1` = Phishing)",
            "",
            "|  | Predicted `0` (Legit) | Predicted `1` (Phishing) |",
            "|---|---:|---:|",
            f"| **Actual `0` (Legit)** | TN = **`{cm['tn']}`** | FP = **`{cm['fp']}`** |",
            f"| **Actual `1` (Phishing)** | FN = **`{cm['fn']}`** | TP = **`{cm['tp']}`** |",
            "",
            "---",
            "",
            "## 3. Skipped Experiments",
            "",
        ]
    )
    if skipped:
        for s in skipped:
            lines.append(f"- `{s['name']}`: {s['reason']}")
    else:
        lines.append("- None. All planned candidate experiments completed safely.")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 4. Saved Artifact & Runtime Validation",
            "",
            f"- Model & vectorizer loaded cleanly: **`{eval_payload['validation_checks']['model_loaded_ok']}` / `{eval_payload['validation_checks']['vectorizer_loaded_ok']}`**",
            f"- Input feature count: **`{eval_payload['validation_checks']['n_features_in']}`**",
            f"- Predictions strictly `{{0, 1}}`, deterministic, no `NaN`/`inf`: **`True`**",
            f"- Probabilities valid (max row-sum error `{eval_payload['validation_checks']['max_proba_sum_error']}`): **`{eval_payload['validation_checks']['probabilities_valid']}`**",
            f"- Single-sample & raw-text vectorizer pipeline checks: **`PASS`**",
            "",
            "## 5. Environment",
            "",
            f"- Python: `{eval_payload['versions']['python']}`",
            f"- scikit-learn: `{eval_payload['versions']['scikit_learn']}`",
            f"- numpy: `{eval_payload['versions']['numpy']}` · scipy: `{eval_payload['versions']['scipy']}` · pandas: `{eval_payload['versions']['pandas']}` · joblib: `{eval_payload['versions']['joblib']}`",
            f"- Total RAM: `{eval_payload['hardware']['total_ram_mb']:.1f} MB`",
        ]
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_training_pipeline() -> dict[str, object]:
    """Execute full sequential Task 5.1 training, selection, test eval, and saving."""
    SAVED_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    vec_md5_before = md5_file(VECTORIZER_PATH)
    start_ram = get_memory_snapshot_mb()
    print(f"Initial RAM: {start_ram['available_mb']:.1f} MB free / {start_ram['total_mb']:.1f} MB total ({start_ram['used_pct']:.0f}% used)")

    if start_ram["available_mb"] >= 0 and start_ram["available_mb"] < MIN_FREE_RAM_MB_LINEAR:
        raise MemoryError(
            f"Critically low free RAM ({start_ram['available_mb']:.1f} MB < {MIN_FREE_RAM_MB_LINEAR:.1f} MB). "
            "Close memory-intensive apps before training."
        )

    print("Loading sparse TF-IDF matrices and labels only...")
    X_train, y_train = load_sparse_split("train")
    X_val, y_val = load_sparse_split("validation")
    X_test, y_test = load_sparse_split("test")
    print(f"  Loaded: train={X_train.shape}, val={X_val.shape}, test={X_test.shape}")

    specs = build_candidate_specs()
    results: list[dict[str, object]] = []
    skipped: list[dict[str, object]] = []
    best_entry: dict[str, object] | None = None
    best_key: tuple[float, float, float, float] | None = None

    for spec in specs:
        ram_before = get_memory_snapshot_mb()
        min_req = float(spec["min_free_ram_mb"])
        if ram_before["available_mb"] >= 0 and ram_before["available_mb"] < min_req:
            reason = (
                f"Skipped for memory safety: {ram_before['available_mb']:.1f} MB free "
                f"< required {min_req:.1f} MB threshold."
            )
            print(f"[SKIP] {spec['name']}: {reason}")
            skipped.append({"name": spec["name"], "family": spec["family"], "reason": reason})
            continue

        print(f"[TRAIN] {spec['name']} (RAM free: {ram_before['available_mb']:.1f} MB)...")
        model = spec["factory"](spec["params"])
        t0 = time.perf_counter()
        model.fit(X_train, y_train)
        fit_s = time.perf_counter() - t0

        val_metrics = evaluate_predictions(model, X_val, y_val)
        ram_after = get_memory_snapshot_mb()

        entry = {
            "name": spec["name"],
            "family": spec["family"],
            "params": {k: (v if v is None or isinstance(v, (int, float, str, bool)) else str(v)) for k, v in spec["params"].items()},
            "fit_time_s": round(float(fit_s), 3),
            "ram_before_mb": ram_before["available_mb"],
            "ram_after_mb": ram_after["available_mb"],
            "validation_metrics": val_metrics,
        }
        results.append(entry)
        print(
            f"  val acc={val_metrics['accuracy']:.4f} prec={val_metrics['precision']:.4f} "
            f"rec={val_metrics['recall']:.4f} f1={val_metrics['f1']:.4f} "
            f"roc={val_metrics['roc_auc']:.4f} pr={val_metrics['pr_auc']:.4f} "
            f"| fit={fit_s:.3f}s infer={val_metrics['inference_time_ms']:.2f}ms"
        )

        # Keep only the winning model object in memory to minimize RAM footprint
        key = selection_key(entry)
        if best_key is None or key > best_key:
            best_key = key
            best_entry = entry
            joblib.dump(model, MODEL_PATH)

        del model
        gc.collect()

    if best_entry is None:
        raise RuntimeError("No candidate models completed training.")

    # Sort validation table best-first
    results.sort(key=selection_key, reverse=True)

    # Single final test evaluation of the validation-selected winner ONLY
    print(f"\n[WINNER] {best_entry['name']} ({best_entry['family']}) — evaluating ONCE on test set...")
    winner_model = joblib.load(MODEL_PATH)
    test_metrics = evaluate_predictions(winner_model, X_test, y_test)
    del winner_model
    gc.collect()

    print(
        f"  TEST acc={test_metrics['accuracy']:.4f} prec={test_metrics['precision']:.4f} "
        f"rec={test_metrics['recall']:.4f} f1={test_metrics['f1']:.4f} "
        f"roc={test_metrics['roc_auc']:.4f} pr={test_metrics['pr_auc']:.4f} "
        f"cm={test_metrics['confusion_matrix']['matrix']}"
    )

    val_checks = validate_saved_model(MODEL_PATH, VECTORIZER_PATH, X_test, y_test)

    vec_md5_after = md5_file(VECTORIZER_PATH)
    if vec_md5_after != vec_md5_before:
        raise RuntimeError("Existing email_vectorizer.joblib checksum changed!")

    timestamp_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    model_size = int(MODEL_PATH.stat().st_size)
    versions = {
        "python": platform.python_version(),
        "scikit_learn": sklearn.__version__,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "pandas": pd.__version__,
        "joblib": joblib.__version__,
    }

    eval_payload = {
        "project": "ScamShield AI",
        "task": "Milestone 5 - Task 5.1 (Email Phishing Detection)",
        "timestamp_utc": timestamp_utc,
        "random_seed": RANDOM_SEED,
        "selection_rule": "validation-only: (f1 desc, recall desc, pr_auc desc, inference_time_ms asc)",
        "selected_model": best_entry,
        "validation_results": results,
        "skipped_experiments": skipped,
        "test_metrics": test_metrics,
        "validation_checks": val_checks,
        "model_path": str(MODEL_PATH),
        "model_size_bytes": model_size,
        "vectorizer_path": str(VECTORIZER_PATH),
        "vectorizer_md5": vec_md5_after,
        "vectorizer_unchanged": vec_md5_before == vec_md5_after,
        "hardware": {"total_ram_mb": start_ram["total_mb"], "initial_free_ram_mb": start_ram["available_mb"]},
        "versions": versions,
    }

    metadata_payload = {
        "model_name": "email_phishing_detection",
        "selected_candidate": best_entry["name"],
        "algorithm": best_entry["family"],
        "params": best_entry["params"],
        "label_mapping": LABEL_MAPPING,
        "positive_class": 1,
        "n_features": 20000,
        "training_date_utc": timestamp_utc,
        "random_seed": RANDOM_SEED,
        "validation_metrics": best_entry["validation_metrics"],
        "test_metrics": test_metrics,
        "model_file": "email_phishing_model.joblib",
        "model_size_bytes": model_size,
        "vectorizer_file": "backend/datasets/processed/final/email/email_vectorizer.joblib",
        "vectorizer_md5": vec_md5_after,
        "package_versions": versions,
    }

    EVAL_JSON_PATH.write_text(json.dumps(eval_payload, indent=2), encoding="utf-8")
    METADATA_PATH.write_text(json.dumps(metadata_payload, indent=2), encoding="utf-8")
    write_markdown_report(eval_payload, EVAL_MD_PATH)
    print(f"\nSaved artifacts to: {SAVED_MODELS_DIR}")
    return eval_payload


if __name__ == "__main__":
    run_training_pipeline()
