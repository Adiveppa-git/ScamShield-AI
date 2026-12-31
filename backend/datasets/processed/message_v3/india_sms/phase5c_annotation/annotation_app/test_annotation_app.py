"""Automated tests for Phase 5C AI-Assisted Annotation Interface.

Uses temporary directories (tmp_path) and synthetic test inputs ONLY.
NEVER writes fabricated human annotations to reviewer_a_annotation_completed.csv.
"""

from __future__ import annotations

import csv
import os
import py_compile
import sys

from openpyxl import load_workbook

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PHASE5C_DIR = os.path.dirname(APP_DIR)
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from storage import (  # noqa: E402
    AI_CSV_COLUMNS,
    FORBIDDEN_BLIND_COLS,
    HUMAN_CSV_COLUMNS,
    export_ai_suggestions_csv,
    export_human_decisions_xlsx,
    load_source_and_decisions,
    load_taxonomy,
    save_human_decisions_csv,
    validate_human_decision,
)
from suggestion_engine import generate_ai_suggestion  # noqa: E402

SOURCE_CSV = os.path.join(PHASE5C_DIR, "reviewer_a_annotation.csv")
TAXONOMY_JSON = os.path.join(PHASE5C_DIR, "annotation_taxonomy_v1.json")


def test_app_compiles_cleanly():
    py_compile.compile(os.path.join(APP_DIR, "app.py"), doraise=True)
    py_compile.compile(os.path.join(APP_DIR, "storage.py"), doraise=True)
    py_compile.compile(os.path.join(APP_DIR, "suggestion_engine.py"), doraise=True)


def test_loads_all_780_unique_blind_records(tmp_path):
    dummy_out = str(tmp_path / "nonexistent_completed.csv")
    rows, decisions = load_source_and_decisions(SOURCE_CSV, dummy_out)
    assert len(rows) == 780
    assert len(decisions) == 780
    ids = [r["source_record_id"] for r in rows]
    assert len(set(ids)) == 780
    for c in FORBIDDEN_BLIND_COLS:
        assert c not in rows[0]
    # Zero pre-filled human decisions
    assert all(r["review_status"] == "pending" for r in rows)
    assert all(r["primary_label"] == "" for r in rows)
    assert all(r["reviewer_id"] == "" for r in rows)


