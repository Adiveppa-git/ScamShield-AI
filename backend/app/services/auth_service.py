"""Asynchronous authentication and user account service (Task 6.3).

Uses the existing `scamshield_ai.users` MongoDB collection and relies on the
unique `uq_users_email` index as final protection against concurrent duplicates.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
import secrets
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    hash_password,
    verify_dummy_password,
    verify_password,
)
from app.database.mongodb import USERS_COLLECTION
from app.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse, normalize_email

PUBLIC_USER_PROJECTION: dict[str, int] = {"hashed_password": 0}

# Unambiguous uppercase alphanumeric alphabet (excludes O/0 and I/1)
ACCOUNT_REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ACCOUNT_REF_RE = re.compile(r"^SS-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$")
_MAX_REF_RETRIES = 8


def generate_account_reference_id() -> str:
    """Generate a random human-readable account reference ID (e.g. SS-7K4M-P9Q2).

    Strictly a display/support identifier — never used for authentication or authorization.
    """
    part1 = "".join(secrets.choice(ACCOUNT_REF_ALPHABET) for _ in range(4))
    part2 = "".join(secrets.choice(ACCOUNT_REF_ALPHABET) for _ in range(4))
    return f"SS-{part1}-{part2}"


def _is_account_ref_duplicate(exc: DuplicateKeyError) -> bool:
    details = str(exc)
    key_pattern = getattr(exc, "details", None)
    if isinstance(key_pattern, dict):
        kp = key_pattern.get("keyPattern")
        if isinstance(kp, dict) and "account_reference_id" in kp:
            return True
    return "account_reference_id" in details or "uq_users_account_reference_id" in details


class DuplicateEmailError(Exception):
    """Raised when registering an email address that already exists."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials are invalid or a token references no user."""


class InactiveUserError(Exception):
    """Raised when an authenticated account has been deactivated."""


def to_user_response(doc: dict[str, Any]) -> UserResponse:
    """Map a MongoDB user document to the safe public `UserResponse` schema."""
    created_at = doc["created_at"]
    updated_at = doc.get("updated_at") or created_at
    return UserResponse(
        id=str(doc["_id"]),
        account_reference_id=doc.get("account_reference_id"),
        name=doc["name"],
        email=doc["email"],
        is_active=bool(doc.get("is_active", True)),
        created_at=created_at,
        updated_at=updated_at,
    )


async def find_user_by_email(
    database: AsyncDatabase[dict[str, Any]],
    email: str,
    *,
    include_password: bool = False,
) -> dict[str, Any] | None:
    """Retrieve a user document by normalized email address."""
    normalized = normalize_email(email)
    projection = None if include_password else PUBLIC_USER_PROJECTION
    return await database[USERS_COLLECTION].find_one({"email": normalized}, projection)


async def find_user_by_id(
    database: AsyncDatabase[dict[str, Any]],
    user_id: str,
) -> dict[str, Any] | None:
    """Retrieve a public user document by MongoDB ObjectId string."""
    try:
        object_id = ObjectId(user_id)
    except (InvalidId, TypeError):
        return None
    return await database[USERS_COLLECTION].find_one({"_id": object_id}, PUBLIC_USER_PROJECTION)


async def ensure_user_account_reference_id(
    database: AsyncDatabase[dict[str, Any]],
    user_doc: dict[str, Any],
) -> dict[str, Any]:
    """Idempotently assign a persistent `account_reference_id` if missing."""
    existing = user_doc.get("account_reference_id")
    if isinstance(existing, str) and ACCOUNT_REF_RE.match(existing):
        return user_doc

    collection = database[USERS_COLLECTION]
    if not hasattr(collection, "find_one_and_update"):
        return user_doc

    user_oid = user_doc["_id"]
    for _ in range(_MAX_REF_RETRIES):
        candidate = generate_account_reference_id()
        try:
            updated = await collection.find_one_and_update(
                {
                    "_id": user_oid,
                    "$or": [
                        {"account_reference_id": {"$exists": False}},
                        {"account_reference_id": None},
                        {"account_reference_id": ""},
                    ],
                },
                {"$set": {"account_reference_id": candidate}},
                projection=PUBLIC_USER_PROJECTION,
                return_document=ReturnDocument.AFTER,
            )
            if updated is not None:
                return updated
            # Another concurrent request assigned one first — reload cleanly
            refreshed = await collection.find_one({"_id": user_oid}, PUBLIC_USER_PROJECTION)
            if refreshed is not None:
                return refreshed
            return user_doc
        except DuplicateKeyError:
            continue
    return user_doc


