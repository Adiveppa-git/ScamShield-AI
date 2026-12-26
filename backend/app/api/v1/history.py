"""Authenticated, user-isolated analysis history API router (Task 6.5).

Endpoints mounted under `/api/v1/history`:
    - GET /api/v1/history               — Paginated history for current user
    - GET /api/v1/history/{analysis_id} — Single record owned by current user
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.asynchronous.database import AsyncDatabase

from app.api.dependencies import get_current_active_user
from app.database.mongodb import get_database
from app.schemas.auth import UserResponse
from app.schemas.history import AnalysisHistoryItem, PaginatedHistoryResponse
from app.services.history_service import (
    HistoryDatabaseError,
    InvalidAnalysisIdError,
    get_user_history_record,
    list_user_history,
)

router = APIRouter(prefix="/history", tags=["History"])


@router.get(
    "",
    response_model=PaginatedHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's analysis history",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Missing, invalid, or expired token."},
        status.HTTP_403_FORBIDDEN: {"description": "Account is inactive."},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Database unavailable."},
    },
)
async def list_history(
    page: int = Query(default=1, ge=1, le=10000, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=50, description="Records per page (max 50)"),
    detection_type: Literal["email", "message", "url"] | None = Query(
        default=None, description="Optional channel filter"
    ),
    current_user: UserResponse = Depends(get_current_active_user),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> PaginatedHistoryResponse:
    """Return paginated analysis history scoped strictly to the logged-in user."""
    try:
        return await list_user_history(
            database,
            user_id=current_user.id,
            page=page,
            limit=limit,
            detection_type=detection_type,
        )
    except HistoryDatabaseError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to retrieve analysis history.",
        ) from None


@router.get(
    "/{analysis_id}",
    response_model=AnalysisHistoryItem,
    status_code=status.HTTP_200_OK,
    summary="Get a single analysis record owned by the authenticated user",
    responses={
        status.HTTP_400_BAD_REQUEST: {"description": "Invalid ObjectId format."},
        status.HTTP_401_UNAUTHORIZED: {"description": "Missing, invalid, or expired token."},
        status.HTTP_403_FORBIDDEN: {"description": "Account is inactive."},
        status.HTTP_404_NOT_FOUND: {"description": "Record not found or owned by another user."},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Database unavailable."},
    },
)
async def get_history_detail(
    analysis_id: str,
    current_user: UserResponse = Depends(get_current_active_user),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> AnalysisHistoryItem:
    """Return one analysis record if and only if owned by the authenticated user."""
    try:
        record = await get_user_history_record(
            database,
            user_id=current_user.id,
            analysis_id=analysis_id,
        )
    except InvalidAnalysisIdError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid analysis_id format.",
        ) from None
    except HistoryDatabaseError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to retrieve analysis record.",
        ) from None

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis record not found.",
        )
    return record
