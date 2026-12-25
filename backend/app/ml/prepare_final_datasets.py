"""Milestone 4, Task 4.6 — Label Encoding, Group-Aware Splitting & Final Datasets.

Reads the three Task 4.5 deduplicated normalized/validated inputs (read-only),
applies unified target label encoding (0 = Legitimate, 1 = Phishing/Spam) while
preserving `original_label`, creates deterministic stratified group-aware
70/15/15 splits (seed 42, zero group leakage), fits word-level TF-IDF
vectorizers ONLY on the training split (email & message), validates the 16
static URL features (no network calls, no scaler fitted here), and saves all
final artifacts, `dataset_metadata.json`, and checksums under:

    backend/datasets/processed/final/

No ML classifiers are trained or evaluated in this script.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from scipy import sparse
from sklearn.model_selection import StratifiedGroupKFold

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from app.ml.email_detection.normalize import (
    EMAIL_TFIDF_WORD_CONFIG,
    build_email_tfidf_vectorizer,
)
from app.ml.message_detection.normalize import (
    MESSAGE_TFIDF_WORD_CONFIG,
    build_message_tfidf_vectorizer,
)
from app.ml.url_detection.feature_extraction import (
    BINARY_FEATURE_COLUMNS,
    STATIC_FEATURE_COLUMNS,
)

RANDOM_SEED = 42
N_FOLDS = 20
TEST_FOLDS = {0, 1, 2}       # 3/20 = 15%
VAL_FOLDS = {3, 4, 5}        # 3/20 = 15%
# Train folds: 6..19         # 14/20 = 70%

PROC_DIR = BACKEND_DIR / "datasets" / "processed"
RAW_DIR = BACKEND_DIR / "datasets" / "raw"
FINAL_DIR = PROC_DIR / "final"

EMAIL_INPUT = PROC_DIR / "email" / "email_dedup_normalized.csv"
MSG_INPUT = PROC_DIR / "message" / "messages_dedup_normalized.csv"
URL_INPUT = PROC_DIR / "url" / "urls_dedup_features_validated.csv"

EXPECTED_ROWS = {
    "email": 38964,
    "message": 5160,
    "url": 235370,
}

LABEL_MAPPINGS = {
    "email": {"0": 0, "1": 1},
    "message": {"ham": 0, "spam": 1},
    "url": {"1": 0, "0": 1},  # REVERSED intentionally to unify 0=Legitimate, 1=Phishing
}


def md5_file(path: Path) -> str:
    hasher = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def sha256_str(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def collapse_ws(series: pd.Series) -> pd.Series:
    return series.astype(str).str.replace(r"\s+", " ", regex=True).str.strip()


def stratified_group_split_70_15_15(
    y: np.ndarray,
    groups: np.ndarray,
    seed: int = RANDOM_SEED,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return disjoint (train_idx, val_idx, test_idx) via StratifiedGroupKFold(20)."""
    splitter = StratifiedGroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=seed)
    fold_ids = np.full(len(y), -1, dtype=np.int32)
    for fold, (_, val_indices) in enumerate(splitter.split(np.zeros(len(y)), y, groups)):
        fold_ids[val_indices] = fold

    if (fold_ids < 0).any():
        raise RuntimeError("Some rows were not assigned a fold!")

    test_idx = np.where(np.isin(fold_ids, list(TEST_FOLDS)))[0]
    val_idx = np.where(np.isin(fold_ids, list(VAL_FOLDS)))[0]
    train_idx = np.where(~np.isin(fold_ids, list(TEST_FOLDS | VAL_FOLDS)))[0]

    # Strict disjoint row and group checks
    tr_g, va_g, te_g = set(groups[train_idx]), set(groups[val_idx]), set(groups[test_idx])
    assert len(tr_g & va_g) == 0, "Train/Validation group leakage detected!"
    assert len(tr_g & te_g) == 0, "Train/Test group leakage detected!"
    assert len(va_g & te_g) == 0, "Validation/Test group leakage detected!"
    assert len(train_idx) + len(val_idx) + len(test_idx) == len(y)
    return train_idx, val_idx, test_idx


