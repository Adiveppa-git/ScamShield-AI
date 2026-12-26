"""Asynchronous authentication and user account service (Task 6.3).

Uses the existing `scamshield_ai.users` MongoDB collection and relies on the
unique `uq_users_email` index as final protection against concurrent duplicates.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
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


async def register_user(
    database: AsyncDatabase[dict[str, Any]],
    payload: UserRegister,
) -> UserResponse:
    """Register a new user account using Argon2id password hashing and UTC timestamps."""
    normalized_email = normalize_email(str(payload.email))
    now = datetime.now(timezone.utc)

    user_doc: dict[str, Any] = {
        "name": payload.name.strip(),
        "email": normalized_email,
        "hashed_password": hash_password(payload.password),
        "created_at": now,
        "updated_at": now,
        "is_active": True,
    }

    try:
        result = await database[USERS_COLLECTION].insert_one(user_doc)
    except DuplicateKeyError:
        raise DuplicateEmailError("An account with this email already exists.") from None

    user_doc["_id"] = result.inserted_id
    return to_user_response(user_doc)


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
    return to_user_response(user)
