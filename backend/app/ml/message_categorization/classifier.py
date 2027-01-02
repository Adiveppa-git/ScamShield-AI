"""Modular multi-class scam message classifier builders & inference contract (Task 12.4).

Reuses existing `normalize_message_text`, `MESSAGE_TFIDF_WORD_CONFIG`, and
`MESSAGE_TFIDF_CHAR_CONFIG` from `app.ml.message_detection.normalize` without
modifying Message V1/V2 behavior or saved artifacts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from app.ml.message_categorization.contracts import (
    DEFAULT_REVIEW_CONFIDENCE_THRESHOLD,
    CategoryPredictionResult,
    TaxonomySpec,
)
from app.ml.message_detection.normalize import (
    MESSAGE_TFIDF_CHAR_CONFIG,
    MESSAGE_TFIDF_WORD_CONFIG,
    normalize_message_text,
)

CandidateName = Literal["logistic_regression", "multinomial_nb", "linear_svc_calibrated"]
SUPPORTED_CANDIDATES: tuple[CandidateName, ...] = (
    "logistic_regression",
    "multinomial_nb",
    "linear_svc_calibrated",
)


def build_feature_extractor(mode: Literal["word", "word_char"] = "word_char") -> Any:
    """Return an un-fitted TF-IDF feature extractor reusing project configs."""
    word_cfg = dict(MESSAGE_TFIDF_WORD_CONFIG)
    if mode == "word":
        return TfidfVectorizer(**word_cfg)
    if mode == "word_char":
        char_cfg = dict(MESSAGE_TFIDF_CHAR_CONFIG)
        return FeatureUnion([
            ("word_tfidf", TfidfVectorizer(**word_cfg)),
            ("char_tfidf", TfidfVectorizer(**char_cfg)),
        ])
    raise ValueError(f"Unsupported feature mode: {mode!r} (expected 'word' or 'word_char').")


def build_classifier_estimator(
    candidate: CandidateName,
    *,
    random_state: int = 42,
    calibration_cv: int = 3,
) -> Any:
    """Instantiate an un-fitted multi-class estimator supporting predict_proba."""
    if candidate == "logistic_regression":
        return LogisticRegression(
            C=5.0,
            max_iter=1000,
            class_weight="balanced",
            random_state=random_state,
        )
    if candidate == "multinomial_nb":
        return MultinomialNB(alpha=0.1)
    if candidate == "linear_svc_calibrated":
        base_svc = LinearSVC(
            C=0.5,
            class_weight="balanced",
            random_state=random_state,
        )
        return CalibratedClassifierCV(
            estimator=base_svc,
            method="sigmoid",
            cv=calibration_cv,
        )
    raise ValueError(
        f"Unsupported candidate={candidate!r} (expected one of {SUPPORTED_CANDIDATES})."
    )


def build_category_pipeline(
    candidate: CandidateName = "logistic_regression",
    *,
    feature_mode: Literal["word", "word_char"] = "word_char",
    random_state: int = 42,
    calibration_cv: int = 3,
) -> Pipeline:
    """Return an un-fitted sklearn Pipeline (TF-IDF + multi-class estimator)."""
    return Pipeline([
        ("features", build_feature_extractor(mode=feature_mode)),
        (
            "classifier",
            build_classifier_estimator(
                candidate,
                random_state=random_state,
                calibration_cv=calibration_cv,
            ),
        ),
    ])


@dataclass
class CategoryModelBundle:
    """Self-describing bundle pairing a fitted pipeline with taxonomy metadata."""

    pipeline: Pipeline
    taxonomy_version: str
    model_version: str
    training_classes: tuple[str, ...]
    candidate_name: str
    review_confidence_threshold: float = DEFAULT_REVIEW_CONFIDENCE_THRESHOLD

    def predict_one(self, message: str) -> CategoryPredictionResult:
        """Classify a single message using the strict CategoryPredictionResult contract."""
        norm = normalize_message_text(message)
        if not norm:
            return CategoryPredictionResult(
                predicted_category="LEGITIMATE",
                confidence=0.0,
                category_probabilities=None,
                taxonomy_version=self.taxonomy_version,
                model_version=self.model_version,
                requires_review=True,
                review_reasons=("empty_input_requires_human_review",),
            )

        pred = str(self.pipeline.predict([norm])[0])
        confidence: float | None = None
        proba_map: dict[str, float] | None = None
        reasons: list[str] = []

        if hasattr(self.pipeline, "predict_proba"):
            probs = np.asarray(self.pipeline.predict_proba([norm])[0], dtype=float)
            classes = [str(c) for c in self.pipeline.classes_]
            proba_map = {cls: float(p) for cls, p in zip(classes, probs)}
            pred_idx = classes.index(pred)
            confidence = float(probs[pred_idx])
            if confidence < self.review_confidence_threshold:
                reasons.append(
                    f"low_confidence_below_{self.review_confidence_threshold:.2f}"
                )
        else:
            reasons.append("model_does_not_provide_probabilities")

        return CategoryPredictionResult(
            predicted_category=pred,
            confidence=confidence,
            category_probabilities=proba_map,
            taxonomy_version=self.taxonomy_version,
            model_version=self.model_version,
            requires_review=bool(reasons),
            review_reasons=tuple(reasons),
        )


def validate_taxonomy_classes_match(
    bundle: CategoryModelBundle,
    taxonomy: TaxonomySpec,
) -> None:
    """Verify a loaded model bundle matches the active taxonomy version & classes."""
    if bundle.taxonomy_version != taxonomy.schema_version:
        raise ValueError(
            f"Taxonomy version mismatch: model={bundle.taxonomy_version!r} vs active={taxonomy.schema_version!r}"
        )
    if set(bundle.training_classes) != taxonomy.training_class_set:
        raise ValueError("Model bundle classes do not match active taxonomy training_classes.")
