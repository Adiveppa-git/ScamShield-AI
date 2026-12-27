"""Async MongoDB service for user-scoped dashboard statistics (Milestone 8, Task 8.1).

Security guarantees:
    - Every aggregation pipeline begins with `{"$match": {"user_id": owner_oid}}`
      derived strictly from the verified JWT.
    - Uses existing `analysis_history` collection and `idx_history_user_created_desc`.
    - Returns accurate zeroed counts when a user has no history.
    - Never logs user content or database internals.
"""

from __future__ import annotations

import logging
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.database.mongodb import ANALYSIS_HISTORY_COLLECTION
from app.schemas.dashboard import (
    DashboardByRiskLevel,
    DashboardByType,
    DashboardRecentItem,
    DashboardRecentResponse,
    DashboardSummaryResponse,
)

logger = logging.getLogger("scamshield_ai.dashboard")


class DashboardDatabaseError(RuntimeError):
    """Safe generic error raised when dashboard queries fail."""


def _to_object_id(user_id: str) -> ObjectId:
    try:
        return ObjectId(user_id)
    except (InvalidId, TypeError):
        raise DashboardDatabaseError("Invalid user identifier.") from None


def _counts_map(rows: list[dict[str, Any]]) -> dict[str, int]:
    result: dict[str, int] = {}
    for row in rows:
        key = row.get("_id")
        if isinstance(key, str):
            result[key] = int(row.get("count", 0))
    return result


async def get_dashboard_summary(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: str,
) -> DashboardSummaryResponse:
    """Compute exact user-scoped dashboard totals using a single MongoDB aggregation."""
    owner_oid = _to_object_id(user_id)
    pipeline: list[dict[str, Any]] = [
        {"$match": {"user_id": owner_oid}},
        {
            "$facet": {
                "total": [{"$count": "count"}],
                "by_type": [{"$group": {"_id": "$detection_type", "count": {"$sum": 1}}}],
                "by_risk_level": [{"$group": {"_id": "$risk_level", "count": {"$sum": 1}}}],
                "by_prediction": [{"$group": {"_id": "$prediction", "count": {"$sum": 1}}}],
            }
        },
    ]

    try:
        cursor = await database[ANALYSIS_HISTORY_COLLECTION].aggregate(pipeline)
        docs = await cursor.to_list(length=1)
    except (PyMongoError, OSError, TimeoutError) as exc:
        logger.error("Failed to aggregate dashboard summary (%s).", type(exc).__name__)
        raise DashboardDatabaseError("Unable to retrieve dashboard summary.") from None

    facets = docs[0] if docs else {}
    total_rows = facets.get("total") or []
    total_analyses = int(total_rows[0]["count"]) if total_rows else 0

    type_counts = _counts_map(facets.get("by_type") or [])
    risk_counts = _counts_map(facets.get("by_risk_level") or [])
    pred_counts = _counts_map(facets.get("by_prediction") or [])

    phishing_count = pred_counts.get("phishing", 0)
    scam_count = pred_counts.get("scam", 0)
    legitimate_count = pred_counts.get("legitimate", 0)

    return DashboardSummaryResponse(
        total_analyses=total_analyses,
        by_type=DashboardByType(
            email=type_counts.get("email", 0),
            message=type_counts.get("message", 0),
            url=type_counts.get("url", 0),
        ),
        by_risk_level=DashboardByRiskLevel(
            low=risk_counts.get("Low", 0),
            medium=risk_counts.get("Medium", 0),
            high=risk_counts.get("High", 0),
        ),
        phishing_count=phishing_count,
        scam_count=scam_count,
        flagged_count=phishing_count + scam_count,
        legitimate_count=legitimate_count,
    )


async def get_dashboard_recent(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: str,
    limit: int = 5,
) -> DashboardRecentResponse:
    """Return the authenticated user's most recent analysis records."""
    owner_oid = _to_object_id(user_id)
    projection = {
        "detection_type": 1,
        "prediction": 1,
        "risk_score": 1,
        "risk_level": 1,
        "created_at": 1,
    }

    try:
        cursor = (
            database[ANALYSIS_HISTORY_COLLECTION]
            .find({"user_id": owner_oid}, projection)
            .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
    except (PyMongoError, OSError, TimeoutError) as exc:
        logger.error("Failed to fetch recent dashboard records (%s).", type(exc).__name__)
        raise DashboardDatabaseError("Unable to retrieve recent analyses.") from None

    items = [
        DashboardRecentItem(
            id=str(doc["_id"]),
            detection_type=doc["detection_type"],
            prediction=doc["prediction"],
            risk_score=int(doc["risk_score"]),
            risk_level=doc["risk_level"],
            created_at=doc["created_at"],
        )
        for doc in docs
    ]
    return DashboardRecentResponse(items=items)
