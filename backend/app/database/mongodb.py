"""Asynchronous MongoDB connection and initialization module (Task 6.2).

Uses PyMongo's native `AsyncMongoClient` (PyMongo 4.18.x, Python 3.10.11+).
Security rules:
    - Connection strings and credentials are never hardcoded, logged, or returned.
    - Error messages report safe categories only (never raw URI strings or secrets).
    - Exactly one client is created per FastAPI application instance and closed cleanly.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException, Request, status
from pymongo import ASCENDING, DESCENDING, AsyncMongoClient, IndexModel
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import CollectionInvalid, ConfigurationError, InvalidURI, PyMongoError

from app.core.config import Settings

logger = logging.getLogger("scamshield_ai.database")

USERS_COLLECTION = "users"
ANALYSIS_HISTORY_COLLECTION = "analysis_history"
ANNOTATION_REVIEWERS_COLLECTION = "annotation_reviewers"
ANNOTATION_TASKS_COLLECTION = "annotation_tasks"
ANNOTATION_SUBMISSIONS_COLLECTION = "annotation_submissions"
ANNOTATION_AUDIT_COLLECTION = "annotation_audit_log"

USER_INDEXES: list[IndexModel] = [
    IndexModel([("email", ASCENDING)], unique=True, name="uq_users_email"),
    IndexModel([("created_at", ASCENDING)], name="idx_users_created_at"),
    IndexModel(
        [("account_reference_id", ASCENDING)],
        unique=True,
        sparse=True,
        name="uq_users_account_reference_id",
    ),
]

ANALYSIS_HISTORY_INDEXES: list[IndexModel] = [
    IndexModel([("user_id", ASCENDING)], name="idx_history_user_id"),
    IndexModel([("created_at", DESCENDING)], name="idx_history_created_at_desc"),
    IndexModel(
        [("user_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_history_user_created_desc",
    ),
]

COLLECTION_INDEX_MAP: dict[str, list[IndexModel]] = {
    USERS_COLLECTION: USER_INDEXES,
    ANALYSIS_HISTORY_COLLECTION: ANALYSIS_HISTORY_INDEXES,
    ANNOTATION_REVIEWERS_COLLECTION: [
        IndexModel([("user_id", ASCENDING)], unique=True, name="uq_ann_reviewers_user_id"),
        IndexModel([("role", ASCENDING)], name="idx_ann_reviewers_role"),
    ],
    ANNOTATION_TASKS_COLLECTION: [
        IndexModel([("record_id", ASCENDING)], unique=True, name="uq_ann_tasks_record_id"),
        IndexModel([("batch_id", ASCENDING)], name="idx_ann_tasks_batch_id"),
        IndexModel([("status", ASCENDING)], name="idx_ann_tasks_status"),
        IndexModel([("source_order", ASCENDING)], name="idx_ann_tasks_source_order"),
        IndexModel([("shuffled_order", ASCENDING)], name="idx_ann_tasks_shuffled_order"),
    ],
    ANNOTATION_SUBMISSIONS_COLLECTION: [
        IndexModel(
            [("record_id", ASCENDING), ("reviewer_role", ASCENDING)],
            unique=True,
            name="uq_ann_sub_record_role",
        ),
        IndexModel(
            [("record_id", ASCENDING), ("reviewer_user_id", ASCENDING)],
            unique=True,
            name="uq_ann_sub_record_user",
        ),
        IndexModel([("reviewer_user_id", ASCENDING)], name="idx_ann_sub_user_id"),
    ],
    ANNOTATION_AUDIT_COLLECTION: [
        IndexModel([("record_id", ASCENDING), ("timestamp_utc", DESCENDING)], name="idx_ann_audit_rec_ts"),
    ],
}


class DatabaseConnectionError(RuntimeError):
    """Safe, credential-free error raised when MongoDB cannot be configured or reached."""


def validate_mongo_config(url: str, db_name: str) -> tuple[str, str]:
    """Validate MongoDB connection URL and database name without echoing credentials."""
    clean_url = (url or "").strip()
    clean_db = (db_name or "").strip()

    if not clean_url:
        raise DatabaseConnectionError(
            "MongoDB is not configured. Set the MONGODB_URL environment variable."
        )
    if not (clean_url.startswith("mongodb://") or clean_url.startswith("mongodb+srv://")):
        raise DatabaseConnectionError(
            "MONGODB_URL must start with 'mongodb://' or 'mongodb+srv://'."
        )
    if not clean_db:
        raise DatabaseConnectionError(
            "MongoDB database name is not configured. Set the MONGODB_DATABASE environment variable."
        )
    if any(ch in clean_db for ch in ("/", "\\", ".", '"', "$", " ")):
        raise DatabaseConnectionError("MONGODB_DATABASE contains invalid characters.")

    return clean_url, clean_db


def create_mongo_client(
    url: str,
    server_selection_timeout_ms: int = 5000,
) -> AsyncMongoClient[dict[str, Any]]:
    """Create a configured `AsyncMongoClient` instance with bounded timeouts."""
    try:
        return AsyncMongoClient(
            url,
            serverSelectionTimeoutMS=server_selection_timeout_ms,
            connectTimeoutMS=server_selection_timeout_ms,
            socketTimeoutMS=server_selection_timeout_ms,
            appname="ScamShield AI",
        )
    except (ConfigurationError, InvalidURI, PyMongoError, ValueError) as exc:
        logger.error("Failed to initialize MongoDB client (%s).", type(exc).__name__)
        raise DatabaseConnectionError("Invalid MongoDB configuration.") from None


async def verify_connection(client: AsyncMongoClient[dict[str, Any]]) -> None:
    """Verify MongoDB reachability using the admin `ping` command."""
    try:
        if hasattr(client, "aconnect"):
            await client.aconnect()
        await client.admin.command("ping")
    except (PyMongoError, OSError, TimeoutError) as exc:
        logger.error("MongoDB ping failed (%s).", type(exc).__name__)
        raise DatabaseConnectionError("Unable to connect to MongoDB.") from None


async def check_database_health(client: AsyncMongoClient[dict[str, Any]] | None) -> bool:
    """Return True if the MongoDB client responds to `ping`, otherwise False."""
    if client is None:
        return False
    try:
        await client.admin.command("ping")
        return True
    except Exception as exc:
        logger.warning("MongoDB health check failed (%s).", type(exc).__name__)
        return False


async def ensure_collections_and_indexes(database: AsyncDatabase[dict[str, Any]]) -> dict[str, list[str]]:
    """Idempotently create required collections and indexes for ScamShield AI."""
    try:
        existing_collections = set(await database.list_collection_names())
        created_indexes: dict[str, list[str]] = {}

        for collection_name, indexes in COLLECTION_INDEX_MAP.items():
            if collection_name not in existing_collections:
                try:
                    await database.create_collection(collection_name)
                    logger.info("Created MongoDB collection '%s'.", collection_name)
                except CollectionInvalid:
                    # Collection was created concurrently or already exists.
                    pass

            collection = database[collection_name]
            index_names = await collection.create_indexes(indexes)
            created_indexes[collection_name] = list(index_names)
            logger.info(
                "Ensured %d index(es) on collection '%s'.",
                len(index_names),
                collection_name,
            )

        return created_indexes
    except (PyMongoError, OSError, TimeoutError) as exc:
        logger.error("Failed to initialize MongoDB collections/indexes (%s).", type(exc).__name__)
        raise DatabaseConnectionError("Failed to initialize MongoDB collections or indexes.") from None


async def connect_to_mongodb(
    settings: Settings,
) -> tuple[AsyncMongoClient[dict[str, Any]], AsyncDatabase[dict[str, Any]]]:
    """Validate configuration, create a single client, verify ping, and select database."""
    url, db_name = validate_mongo_config(settings.MONGODB_URL, settings.MONGODB_DATABASE)
    client = create_mongo_client(
        url=url,
        server_selection_timeout_ms=settings.MONGODB_SERVER_SELECTION_TIMEOUT_MS,
    )
    try:
        await verify_connection(client)
        database = client[db_name]
        logger.info("Connected to MongoDB database '%s'.", db_name)
        return client, database
    except Exception:
        await close_mongo_client(client)
        raise


async def close_mongo_client(client: AsyncMongoClient[dict[str, Any]] | None) -> None:
    """Close the async MongoDB client cleanly if initialized."""
    if client is None:
        return
    try:
        await client.close()
        logger.info("Closed MongoDB client connection.")
    except Exception as exc:
        logger.warning("Error while closing MongoDB client (%s).", type(exc).__name__)


def get_database(request: Request) -> AsyncDatabase[dict[str, Any]]:
    """FastAPI dependency returning the initialized application database handle."""
    database = getattr(request.app.state, "mongo_db", None)
    if database is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is unavailable.",
        )
    return database
