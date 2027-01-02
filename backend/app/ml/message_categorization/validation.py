"""Strict fail-closed dataset validation & leakage checks (Task 12.4)."""

from __future__ import annotations

import csv
import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from app.ml.message_categorization.contracts import (
    DatasetNotReadyError,
    LeakageDetectedError,
    TaxonomySpec,
    TaxonomyValidationError,
)
from app.ml.message_detection.normalize import normalize_message_text

REQUIRED_COLUMNS: tuple[str, ...] = (
    "record_id",
    "sanitized_message",
    "primary_category",
    "group_key",
    "is_synthetic",
    "review_status",
    "reviewer_id",
)

TRUTHY_STRINGS = frozenset({"true", "1", "yes", "y", "synthetic"})
FALSY_STRINGS = frozenset({"false", "0", "no", "n", "real"})


@dataclass
class ValidatedRecord:
    record_id: str
    text: str
    label: str
    group_key: str
    source_dataset: str
    reviewer_id: str


@dataclass
class ValidationReport:
    dataset_path: str
    taxonomy_version: str
    total_rows: int = 0
    valid_rows: int = 0
    class_counts: dict[str, int] = field(default_factory=dict)
    group_counts: dict[str, int] = field(default_factory=dict)
    exact_duplicate_count: int = 0
    synthetic_rows_found: int = 0
    uncertain_rows_found: int = 0
    unknown_label_rows_found: int = 0
    unreviewed_rows_found: int = 0
    empty_text_rows_found: int = 0
    missing_columns: list[str] = field(default_factory=list)
    underrepresented_classes: dict[str, int] = field(default_factory=dict)
    rejection_reasons: list[str] = field(default_factory=list)

    @property
    def is_ready(self) -> bool:
        return not self.rejection_reasons

    def to_dict(self) -> dict:
        return {
            "dataset_path": self.dataset_path,
            "taxonomy_version": self.taxonomy_version,
            "is_ready": self.is_ready,
            "total_rows": self.total_rows,
            "valid_rows": self.valid_rows,
            "class_counts": self.class_counts,
            "group_counts": self.group_counts,
            "exact_duplicate_count": self.exact_duplicate_count,
            "synthetic_rows_found": self.synthetic_rows_found,
            "uncertain_rows_found": self.uncertain_rows_found,
            "unknown_label_rows_found": self.unknown_label_rows_found,
            "unreviewed_rows_found": self.unreviewed_rows_found,
            "empty_text_rows_found": self.empty_text_rows_found,
            "missing_columns": self.missing_columns,
            "underrepresented_classes": self.underrepresented_classes,
            "rejection_reasons": self.rejection_reasons,
        }


def _norm_hash(text: str) -> str:
    return hashlib.sha256(normalize_message_text(text).lower().encode("utf-8")).hexdigest()


def _parse_is_synthetic(raw: object) -> bool | None:
    s = str(raw if raw is not None else "").strip().lower()
    if s in TRUTHY_STRINGS:
        return True
    if s in FALSY_STRINGS:
        return False
    return None


def check_split_leakage(
    train_records: Iterable[ValidatedRecord],
    val_records: Iterable[ValidatedRecord],
    test_records: Iterable[ValidatedRecord],
) -> None:
    """Assert zero template-group (group_key) and zero exact-text overlap across splits."""
    splits = {
        "train": list(train_records),
        "validation": list(val_records),
        "test": list(test_records),
    }
    group_sets = {name: {r.group_key for r in recs} for name, recs in splits.items()}
    hash_sets = {name: {_norm_hash(r.text) for r in recs} for name, recs in splits.items()}

    pairs = (("train", "validation"), ("train", "test"), ("validation", "test"))
    for a, b in pairs:
        grp_overlap = group_sets[a] & group_sets[b]
        if grp_overlap:
            raise LeakageDetectedError(
                f"Template-group leakage between {a} and {b}: {len(grp_overlap)} shared group_key(s)."
            )
        txt_overlap = hash_sets[a] & hash_sets[b]
        if txt_overlap:
            raise LeakageDetectedError(
                f"Exact-text leakage between {a} and {b}: {len(txt_overlap)} shared message(s)."
            )


def check_sealed_benchmark_overlap(
    records: Iterable[ValidatedRecord],
    sealed_csv_paths: dict[str, tuple[Path, str]],
) -> None:
    """Assert zero exact normalized overlap against sealed benchmarks (e.g. uci_test, canary_v1)."""
    rec_hashes = {_norm_hash(r.text) for r in records}
    for name, (path, text_col) in sealed_csv_paths.items():
        if not path.is_file():
            continue
        sealed_hashes: set[str] = set()
        with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
            for row in csv.DictReader(f):
                val = row.get(text_col, "")
                if val:
                    sealed_hashes.add(_norm_hash(val))
        overlap = rec_hashes & sealed_hashes
        if overlap:
            raise LeakageDetectedError(
                f"Sealed benchmark leakage detected against {name!r}: {len(overlap)} exact match(es)."
            )


