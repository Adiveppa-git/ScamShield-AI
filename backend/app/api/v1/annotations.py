"""Authenticated, RBAC-enforced two-reviewer annotation API (Milestone 13 Task 13.1).

Mounted under `/api/v1/annotations`.
Reuses existing Bearer JWT authentication (`get_current_active_user`).
Strict reviewer blindness & separation are enforced on the backend.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.asynchronous.database import AsyncDatabase

from app.api.dependencies import get_current_active_user
from app.database.mongodb import get_database
from app.schemas.annotation import (
    AdjudicationSubmitRequest,
    AnnotationExportResponse,
    AnnotationOverviewResponse,
    AnnotationQualityResponse,
    AnnotationSubmitRequest,
    AnnotationSubmitResponse,
    AnnotationTaskDetailResponse,
    AnnotationTaskListResponse,
    ReviewerProfileResponse,
)
from app.schemas.auth import UserResponse
from app.services.annotation_service import (
    AnnotationAccessError,
    AnnotationConflictError,
    AnnotationNotFoundError,
    AnnotationValidationError,
    compute_quality_metrics,
    export_training_dataset,
    get_overview_metrics,
    get_reviewer_role,
    get_task_detail,
    get_taxonomy_metadata,
    list_my_tasks,
    submit_adjudication,
    submit_annotation,
)

router = APIRouter(prefix="/annotations", tags=["Annotations"])


async def _require_annotation_role(
    current_user: UserResponse = Depends(get_current_active_user),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> tuple[UserResponse, str]:
    try:
        role = await get_reviewer_role(database, current_user.id)
    except AnnotationAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from None
    return current_user, role


@router.get("/me", response_model=ReviewerProfileResponse)
async def get_my_reviewer_profile(
    actor: tuple[UserResponse, str] = Depends(_require_annotation_role),
) -> ReviewerProfileResponse:
    user, role = actor
    tax = get_taxonomy_metadata()
    return ReviewerProfileResponse(
        user_id=user.id,
        role=role,  # type: ignore[arg-type]
        taxonomy_version=tax["schema_version"],
        training_classes=list(tax["training_classes"]),
        review_only_states=list(tax["review_only_states"]),
    )


@router.get("/taxonomy")
async def get_annotation_taxonomy(
    actor: tuple[UserResponse, str] = Depends(_require_annotation_role),
) -> dict[str, Any]:
    _ = actor
    tax = get_taxonomy_metadata()
    return {
        "schema_version": tax["schema_version"],
        "training_classes": tax["training_classes"],
        "review_only_states": tax["review_only_states"],
        "category_boundary_rules": tax.get("category_boundary_rules", []),
        "multi_intent_policy": tax.get("multi_intent_policy", {}),
        "categories": [
            {
                "id": c["id"],
                "group": c["group"],
                "is_training_class": c["is_training_class"],
                "definition": c.get("definition", ""),
                "inclusion_criteria": c.get("inclusion_criteria", []),
                "exclusion_criteria": c.get("exclusion_criteria", []),
                "distinction_from_similar_categories": c.get("distinction_from_similar_categories", ""),
            }
            for c in tax["categories"]
        ],
    }


@router.get("/overview", response_model=AnnotationOverviewResponse)
async def get_annotation_overview(
    actor: tuple[UserResponse, str] = Depends(_require_annotation_role),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> AnnotationOverviewResponse:
    _, role = actor
    return await get_overview_metrics(database, viewer_role=role)


@router.get("/tasks", response_model=AnnotationTaskListResponse)
async def list_annotation_tasks(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    personal_status: str | None = Query(default=None, max_length=32),
    batch_id: str | None = Query(default=None, max_length=32),
    record_id: str | None = Query(default=None, max_length=64),
    actor: tuple[UserResponse, str] = Depends(_require_annotation_role),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> AnnotationTaskListResponse:
    user, role = actor
    try:
        return await list_my_tasks(
            database,
            role=role,
            user_id=user.id,
            page=page,
            page_size=page_size,
            personal_filter=personal_status,
            batch_id=batch_id,
            record_id_query=record_id,
        )
    except AnnotationValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None


@router.get("/tasks/{record_id}", response_model=AnnotationTaskDetailResponse)
async def get_annotation_task(
    record_id: str,
    actor: tuple[UserResponse, str] = Depends(_require_annotation_role),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> AnnotationTaskDetailResponse:
    user, role = actor
    try:
        return await get_task_detail(database, role=role, user_id=user.id, record_id=record_id)
    except AnnotationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None


@router.post("/tasks/{record_id}/submit", response_model=AnnotationSubmitResponse)
async def submit_annotation_decision(
    record_id: str,
    payload: AnnotationSubmitRequest,
    actor: tuple[UserResponse, str] = Depends(_require_annotation_role),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> AnnotationSubmitResponse:
    user, role = actor
    try:
        pstat, recorded_at = await submit_annotation(
            database,
            role=role,
            user_id=user.id,
            record_id=record_id,
            payload=payload,
        )
    except AnnotationAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from None
    except AnnotationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except AnnotationValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    except AnnotationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None

    return AnnotationSubmitResponse(
        record_id=record_id,
        personal_status=pstat,
        recorded_at=recorded_at,
        message="Annotation saved independently." if payload.action == "submit" else "Task skipped.",
    )


@router.post("/tasks/{record_id}/adjudicate")
async def adjudicate_annotation_conflict(
    record_id: str,
    payload: AdjudicationSubmitRequest,
    actor: tuple[UserResponse, str] = Depends(_require_annotation_role),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> dict[str, Any]:
    user, role = actor
    try:
        return await submit_adjudication(
            database,
            role=role,
            user_id=user.id,
            record_id=record_id,
            payload=payload,
        )
    except AnnotationAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from None
    except AnnotationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except AnnotationValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    except AnnotationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None


@router.get("/quality", response_model=AnnotationQualityResponse)
async def get_annotation_quality(
    actor: tuple[UserResponse, str] = Depends(_require_annotation_role),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> AnnotationQualityResponse:
    _, role = actor
    return await compute_quality_metrics(database, viewer_role=role)


@router.post("/export", response_model=AnnotationExportResponse)
async def export_annotation_training_dataset(
    actor: tuple[UserResponse, str] = Depends(_require_annotation_role),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> AnnotationExportResponse:
    _, role = actor
    if role != "adjudicator":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an authorized adjudicator may trigger training dataset export.",
        )
    try:
        res = await export_training_dataset(database)
        return AnnotationExportResponse(
            status="EXPORTED",
            output_path=res["output_path"],
            exported_rows=res["exported_rows"],
            details=res["validation_report"],
        )
    except AnnotationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