async def backfill_missing_account_reference_ids(
    database: AsyncDatabase[dict[str, Any]],
) -> int:
    """Safely and idempotently assign reference IDs to any existing user missing one."""
    collection = database[USERS_COLLECTION]
    if not hasattr(collection, "find"):
        return 0

    assigned = 0
    cursor = collection.find(
        {
            "$or": [
                {"account_reference_id": {"$exists": False}},
                {"account_reference_id": None},
                {"account_reference_id": ""},
            ]
        },
        {"_id": 1, "account_reference_id": 1},
    )
    docs = await cursor.to_list(length=None)
    for doc in docs:
        updated = await ensure_user_account_reference_id(database, doc)
        if updated.get("account_reference_id"):
            assigned += 1
    return assigned


async def register_user(
    database: AsyncDatabase[dict[str, Any]],
    payload: UserRegister,
) -> UserResponse:
    """Register a new user account using Argon2id password hashing and UTC timestamps."""
    normalized_email = normalize_email(str(payload.email))
    now = datetime.now(timezone.utc)
    hashed_password = hash_password(payload.password)

    for _ in range(_MAX_REF_RETRIES):
        user_doc: dict[str, Any] = {
            "name": payload.name.strip(),
            "email": normalized_email,
            "hashed_password": hashed_password,
            "account_reference_id": generate_account_reference_id(),
            "created_at": now,
            "updated_at": now,
            "is_active": True,
        }

        try:
            result = await database[USERS_COLLECTION].insert_one(user_doc)
            user_doc["_id"] = result.inserted_id
            return to_user_response(user_doc)
        except DuplicateKeyError as exc:
            if _is_account_ref_duplicate(exc):
                continue
            raise DuplicateEmailError("An account with this email already exists.") from None

    raise RuntimeError("Unable to allocate a unique account reference ID.")


async def authenticate_user(
    database: AsyncDatabase[dict[str, Any]],
    payload: UserLogin,
) -> dict[str, Any]:
    """Verify email/password credentials without revealing whether the email exists."""
    user = await find_user_by_email(database, str(payload.email), include_password=True)
    if user is None:
        verify_dummy_password()
        raise InvalidCredentialsError("Invalid email or password.")

    stored_hash = user.get("hashed_password")
    if not isinstance(stored_hash, str) or not verify_password(payload.password, stored_hash):
        raise InvalidCredentialsError("Invalid email or password.")

    if not user.get("is_active", True):
        raise InvalidCredentialsError("Invalid email or password.")

    return user


async def login_user(
    database: AsyncDatabase[dict[str, Any]],
    payload: UserLogin,
    settings: Settings,
) -> TokenResponse:
    """Authenticate credentials and issue a signed JWT access token."""
    user = await authenticate_user(database, payload)
    user = await ensure_user_account_reference_id(database, user)
    access_token, expires_in = create_access_token(str(user["_id"]), settings)
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        user=to_user_response(user),
    )


async def get_authenticated_user(
    database: AsyncDatabase[dict[str, Any]],
    user_id: str,
) -> UserResponse:
    """Load an authenticated user from MongoDB and ensure the account is active."""
    user = await find_user_by_id(database, user_id)
    if user is None:
        raise InvalidCredentialsError("Invalid or expired access token.")
    if not user.get("is_active", True):
        raise InactiveUserError("This account is inactive.")
    user = await ensure_user_account_reference_id(database, user)
    return to_user_response(user)


async def update_user_name(
    database: AsyncDatabase[dict[str, Any]],
    *,
    user_id: str,
    name: str,
) -> UserResponse:
    """Update only the authenticated user's full name and `updated_at` timestamp."""
    try:
        object_id = ObjectId(user_id)
    except (InvalidId, TypeError):
        raise InvalidCredentialsError("Invalid or expired access token.") from None

    cleaned_name = name.strip()
    now = datetime.now(timezone.utc)
    updated = await database[USERS_COLLECTION].find_one_and_update(
        {"_id": object_id},
        {"$set": {"name": cleaned_name, "updated_at": now}},
        projection=PUBLIC_USER_PROJECTION,
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        raise InvalidCredentialsError("Invalid or expired access token.")
    if not updated.get("is_active", True):
        raise InactiveUserError("This account is inactive.")
    updated = await ensure_user_account_reference_id(database, updated)
    return to_user_response(updated)
