"""Authenticated ML detection API router for ScamShield AI (Tasks 6.4–6.5).

Endpoints mounted under `/api/v1/detect`:
    - POST /api/v1/detect/email   — Email phishing classification (LogReg + TF-IDF)
    - POST /api/v1/detect/message — Scam message classification (MNB + TF-IDF)
    - POST /api/v1/detect/url     — Static URL phishing classification (RF + 16 features)

All endpoints require an active authenticated user via Bearer JWT (Task 6.3),
include explainable risk scoring (Task 6.5), and persist a privacy-minimal
analysis record into MongoDB `scamshield_ai.analysis_history`.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.asynchronous.database import AsyncDatabase

from app.api.dependencies import get_current_active_user
from app.database.mongodb import get_database
from app.schemas.auth import UserResponse
from app.schemas.detection import (
    DetectionResponse,
    EmailDetectionRequest,
    MessageDetectionRequest,
    URLDetectionRequest,
)
from app.services.detection_service import (
    DetectionError,
    detect_email,
    detect_message,
    detect_url,
)
from app.services.history_service import (
    HistoryDatabaseError,
    build_email_summary,
    build_message_summary,
    build_url_summary,
    save_analysis_record,
)
from app.services.model_loader import LoadedModels, get_loaded_models

logger = logging.getLogger("scamshield_ai.detection")

router = APIRouter(prefix="/detect", tags=["Detection"])


async def _persist_result(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: str,
    result: DetectionResponse,
    input_summary: str,
) -> DetectionResponse:
    try:
        analysis_id = await save_analysis_record(
            database,
            user_id=user_id,
            result=result,
            input_summary=input_summary,
        )
    except HistoryDatabaseError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Analysis could not be saved to history.",
        ) from None
    return result.model_copy(update={"analysis_id": analysis_id})


@router.post(
    "/email",
    response_model=DetectionResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze email subject and body for phishing",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Missing, invalid, or expired token."},
        status.HTTP_403_FORBIDDEN: {"description": "Account is inactive."},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Models or database unavailable."},
    },
)
async def analyze_email(
    payload: EmailDetectionRequest,
    current_user: UserResponse = Depends(get_current_active_user),
    models: LoadedModels = Depends(get_loaded_models),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> DetectionResponse:
    """Classify submitted email content, score risk, and persist user-scoped history."""
    try:
        result = await asyncio.to_thread(detect_email, payload.subject, payload.body, models)
    except DetectionError as exc:
        logger.error("Email detection error (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Email analysis could not be completed.",
        ) from None
    summary = build_email_summary(payload.subject, payload.body)
    return await _persist_result(
        database, user_id=current_user.id, result=result, input_summary=summary
    )


@router.post(
    "/message",
    response_model=DetectionResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze SMS or social-media message text for scams",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Missing, invalid, or expired token."},
        status.HTTP_403_FORBIDDEN: {"description": "Account is inactive."},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Models or database unavailable."},
    },
)
async def analyze_message(
    payload: MessageDetectionRequest,
    current_user: UserResponse = Depends(get_current_active_user),
    models: LoadedModels = Depends(get_loaded_models),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> DetectionResponse:
    """Classify submitted message text, score risk, and persist user-scoped history."""
    try:
        result = await asyncio.to_thread(detect_message, payload.text, models, payload.channel)
    except DetectionError as exc:
        logger.error("Message detection error (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Message analysis could not be completed.",
        ) from None
    summary = build_message_summary(payload.text, payload.channel)
    return await _persist_result(
        database, user_id=current_user.id, result=result, input_summary=summary
    )


@router.post(
    "/url",
    response_model=DetectionResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze a URL statically for phishing (never visits destination)",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Missing, invalid, or expired token."},
        status.HTTP_403_FORBIDDEN: {"description": "Account is inactive."},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Models or database unavailable."},
    },
)
async def analyze_url(
    payload: URLDetectionRequest,
    current_user: UserResponse = Depends(get_current_active_user),
    models: LoadedModels = Depends(get_loaded_models),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> DetectionResponse:
    """Classify a submitted URL statically (zero network calls), score risk, and save history."""
    try:
        result = await asyncio.to_thread(detect_url, payload.url, models)
    except DetectionError as exc:
        logger.error("URL detection error (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="URL analysis could not be completed.",
        ) from None
    summary = build_url_summary(payload.url)
    return await _persist_result(
        database, user_id=current_user.id, result=result, input_summary=summary
    )