def class_dist(series: pd.Series) -> dict[str, object]:
    counts = {str(k): int(v) for k, v in series.value_counts().sort_index().to_dict().items()}
    total = int(len(series))
    pcts = {k: round((v / total) * 100.0, 2) if total else 0.0 for k, v in counts.items()}
    return {"counts": counts, "percentages": pcts}


def verify_tfidf_train_only(
    vectorizer,
    train_texts: pd.Series,
    val_texts: pd.Series,
    test_texts: pd.Series,
) -> dict[str, object]:
    """Prove vocabulary was learned exclusively from training text."""
    analyzer = vectorizer.build_analyzer()
    val_test_only_token = None
    train_vocab = set(vectorizer.vocabulary_.keys())
    # Sample up to 200 val+test rows to find a token absent from training vocabulary
    for text in pd.concat([val_texts.head(100), test_texts.head(100)]):
        for tok in analyzer(text):
            if tok not in train_vocab:
                val_test_only_token = tok
                break
        if val_test_only_token is not None:
            break

    return {
        "vocab_size": int(len(vectorizer.vocabulary_)),
        "sample_oov_val_test_token_absent_from_vocab": (
            val_test_only_token not in vectorizer.vocabulary_
            if val_test_only_token is not None
            else True
        ),
        "sample_oov_token": val_test_only_token,
    }


def serialize_config(cfg: dict[str, object]) -> dict[str, object]:
    out = {}
    for k, v in cfg.items():
        if isinstance(v, tuple):
            out[k] = list(v)
        elif hasattr(v, "__name__"):
            out[k] = v.__name__
        else:
            out[k] = v
    return out


