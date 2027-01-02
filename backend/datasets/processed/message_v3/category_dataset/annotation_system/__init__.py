"""Isolated Milestone 13 Task 13.1 Human Annotation Management System.

Blind, auditable, dual-reviewer workflow for `category_annotation_queue.csv`
under `scam_category_taxonomy_v2`. Never modifies the original queue, taxonomy,
ML models, `.env`, or MongoDB.
"""

from .storage import (
    AnnotationError,
    AnnotationStore,
    AuthorizationError,
    DuplicateSubmissionError,
    ExportRefusedError,
    ReviewerIndependenceError,
    ReviewerSession,
    STATUS_ADJUDICATION_REQUIRED,
    STATUS_AGREED,
    STATUS_APPROVED,
    STATUS_DISAGREED,
    STATUS_DUAL_REVIEWED,
    STATUS_PENDING,
    STATUS_REVIEWED_ONCE,
    STATUS_UNCERTAIN,
    VALID_STATUSES,
    compute_cohens_kappa,
)

__all__ = [
    "AnnotationError",
    "AnnotationStore",
    "AuthorizationError",
    "DuplicateSubmissionError",
    "ExportRefusedError",
    "ReviewerIndependenceError",
    "ReviewerSession",
    "STATUS_ADJUDICATION_REQUIRED",
    "STATUS_AGREED",
    "STATUS_APPROVED",
    "STATUS_DISAGREED",
    "STATUS_DUAL_REVIEWED",
    "STATUS_PENDING",
    "STATUS_REVIEWED_ONCE",
    "STATUS_UNCERTAIN",
    "VALID_STATUSES",
    "compute_cohens_kappa",
]