def validate_approved_dataset(
    dataset_path: Path | None,
    taxonomy: TaxonomySpec,
    *,
    min_examples_per_class: int = 150,
    min_groups_per_class: int = 120,
    require_all_training_classes: bool = True,
    reject_duplicates: bool = True,
    sealed_benchmarks: dict[str, tuple[Path, str]] | None = None,
) -> tuple[list[ValidatedRecord], ValidationReport]:
    """Validate an explicitly approved human-annotated CSV for training.

    Fails closed by raising DatasetNotReadyError or LeakageDetectedError whenever
    any mandatory gate fails.
    """
    if dataset_path is None:
        report = ValidationReport(
            dataset_path="<none>",
            taxonomy_version=taxonomy.schema_version,
            rejection_reasons=[
                "No approved human-annotated dataset path was provided. "
                "Training refuses to use the unreviewed annotation queue or fabricated labels."
            ],
        )
        raise DatasetNotReadyError(report.rejection_reasons[0])

    path = Path(dataset_path)
    report = ValidationReport(
        dataset_path=str(path),
        taxonomy_version=taxonomy.schema_version,
    )
    if not path.is_file():
        report.rejection_reasons.append(f"Approved dataset file does not exist: {path}")
        raise DatasetNotReadyError(report.rejection_reasons[-1])

    with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        missing = [c for c in REQUIRED_COLUMNS if c not in fieldnames]
        if missing:
            report.missing_columns = missing
            report.rejection_reasons.append(f"Missing required column(s): {missing}")
            raise DatasetNotReadyError(report.rejection_reasons[-1])
        rows = list(reader)

    report.total_rows = len(rows)
    if not rows:
        report.rejection_reasons.append("Approved dataset file contains 0 rows.")
        raise DatasetNotReadyError(report.rejection_reasons[-1])

    seen_hashes: set[str] = set()
    class_counter: Counter[str] = Counter()
    class_groups: dict[str, set[str]] = defaultdict(set)
    valid_records: list[ValidatedRecord] = []

    for row in rows:
        raw_text = row.get("sanitized_message") or ""
        norm_text = normalize_message_text(raw_text)
        if not norm_text:
            report.empty_text_rows_found += 1
            continue

        status = (row.get("review_status") or "").strip().lower()
        reviewer = (row.get("reviewer_id") or "").strip()
        if status != "reviewed" or not reviewer:
            report.unreviewed_rows_found += 1
            continue

        is_synth = _parse_is_synthetic(row.get("is_synthetic"))
        if is_synth is not False:
            report.synthetic_rows_found += 1
            continue

        raw_label = (row.get("primary_category") or "").strip()
        if raw_label in taxonomy.review_only_set:
            report.uncertain_rows_found += 1
            continue
        try:
            label = taxonomy.validate_training_label(raw_label)
        except TaxonomyValidationError:
            report.unknown_label_rows_found += 1
            continue

        h = _norm_hash(norm_text)
        if h in seen_hashes:
            report.exact_duplicate_count += 1
            if reject_duplicates:
                continue
        seen_hashes.add(h)

        grp = (row.get("group_key") or "").strip()
        if not grp:
            grp = "grp_fallback_" + h[:12]

        class_counter[label] += 1
        class_groups[label].add(grp)
        valid_records.append(ValidatedRecord(
            record_id=(row.get("record_id") or "").strip(),
            text=norm_text,
            label=label,
            group_key=grp,
            source_dataset=(row.get("source_dataset") or "").strip(),
            reviewer_id=reviewer,
        ))

    report.valid_rows = len(valid_records)
    report.class_counts = dict(sorted(class_counter.items()))
    report.group_counts = {k: len(v) for k, v in sorted(class_groups.items())}

    # Fail-closed gate checks
    if report.synthetic_rows_found > 0:
        report.rejection_reasons.append(
            f"Rejected {report.synthetic_rows_found} synthetic or ambiguous is_synthetic row(s); "
            "synthetic data is prohibited in approved real training/evaluation datasets."
        )
    if report.uncertain_rows_found > 0:
        report.rejection_reasons.append(
            f"Rejected {report.uncertain_rows_found} UNCERTAIN review-only row(s); "
            "UNCERTAIN must never enter model training."
        )
    if report.unknown_label_rows_found > 0:
        report.rejection_reasons.append(
            f"Rejected {report.unknown_label_rows_found} unknown/invalid category label row(s)."
        )
    if report.unreviewed_rows_found > 0:
        report.rejection_reasons.append(
            f"Found {report.unreviewed_rows_found} unreviewed/missing-reviewer row(s) "
            "(review_status must be 'reviewed' with a non-empty reviewer_id)."
        )
    if report.empty_text_rows_found > 0:
        report.rejection_reasons.append(
            f"Found {report.empty_text_rows_found} empty message row(s)."
        )
    if reject_duplicates and report.exact_duplicate_count > 0:
        report.rejection_reasons.append(
            f"Found {report.exact_duplicate_count} exact duplicate message(s) in approved dataset."
        )

    expected_classes = taxonomy.training_classes if require_all_training_classes else tuple(class_counter.keys())
    for cls in expected_classes:
        cnt = class_counter.get(cls, 0)
        gcnt = len(class_groups.get(cls, set()))
        if cnt < min_examples_per_class or gcnt < min_groups_per_class:
            report.underrepresented_classes[cls] = cnt
    if report.underrepresented_classes:
        report.rejection_reasons.append(
            f"Insufficient class coverage (requires >= {min_examples_per_class} examples and "
            f">= {min_groups_per_class} template groups per class): {report.underrepresented_classes}"
        )

    if sealed_benchmarks and valid_records:
        check_sealed_benchmark_overlap(valid_records, sealed_benchmarks)

    if report.rejection_reasons:
        raise DatasetNotReadyError(" | ".join(report.rejection_reasons))

    return valid_records, report
