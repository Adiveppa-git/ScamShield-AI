"""Safe, strict importer from reviewer_a_annotation.xlsx into reviewer_a_annotation_completed.csv.

Guarantees:
- Opens reviewer_a_annotation.xlsx READ-ONLY (never modifies the workbook).
- Extracts ONLY non-blank / non-pending human-entered rows from the 'Annotations' sheet.
- Validates uniqueness, exact source_record_id & text_anonymized match against reviewer_a_annotation.csv,
  and full taxonomy compliance against annotation_taxonomy_v1.json.
- On ANY validation failure, exits non-zero WITHOUT writing or altering any output file.
- Preserves exact human-entered decisions verbatim (never replaces/reinterprets using AI).
- Keeps all remaining records strictly blank and review_status='pending'.
- Logs imported records in reviewer_a_human_audit_log.jsonl with decision_mode='imported_from_reviewer_a_xlsx'.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from openpyxl import load_workbook

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PHASE5C_DIR = os.path.dirname(APP_DIR)
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from storage import (  # noqa: E402
    append_human_audit_event,
    load_source_and_decisions,
    load_taxonomy,
    save_human_decisions_csv,
    sha256_file,
    validate_human_decision,
)


def extract_and_validate(xlsx_path: str, source_csv_path: str, taxonomy_path: str) -> tuple[list[dict[str, str]], list[str]]:
    taxonomy = load_taxonomy(taxonomy_path)
    src_rows, src_map = load_source_and_decisions(source_csv_path, source_csv_path + ".__none__")
    if len(src_rows) != 780:
        return [], [f"Expected 780 source records in {source_csv_path}, found {len(src_rows)}."]

    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    if "Annotations" not in wb.sheetnames:
        wb.close()
        return [], ["Sheet 'Annotations' not found in Excel workbook."]
    ws = wb["Annotations"]
    it = ws.iter_rows(values_only=True)
    headers = [str(h or "").strip() for h in next(it)]

    required_cols = [
        "source_record_id",
        "text_anonymized",
        "reviewer_id",
        "primary_label",
        "subcategory",
        "reason",
        "evidence_confidence",
        "review_status",
    ]
    missing_cols = [c for c in required_cols if c not in headers]
    if missing_cols:
        wb.close()
        return [], [f"Missing required columns in workbook: {missing_cols}"]

    extracted: list[dict[str, str]] = []
    errors: list[str] = []
    seen_ids: set[str] = set()
    reviewer_ids: set[str] = set()

    for excel_row_num, vals in enumerate(it, start=2):
        r = {headers[i]: ("" if vals[i] is None else str(vals[i]).strip()) for i in range(len(headers))}
        rid = r.get("source_record_id", "")
        if not rid:
            continue
        if rid in seen_ids:
            errors.append(f"Row {excel_row_num}: duplicate source_record_id '{rid}' in workbook.")
            continue
        seen_ids.add(rid)

        has_entry = any(r.get(k) for k in ("reviewer_id", "primary_label", "subcategory", "reason", "evidence_confidence"))
        st = r.get("review_status", "").lower()
        if not has_entry and st == "pending":
            continue

        # Verify source match (ID + exact anonymized message)
        if rid not in src_map:
            errors.append(f"Row {excel_row_num} ({rid}): source_record_id does not exist in reviewer_a_annotation.csv.")
        elif r["text_anonymized"].strip() != src_map[rid]["text_anonymized"].strip():
            errors.append(f"Row {excel_row_num} ({rid}): text_anonymized does not match master source record.")

        # Validate exact human fields against taxonomy (zero silent mutation!)
        row_errs = validate_human_decision(
            reviewer_id=r["reviewer_id"],
            primary_label=r["primary_label"],
            subcategory=r["subcategory"],
            reason=r["reason"],
            evidence_confidence=r["evidence_confidence"],
            review_status=r["review_status"],
            taxonomy=taxonomy,
        )
        for e in row_errs:
            errors.append(f"Row {excel_row_num} ({rid}): {e}")

        if r["reviewer_id"]:
            reviewer_ids.add(r["reviewer_id"])

        extracted.append({
            "excel_row_num": str(excel_row_num),
            "source_record_id": rid,
            "reviewer_id": r["reviewer_id"],
            "primary_label": r["primary_label"],
            "subcategory": r["subcategory"],
            "reason": r["reason"],
            "evidence_confidence": r["evidence_confidence"],
            "review_status": r["review_status"],
            "text_matches_source": str(rid in src_map and r["text_anonymized"].strip() == src_map[rid]["text_anonymized"].strip()),
            "row_errors": " | ".join(row_errs),
        })

    wb.close()

    if len(seen_ids) != 780:
        errors.append(f"Expected 780 unique source_record_id rows in workbook, found {len(seen_ids)}.")
    if len(reviewer_ids) > 1:
        errors.append(f"Multiple distinct reviewer_id values found in workbook: {sorted(reviewer_ids)}.")

    return extracted, errors


def main():
    ap = argparse.ArgumentParser(description="Safely import human annotations from reviewer_a_annotation.xlsx.")
    ap.add_argument("--xlsx", default=os.path.join(PHASE5C_DIR, "reviewer_a_annotation.xlsx"))
    ap.add_argument("--source-csv", default=os.path.join(PHASE5C_DIR, "reviewer_a_annotation.csv"))
    ap.add_argument("--taxonomy", default=os.path.join(PHASE5C_DIR, "annotation_taxonomy_v1.json"))
    ap.add_argument("--output-csv", default=os.path.join(PHASE5C_DIR, "reviewer_a_annotation_completed.csv"))
    ap.add_argument("--audit-log", default=os.path.join(PHASE5C_DIR, "reviewer_a_human_audit_log.jsonl"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    xlsx_sha_before = sha256_file(args.xlsx)
    extracted, errors = extract_and_validate(args.xlsx, args.source_csv, args.taxonomy)

    summary = {
        "xlsx_path": args.xlsx,
        "xlsx_sha256_before": xlsx_sha_before,
        "extracted_count": len(extracted),
        "extracted_records": extracted,
        "validation_errors": errors,
        "valid": len(errors) == 0,
        "dry_run": args.dry_run,
    }

    if errors:
        summary["status"] = "IMPORT_ABORTED_VALIDATION_FAILED"
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        raise SystemExit(1)

    if args.dry_run:
        summary["status"] = "DRY_RUN_VALID_READY_TO_IMPORT"
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return

    rows, row_map = load_source_and_decisions(args.source_csv, args.output_csv)
    imported_count = 0
    for rec in extracted:
        rid = rec["source_record_id"]
        target = row_map[rid]
        # Preserve exact human-entered values verbatim
        target["reviewer_id"] = rec["reviewer_id"]
        target["primary_label"] = rec["primary_label"]
        target["subcategory"] = rec["subcategory"]
        target["reason"] = rec["reason"]
        target["evidence_confidence"] = rec["evidence_confidence"]
        target["review_status"] = rec["review_status"]
        imported_count += 1
        append_human_audit_event(
            args.audit_log,
            source_record_id=rid,
            reviewer_id=rec["reviewer_id"],
            primary_label=rec["primary_label"],
            subcategory=rec["subcategory"],
            evidence_confidence=rec["evidence_confidence"],
            review_status=rec["review_status"],
            decision_mode="imported_from_reviewer_a_xlsx",
            ai_suggested_label=None,
        )

    save_human_decisions_csv(rows, args.output_csv)
    xlsx_sha_after = sha256_file(args.xlsx)
    if xlsx_sha_after != xlsx_sha_before:
        raise RuntimeError("Workbook hash unexpectedly changed!")

    summary.update({
        "status": "IMPORTED_VERIFIED",
        "imported_count": imported_count,
        "completed_count": sum(1 for r in rows if r["review_status"] == "completed"),
        "pending_count": sum(1 for r in rows if r["review_status"] == "pending"),
        "output_csv": args.output_csv,
        "output_csv_sha256": sha256_file(args.output_csv),
        "xlsx_sha256_after": xlsx_sha_after,
        "xlsx_unmodified": True,
    })
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
