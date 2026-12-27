"""Authenticated, user-isolated dashboard API router (Milestone 8, Task 8.1).

Endpoints mounted under `/api/v1/dashboard`:
    - GET /api/v1/dashboard/summary — Exact aggregated counts for current user
    - GET /api/v1/dashboard/recent  — Most recent analysis records (default 5, max 20)
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.asynchronous.database import AsyncDatabase

from app.api.dependencies import get_current_active_user
from app.database.mongodb import get_database
from app.schemas.auth import UserResponse
from app.schemas.dashboard import DashboardRecentResponse, DashboardSummaryResponse
from app.services.dashboard_service import (
    DashboardDatabaseError,
    get_dashboard_recent,
    get_dashboard_summary,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get aggregated detection statistics for the authenticated user",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Missing, invalid, or expired token."},
        status.HTTP_403_FORBIDDEN: {"description": "Account is inactive."},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Database unavailable."},
    },
)
async def read_dashboard_summary(
    current_user: UserResponse = Depends(get_current_active_user),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> DashboardSummaryResponse:
    """Return exact MongoDB-aggregated counts scoped strictly to the authenticated user."""
    try:
        return await get_dashboard_summary(database, user_id=current_user.id)
    except DashboardDatabaseError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to retrieve dashboard summary.",
        ) from None


@router.get(
    "/recent",
    response_model=DashboardRecentResponse,
    status_code=status.HTTP_200_OK,
    summary="Get recent analysis records for the authenticated user",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Missing, invalid, or expired token."},
        status.HTTP_403_FORBIDDEN: {"description": "Account is inactive."},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Database unavailable."},
    },
)
async def read_dashboard_recent(
    limit: int = Query(default=5, ge=1, le=20, description="Maximum recent records (1–20)"),
    current_user: UserResponse = Depends(get_current_active_user),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> DashboardRecentResponse:
    """Return the authenticated user's newest analysis records."""
    try:
        return await get_dashboard_recent(database, user_id=current_user.id, limit=limit)
    except DashboardDatabaseError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to retrieve recent analyses.",
        ) from None
