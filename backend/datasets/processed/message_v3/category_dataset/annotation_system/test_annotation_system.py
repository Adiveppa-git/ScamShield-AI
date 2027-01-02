"""Automated tests for Milestone 13 Task 13.1 Human Annotation Management System.

Uses isolated temporary directories (`tmp_path`) exclusively. Never writes to
production state, original queue CSV, taxonomy files, ML models, `.env`, or MongoDB.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

SYS_DIR = Path(__file__).resolve().parent
if str(SYS_DIR) not in sys.path:
    sys.path.insert(0, str(SYS_DIR))

from storage import (  # noqa: E402
    AnnotationError,
    AnnotationStore,
    AuthorizationError,
    DuplicateSubmissionError,
    ExportRefusedError,
    ReviewerIndependenceError,
    STATUS_ADJUDICATION_REQUIRED,
    STATUS_APPROVED,
    STATUS_DISAGREED,
    STATUS_PENDING,
    STATUS_REVIEWED_ONCE,
    STATUS_UNCERTAIN,
    compute_cohens_kappa,
    make_credential_record,
)
from app.ml.message_categorization.contracts import TaxonomyValidationError  # noqa: E402


def _make_creds() -> list[dict[str, str]]:
    return [
        make_credential_record("REVIEWER_A", "REV_ALPHA", "passA!123", "saltA"),
        make_credential_record("REVIEWER_B", "REV_BETA", "passB!123", "saltB"),
        make_credential_record("REVIEWER_B", "REV_ALPHA", "passA!123", "saltA2"),  # tests same-ID independence block
        make_credential_record("ADJUDICATOR", "REV_ADJ", "passAdj!123", "saltAdj"),
    ]


def _write_queue(path: Path, rows: list[dict[str, str]]) -> Path:
    cols = [
        "record_id",
        "sanitized_message",
        "source_dataset",
        "language_tag",
        "group_key",
        "is_synthetic",
        "legacy_binary_label_ref",
        "legacy_phase5c_label",
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return path


def _sample_store(tmp_path: Path, n_rows: int = 4, *, include_synthetic: bool = False) -> AnnotationStore:
    rows = []
    for i in range(1, n_rows + 1):
        rows.append({
            "record_id": f"rec_{i:04d}",
            "sanitized_message": f"Sample sanitized message {i} with email alice{i}@example.com and phone 987654321{i % 10}",
            "source_dataset": "unit_fixture",
            "language_tag": "en",
            "group_key": f"grp_{i:04d}",
            "is_synthetic": "false",
            "legacy_binary_label_ref": "spam",
            "legacy_phase5c_label": "scam",
        })
    if include_synthetic:
        rows.append({
            "record_id": "rec_synth",
            "sanitized_message": "Synthetic row must be excluded.",
            "source_dataset": "synth_fixture",
            "language_tag": "en",
            "group_key": "grp_synth",
            "is_synthetic": "true",
            "legacy_binary_label_ref": "spam",
            "legacy_phase5c_label": "",
        })
    q = _write_queue(tmp_path / "queue.csv", rows)
    return AnnotationStore(queue_path=q, state_dir=tmp_path / "state", credentials=_make_creds())


def test_app_compiles_cleanly():
    src = (SYS_DIR / "app.py").read_text(encoding="utf-8")
    compile(src, "app.py", "exec")
    # Zero hardcoded passwords in app.py
    assert "passA!123" not in src
    assert "passB!123" not in src


def test_authorization_and_synthetic_exclusion(tmp_path: Path):
    store = _sample_store(tmp_path, n_rows=2, include_synthetic=True)
    with pytest.raises(AuthorizationError):
        store.authenticate_reviewer("REVIEWER_A", "REV_ALPHA", "wrong_pass")
    sa = store.authenticate_reviewer("REVIEWER_A", "REV_ALPHA", "passA!123")
    # Synthetic record must NOT appear in metrics/queue
    assert store.compute_quality_metrics()["total_queue_records"] == 2
    assert store.get_next_record(sa)["record_id"] == "rec_0001"


def test_blind_reviewer_isolation_and_pii_masking(tmp_path: Path):
    store = _sample_store(tmp_path, n_rows=5)
    sa = store.authenticate_reviewer("REVIEWER_A", "REV_ALPHA", "passA!123")
    sb = store.authenticate_reviewer("REVIEWER_B", "REV_BETA", "passB!123")

    view_a = store.get_next_record(sa)
    assert view_a is not None
    # Legacy labels & guesses strictly stripped
    for forbidden in ("legacy_binary_label_ref", "legacy_phase5c_label", "primary_category", "slot_b_decision"):
        assert forbidden not in view_a
    # Defense-in-depth PII mask scrubbed raw email & 10-digit phone
    assert "alice1@example.com" not in view_a["sanitized_message"]
    assert "9876543211" not in view_a["sanitized_message"]
    assert "<EMAIL>" in view_a["sanitized_message"]
    assert "<PHONE>" in view_a["sanitized_message"]

    # Reviewer A submits; Reviewer B view must NOT expose Reviewer A decision or identity
    store.submit_review(
        sa,
        view_a["record_id"],
        primary_category="OTP_VERIFICATION",
        confidence="high",
        evidence_reason="Requests OTP code.",
    )
    view_b = store.get_next_record(sb)
    assert view_b is not None
    assert "REV_ALPHA" not in json.dumps(view_b)
    assert "OTP_VERIFICATION" not in json.dumps(view_b)


def test_independence_and_duplicate_submission_prevention(tmp_path: Path):
    store = _sample_store(tmp_path, n_rows=2)
    sa = store.authenticate_reviewer("REVIEWER_A", "REV_ALPHA", "passA!123")
    sb_same_id = store.authenticate_reviewer("REVIEWER_B", "REV_ALPHA", "passA!123")

    st = store.submit_review(
        sa, "rec_0001", primary_category="PAYMENT_UPI", confidence="high", evidence_reason="UPI collect lure."
    )
    assert st == STATUS_REVIEWED_ONCE

    with pytest.raises(DuplicateSubmissionError):
        store.submit_review(
            sa, "rec_0001", primary_category="PAYMENT_UPI", confidence="high", evidence_reason="Again."
        )

    with pytest.raises(ReviewerIndependenceError):
        store.submit_review(
            sb_same_id, "rec_0001", primary_category="PAYMENT_UPI", confidence="high", evidence_reason="Same person."
        )


def test_category_validation_status_machine_and_audit_history(tmp_path: Path):
    store = _sample_store(tmp_path, n_rows=4)
    sa = store.authenticate_reviewer("REVIEWER_A", "REV_ALPHA", "passA!123")
    sb = store.authenticate_reviewer("REVIEWER_B", "REV_BETA", "passB!123")
    adj = store.authenticate_reviewer("ADJUDICATOR", "REV_ADJ", "passAdj!123")

    # Invalid category rejected
    with pytest.raises(TaxonomyValidationError):
        store.submit_review(sa, "rec_0001", primary_category="FAKE_CAT", confidence="high", evidence_reason="Bad.")
    # Missing reason rejected
    with pytest.raises(AnnotationError):
        store.submit_review(sa, "rec_0001", primary_category="LEGITIMATE", confidence="high", evidence_reason=" ")

    # Agreed valid category -> APPROVED
    store.submit_review(sa, "rec_0001", primary_category="LOTTERY_PRIZE", confidence="high", evidence_reason="Prize lure.")
    assert store.get_record_status("rec_0001") == STATUS_REVIEWED_ONCE
    st1 = store.submit_review(sb, "rec_0001", primary_category="LOTTERY_PRIZE", confidence="high", evidence_reason="Lucky draw.")
    assert st1 == STATUS_APPROVED

    # Both UNCERTAIN -> UNCERTAIN (never APPROVED)
    store.submit_review(sa, "rec_0002", primary_category="UNCERTAIN", confidence="low", evidence_reason="Ambiguous.")
    st2 = store.submit_review(sb, "rec_0002", primary_category="UNCERTAIN", confidence="low", evidence_reason="Missing context.")
    assert st2 == STATUS_UNCERTAIN

    # Disagreement -> DISAGREED -> adjudicated -> APPROVED
    store.submit_review(sa, "rec_0003", primary_category="IMPERSONATION", confidence="medium", evidence_reason="Authority cue.")
    st3 = store.submit_review(sb, "rec_0003", primary_category="ACCOUNT_SUSPENSION", confidence="medium", evidence_reason="Block threat.")
    assert st3 == STATUS_DISAGREED
    adj_view = store.get_next_record(adj)
    assert adj_view["record_id"] == "rec_0003"
    assert "REV_ALPHA" not in json.dumps(adj_view)
    assert "REV_BETA" not in json.dumps(adj_view)
    st3_adj = store.submit_adjudication(
        adj, "rec_0003", primary_category="ACCOUNT_SUSPENSION", confidence="high", evidence_reason="Precedence rank 3."
    )
    assert st3_adj == STATUS_APPROVED

    # Flag for adjudication -> ADJUDICATION_REQUIRED
    st4 = store.submit_review(sa, "rec_0004", action="flag_adjudication", evidence_reason="Needs escalation.")
    assert st4 == STATUS_ADJUDICATION_REQUIRED

    # Audit log records metadata ONLY — zero raw message text & zero plaintext reviewer IDs
    audit_text = store.audit_log_file.read_text(encoding="utf-8")
    assert "Sample sanitized message" not in audit_text
    assert "REV_ALPHA" not in audit_text
    assert "REV_BETA" not in audit_text
    assert "REVIEW_SUBMITTED" in audit_text
    assert "ADJUDICATED" in audit_text


def test_kappa_calculation_and_suppression_below_pilot(tmp_path: Path):
    # Hand-verified kappa: 10 items, A=[x]*5+[y]*5, B=[x]*4+[y]*1+[x]*1+[y]*4 -> po=0.8, pe=0.5, k=0.6
    a = ["X"] * 5 + ["Y"] * 5
    b = ["X"] * 4 + ["Y"] + ["X"] + ["Y"] * 4
    assert compute_cohens_kappa(a, b) == pytest.approx(0.6)

    # Below 50 overlap -> MUST suppress kappa (None / INSUFFICIENT_OVERLAP)
    store = _sample_store(tmp_path, n_rows=3)
    sa = store.authenticate_reviewer("REVIEWER_A", "REV_ALPHA", "passA!123")
    sb = store.authenticate_reviewer("REVIEWER_B", "REV_BETA", "passB!123")
    store.submit_review(sa, "rec_0001", primary_category="LEGITIMATE", confidence="high", evidence_reason="Chat.")
    store.submit_review(sb, "rec_0001", primary_category="LEGITIMATE", confidence="high", evidence_reason="Chat.")
    m = store.compute_quality_metrics()
    assert m["dual_reviewed_overlap_count"] == 1
    assert m["cohens_kappa"] is None
    assert m["cohens_kappa_status"] == "INSUFFICIENT_OVERLAP"
    assert m["pilot_target_met"] is False


def test_export_refused_on_pending_and_insufficient_data(tmp_path: Path):
    store = _sample_store(tmp_path, n_rows=2)
    out = tmp_path / "final" / "category_training_dataset.csv"
    with pytest.raises(ExportRefusedError):
        store.export_training_dataset(output_path=out)
    assert not out.exists()


def test_export_succeeds_only_when_all_gates_pass(tmp_path: Path):
    # Create 60 distinct approved records across 2 classes (30/class, perfect agreement -> kappa = 1.0)
    rows = []
    for i in range(1, 61):
        rows.append({
            "record_id": f"ex_{i:04d}",
            "sanitized_message": f"Distinct approved message token_{i} alpha_{i} beta_{i}.",
            "source_dataset": "unit_fixture",
            "language_tag": "en",
            "group_key": f"grp_{i:04d}",
            "is_synthetic": "false",
            "legacy_binary_label_ref": "spam",
            "legacy_phase5c_label": "",
        })
    q = _write_queue(tmp_path / "queue60.csv", rows)
    store = AnnotationStore(queue_path=q, state_dir=tmp_path / "state60", credentials=_make_creds())
    sa = store.authenticate_reviewer("REVIEWER_A", "REV_ALPHA", "passA!123")
    sb = store.authenticate_reviewer("REVIEWER_B", "REV_BETA", "passB!123")

    for i in range(1, 61):
        cat = "OTP_VERIFICATION" if i <= 30 else "PAYMENT_UPI"
        store.submit_review(sa, f"ex_{i:04d}", primary_category=cat, confidence="high", evidence_reason="Clear cue.")
        store.submit_review(sb, f"ex_{i:04d}", primary_category=cat, confidence="high", evidence_reason="Clear cue.")

    m = store.compute_quality_metrics()
    assert m["dual_reviewed_overlap_count"] == 60
    assert m["pilot_target_met"] is True
    assert m["cohens_kappa"] == pytest.approx(1.0)

    out = tmp_path / "final" / "category_training_dataset.csv"
    res = store.export_training_dataset(
        output_path=out,
        min_examples_per_class=20,
        min_groups_per_class=20,
        min_release_overlap=50,
        min_kappa=0.85,
        require_all_training_classes=False,
        sealed_benchmarks={},
    )
    assert res["status"] == "EXPORTED"
    assert res["exported_rows"] == 60
    assert out.is_file()


def test_real_queue_loads_7147_pending_readonly_without_export(tmp_path: Path):
    store = AnnotationStore(state_dir=tmp_path / "isolated_real_state", credentials=_make_creds())
    m = store.compute_quality_metrics()
    assert m["total_queue_records"] == 7147
    assert m["status_counts"][STATUS_PENDING] == 7147
    assert m["cohens_kappa"] is None
    out = tmp_path / "should_not_exist.csv"
    with pytest.raises(ExportRefusedError):
        store.export_training_dataset(output_path=out)
    assert not out.exists()
