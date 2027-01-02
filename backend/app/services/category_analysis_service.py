"""Optional, isolated multi-class scam category analysis service (Milestone 12 Task 12.7).

Safety guarantees:
  - Never alters Message V1/V2 binary prediction, confidence, probabilities, or risk score.
  - Never infers or guesses a category from binary Scam/Legitimate labels or keywords.
  - Never fabricates category predictions or probabilities when no trained model exists.
  - Never logs raw message text or personal information.
  - Never writes to MongoDB or modifies model artifacts.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib

from app.ml.message_categorization.classifier import (
    CategoryModelBundle,
    validate_taxonomy_classes_match,
)
from app.ml.message_categorization.contracts import (
    BACKEND_DIR,
    DEFAULT_TAXONOMY_PATH,
    TaxonomySpec,
    TaxonomyValidationError,
    load_taxonomy_spec,
)

logger = logging.getLogger("scamshield_ai.category_analysis")

DEFAULT_CATEGORY_MODEL_PATH = (
    BACKEND_DIR
    / "app"
    / "ml"
    / "saved_models"
    / "message_categorization"
    / "message_category_model_cat_v1.joblib"
)

STATUS_MODEL_NOT_AVAILABLE = "MODEL_NOT_AVAILABLE"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_COMPLETED = "COMPLETED"
STATUS_ERROR = "CATEGORY_ANALYSIS_ERROR"

_BUNDLE_LOCK = threading.Lock()


@dataclass(frozen=True)
class CategoryAnalysisOutcome:
    """Backward-compatible payload attached under `DetectionResponse.category_analysis`."""

    status: str
    predicted_category: str | None
    confidence: float | None
    category_probabilities: dict[str, float] | None
    taxonomy_version: str | None
    model_version: str | None
    requires_review: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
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
            "reason": self.reason,
        }


def _safe_taxonomy_version(taxonomy_path: Path | None) -> tuple[TaxonomySpec | None, str | None]:
    try:
        spec = load_taxonomy_spec(taxonomy_path)
        return spec, spec.schema_version
    except (TaxonomyValidationError, OSError, ValueError, KeyError) as exc:
        logger.warning("Category taxonomy unavailable (%s).", type(exc).__name__)
        return None, None


def _unavailable_outcome(taxonomy_version: str | None, reason: str) -> CategoryAnalysisOutcome:
    return CategoryAnalysisOutcome(
        status=STATUS_MODEL_NOT_AVAILABLE,
        predicted_category=None,
        confidence=None,
        category_probabilities=None,
        taxonomy_version=taxonomy_version,
        model_version=None,
        requires_review=True,
        reason=reason,
    )


def _error_outcome(
    taxonomy_version: str | None,
    model_version: str | None,
    reason: str,
) -> CategoryAnalysisOutcome:
    return CategoryAnalysisOutcome(
        status=STATUS_ERROR,
        predicted_category=None,
        confidence=None,
        category_probabilities=None,
        taxonomy_version=taxonomy_version,
        model_version=model_version,
        requires_review=True,
        reason=reason,
    )


def load_category_model_bundle(
    model_path: Path | None = None,
    taxonomy_path: Path | None = None,
) -> tuple[CategoryModelBundle | None, CategoryAnalysisOutcome | None]:
    """Load and validate an optional CategoryModelBundle without raising to callers."""
    spec, tax_ver = _safe_taxonomy_version(taxonomy_path)
    if spec is None:
        return None, _error_outcome(None, None, "Active category taxonomy could not be loaded.")

    target = Path(model_path) if model_path is not None else DEFAULT_CATEGORY_MODEL_PATH
    if not target.is_file():
        return None, _unavailable_outcome(
            tax_ver,
            "No trained multi-class scam category model artifact is currently available.",
        )

    try:
        bundle = joblib.load(target)
    except Exception as exc:
        logger.warning("Failed to deserialize category model artifact (%s).", type(exc).__name__)
        return None, _error_outcome(
            tax_ver,
            None,
            "Category model artifact could not be loaded safely.",
        )

    if not isinstance(bundle, CategoryModelBundle):
        logger.warning("Loaded category artifact has invalid type (%s).", type(bundle).__name__)
        return None, _error_outcome(
            tax_ver,
            None,
            "Category model artifact is invalid or incompatible.",
        )

    try:
        validate_taxonomy_classes_match(bundle, spec)
    except ValueError as exc:
        logger.warning("Category model taxonomy mismatch (%s).", type(exc).__name__)
        return None, _error_outcome(
            tax_ver,
            bundle.model_version,
            "Category model taxonomy version or class list does not match the active taxonomy.",
        )

    return bundle, None


def analyze_message_category(
    text: str,
    *,
    bundle: CategoryModelBundle | None = None,
    model_path: Path | None = None,
    taxonomy_path: Path | None = None,
    confidence_threshold: float | None = None,
) -> dict[str, Any]:
    """Run optional multi-class category analysis and return a safe contract dict.

    Never throws into callers, never logs raw message content, and never guesses
    a category when the model is absent, invalid, mismatched, or fails.
    """
    spec, tax_ver = _safe_taxonomy_version(taxonomy_path)
    if spec is None:
        return _error_outcome(None, None, "Active category taxonomy could not be loaded.").to_dict()

    active_bundle = bundle
    if active_bundle is None:
        loaded, failure = load_category_model_bundle(
            model_path=model_path,
            taxonomy_path=taxonomy_path or DEFAULT_TAXONOMY_PATH,
        )
        if failure is not None or loaded is None:
            return (failure or _unavailable_outcome(tax_ver, "Category model unavailable.")).to_dict()
        active_bundle = loaded
    else:
        try:
            validate_taxonomy_classes_match(active_bundle, spec)
        except ValueError as exc:
            logger.warning("Injected category bundle taxonomy mismatch (%s).", type(exc).__name__)
            return _error_outcome(
                tax_ver,
                getattr(active_bundle, "model_version", None),
                "Category model taxonomy version or class list does not match the active taxonomy.",
            ).to_dict()

    try:
        with _BUNDLE_LOCK:
            pred = active_bundle.predict_one(text)
    except Exception as exc:
        logger.warning("Category prediction failed (%s).", type(exc).__name__)
        return _error_outcome(
            tax_ver,
            active_bundle.model_version,
            "Category prediction could not be completed.",
        ).to_dict()

    # Validate predicted label against active training classes (never emit UNCERTAIN/unknown!)
    if pred.predicted_category not in spec.training_class_set:
        logger.warning("Category prediction returned invalid label outside training taxonomy.")
        return _error_outcome(
            tax_ver,
            active_bundle.model_version,
            "Category model returned an invalid label outside the active taxonomy.",
        ).to_dict()

    threshold = (
        confidence_threshold
        if confidence_threshold is not None
        else active_bundle.review_confidence_threshold
    )

    if pred.category_probabilities is None or pred.confidence is None:
        return CategoryAnalysisOutcome(
            status=STATUS_REVIEW_REQUIRED,
            predicted_category=pred.predicted_category,
            confidence=pred.confidence,
            category_probabilities=pred.category_probabilities,
            taxonomy_version=pred.taxonomy_version,
            model_version=pred.model_version,
            requires_review=True,
            reason="Category model does not provide probability outputs; manual review required.",
        ).to_dict()

    if pred.confidence < threshold or pred.requires_review:
        return CategoryAnalysisOutcome(
            status=STATUS_REVIEW_REQUIRED,
            predicted_category=pred.predicted_category,
            confidence=pred.confidence,
            category_probabilities=pred.category_probabilities,
            taxonomy_version=pred.taxonomy_version,
            model_version=pred.model_version,
            requires_review=True,
            reason="Predicted category confidence is below the review threshold; manual review required.",
        ).to_dict()

    return CategoryAnalysisOutcome(
        status=STATUS_COMPLETED,
        predicted_category=pred.predicted_category,
        confidence=pred.confidence,
        category_probabilities=pred.category_probabilities,
        taxonomy_version=pred.taxonomy_version,
        model_version=pred.model_version,
        requires_review=False,
        reason="Valid multi-class category prediction produced.",
    ).to_dict()