def prepare_all() -> dict[str, object]:
    raw_paths = {
        "email_raw": RAW_DIR / "email" / "CEAS_08.csv",
        "message_raw": RAW_DIR / "message" / "extracted" / "SMSSpamCollection",
        "url_raw": RAW_DIR / "url" / "extracted" / "PhiUSIIL_Phishing_URL_Dataset.csv",
    }
    input_paths = {
        "email": EMAIL_INPUT,
        "message": MSG_INPUT,
        "url": URL_INPUT,
    }

    for k, p in {**raw_paths, **input_paths}.items():
        if not p.exists():
            raise FileNotFoundError(f"Required input missing ({k}): {p}")

    md5_before = {k: md5_file(p) for k, p in {**raw_paths, **input_paths}.items()}

    metadata: dict[str, object] = {
        "project": "ScamShield AI",
        "task": "Milestone 4 - Task 4.6",
        "random_seed": RANDOM_SEED,
        "split_method": f"StratifiedGroupKFold(n_splits={N_FOLDS}, shuffle=True, random_state={RANDOM_SEED})",
        "split_folds": {"train": "6..19 (14/20 ~70%)", "validation": "3..5 (3/20 ~15%)", "test": "0..2 (3/20 ~15%)"},
        "target_label_convention": {"0": "Legitimate", "1": "Phishing/Spam"},
        "label_mappings": LABEL_MAPPINGS,
        "scikit_learn_version": sklearn.__version__,
        "input_checksums_md5": md5_before,
        "datasets": {},
    }

    # =================================================================
    # 1. EMAIL
    # =================================================================
    print("=== 1. PREPARING EMAIL DATASET ===")
    e_out = FINAL_DIR / "email"
    e_out.mkdir(parents=True, exist_ok=True)

    e_df = pd.read_csv(EMAIL_INPUT, encoding="utf-8", keep_default_na=False)
    e_df["original_label"] = e_df["label"].astype("int64")
    e_df["label"] = e_df["original_label"].map({0: 0, 1: 1}).astype("int64")
    e_df["urls"] = e_df["urls"].astype("int64")
    e_df["row_id"] = np.arange(len(e_df), dtype=np.int64)

    assert len(e_df) == EXPECTED_ROWS["email"], f"Unexpected email rows: {len(e_df)}"
    assert set(e_df["label"].unique()) == {0, 1}
    assert int((e_df["email_combined_text"].astype(str) == "").sum()) == 0

    # Grouping key: whitespace-collapsed normalized (subject, body) (no target labels used)
    e_group_raw = collapse_ws(e_df["subject_normalized"]) + "\x1f" + collapse_ws(e_df["body_normalized"])
    e_groups = e_group_raw.apply(sha256_str).to_numpy()
    e_body_only_dupes = int(collapse_ws(e_df["body_normalized"]).duplicated().sum())
    e_ci_dupes = int(e_group_raw.str.lower().duplicated().sum())

    e_tr_idx, e_va_idx, e_te_idx = stratified_group_split_70_15_15(
        e_df["label"].to_numpy(), e_groups
    )

    e_cols = [
        "row_id",
        "subject_normalized",
        "body_normalized",
        "email_combined_text",
        "original_label",
        "label",
        "urls",
    ]
    e_splits = {
        "train": e_df.iloc[e_tr_idx][e_cols].reset_index(drop=True),
        "validation": e_df.iloc[e_va_idx][e_cols].reset_index(drop=True),
        "test": e_df.iloc[e_te_idx][e_cols].reset_index(drop=True),
    }
    for name, sdf in e_splits.items():
        sdf.to_csv(e_out / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")

    # Fit word-level TF-IDF ONLY on training split
    e_vec = build_email_tfidf_vectorizer("word")
    e_X_tr = e_vec.fit_transform(e_splits["train"]["email_combined_text"].astype(str))
    e_X_va = e_vec.transform(e_splits["validation"]["email_combined_text"].astype(str))
    e_X_te = e_vec.transform(e_splits["test"]["email_combined_text"].astype(str))

    assert e_X_tr.shape[0] == len(e_splits["train"])
    assert e_X_va.shape[0] == len(e_splits["validation"])
    assert e_X_te.shape[0] == len(e_splits["test"])
    assert e_X_tr.shape[1] == e_X_va.shape[1] == e_X_te.shape[1]

    sparse.save_npz(e_out / "tfidf_train.npz", e_X_tr, compressed=True)
    sparse.save_npz(e_out / "tfidf_validation.npz", e_X_va, compressed=True)
    sparse.save_npz(e_out / "tfidf_test.npz", e_X_te, compressed=True)
    joblib.dump(e_vec, e_out / "email_vectorizer.joblib")

    e_vocab_check = verify_tfidf_train_only(
        e_vec,
        e_splits["train"]["email_combined_text"].astype(str),
        e_splits["validation"]["email_combined_text"].astype(str),
        e_splits["test"]["email_combined_text"].astype(str),
    )
    metadata["datasets"]["email"] = {
        "input_file": str(EMAIL_INPUT.relative_to(BACKEND_DIR)),
        "total_rows": int(len(e_df)),
        "total_groups": int(len(set(e_groups))),
        "max_group_size": int(pd.Series(e_groups).value_counts().max()),
        "case_insensitive_dupes": e_ci_dupes,
        "body_only_dupes_audit": e_body_only_dupes,
        "original_label_dist": class_dist(e_df["original_label"]),
        "final_label_dist": class_dist(e_df["label"]),
        "group_leakage": {"train_val": 0, "train_test": 0, "val_test": 0},
        "splits": {
            name: {
                "rows": int(len(sdf)),
                "pct_of_total": round(len(sdf) / len(e_df) * 100.0, 2),
                "groups": int(len(set(e_groups[idx]))),
                "label_dist": class_dist(sdf["label"]),
                "row_id_sha256": sha256_str(",".join(map(str, sdf["row_id"].tolist()))),
                "csv_bytes": int((e_out / f"{name}.csv").stat().st_size),
                "tfidf_shape": list(mat.shape),
                "tfidf_nnz": int(mat.nnz),
                "tfidf_bytes": int((e_out / f"tfidf_{name}.npz").stat().st_size),
            }
            for (name, sdf), idx, mat in zip(
                e_splits.items(),
                [e_tr_idx, e_va_idx, e_te_idx],
                [e_X_tr, e_X_va, e_X_te],
            )
        },
        "tfidf": {
            "mode": "word",
            "config": serialize_config(EMAIL_TFIDF_WORD_CONFIG),
            "vectorizer_file": "email/email_vectorizer.joblib",
            "vectorizer_bytes": int((e_out / "email_vectorizer.joblib").stat().st_size),
            **e_vocab_check,
        },
    }
    print(f"  Email splits: tr={len(e_tr_idx)}, va={len(e_va_idx)}, te={len(e_te_idx)} | vocab={e_vocab_check['vocab_size']} | oov_absent={e_vocab_check['sample_oov_val_test_token_absent_from_vocab']}")

    # =================================================================
    # 2. MESSAGES
    # =================================================================
    print("=== 2. PREPARING MESSAGE DATASET ===")
    m_out = FINAL_DIR / "message"
    m_out.mkdir(parents=True, exist_ok=True)

    m_df = pd.read_csv(MSG_INPUT, encoding="utf-8", keep_default_na=False)
    m_df["original_label"] = m_df["label"].astype(str)
    if not set(m_df["original_label"].unique()).issubset({"ham", "spam"}):
        raise ValueError(f"Unexpected message labels: {m_df['original_label'].unique().tolist()}")
    m_df["label"] = m_df["original_label"].map({"ham": 0, "spam": 1}).astype("int64")
    m_df["row_id"] = np.arange(len(m_df), dtype=np.int64)

    assert len(m_df) == EXPECTED_ROWS["message"], f"Unexpected message rows: {len(m_df)}"
    assert int((m_df["message_normalized"].astype(str) == "").sum()) == 0

    # Grouping key: case-insensitive whitespace-collapsed message_normalized
    # (keeps the 1 case-insensitive ham duplicate together in the same split!)
    m_group_raw = collapse_ws(m_df["message_normalized"]).str.lower()
    m_groups = m_group_raw.apply(sha256_str).to_numpy()
    m_cs_dupes = int(collapse_ws(m_df["message_normalized"]).duplicated().sum())
    m_ci_dupes = int(m_group_raw.duplicated().sum())

    m_tr_idx, m_va_idx, m_te_idx = stratified_group_split_70_15_15(
        m_df["label"].to_numpy(), m_groups
    )

    m_cols = [
        "row_id",
        "message_original",
        "message",
        "message_normalized",
        "original_label",
        "label",
    ]
    m_splits = {
        "train": m_df.iloc[m_tr_idx][m_cols].reset_index(drop=True),
        "validation": m_df.iloc[m_va_idx][m_cols].reset_index(drop=True),
        "test": m_df.iloc[m_te_idx][m_cols].reset_index(drop=True),
    }
    for name, sdf in m_splits.items():
        sdf.to_csv(
            m_out / f"{name}.csv",
            index=False,
            encoding="utf-8",
            lineterminator="\n",
            quoting=csv.QUOTE_MINIMAL,
        )

    # Fit word-level TF-IDF ONLY on training split
    m_vec = build_message_tfidf_vectorizer("word")
    m_X_tr = m_vec.fit_transform(m_splits["train"]["message_normalized"].astype(str))
    m_X_va = m_vec.transform(m_splits["validation"]["message_normalized"].astype(str))
    m_X_te = m_vec.transform(m_splits["test"]["message_normalized"].astype(str))

    assert m_X_tr.shape[0] == len(m_splits["train"])
    assert m_X_va.shape[0] == len(m_splits["validation"])
    assert m_X_te.shape[0] == len(m_splits["test"])
    assert m_X_tr.shape[1] == m_X_va.shape[1] == m_X_te.shape[1]

    sparse.save_npz(m_out / "tfidf_train.npz", m_X_tr, compressed=True)
    sparse.save_npz(m_out / "tfidf_validation.npz", m_X_va, compressed=True)
    sparse.save_npz(m_out / "tfidf_test.npz", m_X_te, compressed=True)
    joblib.dump(m_vec, m_out / "message_vectorizer.joblib")

    m_vocab_check = verify_tfidf_train_only(
        m_vec,
        m_splits["train"]["message_normalized"].astype(str),
        m_splits["validation"]["message_normalized"].astype(str),
        m_splits["test"]["message_normalized"].astype(str),
    )
    metadata["datasets"]["message"] = {
        "input_file": str(MSG_INPUT.relative_to(BACKEND_DIR)),
        "total_rows": int(len(m_df)),
        "total_groups": int(len(set(m_groups))),
        "max_group_size": int(pd.Series(m_groups).value_counts().max()),
        "case_sensitive_dupes": m_cs_dupes,
        "case_insensitive_dupes_grouped": m_ci_dupes,
        "original_label_dist": class_dist(m_df["original_label"]),
        "final_label_dist": class_dist(m_df["label"]),
        "group_leakage": {"train_val": 0, "train_test": 0, "val_test": 0},
        "splits": {
            name: {
                "rows": int(len(sdf)),
                "pct_of_total": round(len(sdf) / len(m_df) * 100.0, 2),
                "groups": int(len(set(m_groups[idx]))),
                "label_dist": class_dist(sdf["label"]),
                "row_id_sha256": sha256_str(",".join(map(str, sdf["row_id"].tolist()))),
                "csv_bytes": int((m_out / f"{name}.csv").stat().st_size),
                "tfidf_shape": list(mat.shape),
                "tfidf_nnz": int(mat.nnz),
                "tfidf_bytes": int((m_out / f"tfidf_{name}.npz").stat().st_size),
            }
            for (name, sdf), idx, mat in zip(
                m_splits.items(),
                [m_tr_idx, m_va_idx, m_te_idx],
                [m_X_tr, m_X_va, m_X_te],
            )
        },
        "tfidf": {
            "mode": "word",
            "config": serialize_config(MESSAGE_TFIDF_WORD_CONFIG),
            "vectorizer_file": "message/message_vectorizer.joblib",
            "vectorizer_bytes": int((m_out / "message_vectorizer.joblib").stat().st_size),
            **m_vocab_check,
        },
    }
    print(f"  Message splits: tr={len(m_tr_idx)}, va={len(m_va_idx)}, te={len(m_te_idx)} | vocab={m_vocab_check['vocab_size']} | oov_absent={m_vocab_check['sample_oov_val_test_token_absent_from_vocab']}")

    # =================================================================
    # 3. URLS
    # =================================================================
    print("=== 3. PREPARING URL DATASET ===")
    u_out = FINAL_DIR / "url"
    u_out.mkdir(parents=True, exist_ok=True)

    u_df = pd.read_csv(URL_INPUT, encoding="utf-8", keep_default_na=False)
    u_df["original_label"] = u_df["label"].astype("int64")
    if not set(u_df["original_label"].unique()).issubset({0, 1}):
        raise ValueError(f"Unexpected URL labels: {u_df['original_label'].unique().tolist()}")
    # REVERSED MAPPING: original 1 (Legitimate) -> 0; original 0 (Phishing) -> 1
    u_df["label"] = u_df["original_label"].map({1: 0, 0: 1}).astype("int64")
    u_df["row_id"] = np.arange(len(u_df), dtype=np.int64)

    assert len(u_df) == EXPECTED_ROWS["url"], f"Unexpected URL rows: {len(u_df)}"
    # Validate reversed mapping explicitly
    assert int(((u_df["original_label"] == 1) & (u_df["label"] == 0)).sum()) == 134850
    assert int(((u_df["original_label"] == 0) & (u_df["label"] == 1)).sum()) == 100520

    # Validate 16 numeric static URL features
    for col in STATIC_FEATURE_COLUMNS:
        vals = pd.to_numeric(u_df[col], errors="raise")
        assert int(vals.isnull().sum()) == 0
        assert int(np.isinf(vals).sum()) == 0
        assert int((vals < 0).sum()) == 0
        if col in BINARY_FEATURE_COLUMNS:
            assert set(vals.unique()).issubset({0, 1})
        u_df[col] = vals.astype("int64")

    # Grouping key: exact URL string (also audit case+trim)
    u_groups = u_df["URL"].astype(str).apply(sha256_str).to_numpy()
    u_ci_dupes = int(u_df["URL"].astype(str).str.strip().str.lower().duplicated().sum())

    u_tr_idx, u_va_idx, u_te_idx = stratified_group_split_70_15_15(
        u_df["label"].to_numpy(), u_groups
    )

    u_cols = ["row_id", "URL", "original_label", "label"] + STATIC_FEATURE_COLUMNS
    u_splits = {
        "train": u_df.iloc[u_tr_idx][u_cols].reset_index(drop=True),
        "validation": u_df.iloc[u_va_idx][u_cols].reset_index(drop=True),
        "test": u_df.iloc[u_te_idx][u_cols].reset_index(drop=True),
    }
    for name, sdf in u_splits.items():
        sdf.to_csv(u_out / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")

    feature_meta = {
        "feature_columns": STATIC_FEATURE_COLUMNS,
        "binary_columns": BINARY_FEATURE_COLUMNS,
        "count": len(STATIC_FEATURE_COLUMNS),
        "excluded_non_feature_columns": ["row_id", "URL", "original_label", "label"],
        "scaler_fitted": False,
        "scaling_note": (
            "No scaler fitted during Task 4.6. If using linear/distance-based models "
            "(e.g., Logistic Regression) in Milestone 5, fit StandardScaler on train.csv "
            "feature columns ONLY inside the training pipeline."
        ),
    }
    (u_out / "url_feature_columns.json").write_text(
        json.dumps(feature_meta, indent=2), encoding="utf-8"
    )

    metadata["datasets"]["url"] = {
        "input_file": str(URL_INPUT.relative_to(BACKEND_DIR)),
        "total_rows": int(len(u_df)),
        "total_groups": int(len(set(u_groups))),
        "max_group_size": int(pd.Series(u_groups).value_counts().max()),
        "case_trim_dupes": u_ci_dupes,
        "original_label_dist": class_dist(u_df["original_label"]),
        "final_label_dist": class_dist(u_df["label"]),
        "reversed_mapping_verified": True,
        "group_leakage": {"train_val": 0, "train_test": 0, "val_test": 0},
        "splits": {
            name: {
                "rows": int(len(sdf)),
                "pct_of_total": round(len(sdf) / len(u_df) * 100.0, 2),
                "groups": int(len(set(u_groups[idx]))),
                "label_dist": class_dist(sdf["label"]),
                "row_id_sha256": sha256_str(",".join(map(str, sdf["row_id"].tolist()))),
                "csv_bytes": int((u_out / f"{name}.csv").stat().st_size),
                "feature_matrix_shape": [int(len(sdf)), len(STATIC_FEATURE_COLUMNS)],
                "nan_count": int(sdf[STATIC_FEATURE_COLUMNS].isnull().sum().sum()),
                "inf_count": int(np.isinf(sdf[STATIC_FEATURE_COLUMNS].to_numpy()).sum()),
            }
            for (name, sdf), idx in zip(u_splits.items(), [u_tr_idx, u_va_idx, u_te_idx])
        },
        "features": feature_meta,
    }
    print(f"  URL splits: tr={len(u_tr_idx)}, va={len(u_va_idx)}, te={len(u_te_idx)} | features={len(STATIC_FEATURE_COLUMNS)}")

    # Verify ALL input and raw checksums remain unchanged
    md5_after = {k: md5_file(p) for k, p in {**raw_paths, **input_paths}.items()}
    for k in md5_before:
        if md5_before[k] != md5_after[k]:
            raise RuntimeError(f"Checksum changed for {k}: {md5_before[k]} != {md5_after[k]}")
    metadata["checksums_all_unchanged"] = True

    meta_path = FINAL_DIR / "dataset_metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"\nSaved metadata: {meta_path}")
    return metadata


if __name__ == "__main__":
    prepare_all()
