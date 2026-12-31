"""Storage, taxonomy validation, and export helpers for Phase 5C AI-assisted annotation.

Safety guarantees:
- Read-only on reviewer_a_annotation.csv (blank master template) and annotation_taxonomy_v1.json.
- Never touches reviewer_a_annotation.xlsx, reviewer_b_annotation.*, phase5b_reference_lookup.csv,
  raw datasets, Phase 5B files, ML models, MongoDB, .env, or Git.
- Saves human decisions ONLY to reviewer_a_annotation_completed.csv (and optional .xlsx export).
- Writes AI suggestions to a strictly separate file (ai_suggestions_separate.csv) tagged AI_SUGGESTION.
- Uses atomic writes (tmp -> os.replace) so refreshes/crashes never corrupt saved annotations.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

FORBIDDEN_BLIND_COLS = {
    "original_label",
    "proposed_label",
    "binary_label",
    "label_change",
    "category_reason",
    "quarantine_reason",
}

HUMAN_CSV_COLUMNS = [
    "source_record_id",
    "raw_row_number",
    "source_id",
    "group_key",
    "language_tag",
    "url_tokens_present",
    "pii_masked_types",
    "text_anonymized",
    "reviewer_id",
    "primary_label",
    "subcategory",
    "reason",
    "evidence_confidence",
    "review_status",
]

AI_CSV_COLUMNS = [
    "source_record_id",
    "suggestion_source",
    "engine_type",
    "human_approved",
    "suggested_primary_label",
    "suggested_subcategory",
    "confidence",
    "matched_evidence_terms",
    "explanation",
    "caveat",
]


def load_taxonomy(taxonomy_path: str) -> dict[str, Any]:
    with open(taxonomy_path, "r", encoding="utf-8") as f:
        return json.load(f)


def valid_subcategories_for(primary_label: str, taxonomy: dict[str, Any]) -> list[str]:
    if primary_label == "scam":
        return list(taxonomy["scam_subcategories"])
    if primary_label == "legitimate":
        return list(taxonomy["legitimate_categories"])
    if primary_label == "uncertain":
        return list(taxonomy["uncertain_subcategories"])
    return []


def validate_human_decision(
    reviewer_id: str,
    primary_label: str,
    subcategory: str,
    reason: str,
    evidence_confidence: str,
    review_status: str,
    taxonomy: dict[str, Any],
) -> list[str]:
    """Validate a single human decision against annotation_taxonomy_v1.json."""
    errors: list[str] = []
    valid_primary = {x["value"] for x in taxonomy["primary_labels"]}
    valid_conf = set(taxonomy["evidence_confidence_levels"])
    valid_status = set(taxonomy["review_statuses"])

    rev = (reviewer_id or "").strip()
    pl = (primary_label or "").strip().lower()
    sub = (subcategory or "").strip()
    rsn = (reason or "").strip()
    conf = (evidence_confidence or "").strip().lower()
    st = (review_status or "").strip().lower()

    if st not in valid_status:
        errors.append(f"Invalid review_status '{st}'. Expected one of {sorted(valid_status)}.")
        return errors

    if st == "pending":
        return errors

    if not rev:
        errors.append("reviewer_id is required when review_status is not 'pending'.")

    if st == "skipped_unclear":
        if not rsn:
            errors.append("Please provide a short reason when marking a record 'skipped_unclear'.")
        return errors

    # 'completed' and 'needs_adjudication' require full validated annotation
    if pl not in valid_primary:
        errors.append(f"Select a valid primary_label ({', '.join(sorted(valid_primary))}).")
    else:
        allowed_subs = valid_subcategories_for(pl, taxonomy)
        if pl == "uncertain":
            if sub and sub not in allowed_subs:
                errors.append(f"For 'uncertain', subcategory must be '{allowed_subs[0]}' or blank.")
        else:
            if sub not in allowed_subs:
                errors.append(f"For '{pl}', subcategory must be one of: {', '.join(allowed_subs)}.")

    if conf not in valid_conf:
        errors.append(f"Select a valid evidence_confidence ({', '.join(sorted(valid_conf))}).")

    if not rsn:
        errors.append("Provide an evidence-based reason observed in the anonymized text.")

    return errors


def load_source_and_decisions(source_csv_path: str, completed_csv_path: str) -> tuple[list[dict[str, str]], dict[str, dict[str, str]]]:
    """Load the 780 blind source records and overlay any previously saved human decisions."""
    with open(source_csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        cols = list(reader.fieldnames or [])
        leaked = sorted(FORBIDDEN_BLIND_COLS & set(cols))
        if leaked:
            raise ValueError(f"Blind-review integrity violated! Forbidden columns in source CSV: {leaked}")
        source_rows = [{k: ("" if v is None else str(v)) for k, v in r.items()} for r in reader]

    ids = [r["source_record_id"] for r in source_rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate source_record_id detected in source CSV!")

    saved_map: dict[str, dict[str, str]] = {}
    if os.path.exists(completed_csv_path):
        with open(completed_csv_path, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                rid = (r.get("source_record_id") or "").strip()
                if rid:
                    saved_map[rid] = {k: ("" if v is None else str(v)) for k, v in r.items()}

    # Merge strictly preserving ALL source rows and source order
    merged: list[dict[str, str]] = []
    for sr in source_rows:
        rid = sr["source_record_id"]
        row = {c: sr.get(c, "") for c in HUMAN_CSV_COLUMNS}
        if rid in saved_map:
            prev = saved_map[rid]
            for edit_col in ("reviewer_id", "primary_label", "subcategory", "reason", "evidence_confidence", "review_status"):
                row[edit_col] = prev.get(edit_col, row[edit_col])
            if not row["review_status"]:
                row["review_status"] = "pending"
        merged.append(row)

    decisions = {r["source_record_id"]: r for r in merged}
    return merged, decisions


def save_human_decisions_csv(rows: list[dict[str, str]], output_csv_path: str) -> str:
    """Atomically write all 780 rows (preserving source_record_id) to reviewer_a_annotation_completed.csv."""
    os.makedirs(os.path.dirname(output_csv_path), exist_ok=True)
    tmp_path = output_csv_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=HUMAN_CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            out_r = {c: r.get(c, "") for c in HUMAN_CSV_COLUMNS}
            if not out_r["review_status"]:
                out_r["review_status"] = "pending"
            writer.writerow(out_r)
    os.replace(tmp_path, output_csv_path)
    return output_csv_path


def append_human_audit_event(
    audit_log_path: str,
    source_record_id: str,
    reviewer_id: str,
    primary_label: str,
    subcategory: str,
    evidence_confidence: str,
    review_status: str,
    decision_mode: str,
    ai_suggested_label: str | None = None,
) -> None:
    """Append an explicit human-action event to a separate JSONL audit log."""
    os.makedirs(os.path.dirname(audit_log_path), exist_ok=True)
    event = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "actor": "HUMAN_REVIEWER",
        "source_record_id": source_record_id,
        "reviewer_id": reviewer_id,
        "primary_label": primary_label,
        "subcategory": subcategory,
        "evidence_confidence": evidence_confidence,
        "review_status": review_status,
        "decision_mode": decision_mode,
        "ai_suggested_label_shown": ai_suggested_label,
    }
    with open(audit_log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def export_human_decisions_xlsx(rows: list[dict[str, str]], taxonomy: dict[str, Any], output_xlsx_path: str) -> str:
    """Export human decisions to an Excel workbook preserving all 780 rows & summary formulas."""
    os.makedirs(os.path.dirname(output_xlsx_path), exist_ok=True)
    wb = Workbook()
    navy = PatternFill("solid", fgColor="1E293B")
    edit_hdr = PatternFill("solid", fgColor="1D4ED8")
    hdr_font = Font(bold=True, color="FFFFFF", size=10)
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws = wb.active
    ws.title = "Annotations"
    ws.append(HUMAN_CSV_COLUMNS)
    editable_start = HUMAN_CSV_COLUMNS.index("reviewer_id") + 1
    for ci, name in enumerate(HUMAN_CSV_COLUMNS, start=1):
        c = ws.cell(1, ci)
        c.fill = edit_hdr if ci >= editable_start else navy
        c.font = hdr_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(ci)].width = 64 if name == "text_anonymized" else (34 if name == "reason" else 20)

    for ri, r in enumerate(rows, start=2):
        for ci, name in enumerate(HUMAN_CSV_COLUMNS, start=1):
            cell = ws.cell(ri, ci, r.get(name, ""))
            cell.border = border
            cell.alignment = Alignment(wrap_text=(name in ("text_anonymized", "reason")), vertical="top")

    last_row = len(rows) + 1
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(HUMAN_CSV_COLUMNS))}{last_row}"

    ws_sum = wb.create_sheet("Progress_Summary")
    ws_sum.column_dimensions["A"].width = 34
    ws_sum.column_dimensions["B"].width = 16
    ws_sum.append(["Metric", "Count"])
    ws_sum.cell(1, 1).fill = navy
    ws_sum.cell(1, 2).fill = navy
    ws_sum.cell(1, 1).font = hdr_font
    ws_sum.cell(1, 2).font = hdr_font
    for lbl, formula in [
        ("Total Records", f"=COUNTA(Annotations!A2:A{last_row})"),
        ("Status: completed", f'=COUNTIF(Annotations!N2:N{last_row},"completed")'),
        ("Status: pending", f'=COUNTIF(Annotations!N2:N{last_row},"pending")'),
        ("Status: needs_adjudication", f'=COUNTIF(Annotations!N2:N{last_row},"needs_adjudication")'),
        ("Status: skipped_unclear", f'=COUNTIF(Annotations!N2:N{last_row},"skipped_unclear")'),
        ("Label: scam", f'=COUNTIF(Annotations!J2:J{last_row},"scam")'),
        ("Label: legitimate", f'=COUNTIF(Annotations!J2:J{last_row},"legitimate")'),
        ("Label: uncertain", f'=COUNTIF(Annotations!J2:J{last_row},"uncertain")'),
        ("Label: (blank)", f'=COUNTBLANK(Annotations!J2:J{last_row})'),
    ]:
        ri = ws_sum.max_row + 1
        ws_sum.cell(ri, 1, lbl).border = border
        ws_sum.cell(ri, 2, formula).border = border

    ws_tax = wb.create_sheet("Taxonomy")
    ws_tax.append(["taxonomy_version", taxonomy.get("schema_version", "phase5c_annotation_v1")])
    ws_tax.append(["scam_subcategories", " | ".join(taxonomy["scam_subcategories"])])
    ws_tax.append(["legitimate_categories", " | ".join(taxonomy["legitimate_categories"])])
    ws_tax.append(["uncertain_subcategories", " | ".join(taxonomy["uncertain_subcategories"])])

    tmp_path = output_xlsx_path + ".tmp"
    wb.save(tmp_path)
    os.replace(tmp_path, output_xlsx_path)
    return output_xlsx_path


def export_ai_suggestions_csv(rows: list[dict[str, str]], suggestions_map: dict[str, dict[str, Any]], output_csv_path: str) -> str:
    """Export all AI_SUGGESTION records to a strictly separate CSV (never mixed with human labels)."""
    os.makedirs(os.path.dirname(output_csv_path), exist_ok=True)
    tmp_path = output_csv_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=AI_CSV_COLUMNS)
        w.writeheader()
        for r in rows:
            rid = r["source_record_id"]
            s = suggestions_map[rid]
            w.writerow({
                "source_record_id": rid,
                "suggestion_source": "AI_SUGGESTION",
                "engine_type": s["engine_type"],
                "human_approved": "false",
                "suggested_primary_label": s["suggested_primary_label"],
                "suggested_subcategory": s["suggested_subcategory"],
                "confidence": s["confidence"],
                "matched_evidence_terms": " | ".join(s["matched_evidence_terms"]),
                "explanation": s["explanation"],
                "caveat": s["caveat"],
            })
    os.replace(tmp_path, output_csv_path)
    return output_csv_path


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()
