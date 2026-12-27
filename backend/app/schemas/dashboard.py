"""Pydantic v2 response schemas for user-scoped dashboard APIs (Milestone 8, Task 8.1)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DashboardByType(BaseModel):
    """Per-channel analysis counts for the authenticated user."""

    email: int = Field(default=0, ge=0)
    message: int = Field(default=0, ge=0)
    url: int = Field(default=0, ge=0)


class DashboardByRiskLevel(BaseModel):
    """Per-risk-level counts matching docs/architecture.md bands."""

    low: int = Field(default=0, ge=0)
    medium: int = Field(default=0, ge=0)
    high: int = Field(default=0, ge=0)


class DashboardSummaryResponse(BaseModel):
    """Response schema for GET /api/v1/dashboard/summary."""

    total_analyses: int = Field(default=0, ge=0)
    by_type: DashboardByType = Field(default_factory=DashboardByType)
    by_risk_level: DashboardByRiskLevel = Field(default_factory=DashboardByRiskLevel)
    phishing_count: int = Field(default=0, ge=0)
    scam_count: int = Field(default=0, ge=0)
    flagged_count: int = Field(default=0, ge=0)
    legitimate_count: int = Field(default=0, ge=0)


class DashboardRecentItem(BaseModel):
    """Minimal recent analysis record for dashboard activity feed."""

    id: str
    detection_type: Literal["email", "message", "url"]
    prediction: Literal["legitimate", "phishing", "scam"]
    risk_score: int = Field(..., ge=0, le=100)
    risk_level: Literal["Low", "Medium", "High"]
    created_at: datetime


class DashboardRecentResponse(BaseModel):
    """Response schema for GET /api/v1/dashboard/recent."""

    items: list[DashboardRecentItem] = Field(default_factory=list)
