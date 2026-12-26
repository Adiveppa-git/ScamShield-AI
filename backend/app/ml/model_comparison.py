"""Milestone 5, Task 5.4 — Consolidated Cross-Model Comparison.

Reads the existing Task 5.1 (email), Task 5.2 (message), and Task 5.3 (URL)
evaluation JSON files strictly READ-ONLY (never retrains, never overwrites
existing models or evaluation reports, never tunes on test results) and builds:

    backend/app/ml/saved_models/model_comparison.json
    backend/app/ml/saved_models/model_comparison_report.md
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
SAVED_MODELS_DIR = BACKEND_DIR / "app" / "ml" / "saved_models"

EVAL_PATHS = {
    "email": SAVED_MODELS_DIR / "email" / "email_model_evaluation.json",
    "message": SAVED_MODELS_DIR / "message" / "message_model_evaluation.json",
    "url": SAVED_MODELS_DIR / "url" / "url_model_evaluation.json",
}
META_PATHS = {
    "email": SAVED_MODELS_DIR / "email" / "email_model_metadata.json",
    "message": SAVED_MODELS_DIR / "message" / "message_model_metadata.json",
    "url": SAVED_MODELS_DIR / "url" / "url_model_metadata.json",
}

OUT_JSON = SAVED_MODELS_DIR / "model_comparison.json"
OUT_MD = SAVED_MODELS_DIR / "model_comparison_report.md"


def md5_file(path: Path) -> str:
    hasher = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def _best_per_family(val_results: list[dict[str, object]]) -> list[dict[str, object]]:
    """Return the best validation run per algorithm family (preserving Task 5.1–5.3 ranking)."""
    best: dict[str, dict[str, object]] = {}
    for entry in val_results:
        fam = str(entry["family"])
        if fam not in best:
            best[fam] = entry
    return list(best.values())


def _domain_rationale(domain: str, winner: dict[str, object], best_by_family: list[dict[str, object]]) -> str:
    m = winner["validation_metrics"]
    if domain == "email":
        return (
            f"LogisticRegression (`{winner['name']}`) achieved the highest validation F1 ({m['f1']:.6f}), "
            f"recall ({m['recall']:.6f}), and PR-AUC ({m['pr_auc']:.6f}) on 20,000-dim sparse TF-IDF email vectors. "
            "Linear L2 models excel on high-dimensional bag-of-words text and run ~43x faster at inference than "
            "Random Forest (6.66 ms vs 289.60 ms)."
        )
    if domain == "message":
        return (
            f"MultinomialNB (`{winner['name']}`) achieved the highest validation F1 ({m['f1']:.6f}), "
            f"recall ({m['recall']:.6f}), ROC-AUC ({m['roc_auc']:.6f}), and PR-AUC ({m['pr_auc']:.6f}) on "
            "9,502-dim sparse short-text SMS TF-IDF vectors, with minimal training time (0.015s) and fast inference (1.06 ms)."
        )
    return (
        f"RandomForestClassifier (`{winner['name']}`) achieved the top validation F1 ({m['f1']:.6f}) "
        f"and recall ({m['recall']:.6f}) on 16 mixed tabular URL features, edging out HistGradientBoostingClassifier "
        "by 0.000001 F1 (2 fewer validation FN). Tree ensembles capture non-linear thresholds across length/count/binary features "
        "better than linear Logistic Regression (0.9945 vs 0.9916 F1)."
    )


def build_comparison() -> dict[str, object]:
    """Load existing Task 5.1–5.3 reports and assemble consolidated comparison."""
    source_checksums = {}
    domains: dict[str, object] = {}
    all_validation_rows: list[dict[str, object]] = []
    selected_summary: list[dict[str, object]] = []

    for domain in ("email", "message", "url"):
        ep = EVAL_PATHS[domain]
        mp = META_PATHS[domain]
        if not ep.exists() or not mp.exists():
            raise FileNotFoundError(f"Missing evaluation/metadata file for {domain}: {ep} / {mp}")

        source_checksums[f"{domain}_eval"] = md5_file(ep)
        source_checksums[f"{domain}_meta"] = md5_file(mp)

        ev = json.loads(ep.read_text(encoding="utf-8"))
        meta = json.loads(mp.read_text(encoding="utf-8"))
        winner = ev["selected_model"]
        test_m = ev["test_metrics"]
        val_results = ev["validation_results"]
        best_fam = _best_per_family(val_results)

        for entry in val_results:
            vm = entry["validation_metrics"]
            all_validation_rows.append(
                {
                    "domain": domain,
                    "model_name": entry["name"],
                    "algorithm": entry["family"],
                    "selected": entry["name"] == winner["name"],
                    "accuracy": vm["accuracy"],
                    "precision": vm["precision"],
                    "recall": vm["recall"],
                    "f1": vm["f1"],
                    "roc_auc": vm["roc_auc"],
                    "pr_auc": vm["pr_auc"],
                    "fit_time_s": entry["fit_time_s"],
                    "inference_time_ms": vm["inference_time_ms"],
                    "ms_per_sample": vm["ms_per_sample"],
                }
            )

        rationale = _domain_rationale(domain, winner, best_fam)
        domains[domain] = {
            "selected_candidate": winner["name"],
            "selected_algorithm": winner["family"],
            "selected_params": winner["params"],
            "selection_rationale": rationale,
            "model_file": meta["model_file"],
            "model_size_bytes": ev["model_size_bytes"],
            "n_features": meta["n_features"],
            "validation_metrics": winner["validation_metrics"],
            "validation_fit_time_s": winner["fit_time_s"],
            "test_metrics": test_m,
            "best_per_algorithm_validation": [
                {
                    "model_name": b["name"],
                    "algorithm": b["family"],
                    "fit_time_s": b["fit_time_s"],
                    "selected": b["name"] == winner["name"],
                    **b["validation_metrics"],
                }
                for b in best_fam
            ],
            "total_candidates_tested": len(val_results),
            "skipped_experiments": ev.get("skipped_experiments", []),
            "source_eval_md5": source_checksums[f"{domain}_eval"],
            "source_meta_md5": source_checksums[f"{domain}_meta"],
        }
        selected_summary.append(
            {
                "domain": domain,
                "selected_candidate": winner["name"],
                "algorithm": winner["family"],
                "n_features": meta["n_features"],
                "model_size_bytes": ev["model_size_bytes"],
                "fit_time_s": winner["fit_time_s"],
                "val_f1": winner["validation_metrics"]["f1"],
                "val_recall": winner["validation_metrics"]["recall"],
                "val_ms_per_sample": winner["validation_metrics"]["ms_per_sample"],
                "test_f1": test_m["f1"],
                "test_recall": test_m["recall"],
                "test_precision": test_m["precision"],
                "test_accuracy": test_m["accuracy"],
                "test_roc_auc": test_m["roc_auc"],
                "test_pr_auc": test_m["pr_auc"],
                "test_ms_per_sample": test_m["ms_per_sample"],
            }
        )

    # Cross-domain analytical highlights (strictly separated metrics!)
    fastest_inference = min(selected_summary, key=lambda r: r["test_ms_per_sample"])
    highest_val_recall = max(selected_summary, key=lambda r: r["val_recall"])
    highest_test_recall = max(selected_summary, key=lambda r: r["test_recall"])

    url_eval = json.loads(EVAL_PATHS["url"].read_text(encoding="utf-8"))
    fp_github = next(
        (
            sc
            for sc in url_eval["validation_checks"]["synthetic_live_extraction_checks"]
            if sc["case"] == "deep_https_benign_style"
        ),
        None,
    )

    msg_val_rec = domains["message"]["validation_metrics"]["recall"]
    msg_test_rec = domains["message"]["test_metrics"]["recall"]

    payload = {
        "project": "ScamShield AI",
        "task": "Milestone 5 - Task 5.4 (Cross-Model Comparison)",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": (
            "Read-only consolidation of Task 5.1, 5.2, and 5.3 results. No models were retrained "
            "or overwritten, and no hyperparameters were changed based on test metrics. "
            "Raw metrics across domains are NOT directly comparable as single scores because "
            "dataset sizes, feature spaces, and class balances differ."
        ),
        "domains": domains,
        "selected_models_summary": selected_summary,
        "highlights": {
            "lowest_per_sample_test_latency": {
                "domain": fastest_inference["domain"],
                "model": fastest_inference["selected_candidate"],
                "ms_per_sample": fastest_inference["test_ms_per_sample"],
            },
            "highest_validation_recall": {
                "domain": highest_val_recall["domain"],
                "model": highest_val_recall["selected_candidate"],
                "recall": highest_val_recall["val_recall"],
            },
            "highest_test_recall": {
                "domain": highest_test_recall["domain"],
                "model": highest_test_recall["selected_candidate"],
                "recall": highest_test_recall["test_recall"],
            },
        },
        "limitations": {
            "email": (
                "CEAS_08 is a 2008 benchmark corpus; 604 rows share identical body text with distinct "
                "subjects, and receiver missingness skew (459 legit vs 3 phish) was excluded from modeling."
            ),
            "message": (
                f"Validation spam recall ({msg_val_rec*100:.2f}%) dropped to {msg_test_rec*100:.2f}% "
                "on the held-out test split (14 FN / 99 spam, 1 FP / 675 ham). Small alpha=0.01 reacts "
                "sharply to unseen rare tokens in short SMS messages. Corpus is English SMS only "
                "(WhatsApp/Instagram/Facebook styles may differ)."
            ),
            "url": (
                "PhiUSIIL legitimate URLs are 100.00% bare root-level https://www.<domain> homepages "
                "(is_https=1, path_length=0, num_query_params=0). Real-world legitimate deep links trigger "
                f"false positives — verified example: {fp_github}"
            ),
        },
        "all_validation_runs": all_validation_rows,
        "source_checksums_md5": source_checksums,
    }

    OUT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown_report(payload, OUT_MD)
    return payload


def write_markdown_report(payload: dict[str, object], path: Path) -> None:
    lines = [
        "# ScamShield AI — Cross-Model Comparison Report (Task 5.4)",
        "",
        f"**Generated:** {payload['generated_utc']}  ",
        "**Scope:** Read-only consolidation of Task 5.1 (Email), Task 5.2 (Message), and Task 5.3 (URL).  ",
        "**Note:** Validation and test metrics are strictly separated below. No models were retrained, overwritten, or retuned.",
        "",
        "> **Methodological Caution:** Do **not** rank models across domains by raw accuracy alone. The three datasets differ sharply in size, feature representation (20k sparse TF-IDF vs 9.5k sparse TF-IDF vs 16 numeric tabular features), and class balance (55.6% email phishing vs 12.4% SMS spam vs 42.7% URL phishing).",
        "",
        "---",
        "",
        "## 1. Best Model per Algorithm Family — Validation Metrics Only",
        "",
        "| Domain | Algorithm | Best Candidate | Val Acc | Val Prec | Val Rec | Val F1 | ROC-AUC | PR-AUC | Fit (s) | Infer (ms) | Selected? |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]

    for domain in ("email", "message", "url"):
        d = payload["domains"][domain]
        for b in d["best_per_algorithm_validation"]:
            sel = "**YES ★**" if b["selected"] else "No"
            lines.append(
                f"| **{domain.capitalize()}** | `{b['algorithm']}` | `{b['model_name']}` | "
                f"{b['accuracy']:.4f} | {b['precision']:.4f} | {b['recall']:.4f} | {b['f1']:.4f} | "
                f"{b['roc_auc']:.4f} | {b['pr_auc']:.4f} | {b['fit_time_s']:.3f} | {b['inference_time_ms']:.2f} | {sel} |"
            )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. Selected Models — Held-Out Test Metrics (Single Final Evaluation)",
            "",
            "| Domain | Selected Model | Algorithm | Features | Size | Test Acc | Test Prec | Test Rec | Test F1 | ROC-AUC | PR-AUC | Test Infer (ms) | ms/sample |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )

    for row in payload["selected_models_summary"]:
        size_str = f"{row['model_size_bytes']/1024:.1f} KB" if row["model_size_bytes"] < 1024 * 1024 else f"{row['model_size_bytes']/(1024*1024):.2f} MB"
        tm = payload["domains"][row["domain"]]["test_metrics"]
        lines.append(
            f"| **{row['domain'].capitalize()}** | `{row['selected_candidate']}` | `{row['algorithm']}` | "
            f"{row['n_features']} | {size_str} | {row['test_accuracy']:.4f} | {row['test_precision']:.4f} | "
            f"{row['test_recall']:.4f} | {row['test_f1']:.4f} | {row['test_roc_auc']:.4f} | {row['test_pr_auc']:.4f} | "
            f"{tm['inference_time_ms']:.2f} | {row['test_ms_per_sample']:.5f} |"
        )

    lines.extend(
        [
            "",
            "### Confusion Matrices (Test Splits)",
            "",
            "| Domain | TN (Legit OK) | FP (False Alarm) | FN (Missed Fraud) | TP (Fraud Caught) |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for domain in ("email", "message", "url"):
        cm = payload["domains"][domain]["test_metrics"]["confusion_matrix"]
        lines.append(f"| **{domain.capitalize()}** | `{cm['tn']}` | `{cm['fp']}` | `{cm['fn']}` | `{cm['tp']}` |")

    hl = payload["highlights"]
    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. Domain-Specific Selection Rationale",
            "",
        ]
    )
    for domain in ("email", "message", "url"):
        lines.append(f"- **{domain.capitalize()}:** {payload['domains'][domain]['selection_rationale']}")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 4. Latency & Recall Highlights",
            "",
            f"- **Lowest per-sample test latency:** **`{hl['lowest_per_sample_test_latency']['domain']}`** (`{hl['lowest_per_sample_test_latency']['model']}` at `{hl['lowest_per_sample_test_latency']['ms_per_sample']:.5f} ms/sample`). *(Note: email/message latency covers classifier scoring on pre-vectorized sparse input; live requests also include cheap single-text TF-IDF transform.)*",
            f"- **Highest validation recall (fraud/spam class `1`):** **`{hl['highest_validation_recall']['domain']}`** (`{hl['highest_validation_recall']['recall']:.6f}`).",
            f"- **Highest test recall (fraud/spam class `1`):** **`{hl['highest_test_recall']['domain']}`** (`{hl['highest_test_recall']['recall']:.6f}`).",
            "- **Model footprints:** Email `157.1 KB` · Message `297.7 KB` · URL `4.47 MB` (all easily fit in low-RAM environments).",
            "- **Runner-up note (URL):** `HistGradientBoostingClassifier` (`hgb_iter200_depth8_lr0.1`) trailed `RandomForestClassifier` by just `0.000001` validation F1 (`0.994451` vs `0.994452`) while fitting `4×` faster (`1.43s` vs `5.72s`) and predicting `2.3×` faster (`86.94 ms` vs `202.90 ms`).",
            "",
            "---",
            "",
            "## 5. Critical Dataset & Model Limitations",
            "",
            f"- **Email:** {payload['limitations']['email']}",
            f"- **Message (Recall Gap — 98.06% Val vs 85.86% Test):** {payload['limitations']['message']}",
            f"- **URL (PhiUSIIL Root-HTTPS Bias):** PhiUSIIL legitimate URLs are **100.00% bare root-level `https://www.<domain>` homepages** (`is_https=1`, `path_length=0`, `num_query_params=0`). Even dropping `is_https`/`is_http` only shifts validation F1 from `0.9945` → `0.9933`. **Verified false positive:** `https://github.com/python/cpython` is predicted **`1` (Phishing)** with probability `[0.0, 1.0]`. Supplement with diverse benign deep-link URLs before production use.",
            "",
            "---",
            "",
            "## 6. Conclusion — Why Three Different Algorithms Were Selected",
            "",
            "Each detection channel has a fundamentally different input representation, sparsity profile, and class balance, so **no single algorithm dominates all three**:",
            "",
            "1. **Email → Logistic Regression (`C=5.0`):** Best fit for large, high-dimensional (`27,273 × 20,000`) sparse TF-IDF email bodies with a moderately balanced split (`55.6%` phishing), combining top F1/recall with tiny footprint (`157 KB`) and sub-millisecond inference.",
            "2. **Message → Multinomial Naive Bayes (`alpha=0.01`):** Best fit for compact (`3,611 × 9,502`) very sparse short-text SMS vectors, achieving the top validation F1/ROC-AUC/PR-AUC in `0.015s` — with an explicit documented caveat to monitor rare-word recall sensitivity (`85.86%` test recall).",
            "3. **URL → Random Forest (`100` trees, `max_depth=20`, `class_weight='balanced'`):** Best fit for dense low-dimensional (`164,756 × 16`) mixed numerical/binary static URL features where non-linear interactions outperform linear boundaries — with an explicit warning regarding PhiUSIIL's bare-HTTPS-homepage construction bias.",
            "",
            "---",
            "",
            "## 7. Source Evaluation Integrity (MD5 Read-Only Inputs)",
            "",
            "| Source File | MD5 |",
            "|---|---|",
        ]
    )
    for k, h in payload["source_checksums_md5"].items():
        lines.append(f"| `{k}` | `{h}` |")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    p = build_comparison()
    print("Generated:")
    print(" ", OUT_JSON, f"({OUT_JSON.stat().st_size:,} B)")
    print(" ", OUT_MD, f"({OUT_MD.stat().st_size:,} B)")
    print("Highlights:", json.dumps(p["highlights"], indent=2))
