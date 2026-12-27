"""Async MongoDB service for persisting and querying user-scoped analysis history (Task 6.5).

Privacy & security guarantees:
    - Stores only privacy-minimal `input_summary` metadata (NO raw email bodies,
      NO raw message texts, NO URL query strings/tokens, NO passwords or JWTs).
    - Every query filters strictly by `user_id` derived from the verified JWT.
    - Returns `None` for missing or cross-user record IDs so callers emit HTTP 404.
    - Logs error class names only — never raw submitted content or secrets.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.database.mongodb import ANALYSIS_HISTORY_COLLECTION
from app.schemas.detection import DetectionResponse
from app.schemas.history import AnalysisHistoryItem, PaginatedHistoryResponse

logger = logging.getLogger("scamshield_ai.history")


class InvalidAnalysisIdError(ValueError):
    """Raised when an analysis_id path parameter is not a valid MongoDB ObjectId."""


class HistoryDatabaseError(RuntimeError):
    """Safe, generic error raised when MongoDB history operations fail."""


def build_email_summary(subject: str, body: str) -> str:
    """Privacy-minimal summary for email history without retaining raw body text."""
    return f"Email (subject: {len(subject)} chars, body: {len(body)} chars)"


def build_message_summary(text: str, channel: str | None) -> str:
    """Privacy-minimal summary for message history without retaining raw text."""
    label = channel or "unspecified channel"
    return f"Message ({label}, {len(text)} chars)"


def build_url_summary(url: str) -> str:
    """Privacy-minimal summary storing scheme and hostname only (no query/token)."""
    try:
        parsed = urlsplit(url)
        scheme = (parsed.scheme or "unknown").lower()
        host = parsed.hostname or "unknown-host"
        return f"URL ({scheme}://{host})"
    except ValueError:
        return "URL (unparsed)"


def _parse_object_id(raw_id: str, error_cls: type[Exception]) -> ObjectId:
    try:
        return ObjectId(raw_id)
    except (InvalidId, TypeError):
        raise error_cls("Invalid identifier format.") from None


def _doc_to_history_item(doc: dict[str, Any]) -> AnalysisHistoryItem:
    return AnalysisHistoryItem(
        id=str(doc["_id"]),
        detection_type=doc["detection_type"],
        prediction=doc["prediction"],
        model_confidence=doc.get("model_confidence"),
        risk_score=int(doc["risk_score"]),
        risk_level=doc["risk_level"],
        suspicious_indicators=list(doc.get("suspicious_indicators") or []),
        reasons=list(doc.get("reasons") or []),
        explanation=str(doc["explanation"]),
        recommended_action=str(doc["recommended_action"]),
        input_summary=doc.get("input_summary"),
        channel=doc.get("channel"),
        model_name=doc.get("model_name"),
        limitations_note=doc.get("limitations_note"),
        created_at=doc["created_at"],
    )


async def save_analysis_record(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: str,
    result: DetectionResponse,
    input_summary: str,
) -> str:
    """Persist a completed detection result scoped to the authenticated user."""
    owner_oid = _parse_object_id(user_id, HistoryDatabaseError)
    now = datetime.now(timezone.utc)

    record: dict[str, Any] = {
        "user_id": owner_oid,
        "detection_type": result.detection_type,
        "prediction": result.prediction,
        "model_confidence": result.model_confidence,
        "risk_score": result.risk_score,
        "risk_level": result.risk_level,
        "suspicious_indicators": list(result.suspicious_indicators),
        "reasons": list(result.reasons),
        "explanation": result.explanation,
        "recommended_action": result.recommended_action,
        "input_summary": input_summary,
        "channel": result.channel,
        "model_name": result.model_name,
        "limitations_note": result.limitations_note,
        "created_at": now,
    }

    try:
        insert_res = await database[ANALYSIS_HISTORY_COLLECTION].insert_one(record)
        return str(insert_res.inserted_id)
    except (PyMongoError, OSError, TimeoutError) as exc:
        logger.error("Failed to save analysis history (%s).", type(exc).__name__)
        raise HistoryDatabaseError("Unable to save analysis record.") from None


async def list_user_history(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: str,
    page: int = 1,
    limit: int = 10,
    detection_type: str | None = None,
) -> PaginatedHistoryResponse:
    """List paginated analysis history owned strictly by `user_id`, newest first."""
    owner_oid = _parse_object_id(user_id, HistoryDatabaseError)
    query: dict[str, Any] = {"user_id": owner_oid}
    if detection_type is not None:
        query["detection_type"] = detection_type

    skip = (page - 1) * limit
    collection = database[ANALYSIS_HISTORY_COLLECTION]

    try:
        total = int(await collection.count_documents(query))
        cursor = (
            collection.find(query)
            .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
            .skip(skip)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
    except (PyMongoError, OSError, TimeoutError) as exc:
        logger.error("Failed to query analysis history (%s).", type(exc).__name__)
        raise HistoryDatabaseError("Unable to retrieve analysis history.") from None

    total_pages = int(math.ceil(total / limit)) if total > 0 else 0
    return PaginatedHistoryResponse(
        items=[_doc_to_history_item(doc) for doc in docs],
        page=page,
        limit=limit,
        total=total,
        total_pages=total_pages,
    )


async def get_user_history_record(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: str,
    analysis_id: str,
) -> AnalysisHistoryItem | None:
    """Fetch a single analysis record strictly owned by `user_id`, or return None."""
    owner_oid = _parse_object_id(user_id, HistoryDatabaseError)
    record_oid = _parse_object_id(analysis_id, InvalidAnalysisIdError)

    try:
        doc = await database[ANALYSIS_HISTORY_COLLECTION].find_one(
            {"_id": record_oid, "user_id": owner_oid}
        )
    except (PyMongoError, OSError, TimeoutError) as exc:
        logger.error("Failed to fetch analysis record (%s).", type(exc).__name__)
        raise HistoryDatabaseError("Unable to retrieve analysis record.") from None

    if doc is None:
        return None
    return _doc_to_history_item(doc)
