"""Milestone 5, Task 5.6 — Saved Model & Preprocessing Verification Utility.

Loads all three finalized ScamShield AI detection models and their referenced
preprocessing components (without refitting, modifying, or overwriting any
file), verifies exact feature compatibility, non-negativity (for MNB), feature
order (for URL), MD5 integrity against `model_inventory.json`, single-sample
and batch end-to-end predictions, valid probabilities, and determinism.

Does NOT start FastAPI or perform any network requests.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from app.ml.email_detection.normalize import combine_email_text
from app.ml.message_detection.normalize import normalize_message_text
from app.ml.url_detection.feature_extraction import extract_static_url_features

INVENTORY_PATH = BACKEND_DIR / "app" / "ml" / "saved_models" / "model_inventory.json"


def md5_file(path: Path) -> str:
    hasher = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def _check_proba_and_preds(model, X, label: str) -> dict[str, object]:
    preds_1 = model.predict(X)
    preds_2 = model.predict(X)
    if not np.array_equal(preds_1, preds_2):
        raise AssertionError(f"[{label}] Predictions are NOT deterministic.")
    if not set(np.unique(preds_1)).issubset({0, 1}):
        raise AssertionError(f"[{label}] Invalid predicted labels: {np.unique(preds_1).tolist()}")
    if int(np.isnan(preds_1).sum() + np.isinf(preds_1).sum()) != 0:
        raise AssertionError(f"[{label}] NaN/inf found in predictions.")

    probs_list: list[list[float]] = []
    max_sum_err = 0.0
    if hasattr(model, "predict_proba"):
        probs = model.predict_proba(X)
        if probs.shape != (X.shape[0], 2):
            raise AssertionError(f"[{label}] Unexpected probability shape: {probs.shape}")
        if int(np.isnan(probs).sum() + np.isinf(probs).sum()) != 0:
            raise AssertionError(f"[{label}] NaN/inf found in probabilities.")
        if float(probs.min()) < -1e-9 or float(probs.max()) > 1.0 + 1e-9:
            raise AssertionError(f"[{label}] Probability out of [0, 1]: min={probs.min()}, max={probs.max()}")
        max_sum_err = float(np.abs(probs.sum(axis=1) - 1.0).max())
        if max_sum_err >= 1e-5:
            raise AssertionError(f"[{label}] Probabilities do not sum to 1 (err={max_sum_err}).")
        probs_list = [[round(float(v), 6) for v in row] for row in probs]

    return {
        "predictions": [int(v) for v in preds_1],
        "probabilities": probs_list,
        "deterministic": True,
        "max_proba_sum_error": round(max_sum_err, 9),
    }


def verify_all_models(inventory_path: Path = INVENTORY_PATH) -> dict[str, object]:
    """Verify all three saved models, preprocessing deps, and prediction pipelines."""
    if not inventory_path.exists():
        raise FileNotFoundError(f"Model inventory not found: {inventory_path}")

    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    results: dict[str, object] = {}

    print("=" * 68)
    print("SCAMSHIELD AI — SAVED MODELS & PREPROCESSING VERIFICATION")
    print("=" * 68)

    # 1. Verify every required file in inventory exists & matches recorded MD5
    for entry in inventory["models"]:
        dom = entry["domain"]
        model_path = BACKEND_DIR / entry["model_path"]
        meta_path = BACKEND_DIR / entry["metadata_path"]
        preproc_path = BACKEND_DIR / entry["preprocessing"]["path"]
        eval_json_path = BACKEND_DIR / entry["evaluation_report_json"]
        eval_md_path = BACKEND_DIR / entry["evaluation_report_md"]

        for req_name, req_path in [
            ("model", model_path),
            ("metadata", meta_path),
            ("preprocessing", preproc_path),
            ("eval_json", eval_json_path),
            ("eval_md", eval_md_path),
        ]:
            if not req_path.exists():
                raise FileNotFoundError(f"[{dom}] Missing {req_name} artifact: {req_path}")

        actual_model_md5 = md5_file(model_path)
        if actual_model_md5 != entry["model_md5"]:
            raise ValueError(f"[{dom}] Model MD5 mismatch: {actual_model_md5} != {entry['model_md5']}")

        actual_preproc_md5 = md5_file(preproc_path)
        if actual_preproc_md5 != entry["preprocessing"]["md5"]:
            raise ValueError(f"[{dom}] Preprocessing MD5 mismatch: {actual_preproc_md5} != {entry['preprocessing']['md5']}")

        model = joblib.load(model_path)
        expected_features = int(entry["input_dimensions"])
        actual_features = getattr(model, "n_features_in_", None)
        if actual_features != expected_features:
            raise ValueError(f"[{dom}] Feature count mismatch: model expects {actual_features}, inventory says {expected_features}")

        if dom == "email":
            vec = joblib.load(preproc_path)
            if len(vec.vocabulary_) != expected_features:
                raise ValueError(f"[email] Vectorizer vocab {len(vec.vocabulary_)} != {expected_features}")
            samples = [
                combine_email_text("Team meeting notes", "Hi team, attached are the minutes from today's standup."),
                combine_email_text("URGENT: Verify your account", "Your password expires today. Click http://example-login.invalid/verify immediately."),
            ]
            X_single = vec.transform([samples[0]])
            X_batch = vec.transform(samples)
            single_res = _check_proba_and_preds(model, X_single, "email_single")
            batch_res = _check_proba_and_preds(model, X_batch, "email_batch")
            extra = {"vocab_size": len(vec.vocabulary_)}

        elif dom == "message":
            vec = joblib.load(preproc_path)
            if len(vec.vocabulary_) != expected_features:
                raise ValueError(f"[message] Vectorizer vocab {len(vec.vocabulary_)} != {expected_features}")
            samples = [
                normalize_message_text("Hey, are we still meeting for lunch at 1pm?"),
                normalize_message_text("FREE PRIZE!! Win £1000 cash now, call 08001234567 to CLAIM!"),
            ]
            X_single = vec.transform([samples[0]])
            X_batch = vec.transform(samples)
            if X_batch.nnz > 0 and float(X_batch.data.min()) < 0.0:
                raise ValueError("[message] Negative TF-IDF value detected — incompatible with MultinomialNB.")
            single_res = _check_proba_and_preds(model, X_single, "message_single")
            batch_res = _check_proba_and_preds(model, X_batch, "message_batch")
            extra = {"vocab_size": len(vec.vocabulary_), "tfidf_non_negative": True}

        elif dom == "url":
            fmeta = json.loads(preproc_path.read_text(encoding="utf-8"))
            fcols = list(fmeta["feature_columns"])
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if fcols != meta["feature_columns"] or len(fcols) != expected_features:
                raise ValueError(f"[url] Feature order/count mismatch between {preproc_path} and metadata.")
            urls = [
                "https://www.example.com",
                "http://198.51.100.42/login/verify?account=update",
            ]
            rows = []
            for u in urls:
                feat = extract_static_url_features(u)
                rows.append([feat[c] for c in fcols])
            X_batch = np.array(rows, dtype=np.float32)
            X_single = X_batch[0:1]
            single_res = _check_proba_and_preds(model, X_single, "url_single")
            batch_res = _check_proba_and_preds(model, X_batch, "url_batch")
            extra = {"feature_count": len(fcols), "feature_order_verified": True, "network_calls": 0}
        else:
            raise ValueError(f"Unknown domain in inventory: {dom}")

        results[dom] = {
            "status": "PASS",
            "algorithm": entry["algorithm"],
            "n_features_in": int(actual_features),
            "model_md5_verified": True,
            "preprocessing_md5_verified": True,
            "single_prediction": single_res,
            "batch_prediction": batch_res,
            **extra,
        }
        print(
            f"[PASS] {dom.upper():7s} | {entry['algorithm']:22s} | features={actual_features:5d} | "
            f"batch_preds={batch_res['predictions']} | deterministic=True | md5=OK"
        )

    print("\nALL THREE SAVED MODELS & PREPROCESSING COMPONENTS VERIFIED SUCCESSFULLY.")
    return results


if __name__ == "__main__":
    verify_all_models()
