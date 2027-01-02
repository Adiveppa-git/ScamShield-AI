"""Automated tests for Milestone 12 Task 12.2 category dataset workspace."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent
sys.path.insert(0, str(WORKSPACE))

import prepare_category_dataset as pcd  # noqa: E402


def test_taxonomy_structure_and_rules():
    tax = json.loads((WORKSPACE / "taxonomy" / "scam_category_taxonomy_v1.json").read_text(encoding="utf-8"))
    expected_training = [
        "OTP_VERIFICATION",
        "PAYMENT_UPI",
        "LOTTERY_PRIZE",
        "JOB_RECRUITMENT",
        "BANKING_FINANCIAL",
        "IMPERSONATION",
        "ACCOUNT_SUSPENSION",
        "OTHER_SCAM",
        "PROMOTIONAL_SPAM",
        "LEGITIMATE",
    ]
    assert tax["training_classes"] == expected_training
    assert tax["review_only_states"] == ["UNCERTAIN"]
    assert "UNCERTAIN" not in tax["training_classes"]
    assert set(tax["allowed_review_statuses"]) == {"pending", "reviewed", "disagreement", "quarantined"}
    cat_ids = {c["id"] for c in tax["categories"]}
    assert cat_ids == set(expected_training) | {"UNCERTAIN"}
    for c in tax["categories"]:
        assert c["description"]
        assert c["inclusion_criteria"]
        assert c["exclusion_criteria"]
        assert c["positive_examples"]
        assert c["counterexamples"]
        if c["id"] == "UNCERTAIN":
            assert c["is_training_class"] is False
        else:
            assert c["is_training_class"] is True


def test_pii_masking_unit():
    sample = (
        "Dear Rahul Verma, send Rs 500 to fake.user@okaxis or email test.person@example.com, "
        "call +91 9876543210 or 07912345678, OTP is 482910, card 4111-2222-3333-4444, "
        "PAN ABCDE1234F, Aadhaar 2345 6789 0123, visit https://bit.ly/abc or http://evil.example/app.apk"
    )
    sanitized, counts = pcd.mask_pii(sample)
    assert "fake.user@okaxis" not in sanitized
    assert "test.person@example.com" not in sanitized
    assert "9876543210" not in sanitized
    assert "07912345678" not in sanitized
    assert "482910" not in sanitized
    assert "4111-2222-3333-4444" not in sanitized
    assert "ABCDE1234F" not in sanitized
    assert "2345 6789 0123" not in sanitized
    assert "https://bit.ly/abc" not in sanitized
    assert "app.apk" not in sanitized
    assert "<UPI_ID>" in sanitized
    assert "<EMAIL>" in sanitized
    assert "<PHONE>" in sanitized
    assert "<OTP>" in sanitized
    assert "<CARD>" in sanitized
    assert "<GOV_ID>" in sanitized
    assert "<URL_SHORT>" in sanitized
    assert "<URL_APK>" in sanitized
    assert "<NAME>" in sanitized
    assert pcd.audit_residual_pii(sanitized) == {}
    assert sum(counts.values()) >= 9


def test_pii_preserves_generic_salutation():
    san, _ = pcd.mask_pii("Dear Customer, your OTP is 123456. Do not share.")
    assert "Dear Customer," in san
    assert "123456" not in san
    assert "<OTP>" in san


def test_normalization_and_usability():
    norm, _ = pcd.normalize_text("  Hello\r\n\tworld  ")
    assert norm == "Hello world"
    assert pcd.assess_usability("<Media omitted>") == (False, "whatsapp_artifact")
    assert pcd.assess_usability("?This message was deleted.") == (False, "whatsapp_artifact")
    assert pcd.assess_usability("null") == (False, "empty_or_null")
    assert pcd.assess_usability("...") == (False, "punctuation_only")
    assert pcd.assess_usability("Valid security message here.") == (True, "ok")


def test_near_duplicate_clustering():
    texts = [
        "Urgent prize draw call <PHONE> to claim INR 5000 cash reward today",
        "Urgent prize draw call <PHONE> to claim INR 9000 cash reward today",
        "Hey are we still meeting at the coffee shop around five tonight?",
    ]
    gks, tmpl_g, pairs = pcd.cluster_near_duplicates(texts, threshold=0.80)
    assert gks[0] == gks[1]
    assert gks[0] != gks[2]
    assert tmpl_g == 1 or pairs >= 1


def test_deduplicated_output_has_no_exact_dups_no_sealed_overlap_no_residual_pii():
    dedup_path = WORKSPACE / "intermediate" / "deduplicated_messages.csv"
    assert dedup_path.exists()
    with dedup_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) > 0
    hashes = [r["exact_hash_sanitized"] for r in rows]
    assert len(hashes) == len(set(hashes)), "Exact duplicates found in deduplicated_messages.csv!"
    assert all(r["sealed_eval_overlap"] == "none" for r in rows)
    assert all(r["is_synthetic"] == "false" for r in rows)
    assert all(r["source_dataset"] != "message_modern_canary_v1" for r in rows)
    assert all(r["source_dataset"] != "uci_sms_test" for r in rows)
    assert all(r["group_key"].startswith("grp_") for r in rows)
    assert all(r["source_file_sha256"] for r in rows)
    # Zero residual raw PII checks
    for r in rows:
        assert pcd.audit_residual_pii(r["sanitized_message"]) == {}, f"Residual PII in {r['record_id']}"


def test_annotation_queue_conformance_and_no_auto_category_labels():
    tax = json.loads((WORKSPACE / "taxonomy" / "scam_category_taxonomy_v1.json").read_text(encoding="utf-8"))
    allowed_statuses = set(tax["allowed_review_statuses"])
    qpath = WORKSPACE / "review" / "category_annotation_queue.csv"
    assert qpath.exists()
    with qpath.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    ids = [r["record_id"] for r in rows]
    assert len(ids) == len(set(ids))
    for r in rows:
        assert r["review_status"] in allowed_statuses
        assert r["primary_category"] == "", "No auto-assigned category labels allowed!"
        assert r["is_synthetic"] == "false"
    # Final training dataset MUST NOT be prematurely fabricated
    assert not (WORKSPACE / "final" / "category_training_dataset.csv").exists()
