"""Pydantic v2 schemas for the two-reviewer web annotation system (Milestone 13 Task 13.1).

Strict security rules:
  - Request schemas use `extra="forbid"` to prevent spoofing `reviewer_id`, `role`, or `status`.
  - Response schemas NEVER expose legacy binary labels, partner decisions, partner
    confidence/evidence/notes, or partner identities before/after submission.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ReviewerRole = Literal["reviewer_a", "reviewer_b", "adjudicator"]
AnnotationStatus = Literal[
    "PENDING",
    "REVIEWED_ONCE",
    "DUAL_REVIEWED",
    "AGREED",
    "DISAGREED",
    "ADJUDICATION_REQUIRED",
    "UNCERTAIN",
    "APPROVED",
]
SubmitAction = Literal["submit", "skip"]


class AnnotationSubmitRequest(BaseModel):
    """Request payload for POST /api/v1/annotations/tasks/{record_id}/submit."""

    model_config = ConfigDict(extra="forbid")

    action: SubmitAction = "submit"
    primary_category: str | None = Field(default=None, max_length=64)
    confidence: int | None = Field(default=None, ge=1, le=5)
    evidence_reason: str = Field(default="", max_length=1500)
    notes: str | None = Field(default=None, max_length=1000)
    is_uncertain: bool = False

    @field_validator("evidence_reason", "notes", "primary_category", mode="before")
    @classmethod
    def reject_null_bytes(cls, value: object) -> object:
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError("Input contains invalid null characters.")
            return value.strip()
        return value

    @model_validator(mode="after")
    def require_fields_for_submit(self) -> AnnotationSubmitRequest:
        if self.action == "submit":
            if self.is_uncertain:
                self.primary_category = "UNCERTAIN"
            if not self.primary_category:
                raise ValueError("primary_category is required when submitting an annotation.")
            if self.confidence is None:
                raise ValueError("confidence (1-5) is required when submitting an annotation.")
            if not self.evidence_reason:
                raise ValueError("evidence_reason is required when submitting an annotation.")
        return self


class AdjudicationSubmitRequest(BaseModel):
    """Request payload for POST /api/v1/annotations/tasks/{record_id}/adjudicate."""

    model_config = ConfigDict(extra="forbid")

    final_category: str = Field(..., min_length=1, max_length=64)
    confidence: int = Field(..., ge=1, le=5)
    explanation: str = Field(..., min_length=1, max_length=1500)

    @field_validator("final_category", "explanation", mode="before")
    @classmethod
    def clean_strings(cls, value: object) -> object:
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError("Input contains invalid null characters.")
            return value.strip()
        return value


class OwnSubmissionView(BaseModel):
    """Authenticated reviewer's own submission ONLY (never partner's)."""

    action: SubmitAction
    primary_category: str | None = None
    confidence: int | None = None
    evidence_reason: str = ""
    notes: str | None = None
    is_uncertain: bool = False
    submitted_at: datetime


class AnonymousSlotDecision(BaseModel):
    """Anonymized submission shown ONLY to an authorized adjudicator."""

    primary_category: str | None = None
    confidence: int | None = None
    evidence_reason: str = ""
    notes: str | None = None
    is_uncertain: bool = False


class AnnotationTaskListItem(BaseModel):
    record_id: str
    sanitized_message: str
    group_key: str
    language_tag: str
    taxonomy_version: str
    batch_id: str | None = None
    personal_status: Literal["PENDING", "SUBMITTED", "SKIPPED", "ADJUDICATION_REQUIRED", "DISAGREED"]


class AnnotationTaskListResponse(BaseModel):
    items: list[AnnotationTaskListItem]
    total: int
    page: int
    page_size: int


class AnnotationTaskDetailResponse(BaseModel):
    record_id: str
    sanitized_message: str
    group_key: str
    language_tag: str
    taxonomy_version: str
    batch_id: str | None = None
    personal_status: str
    my_submission: OwnSubmissionView | None = None
    # Strictly populated ONLY for role == "adjudicator" on conflicted records!
    adjudication_context: dict[str, AnonymousSlotDecision | str | None] | None = None


class AnnotationSubmitResponse(BaseModel):
    record_id: str
    personal_status: str
    recorded_at: datetime
    message: str


class AnnotationOverviewResponse(BaseModel):
    total_records: int
    pending_records: int
    reviewer_a_completed: int
    reviewer_b_completed: int
    dual_reviewed_count: int
    agreed_count: int | None = None
    disagreed_count: int | None = None
    adjudication_required_count: int | None = None
    uncertain_count: int | None = None
    approved_count: int
    agreement_metrics_hidden: bool = False


class AnnotationQualityResponse(BaseModel):
    taxonomy_version: str
    independently_reviewed_count: int
    matching_labels_count: int | None = None
    disagreements_count: int | None = None
    agreement_percentage: float | None = None
    cohens_kappa: float | None = None
    cohens_kappa_status: str
    pilot_target: int
    pilot_target_met: bool
    release_target: int
    release_target_met: bool
    target_kappa: float
    meets_release_agreement: bool | None = None
    per_class_counts: dict[str, int]
    agreement_metrics_hidden: bool = False


class ReviewerProfileResponse(BaseModel):
    user_id: str
    role: ReviewerRole
    taxonomy_version: str
    training_classes: list[str]
    review_only_states: list[str]


class AnnotationExportResponse(BaseModel):
    status: str
    output_path: str | None = None
    exported_rows: int = 0
    reason: str | None = None
    details: dict[str, Any] | None = None