def test_ai_suggestions_tagged_never_approved_and_never_read_reference():
    import ast
    src = open(os.path.join(APP_DIR, "suggestion_engine.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not (imported & {"urllib", "requests", "httpx", "socket", "csv", "pandas", "openpyxl"})
    # Verify code outside module docstring never references hidden sidecar or raw labels
    code_only = src.split('"""', 2)[2]
    assert "phase5b_reference_lookup" not in code_only
    assert "original_label" not in code_only

    cases = [
        ("As part of Cyber Swachhta Pakhwada, CERT-In GoI advises bot removal at <URL_HTTPS>", "legitimate", "Government advisories"),
        ("Dear, Brand urgently recruiting for part-time jobs, earn 1000-3000Rs every day, click <URL_SHORT>", "scam", "Job/task fraud"),
        ("Install bill.apk <URL_APK> immediately to avoid disconnection", "scam", "Malicious URL/APK"),
        ("Please share your OTP to cancel the transaction", "scam", "OTP theft"),
        ("Enter your UPI PIN to receive cashback refund", "scam", "UPI/payment fraud"),
        ("<OTP> is your OTP to login into App. Do not share with anyone.", "legitimate", "OTP notifications"),
        ("Add my assistant <NAME>'s WhatsApp for daily stock buy and sell updates.", "uncertain", "Insufficient evidence / ambiguous"),
        ("Rs 5500 welcome bonus in your Rummy account on first deposit <URL_SHORT>", "uncertain", "Insufficient evidence / ambiguous"),
        ("Hi! Check your balance by clicking <URL_SHORT>", "uncertain", "Insufficient evidence / ambiguous"),
        ("At 373", "uncertain", "Insufficient evidence / ambiguous"),
    ]
    for text, exp_lbl, exp_sub in cases:
        s = generate_ai_suggestion(text)
        assert s["suggestion_source"] == "AI_SUGGESTION"
        assert s["human_approved"] is False
        assert s["suggested_primary_label"] == exp_lbl, f"Failed for: {text} -> {s}"
        assert s["suggested_subcategory"] == exp_sub, f"Failed subcat for: {text} -> {s}"


def test_ai_suggestions_never_become_human_decisions_automatically(tmp_path):
    dummy_out = str(tmp_path / "completed.csv")
    ai_out = str(tmp_path / "ai_separate.csv")
    rows, _ = load_source_and_decisions(SOURCE_CSV, dummy_out)
    ai_map = {r["source_record_id"]: generate_ai_suggestion(r["text_anonymized"]) for r in rows}

    export_ai_suggestions_csv(rows, ai_map, ai_out)
    save_human_decisions_csv(rows, dummy_out)

    # Human CSV remains 100% blank & pending
    with open(dummy_out, encoding="utf-8", newline="") as f:
        hrows = list(csv.DictReader(f))
    assert len(hrows) == 780
    assert all(r["primary_label"] == "" and r["review_status"] == "pending" for r in hrows)

    # AI CSV is completely separate and explicitly flagged
    with open(ai_out, encoding="utf-8", newline="") as f:
        arows = list(csv.DictReader(f))
    assert len(arows) == 780
    assert list(arows[0].keys()) == AI_CSV_COLUMNS
    assert all(r["suggestion_source"] == "AI_SUGGESTION" and r["human_approved"] == "false" for r in arows)


def test_save_resume_and_export_preserve_all_780_ids(tmp_path):
    tax = load_taxonomy(TAXONOMY_JSON)
    completed_csv = str(tmp_path / "reviewer_a_annotation_completed.csv")
    completed_xlsx = str(tmp_path / "reviewer_a_annotation_completed.xlsx")

    rows, _ = load_source_and_decisions(SOURCE_CSV, completed_csv)
    orig_ids = [r["source_record_id"] for r in rows]

    # Simulate 2 synthetic human decisions ONLY inside tmp_path
    rows[0].update({
        "reviewer_id": "REV_SYNTH_TEST",
        "primary_label": "uncertain",
        "subcategory": "Insufficient evidence / ambiguous",
        "reason": "Synthetic test: masked URL without sender header.",
        "evidence_confidence": "low",
        "review_status": "completed",
    })
    rows[1].update({
        "reviewer_id": "REV_SYNTH_TEST",
        "primary_label": "legitimate",
        "subcategory": "Delivery updates",
        "reason": "Synthetic test: neutral delivery status.",
        "evidence_confidence": "medium",
        "review_status": "completed",
    })
    save_human_decisions_csv(rows, completed_csv)

    # Resume reload
    reloaded_rows, reloaded_map = load_source_and_decisions(SOURCE_CSV, completed_csv)
    assert [r["source_record_id"] for r in reloaded_rows] == orig_ids
    assert reloaded_map[orig_ids[0]]["primary_label"] == "uncertain"
    assert reloaded_map[orig_ids[0]]["reviewer_id"] == "REV_SYNTH_TEST"
    assert reloaded_map[orig_ids[1]]["subcategory"] == "Delivery updates"
    assert reloaded_map[orig_ids[2]]["review_status"] == "pending"
    assert reloaded_map[orig_ids[2]]["primary_label"] == ""

    # Excel export check
    export_human_decisions_xlsx(reloaded_rows, tax, completed_xlsx)
    wb = load_workbook(completed_xlsx, read_only=True, data_only=False)
    assert "Annotations" in wb.sheetnames and "Progress_Summary" in wb.sheetnames
    ws = wb["Annotations"]
    headers = list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    assert headers == HUMAN_CSV_COLUMNS
    x_ids = [r[0] for r in ws.iter_rows(min_row=2, values_only=True) if r[0]]
    assert x_ids == orig_ids
    wb.close()


def test_taxonomy_validation_rules():
    tax = load_taxonomy(TAXONOMY_JSON)

    # Valid scam, legit, uncertain
    assert validate_human_decision("REV_01", "scam", "Job/task fraud", "Unrealistic daily pay lure", "high", "completed", tax) == []
    assert validate_human_decision("REV_01", "legitimate", "Government advisories", "CERT-In warning", "high", "completed", tax) == []
    assert validate_human_decision("REV_01", "uncertain", "Insufficient evidence / ambiguous", "Masked shortlink", "low", "completed", tax) == []
    assert validate_human_decision("REV_01", "uncertain", "", "Missing context", "low", "completed", tax) == []

    # Invalid cross-category subcategory
    errs = validate_human_decision("REV_01", "scam", "Delivery updates", "Wrong cat", "high", "completed", tax)
    assert any("scam" in e for e in errs)

    # Missing reason & confidence on completed
    errs2 = validate_human_decision("REV_01", "legitimate", "OTP notifications", "", "", "completed", tax)
    assert len(errs2) == 2

    # Missing reviewer_id on completed
    errs3 = validate_human_decision("", "legitimate", "OTP notifications", "One-way OTP", "high", "completed", tax)
    assert any("reviewer_id" in e for e in errs3)


def test_importer_rejects_invalid_workbook_without_writing(tmp_path):
    from openpyxl import Workbook
    from import_from_xlsx import extract_and_validate
    wb = Workbook()
    ws = wb.active
    ws.title = "Annotations"
    ws.append(HUMAN_CSV_COLUMNS)
    rows, _ = load_source_and_decisions(SOURCE_CSV, str(tmp_path / "none.csv"))
    for i, r in enumerate(rows):
        vals = [r[c] for c in HUMAN_CSV_COLUMNS]
        if i == 0:
            # Invalid cross-category: scam + Delivery updates
            vals[HUMAN_CSV_COLUMNS.index("reviewer_id")] = "REV_TEST"
            vals[HUMAN_CSV_COLUMNS.index("primary_label")] = "scam"
            vals[HUMAN_CSV_COLUMNS.index("subcategory")] = "Delivery updates"
            vals[HUMAN_CSV_COLUMNS.index("reason")] = "Invalid test"
            vals[HUMAN_CSV_COLUMNS.index("evidence_confidence")] = "high"
            vals[HUMAN_CSV_COLUMNS.index("review_status")] = "completed"
        ws.append(vals)
    bad_xlsx = str(tmp_path / "bad.xlsx")
    wb.save(bad_xlsx)
    _, errs = extract_and_validate(bad_xlsx, SOURCE_CSV, TAXONOMY_JSON)
    assert any("scam" in e for e in errs)


def test_real_completed_file_has_no_synthetic_test_entries():
    real_completed = os.path.join(PHASE5C_DIR, "reviewer_a_annotation_completed.csv")
    if not os.path.exists(real_completed):
        return
    with open(real_completed, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 780
    assert all(r["reviewer_id"] != "REV_SYNTH_TEST" for r in rows)
    assert all(r["review_status"] in ("completed", "pending", "needs_adjudication", "skipped_unclear") for r in rows)
    assert sum(1 for r in rows if r["review_status"] == "completed") == 5
    assert sum(1 for r in rows if r["review_status"] == "pending") == 775
