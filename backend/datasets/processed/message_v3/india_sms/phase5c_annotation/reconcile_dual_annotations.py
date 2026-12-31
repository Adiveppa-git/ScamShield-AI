"""ScamShield AI — Message V3 Phase 5C: Dual-Annotation Reconciliation & Cohen's Kappa Tool.

Usage:
    python reconcile_dual_annotations.py \
        --reviewer-a reviewer_a_annotation.csv \
        --reviewer-b reviewer_b_annotation.csv \
        --reference phase5b_reference_lookup.csv \
        --output-dir ./reconciled_output

Supports both .csv and .xlsx (reads 'Annotations' sheet when .xlsx is provided).
Refuses to invent or claim reviewer agreement when fewer than 2 reviewers have
completed overlapping records. Quarantines all disagreements into adjudication_queue.csv.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import Counter
from datetime import datetime, timezone

VALID_PRIMARY = {"scam", "legitimate", "uncertain"}
BINARY_MAP = {"scam": "1", "legitimate": "0", "uncertain": ""}

SCAM_SUBS = {
    "UPI/payment fraud",
    "OTP theft",
    "KYC/bank impersonation",
    "Investment fraud",
    "Job/task fraud",
    "Malicious URL/APK",
    "Government impersonation",
    "Other confirmed fraud",
}
LEGIT_SUBS = {
    "Telecom promotions",
    "Retail promotions",
    "Bank notifications",
    "OTP notifications",
    "Delivery updates",
    "Government advisories",
    "Employment notifications",
    "Personal messages",
}
UNCERTAIN_SUBS = {"", "Insufficient evidence / ambiguous"}
VALID_CONF = {"high", "medium", "low"}
VALID_STATUS = {"pending", "completed", "needs_adjudication", "skipped_unclear"}


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def load_table(path: str) -> list[dict[str, str]]:
    if path.lower().endswith(".xlsx"):
        from openpyxl import load_workbook

        wb = load_workbook(path, data_only=True, read_only=True)
        ws = wb["Annotations"] if "Annotations" in wb.sheetnames else wb.active
        it = ws.iter_rows(values_only=True)
        headers = [str(h or "").strip() for h in next(it)]
        rows = []
        for vals in it:
            row = {headers[i]: ("" if vals[i] is None else str(vals[i]).strip()) for i in range(len(headers))}
            if row.get("source_record_id"):
                rows.append(row)
        wb.close()
        return rows

    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return [{k: ("" if v is None else str(v).strip()) for k, v in r.items()} for r in csv.DictReader(f)]


def cohens_kappa(pairs: list[tuple[str, str]], classes: list[str]) -> dict:
    n = len(pairs)
    if n == 0:
        return {"n": 0, "observed_agreement": None, "expected_agreement": None, "kappa": None, "interpretation": "NO_OVERLAP"}

    matrix = {a: {b: 0 for b in classes} for a in classes}
    for a, b in pairs:
        if a in matrix and b in matrix[a]:
            matrix[a][b] += 1

    agree = sum(matrix[c][c] for c in classes)
    po = agree / n
    pe = sum(
        (sum(matrix[c][b] for b in classes) / n) * (sum(matrix[a][c] for a in classes) / n)
        for c in classes
    )
    if abs(1.0 - pe) < 1e-12:
        kappa = 1.0 if abs(po - 1.0) < 1e-12 else 0.0
    else:
        kappa = (po - pe) / (1.0 - pe)

    if kappa < 0:
        band = "poor"
    elif kappa < 0.21:
        band = "slight"
    elif kappa < 0.41:
        band = "fair"
    elif kappa < 0.61:
        band = "moderate"
    elif kappa < 0.81:
        band = "substantial"
    else:
        band = "almost_perfect"

    return {
        "n": n,
        "agreements": agree,
        "disagreements": n - agree,
        "observed_agreement": round(po, 6),
        "expected_agreement": round(pe, 6),
        "kappa": round(kappa, 6),
        "interpretation_landis_koch": band,
        "meets_project_target_0_85": kappa >= 0.85,
        "confusion_matrix": matrix,
    }


def validate_completed_rows(rows: list[dict[str, str]], tag: str) -> tuple[dict[str, dict[str, str]], list[str]]:
    errors = []
    indexed: dict[str, dict[str, str]] = {}
    reviewer_ids = set()

    for idx, r in enumerate(rows, start=2):
        rid = r.get("source_record_id", "")
        if not rid:
            errors.append(f"{tag} line {idx}: missing source_record_id")
            continue
        if rid in indexed:
            errors.append(f"{tag} line {idx}: duplicate source_record_id={rid}")
            continue
        indexed[rid] = r

        status = r.get("review_status", "").lower()
        if status and status not in VALID_STATUS:
            errors.append(f"{tag} {rid}: invalid review_status='{status}'")

        if status != "completed":
            continue

        rev_id = r.get("reviewer_id", "").strip()
        if not rev_id:
            errors.append(f"{tag} {rid}: status=completed but reviewer_id is empty")
        else:
            reviewer_ids.add(rev_id)

        pl = r.get("primary_label", "").lower()
        if pl not in VALID_PRIMARY:
            errors.append(f"{tag} {rid}: invalid primary_label='{pl}'")
        sub = r.get("subcategory", "").strip()
        if pl == "scam" and sub not in SCAM_SUBS:
            errors.append(f"{tag} {rid}: primary_label='scam' requires valid scam subcategory, got '{sub}'")
        elif pl == "legitimate" and sub not in LEGIT_SUBS:
            errors.append(f"{tag} {rid}: primary_label='legitimate' requires valid legitimate category, got '{sub}'")
        elif pl == "uncertain" and sub not in UNCERTAIN_SUBS:
            errors.append(f"{tag} {rid}: primary_label='uncertain' must use 'Insufficient evidence / ambiguous' or blank, got '{sub}'")

        conf = r.get("evidence_confidence", "").lower()
        if conf not in VALID_CONF:
            errors.append(f"{tag} {rid}: invalid evidence_confidence='{conf}'")

        if not r.get("reason", "").strip():
            errors.append(f"{tag} {rid}: status=completed requires non-empty reason")

    if len(reviewer_ids) > 1:
        errors.append(f"{tag}: multiple reviewer_id values found in one file: {sorted(reviewer_ids)}")

    return indexed, errors


def write_csv(path: str, cols: list[str], rows: list[dict]):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description="Reconcile dual human annotations and compute Cohen's kappa.")
    ap.add_argument("--reviewer-a", required=True, help="Path to Reviewer A CSV or XLSX")
    ap.add_argument("--reviewer-b", required=True, help="Path to Reviewer B CSV or XLSX")
    ap.add_argument("--reference", required=True, help="Path to phase5b_reference_lookup.csv")
    ap.add_argument("--output-dir", required=True, help="Output directory for reconciled files & report")
    args = ap.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    rows_a = load_table(args.reviewer_a)
    rows_b = load_table(args.reviewer_b)
    ref_rows = {r["source_record_id"]: r for r in load_table(args.reference)}

    idx_a, err_a = validate_completed_rows(rows_a, "ReviewerA")
    idx_b, err_b = validate_completed_rows(rows_b, "ReviewerB")
    validation_errors = err_a + err_b

    comp_a = {k: v for k, v in idx_a.items() if v.get("review_status", "").lower() == "completed"}
    comp_b = {k: v for k, v in idx_b.items() if v.get("review_status", "").lower() == "completed"}

    rev_a_ids = sorted({v["reviewer_id"] for v in comp_a.values() if v.get("reviewer_id")})
    rev_b_ids = sorted({v["reviewer_id"] for v in comp_b.values() if v.get("reviewer_id")})

    if rev_a_ids and rev_b_ids and set(rev_a_ids) == set(rev_b_ids):
        validation_errors.append(f"Independent review violated: both files share identical reviewer_id={rev_a_ids}")

    overlap_ids = sorted(set(comp_a.keys()) & set(comp_b.keys()))

    if validation_errors:
        report = {
            "status": "VALIDATION_FAILED",
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "validation_errors": validation_errors,
            "cohens_kappa_3class": None,
            "cohens_kappa_binary_only": None,
        }
        out_rep = os.path.join(args.output_dir, "annotation_agreement_report.json")
        with open(out_rep, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(json.dumps(report, indent=2))
        raise SystemExit(1)

    if not overlap_ids:
        report = {
            "status": "AWAITING_HUMAN_ANNOTATIONS",
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "reviewer_a_file": os.path.basename(args.reviewer_a),
            "reviewer_a_sha256": sha256_file(args.reviewer_a),
            "reviewer_b_file": os.path.basename(args.reviewer_b),
            "reviewer_b_sha256": sha256_file(args.reviewer_b),
            "reviewer_a_completed_count": len(comp_a),
            "reviewer_b_completed_count": len(comp_b),
            "overlapping_completed_count": 0,
            "cohens_kappa_3class": None,
            "cohens_kappa_binary_only": None,
            "message": "No overlapping completed human annotations found yet. Agreement metrics are NOT calculated.",
        }
        out_rep = os.path.join(args.output_dir, "annotation_agreement_report.json")
        with open(out_rep, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(json.dumps(report, indent=2))
        return

    pairs_3 = [(comp_a[k]["primary_label"].lower(), comp_b[k]["primary_label"].lower()) for k in overlap_ids]
    pairs_bin = [(a, b) for a, b in pairs_3 if a in ("scam", "legitimate") and b in ("scam", "legitimate")]

    kappa_3 = cohens_kappa(pairs_3, ["scam", "legitimate", "uncertain"])
    kappa_bin = cohens_kappa(pairs_bin, ["scam", "legitimate"])

    consensus_rows = []
    adjudication_rows = []
    subcat_agree = 0
    subcat_total = 0

    for rid in overlap_ids:
        ra = comp_a[rid]
        rb = comp_b[rid]
        ref = ref_rows.get(rid, {})
        la = ra["primary_label"].lower()
        lb = rb["primary_label"].lower()
        sa = ra.get("subcategory", "").strip()
        sb = rb.get("subcategory", "").strip()

        if la == lb:
            subcat_total += 1
            if sa == sb:
                subcat_agree += 1
            consensus_rows.append({
                "source_record_id": rid,
                "raw_row_number": ref.get("raw_row_number", ra.get("raw_row_number", "")),
                "source_id": ref.get("source_id", ra.get("source_id", "")),
                "group_key": ref.get("group_key", ra.get("group_key", "")),
                "exact_hash": ref.get("exact_hash", ""),
                "text_anonymized": ra.get("text_anonymized", ""),
                "consensus_primary_label": la,
                "consensus_binary_label": BINARY_MAP[la],
                "subcategory_agreement": "exact" if sa == sb else "differs",
                "reviewer_a_id": ra["reviewer_id"],
                "reviewer_a_subcategory": sa,
                "reviewer_a_confidence": ra["evidence_confidence"].lower(),
                "reviewer_a_reason": ra["reason"],
                "reviewer_b_id": rb["reviewer_id"],
                "reviewer_b_subcategory": sb,
                "reviewer_b_confidence": rb["evidence_confidence"].lower(),
                "reviewer_b_reason": rb["reason"],
                "agreement_status": "unanimous_uncertain" if la == "uncertain" else "unanimous_binary",
            })
        else:
            if {la, lb} == {"scam", "legitimate"}:
                dtype = "binary_conflict_scam_vs_legitimate"
            else:
                dtype = "binary_vs_uncertain"
            adjudication_rows.append({
                "source_record_id": rid,
                "raw_row_number": ref.get("raw_row_number", ra.get("raw_row_number", "")),
                "source_id": ref.get("source_id", ra.get("source_id", "")),
                "group_key": ref.get("group_key", ra.get("group_key", "")),
                "original_label_reference": ref.get("original_label", ""),
                "phase5b_category_reason": ref.get("category_reason", ""),
                "text_anonymized": ra.get("text_anonymized", ""),
                "reviewer_a_id": ra["reviewer_id"],
                "reviewer_a_primary_label": la,
                "reviewer_a_subcategory": sa,
                "reviewer_a_reason": ra["reason"],
                "reviewer_a_confidence": ra["evidence_confidence"].lower(),
                "reviewer_b_id": rb["reviewer_id"],
                "reviewer_b_primary_label": lb,
                "reviewer_b_subcategory": sb,
                "reviewer_b_reason": rb["reason"],
                "reviewer_b_confidence": rb["evidence_confidence"].lower(),
                "disagreement_type": dtype,
                "adjudicator_id": "",
                "adjudicated_primary_label": "",
                "adjudicated_subcategory": "",
                "adjudicated_binary_label": "",
                "adjudicated_reason": "",
                "adjudication_status": "pending_adjudication",
            })

    cons_cols = [
        "source_record_id", "raw_row_number", "source_id", "group_key", "exact_hash",
        "text_anonymized", "consensus_primary_label", "consensus_binary_label",
        "subcategory_agreement", "reviewer_a_id", "reviewer_a_subcategory",
        "reviewer_a_confidence", "reviewer_a_reason", "reviewer_b_id",
        "reviewer_b_subcategory", "reviewer_b_confidence", "reviewer_b_reason",
        "agreement_status",
    ]
    adj_cols = [
        "source_record_id", "raw_row_number", "source_id", "group_key",
        "original_label_reference", "phase5b_category_reason", "text_anonymized",
        "reviewer_a_id", "reviewer_a_primary_label", "reviewer_a_subcategory",
        "reviewer_a_reason", "reviewer_a_confidence",
        "reviewer_b_id", "reviewer_b_primary_label", "reviewer_b_subcategory",
        "reviewer_b_reason", "reviewer_b_confidence",
        "disagreement_type", "adjudicator_id", "adjudicated_primary_label",
        "adjudicated_subcategory", "adjudicated_binary_label",
        "adjudicated_reason", "adjudication_status",
    ]

    write_csv(os.path.join(args.output_dir, "reconciled_consensus.csv"), cons_cols, consensus_rows)
    write_csv(os.path.join(args.output_dir, "adjudication_queue.csv"), adj_cols, adjudication_rows)

    consensus_counts = Counter(r["consensus_primary_label"] for r in consensus_rows)
    disagree_counts = Counter(r["disagreement_type"] for r in adjudication_rows)

    report = {
        "status": "RECONCILED_HUMAN_ANNOTATIONS",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "reviewer_a_file": os.path.basename(args.reviewer_a),
        "reviewer_a_sha256": sha256_file(args.reviewer_a),
        "reviewer_a_id": rev_a_ids[0],
        "reviewer_b_file": os.path.basename(args.reviewer_b),
        "reviewer_b_sha256": sha256_file(args.reviewer_b),
        "reviewer_b_id": rev_b_ids[0],
        "reviewer_a_completed_count": len(comp_a),
        "reviewer_b_completed_count": len(comp_b),
        "overlapping_completed_count": len(overlap_ids),
        "reviewer_a_only_pending_partner": len(comp_a) - len(overlap_ids),
        "reviewer_b_only_pending_partner": len(comp_b) - len(overlap_ids),
        "cohens_kappa_3class": kappa_3,
        "cohens_kappa_binary_only": kappa_bin,
        "subcategory_exact_agreement_on_primary_match": {
            "matches": subcat_agree,
            "total": subcat_total,
            "rate": round(subcat_agree / subcat_total, 6) if subcat_total else None,
        },
        "consensus_counts": dict(consensus_counts),
        "quarantined_disagreements_count": len(adjudication_rows),
        "disagreement_breakdown": dict(disagree_counts),
    }

    out_rep = os.path.join(args.output_dir, "annotation_agreement_report.json")
    with open(out_rep, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
