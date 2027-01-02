"""Data contracts, taxonomy loader, and strict error types (Task 12.4)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[3]
DEFAULT_TAXONOMY_PATH = (
    BACKEND_DIR
    / "datasets"
    / "processed"
    / "message_v3"
    / "category_dataset"
    / "taxonomy"
    / "scam_category_taxonomy_v2.json"
)
DEFAULT_REVIEW_CONFIDENCE_THRESHOLD = 0.60


class TaxonomyValidationError(ValueError):
    """Raised when taxonomy definitions or label values are invalid."""


class DatasetNotReadyError(RuntimeError):
    """Raised when training is refused because approved dataset gates failed."""


class LeakageDetectedError(RuntimeError):
    """Raised when duplicate, template-group, or sealed-benchmark leakage is found."""


@dataclass(frozen=True)
class TaxonomySpec:
    """Immutable view of the finalized scam category taxonomy."""

    schema_version: str
    training_classes: tuple[str, ...]
    scam_classes: tuple[str, ...]
    non_scam_classes: tuple[str, ...]
    review_only_states: tuple[str, ...]
    allowed_review_statuses: tuple[str, ...]
    source_path: Path

    @property
    def training_class_set(self) -> frozenset[str]:
        return frozenset(self.training_classes)

    @property
    def review_only_set(self) -> frozenset[str]:
        return frozenset(self.review_only_states)

    def validate_training_label(self, label: object) -> str:
        if not isinstance(label, str) or not label.strip():
            raise TaxonomyValidationError("Category label is empty or non-string.")
        cleaned = label.strip()
        if cleaned in self.review_only_set:
            raise TaxonomyValidationError(
                f"Label {cleaned!r} is a review-only state and MUST NOT be used for model training."
            )
        if cleaned not in self.training_class_set:
            raise TaxonomyValidationError(
                f"Unknown category label {cleaned!r} (expected one of {list(self.training_classes)})."
            )
        return cleaned


def load_taxonomy_spec(path: Path | None = None) -> TaxonomySpec:
    """Load and sanity-check the authoritative taxonomy JSON (defaults to v2)."""
    tax_path = Path(path) if path is not None else DEFAULT_TAXONOMY_PATH
    if not tax_path.is_file():
        raise TaxonomyValidationError(f"Taxonomy file not found: {tax_path}")
    raw = json.loads(tax_path.read_text(encoding="utf-8"))

    training = tuple(raw.get("training_classes", []))
    review_only = tuple(raw.get("review_only_states", []))
    scam = tuple(raw.get("scam_classes", []))
    non_scam = tuple(raw.get("non_scam_classes", []))
    statuses = tuple(raw.get("allowed_review_statuses", []))

    if not training or len(training) != len(set(training)):
        raise TaxonomyValidationError("Taxonomy training_classes must be non-empty and unique.")
    if set(training) & set(review_only):
        raise TaxonomyValidationError("review_only_states must NOT overlap training_classes.")
    if set(scam) | set(non_scam) != set(training):
        raise TaxonomyValidationError("scam_classes union non_scam_classes must equal training_classes.")

    return TaxonomySpec(
        schema_version=str(raw["schema_version"]),
        training_classes=training,
        scam_classes=scam,
        non_scam_classes=non_scam,
        review_only_states=review_only,
        allowed_review_statuses=statuses,
        source_path=tax_path,
    )


@dataclass(frozen=True)
class CategoryPredictionResult:
    """Validated output contract for multi-class scam message categorization."""

    predicted_category: str
    confidence: float | None
    category_probabilities: dict[str, float] | None
    taxonomy_version: str
    model_version: str
    requires_review: bool
    review_reasons: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.predicted_category:
            raise ValueError("predicted_category must be non-empty.")
        if self.confidence is not None:
            if not math.isfinite(self.confidence) or not (0.0 <= self.confidence <= 1.0):
                raise ValueError(f"confidence must be finite in [0, 1], got {self.confidence!r}.")
        if self.category_probabilities is not None:
            if not self.category_probabilities:
                raise ValueError("category_probabilities must be non-empty when provided.")
            for k, v in self.category_probabilities.items():
                if not isinstance(k, str) or not math.isfinite(v) or not (0.0 <= v <= 1.0):
                    raise ValueError(f"Invalid probability entry {k!r}: {v!r}")
            total = sum(self.category_probabilities.values())
            if not (0.98 <= total <= 1.02):
                raise ValueError(f"category_probabilities must sum to ~1.0, got {total:.4f}.")
        if not self.taxonomy_version or not self.model_version:
            raise ValueError("taxonomy_version and model_version must be non-empty.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "predicted_category": self.predicted_category,
            "confidence": round(self.confidence, 6) if self.confidence is not None else None,
            "category_probabilities": (
                {k: round(v, 6) for k, v in self.category_probabilities.items()}
                if self.category_probabilities is not None
                else None
            ),
            "taxonomy_version": self.taxonomy_version,
            "model_version": self.model_version,
            "requires_review": self.requires_review,
            "review_reasons": list(self.review_reasons),
        }
