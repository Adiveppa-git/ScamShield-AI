"""Pydantic v2 schemas for user-scoped analysis history APIs (Task 6.5)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.risk_scoring_service import DetectionType, PredictionLabel, RiskLevel


class AnalysisHistoryItem(BaseModel):
    """Single persisted analysis record returned to its authenticated owner."""

    model_config = ConfigDict(extra="ignore")

    id: str
    detection_type: DetectionType
    prediction: PredictionLabel
    model_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    risk_score: int = Field(..., ge=0, le=100)
    risk_level: RiskLevel
    suspicious_indicators: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    explanation: str
    recommended_action: str
    input_summary: str | None = None
    channel: Literal["SMS", "WhatsApp", "Instagram", "Facebook", "Other"] | None = None
    model_name: str | None = None
    limitations_note: str | None = None
    created_at: datetime


class PaginatedHistoryResponse(BaseModel):
    """Paginated response wrapper for GET /api/v1/history."""

    items: list[AnalysisHistoryItem]
    page: int = Field(..., ge=1)
    limit: int = Field(..., ge=1, le=50)
    total: int = Field(..., ge=0)
    total_pages: int = Field(..., ge=0)
