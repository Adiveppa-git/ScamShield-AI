"""Isolated multi-class scam message categorization package (Milestone 12 Task 12.4).

Does NOT alter Message V1/V2 production detection models, loader, or API routes.
"""

from app.ml.message_categorization.contracts import (
    CategoryPredictionResult,
    DatasetNotReadyError,
    LeakageDetectedError,
    TaxonomySpec,
    TaxonomyValidationError,
    load_taxonomy_spec,
)

__all__ = [
    "CategoryPredictionResult",
    "DatasetNotReadyError",
    "LeakageDetectedError",
    "TaxonomySpec",
    "TaxonomyValidationError",
    "load_taxonomy_spec",
]
