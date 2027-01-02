"""Automated validation tests for Milestone 12 Task 12.3 taxonomy v2."""

from __future__ import annotations

import csv
import json
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent
V1_PATH = WORKSPACE / "taxonomy" / "scam_category_taxonomy_v1.json"
V2_PATH = WORKSPACE / "taxonomy" / "scam_category_taxonomy_v2.json"
EXAMPLES_PATH = WORKSPACE / "review" / "annotation_quality_examples_synthetic_v2.json"
QUEUE_PATH = WORKSPACE / "review" / "category_annotation_queue.csv"

EXPECTED_TRAINING = [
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


def _load_v2() -> dict:
    return json.loads(V2_PATH.read_text(encoding="utf-8"))


def test_unique_ids_and_exact_10_training_classes():
    v2 = _load_v2()
    ids = [c["id"] for c in v2["categories"]]
    assert len(ids) == len(set(ids)), "Duplicate category IDs!"
    assert v2["training_classes"] == EXPECTED_TRAINING
    assert len(v2["training_classes"]) == 10
    assert v2["review_only_states"] == ["UNCERTAIN"]
    assert "UNCERTAIN" not in v2["training_classes"]
    assert set(ids) == set(EXPECTED_TRAINING) | {"UNCERTAIN"}


def test_uncertain_excluded_from_training_flags():
    v2 = _load_v2()
    for c in v2["categories"]:
        if c["id"] == "UNCERTAIN":
            assert c["is_training_class"] is False
            assert c["group"] == "review_only"
        else:
            assert c["is_training_class"] is True


def test_every_category_complete_and_no_duplicate_definitions():
    v2 = _load_v2()
    required_list_fields = (
        "inclusion_criteria",
        "exclusion_criteria",
        "positive_examples",
        "negative_examples",
        "borderline_examples",
        "common_annotation_mistakes",
    )
    defs = []
    for c in v2["categories"]:
        assert isinstance(c["definition"], str) and len(c["definition"].strip()) >= 20
        defs.append(c["definition"].strip().lower())
        assert isinstance(c["required_evidence"], str) and len(c["required_evidence"].strip()) >= 15
        assert isinstance(c["distinction_from_similar_categories"], str) and len(c["distinction_from_similar_categories"].strip()) >= 15
        for fld in required_list_fields:
            assert isinstance(c[fld], list) and len(c[fld]) >= 1, f"{c['id']} missing {fld}"
    assert len(defs) == len(set(defs)), "Duplicate category definitions found!"


def test_precedence_rules_valid():
    v2 = _load_v2()
    scam_classes = v2["scam_classes"]
    prec = v2["multi_intent_policy"]["primary_precedence_order"]
    assert len(scam_classes) == 8
    assert len(prec) == len(set(prec)) == 8
    assert set(prec) == set(scam_classes)
    rank_by_id = {c["id"]: c["precedence_rank"] for c in v2["categories"]}
    for idx, cid in enumerate(prec, start=1):
        assert rank_by_id[cid] == idx
    for non_scam in ("PROMOTIONAL_SPAM", "LEGITIMATE", "UNCERTAIN"):
        assert rank_by_id[non_scam] is None
    assert len(v2["multi_intent_policy"]["canonical_worked_examples"]) == 4


def test_all_seven_boundary_pairs_present():
    v2 = _load_v2()
    rules = v2["category_boundary_rules"]
    assert len(rules) == 7
    pairs = {tuple(r["pair"]) for r in rules}
    expected_pairs = {
        ("OTP_VERIFICATION", "BANKING_FINANCIAL"),
        ("PAYMENT_UPI", "BANKING_FINANCIAL"),
        ("LOTTERY_PRIZE", "PROMOTIONAL_SPAM"),
        ("JOB_RECRUITMENT", "LEGITIMATE"),
        ("IMPERSONATION", "ACCOUNT_SUSPENSION"),
        ("PROMOTIONAL_SPAM", "LEGITIMATE"),
        ("OTHER_SCAM", "KNOWN_SCAM_CATEGORY"),
    }
    assert pairs == expected_pairs


def test_schema_compatibility_with_v1_and_queue():
    v1 = json.loads(V1_PATH.read_text(encoding="utf-8"))
    v2 = _load_v2()
    assert v2["training_classes"] == v1["training_classes"]
    assert v2["review_only_states"] == v1["review_only_states"]
    assert v2["allowed_review_statuses"] == v1["allowed_review_statuses"]
    assert v2["annotation_confidence_levels"] == v1["annotation_confidence_levels"]

    with QUEUE_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        rows = list(reader)
    for req_col in v2["pipeline_compatibility"]["compatible_with_queue_schema_columns"]:
        assert req_col in cols, f"Missing queue col: {req_col}"
    # Confirm zero automatic labels were applied to pending queue
    assert len(rows) == 7147
    assert all(r["primary_category"] == "" for r in rows)
    assert all(r["review_status"] == "pending" for r in rows)


def test_synthetic_examples_tagged_and_cover_all_classes():
    v2 = _load_v2()
    data = json.loads(EXAMPLES_PATH.read_text(encoding="utf-8"))
    assert data["is_synthetic"] is True
    assert data["illustrative_only"] is True
    assert data["never_use_for_training_or_eval"] is True

    valid_labels = set(v2["training_classes"]) | set(v2["review_only_states"])
    valid_conf = set(v2["annotation_confidence_levels"])
    seen_primary = set()
    seen_kinds = set()
    ids = set()

    for ex in data["examples"]:
        assert ex["example_id"] not in ids
        ids.add(ex["example_id"])
        assert ex["is_synthetic"] is True
        assert ex["illustrative_only"] is True
        assert ex["never_use_for_training_or_eval"] is True
        assert ex["primary_category"] in valid_labels
        assert ex["confidence"] in valid_conf
        assert ex["rationale"].strip()
        if ex["secondary_category"]:
            for sc in ex["secondary_category"].split(","):
                assert sc in valid_labels
        seen_primary.add(ex["primary_category"])
        seen_kinds.add(ex["kind"])

    assert seen_primary == valid_labels, f"Missing coverage: {valid_labels - seen_primary}"
    assert {"positive", "negative", "borderline", "multi_intent"}.issubset(seen_kinds)
