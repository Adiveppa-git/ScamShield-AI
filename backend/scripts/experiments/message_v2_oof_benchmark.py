"""Workstream 1: Message Detection Model V2 — 5-Fold OOF CV Benchmark & Artifact Builder.

Follows next_stage_model_improvement_roadmap.md strictly:
  - Keeps existing V1 model & vectorizer completely untouched (read-only).
  - Never fits any calibrator, scaler, hyperparameter, or threshold on `test.csv`.
  - Uses StratifiedGroupKFold(n_splits=5) inside `train.csv` (grouped by normalized text).
  - Compares:
      * Baseline: MultinomialNB(alpha=0.01) + OOF sigmoid calibration check
      * Candidate A: LogisticRegression (C grid, class_weight grid, raw vs OOF sigmoid)
      * Candidate B: ComplementNB (alpha grid, norm grid, + OOF sigmoid calibration)
      * Candidate C: LinearSVC (C grid, class_weight grid, + inner 5-fold Platt scaling)
  - Selects winning candidate and decision threshold strictly on OOF CV + validation.csv.
  - Evaluates winner ONCE on sealed `test.csv` AND on independent `message_modern_canary_v1.csv`.
  - Verifies zero exact / near-duplicate leakage between canary and train/val/test.
  - Writes ALL V2 artifacts separately under `backend/app/ml/saved_models/message/v2/`
    and experiment logs under `backend/artifacts/experiments/message_v2/`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import scipy.sparse as sp
import sklearn
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    fbeta_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.naive_bayes import ComplementNB, MultinomialNB
from sklearn.svm import LinearSVC

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.message_detection.normalize import normalize_message_text

V1_MODEL_PATH = BACKEND_DIR / "app/ml/saved_models/message/message_scam_model.joblib"
V1_VEC_PATH = BACKEND_DIR / "datasets/processed/final/message/message_vectorizer.joblib"
DATA_DIR = BACKEND_DIR / "datasets/processed/final/message"
CANARY_PATH = BACKEND_DIR / "datasets/evaluation/message_modern_canary_v1.csv"

V2_DIR = BACKEND_DIR / "app/ml/saved_models/message/v2"
EXP_DIR = BACKEND_DIR / "artifacts/experiments/message_v2"

SEED = 42
N_FOLDS = 5


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def token_set(text: str) -> set[str]:
    return {t for t in norm_key(text).split() if len(t) >= 2}


def check_canary_leakage(canary_texts: list[str], existing_texts: list[str]) -> dict[str, Any]:
    existing_keys = {norm_key(t) for t in existing_texts}
    exact_hits = sum(1 for t in canary_texts if norm_key(t) in existing_keys)
    # Check Jaccard >= 0.85 against existing corpus
    ex_sets = [token_set(t) for t in existing_texts]
    near_dups = 0
    for ct in canary_texts:
        cs = token_set(ct)
        if not cs:
            continue
        for es in ex_sets:
            if not es:
                continue
            inter = len(cs & es)
            if inter == 0:
                continue
            if inter / len(cs | es) >= 0.85:
                near_dups += 1
                break
    return {
        "canary_rows": len(canary_texts),
        "existing_rows_checked": len(existing_texts),
        "exact_normalized_overlaps": exact_hits,
        "jaccard_ge_085_near_dups": near_dups,
        "leakage_free": exact_hits == 0 and near_dups == 0,
    }


def compute_ece_mce(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> tuple[float, float, list[dict[str, Any]]]:
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    mce = 0.0
    n = len(y_true)
    bins: list[dict[str, Any]] = []
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (y_prob >= lo) & (y_prob <= hi) if i == n_bins - 1 else (y_prob >= lo) & (y_prob < hi)
        cnt = int(mask.sum())
        if cnt == 0:
            bins.append({"bin": f"[{lo:.1f},{hi:.1f}]", "count": 0, "mean_prob": None, "frac_pos": None, "gap": None})
            continue
        mp = float(y_prob[mask].mean())
        fp = float(y_true[mask].mean())
        gap = abs(mp - fp)
        ece += (cnt / n) * gap
        if gap > mce:
            mce = gap
        bins.append({"bin": f"[{lo:.1f},{hi:.1f}]", "count": cnt, "mean_prob": round(mp, 4), "frac_pos": round(fp, 4), "gap": round(gap, 4)})
    return round(float(ece), 6), round(float(mce), 6), bins


def evaluate_probs(y_true: np.ndarray, p_pos: np.ndarray, threshold: float = 0.5, include_bins: bool = False) -> dict[str, Any]:
    p_pos = np.clip(np.asarray(p_pos, dtype=float), 1e-12, 1.0 - 1e-12)
    y_pred = (p_pos >= threshold).astype(int)
    pred_conf = np.where(y_pred == 1, p_pos, 1.0 - p_pos)
    wrong = y_pred != y_true
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    ece, mce, bins = compute_ece_mce(y_true, p_pos)
    out: dict[str, Any] = {
        "threshold": round(float(threshold), 3),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 6),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 6),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 6),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 6),
        "f1_5": round(float(fbeta_score(y_true, y_pred, beta=1.5, zero_division=0)), 6),
        "roc_auc": round(float(roc_auc_score(y_true, p_pos)), 6),
        "pr_auc": round(float(average_precision_score(y_true, p_pos)), 6),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "fpr": round(float(fp / (fp + tn)) if (fp + tn) else 0.0, 6),
        "brier": round(float(brier_score_loss(y_true, p_pos)), 6),
        "log_loss": round(float(log_loss(y_true, p_pos)), 6),
        "ece": ece,
        "mce": mce,
        "mean_pred_conf": round(float(pred_conf.mean()), 4),
        "conf_minus_acc_gap": round(float(pred_conf.mean() - accuracy_score(y_true, y_pred)), 4),
        "round_100_pct": round(100.0 * float((np.round(pred_conf * 1000) / 10 == 100.0).mean()), 2),
        "errors_total": int(wrong.sum()),
        "errors_conf_ge_90": int((wrong & (pred_conf >= 0.90)).sum()),
        "errors_conf_ge_95": int((wrong & (pred_conf >= 0.95)).sum()),
        "errors_conf_ge_99": int((wrong & (pred_conf >= 0.99)).sum()),
        "mean_conf_on_errors": round(float(pred_conf[wrong].mean()), 4) if wrong.any() else None,
        "max_conf_on_errors": round(float(pred_conf[wrong].max()), 4) if wrong.any() else None,
    }
    if include_bins:
        out["calibration_bins_uniform"] = bins
        fq, mq = calibration_curve(y_true, p_pos, n_bins=10, strategy="quantile")
        out["calibration_bins_quantile"] = [
            {"mean_prob": round(float(m), 4), "frac_pos": round(float(f), 4), "gap": round(abs(float(m) - float(f)), 4)}
            for m, f in zip(mq, fq)
        ]
    return out


def make_candidates() -> list[tuple[str, str, dict[str, Any], Any]]:
    cands: list[tuple[str, str, dict[str, Any], Any]] = []

    # Baseline MNB (raw & OOF sigmoid)
    cands.append((
        "mnb_alpha001_raw",
        "MultinomialNB",
        {"alpha": 0.01, "calibration": "none"},
        lambda: MultinomialNB(alpha=0.01, fit_prior=True),
    ))
    cands.append((
        "mnb_alpha001_oof_sigmoid",
        "MultinomialNB+Sigmoid",
        {"alpha": 0.01, "calibration": "sigmoid_cv5"},
        lambda: CalibratedClassifierCV(MultinomialNB(alpha=0.01, fit_prior=True), method="sigmoid", cv=5),
    ))

    # Candidate A: LogisticRegression (raw & OOF sigmoid)
    for c_val in (0.5, 1.0, 2.0, 5.0, 10.0):
        for cw in (None, "balanced"):
            tag = f"c{c_val}_{cw or 'none'}"
            cands.append((
                f"logreg_{tag}_raw",
                "LogisticRegression",
                {"C": c_val, "class_weight": cw, "solver": "liblinear", "calibration": "none"},
                lambda c=c_val, w=cw: LogisticRegression(C=c, class_weight=w, solver="liblinear", max_iter=1000, random_state=SEED),
            ))
            cands.append((
                f"logreg_{tag}_oof_sigmoid",
                "LogisticRegression+Sigmoid",
                {"C": c_val, "class_weight": cw, "solver": "liblinear", "calibration": "sigmoid_cv5"},
                lambda c=c_val, w=cw: CalibratedClassifierCV(
                    LogisticRegression(C=c, class_weight=w, solver="liblinear", max_iter=1000, random_state=SEED),
                    method="sigmoid",
                    cv=5,
                ),
            ))

    # Candidate B: ComplementNB (+ OOF sigmoid)
    for alpha in (0.1, 0.25, 0.5, 1.0):
        for norm in (False, True):
            tag = f"a{alpha}_norm{int(norm)}"
            cands.append((
                f"cnb_{tag}_oof_sigmoid",
                "ComplementNB+Sigmoid",
                {"alpha": alpha, "norm": norm, "calibration": "sigmoid_cv5"},
                lambda a=alpha, n=norm: CalibratedClassifierCV(
                    ComplementNB(alpha=a, norm=n),
                    method="sigmoid",
                    cv=5,
                ),
            ))

    # Candidate C: LinearSVC + inner 5-fold Platt scaling
    for c_val in (0.1, 0.25, 0.5, 1.0, 2.0):
        for cw in (None, "balanced"):
            tag = f"c{c_val}_{cw or 'none'}"
            cands.append((
                f"linsvc_{tag}_platt",
                "LinearSVC+Platt",
                {"C": c_val, "class_weight": cw, "calibration": "sigmoid_cv5"},
                lambda c=c_val, w=cw: CalibratedClassifierCV(
                    LinearSVC(C=c, class_weight=w, random_state=SEED, max_iter=5000),
                    method="sigmoid",
                    cv=5,
                ),
            ))

    return cands


def select_threshold_oof(y_true: np.ndarray, p_pos: np.ndarray) -> tuple[float, dict[str, Any]]:
    """Sweep threshold [0.25, 0.70] maximizing F1.5 subject to Precision >= 0.90 on OOF."""
    best_t = 0.50
    best_score = -1.0
    best_metrics: dict[str, Any] = {}
    for t in np.arange(0.25, 0.701, 0.01):
        y_pred = (p_pos >= t).astype(int)
        prec = float(precision_score(y_true, y_pred, zero_division=0))
        if prec < 0.90:
            continue
        f15 = float(fbeta_score(y_true, y_pred, beta=1.5, zero_division=0))
        # Prefer higher F1.5, tie-break closer to 0.50
        if f15 > best_score + 1e-9 or (abs(f15 - best_score) <= 1e-9 and abs(t - 0.50) < abs(best_t - 0.50)):
            best_score = f15
            best_t = float(round(t, 2))
            best_metrics = {
                "threshold": best_t,
                "precision": round(prec, 6),
                "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 6),
                "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 6),
                "f1_5": round(f15, 6),
            }
    if not best_metrics:
        best_t = 0.50
        y_pred = (p_pos >= 0.50).astype(int)
        best_metrics = {
            "threshold": 0.50,
            "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 6),
            "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 6),
            "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 6),
            "f1_5": round(float(fbeta_score(y_true, y_pred, beta=1.5, zero_division=0)), 6),
        }
    return best_t, best_metrics


def main() -> None:
    V2_DIR.mkdir(parents=True, exist_ok=True)
    EXP_DIR.mkdir(parents=True, exist_ok=True)

    # Record V1 baseline hashes BEFORE anything
    v1_model_sha = sha256_file(V1_MODEL_PATH)
    v1_vec_sha = sha256_file(V1_VEC_PATH)

    vec = joblib.load(V1_VEC_PATH)
    v1_model = joblib.load(V1_MODEL_PATH)

    df_tr = pd.read_csv(DATA_DIR / "train.csv")
    df_val = pd.read_csv(DATA_DIR / "validation.csv")
    df_test = pd.read_csv(DATA_DIR / "test.csv")
    df_canary = pd.read_csv(CANARY_PATH)

    X_tr = sp.load_npz(DATA_DIR / "tfidf_train.npz")
    y_tr = df_tr["label"].to_numpy(int)
    groups_tr = df_tr["message_normalized"].astype(str).map(norm_key).to_numpy()

    X_val = sp.load_npz(DATA_DIR / "tfidf_validation.npz")
    y_val = df_val["label"].to_numpy(int)

    X_test = sp.load_npz(DATA_DIR / "tfidf_test.npz")
    y_test = df_test["label"].to_numpy(int)

    # Canary leakage check against ALL existing splits (train + val + test)
    all_existing_texts = (
        df_tr["message_normalized"].astype(str).tolist()
        + df_val["message_normalized"].astype(str).tolist()
        + df_test["message_normalized"].astype(str).tolist()
    )
    canary_texts = df_canary["text"].astype(str).tolist()
    leak_report = check_canary_leakage(canary_texts, all_existing_texts)
    print(f"[CANARY_LEAKAGE] {json.dumps(leak_report)}")
    assert leak_report["leakage_free"], f"Canary leakage detected: {leak_report}"

    X_canary = vec.transform([normalize_message_text(t) for t in canary_texts])
    y_canary = df_canary["label"].to_numpy(int)

    # 5-fold StratifiedGroupKFold strictly on train.csv
    sgkf = StratifiedGroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    folds = list(sgkf.split(X_tr, y_tr, groups_tr))

    candidates = make_candidates()
    print(f"[OOF_BENCHMARK] Evaluating {len(candidates)} candidates across {N_FOLDS}-fold StratifiedGroupKFold on train.csv (n={len(y_tr)})...")

    leaderboard: list[dict[str, Any]] = []
    for cand_id, family, params, builder in candidates:
        oof_prob = np.zeros(len(y_tr), dtype=float)
        t0 = time.perf_counter()
        for tr_idx, hold_idx in folds:
            est = builder()
            est.fit(X_tr[tr_idx], y_tr[tr_idx])
            oof_prob[hold_idx] = est.predict_proba(X_tr[hold_idx])[:, 1]
        cv_s = round(time.perf_counter() - t0, 3)

        oof_05 = evaluate_probs(y_tr, oof_prob, threshold=0.50)
        best_t, best_t_info = select_threshold_oof(y_tr, oof_prob)
        oof_opt = evaluate_probs(y_tr, oof_prob, threshold=best_t)

        # Fit full candidate on train.csv ONLY -> evaluate on validation.csv (selection check only; never test!)
        full_est = builder()
        full_est.fit(X_tr, y_tr)
        val_prob = full_est.predict_proba(X_val)[:, 1]
        val_05 = evaluate_probs(y_val, val_prob, threshold=0.50)
        val_opt = evaluate_probs(y_val, val_prob, threshold=best_t)

        # Composite selection score (strictly OOF, NEVER test):
        # Reward recall/F1.5 + strong calibration (low brier + low log_loss + low high-conf errors)
        # while honoring precision >= 0.90 and avoiding 100%-rounding inflation.
        selection_eligible = oof_opt["precision"] >= 0.90 and val_opt["precision"] >= 0.90
        selection_score = (
            oof_opt["f1_5"]
            - 2.0 * oof_05["brier"]
            - 0.25 * oof_05["log_loss"]
            - 0.01 * oof_05["errors_conf_ge_99"]
        )

        leaderboard.append({
            "candidate_id": cand_id,
            "family": family,
            "params": params,
            "cv_seconds": cv_s,
            "oof_threshold_selected": best_t,
            "oof_threshold_info": best_t_info,
            "oof_at_05": oof_05,
            "oof_at_opt_t": oof_opt,
            "val_at_05": val_05,
            "val_at_opt_t": val_opt,
            "selection_eligible": selection_eligible,
            "selection_score": round(float(selection_score), 6),
        })

    # Rank strictly by OOF selection_score (never touching test.csv!)
    leaderboard.sort(key=lambda r: (r["selection_eligible"], r["selection_score"]), reverse=True)

    # Pick winning NON-baseline candidate from top of leaderboard
    winner_row = next(r for r in leaderboard if r["candidate_id"] != "mnb_alpha001_raw")
    winner_id = winner_row["candidate_id"]
    winner_t = winner_row["oof_threshold_selected"]
    winner_builder = next(b for cid, _, _, b in candidates if cid == winner_id)

    # Also evaluate top 1 winner per family (strictly chosen via OOF, then locked evaluation on test + canary)
    best_per_family: dict[str, dict[str, Any]] = {}
    for fam in ("MultinomialNB", "LogisticRegression", "LogisticRegression+Sigmoid", "ComplementNB+Sigmoid", "LinearSVC+Platt"):
        hit = next((r for r in leaderboard if r["family"] == fam), None)
        if hit:
            best_per_family[fam] = hit

    print(f"[WINNER_SELECTED_ON_OOF] id={winner_id} family={winner_row['family']} t={winner_t} score={winner_row['selection_score']}")

    # Fit final V2 winner on train.csv ONLY (preserving locked val/test discipline)
    winner_model = winner_builder()
    winner_model.fit(X_tr, y_tr)

    # Measure single-sample CPU latency
    lat_samples = []
    for i in range(min(100, X_test.shape[0])):
        ts = time.perf_counter()
        _ = winner_model.predict_proba(X_test[i])
        lat_samples.append((time.perf_counter() - ts) * 1000.0)
    median_lat_ms = round(float(np.median(lat_samples)), 3)
    p95_lat_ms = round(float(np.percentile(lat_samples, 95)), 3)

    # === SEALED FINAL EVALUATION (ONCE!) ON test.csv + canary ===
    v1_test_p = v1_model.predict_proba(X_test)[:, 1]
    v1_canary_p = v1_model.predict_proba(X_canary)[:, 1]
    v2_test_p = winner_model.predict_proba(X_test)[:, 1]
    v2_canary_p = winner_model.predict_proba(X_canary)[:, 1]

    v1_test_eval = evaluate_probs(y_test, v1_test_p, threshold=0.50, include_bins=True)
    v1_canary_eval = evaluate_probs(y_canary, v1_canary_p, threshold=0.50, include_bins=True)
    v2_test_eval_05 = evaluate_probs(y_test, v2_test_p, threshold=0.50, include_bins=True)
    v2_test_eval_opt = evaluate_probs(y_test, v2_test_p, threshold=winner_t, include_bins=True)
    v2_canary_eval_05 = evaluate_probs(y_canary, v2_canary_p, threshold=0.50, include_bins=True)
    v2_canary_eval_opt = evaluate_probs(y_canary, v2_canary_p, threshold=winner_t, include_bins=True)

    # Also compare best representative of each candidate family on test & canary (reporting ONLY — selection already locked!)
    family_final_table: dict[str, Any] = {}
    for fam, row in best_per_family.items():
        fb = next(b for cid, _, _, b in candidates if cid == row["candidate_id"])
        est = fb()
        est.fit(X_tr, y_tr)
        tp = est.predict_proba(X_test)[:, 1]
        cp = est.predict_proba(X_canary)[:, 1]
        ft = row["oof_threshold_selected"]
        family_final_table[fam] = {
            "candidate_id": row["candidate_id"],
            "params": row["params"],
            "oof_threshold": ft,
            "test_at_05": evaluate_probs(y_test, tp, threshold=0.50),
            "test_at_opt_t": evaluate_probs(y_test, tp, threshold=ft),
            "canary_at_05": evaluate_probs(y_canary, cp, threshold=0.50),
            "canary_at_opt_t": evaluate_probs(y_canary, cp, threshold=ft),
        }

    # Error overlap: which of V1's 14 FNs on test.csv does V2 catch?
    v1_pred = (v1_test_p >= 0.50).astype(int)
    v2_pred_05 = (v2_test_p >= 0.50).astype(int)
    v2_pred_opt = (v2_test_p >= winner_t).astype(int)
    v1_fn_mask = (y_test == 1) & (v1_pred == 0)
    caught_by_v2_05 = int((v1_fn_mask & (v2_pred_05 == 1)).sum())
    caught_by_v2_opt = int((v1_fn_mask & (v2_pred_opt == 1)).sum())

    # Canary breakdown by channel (benign FPR & scam recall)
    canary_by_channel: dict[str, Any] = {}
    for ch in sorted(df_canary["channel"].unique()):
        cmask = (df_canary["channel"] == ch).to_numpy()
        yc = y_canary[cmask]
        pv1 = (v1_canary_p[cmask] >= 0.50).astype(int)
        pv2 = (v2_canary_p[cmask] >= winner_t).astype(int)
        pos_c = int((yc == 1).sum())
        neg_c = int((yc == 0).sum())
        canary_by_channel[str(ch)] = {
            "n": int(cmask.sum()),
            "pos": pos_c,
            "neg": neg_c,
            "v1_rec": round(float(((yc == 1) & (pv1 == 1)).sum() / pos_c), 4) if pos_c else None,
            "v2_rec": round(float(((yc == 1) & (pv2 == 1)).sum() / pos_c), 4) if pos_c else None,
            "v1_fpr": round(float(((yc == 0) & (pv1 == 1)).sum() / neg_c), 4) if neg_c else None,
            "v2_fpr": round(float(((yc == 0) & (pv2 == 1)).sum() / neg_c), 4) if neg_c else None,
        }

    # Check roadmap Section 1.6 acceptance criteria honestly (at selected threshold AND 0.50)
    def check_criteria(t_ev: dict[str, Any], c_ev: dict[str, Any]) -> dict[str, Any]:
        checks = {
            "test_recall_ge_092": (t_ev["recall"] >= 0.92, t_ev["recall"], ">= 0.92"),
            "test_precision_ge_092": (t_ev["precision"] >= 0.92, t_ev["precision"], ">= 0.92"),
            "test_f1_ge_094": (t_ev["f1"] >= 0.94, t_ev["f1"], ">= 0.94"),
            "test_brier_lt_v1": (t_ev["brier"] < v1_test_eval["brier"], t_ev["brier"], f"< {v1_test_eval['brier']}"),
            "test_log_loss_lt_v1": (t_ev["log_loss"] < v1_test_eval["log_loss"], t_ev["log_loss"], f"< {v1_test_eval['log_loss']}"),
            "test_ece_le_v1": (t_ev["ece"] <= v1_test_eval["ece"], t_ev["ece"], f"<= {v1_test_eval['ece']}"),
            "test_err_conf_ge95_le_3": (t_ev["errors_conf_ge_95"] <= 3, t_ev["errors_conf_ge_95"], "<= 3"),
            "test_err_conf_ge99_eq_0": (t_ev["errors_conf_ge_99"] == 0, t_ev["errors_conf_ge_99"], "== 0"),
            "test_round_100_lt_35pct": (t_ev["round_100_pct"] < 35.0, t_ev["round_100_pct"], "< 35.0%"),
            "canary_fpr_le_010": (c_ev["fpr"] <= 0.10, c_ev["fpr"], "<= 0.10"),
            "canary_recall_gt_v1": (c_ev["recall"] > v1_canary_eval["recall"], c_ev["recall"], f"> {v1_canary_eval['recall']}"),
            "latency_p95_lt_10ms": (p95_lat_ms < 10.0, p95_lat_ms, "< 10.0 ms"),
        }
        return {k: {"passed": bool(ok), "actual": act, "target": tgt} for k, (ok, act, tgt) in checks.items()}

    criteria_opt = check_criteria(v2_test_eval_opt, v2_canary_eval_opt)
    criteria_05 = check_criteria(v2_test_eval_05, v2_canary_eval_05)

    # Save versioned V2 artifacts strictly under saved_models/message/v2/
    v2_model_path = V2_DIR / "message_scam_model_v2.joblib"
    joblib.dump(winner_model, v2_model_path, compress=3)
    v2_model_sha = sha256_file(v2_model_path)
    v2_model_size = v2_model_path.stat().st_size

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    metadata = {
        "name": "message_scam_detection_v2",
        "version": "v2",
        "generated_utc": now_utc,
        "selected_candidate_id": winner_id,
        "family": winner_row["family"],
        "params": winner_row["params"],
        "decision_threshold_oof": winner_t,
        "default_probability_threshold": 0.50,
        "input_dimensions": int(X_tr.shape[1]),
        "vectorizer_path_rel": "datasets/processed/final/message/message_vectorizer.joblib",
        "vectorizer_sha256": v1_vec_sha,
        "classes": [0, 1],
        "label_mapping": {"0": "Legitimate / Ham", "1": "Spam / Scam"},
        "positive_class": 1,
        "cv_protocol": f"StratifiedGroupKFold(n_splits={N_FOLDS}, shuffle=True, random_state={SEED}) on train.csv only",
        "sklearn_version": sklearn.__version__,
        "lineage_v1_model_sha256": v1_model_sha,
        "production_default": False,
        "activation_flag": "MESSAGE_MODEL_VERSION=v2 (default remains v1)",
    }
    (V2_DIR / "message_model_metadata_v2.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    evaluation = {
        "generated_utc": now_utc,
        "winner_id": winner_id,
        "winner_oof_threshold": winner_t,
        "canary_leakage_check": leak_report,
        "v1_baseline_test": v1_test_eval,
        "v1_baseline_canary": v1_canary_eval,
        "v2_winner_test_at_05": v2_test_eval_05,
        "v2_winner_test_at_opt_t": v2_test_eval_opt,
        "v2_winner_canary_at_05": v2_canary_eval_05,
        "v2_winner_canary_at_opt_t": v2_canary_eval_opt,
        "v1_fn_caught_by_v2": {
            "v1_fn_total": int(v1_fn_mask.sum()),
            "caught_at_05": caught_by_v2_05,
            "caught_at_opt_t": caught_by_v2_opt,
        },
        "canary_by_channel": canary_by_channel,
        "latency_ms": {"median": median_lat_ms, "p95": p95_lat_ms, "samples": len(lat_samples)},
        "model_size_bytes": v2_model_size,
        "acceptance_criteria_at_opt_t": criteria_opt,
        "acceptance_criteria_at_05": criteria_05,
        "best_per_family_final_eval": family_final_table,
    }
    (V2_DIR / "message_model_evaluation_v2.json").write_text(json.dumps(evaluation, indent=2), encoding="utf-8")

    manifest = {
        "version": "v2",
        "generated_utc": now_utc,
        "model_file": "message_scam_model_v2.joblib",
        "model_sha256": v2_model_sha,
        "model_size_bytes": v2_model_size,
        "metadata_file": "message_model_metadata_v2.json",
        "metadata_sha256": sha256_file(V2_DIR / "message_model_metadata_v2.json"),
        "evaluation_file": "message_model_evaluation_v2.json",
        "evaluation_sha256": sha256_file(V2_DIR / "message_model_evaluation_v2.json"),
        "reused_vectorizer_sha256": v1_vec_sha,
        "v1_model_sha256_unchanged": sha256_file(V1_MODEL_PATH) == v1_model_sha,
        "v1_vectorizer_sha256_unchanged": sha256_file(V1_VEC_PATH) == v1_vec_sha,
        "canary_dataset_sha256": sha256_file(CANARY_PATH),
    }
    (V2_DIR / "message_model_manifest_v2.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Full experiment leaderboard saved under artifacts/experiments/message_v2/
    (EXP_DIR / "oof_leaderboard.json").write_text(json.dumps(leaderboard, indent=2), encoding="utf-8")

    # Assert V1 untouched
    assert sha256_file(V1_MODEL_PATH) == v1_model_sha, "V1 model changed!"
    assert sha256_file(V1_VEC_PATH) == v1_vec_sha, "V1 vectorizer changed!"

    # Compact console summary
    print("\n=== TOP 5 OOF LEADERBOARD ===")
    for row in leaderboard[:5]:
        print(
            f"  {row['candidate_id']:32s} | score={row['selection_score']:.4f} | t={row['oof_threshold_selected']:.2f} "
            f"| oof_rec={row['oof_at_opt_t']['recall']:.4f} prec={row['oof_at_opt_t']['precision']:.4f} f1={row['oof_at_opt_t']['f1']:.4f} "
            f"brier={row['oof_at_05']['brier']:.5f} ll={row['oof_at_05']['log_loss']:.4f} e99={row['oof_at_05']['errors_conf_ge_99']}"
        )
    print("\n=== FINAL SEALED TEST COMPARISON ===")
    print(f"V1  test@0.50: {json.dumps({k: v1_test_eval[k] for k in ('accuracy','precision','recall','f1','brier','log_loss','ece','round_100_pct','errors_conf_ge_90','errors_conf_ge_95','errors_conf_ge_99','confusion_matrix')})}")
    print(f"V2  test@0.50: {json.dumps({k: v2_test_eval_05[k] for k in ('accuracy','precision','recall','f1','brier','log_loss','ece','round_100_pct','errors_conf_ge_90','errors_conf_ge_95','errors_conf_ge_99','confusion_matrix')})}")
    print(f"V2  test@{winner_t:.2f}: {json.dumps({k: v2_test_eval_opt[k] for k in ('accuracy','precision','recall','f1','brier','log_loss','ece','round_100_pct','errors_conf_ge_90','errors_conf_ge_95','errors_conf_ge_99','confusion_matrix')})}")
    print("\n=== MODERN CANARY COMPARISON ===")
    print(f"V1  canary@0.50: {json.dumps({k: v1_canary_eval[k] for k in ('accuracy','precision','recall','f1','fpr','brier','log_loss','ece','round_100_pct','errors_conf_ge_90','errors_conf_ge_95','errors_conf_ge_99','confusion_matrix')})}")
    print(f"V2  canary@0.50: {json.dumps({k: v2_canary_eval_05[k] for k in ('accuracy','precision','recall','f1','fpr','brier','log_loss','ece','round_100_pct','errors_conf_ge_90','errors_conf_ge_95','errors_conf_ge_99','confusion_matrix')})}")
    print(f"V2  canary@{winner_t:.2f}: {json.dumps({k: v2_canary_eval_opt[k] for k in ('accuracy','precision','recall','f1','fpr','brier','log_loss','ece','round_100_pct','errors_conf_ge_90','errors_conf_ge_95','errors_conf_ge_99','confusion_matrix')})}")
    print(f"\n=== V1 FNs CAUGHT BY V2 === {evaluation['v1_fn_caught_by_v2']}")
    print(f"=== LATENCY MS === {evaluation['latency_ms']}")
    print(f"=== ACCEPTANCE CRITERIA (at opt_t={winner_t}) ===")
    for k, v in criteria_opt.items():
        print(f"  {'PASS' if v['passed'] else 'FAIL'}  {k:28s}: actual={v['actual']}  target={v['target']}")
    print(f"\nV2_MODEL_SHA256={v2_model_sha}")
    print(f"V2_MODEL_BYTES={v2_model_size}")


if __name__ == "__main__":
    main()
