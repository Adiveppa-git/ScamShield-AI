"""Reusable FastAPI authentication dependencies for protected endpoints (Task 6.3).

Uses `HTTPBearer` so JSON login (`POST /api/v1/auth/login`) works cleanly in
Swagger UI without requiring form-encoded credentials or `python-multipart`.
Reusable for future Tasks 6.4–6.5 detection and analysis-history endpoints.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings, get_settings
from app.core.security import AuthConfigurationError, InvalidTokenError, decode_access_token
from app.database.mongodb import get_database
from app.schemas.auth import UserResponse
from app.services.auth_service import (
    InactiveUserError,
    InvalidCredentialsError,
    get_authenticated_user,
)

TOKEN_URL = "/api/v1/auth/login"

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    description=f"Paste the JWT access_token returned by POST {TOKEN_URL}",
)


def _unauthorized(detail: str = "Could not validate credentials.") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_runtime_settings(request: Request) -> Settings:
    """Return the Settings instance attached to the app (or cached default)."""
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def get_token_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_runtime_settings),
) -> dict[str, Any]:
    """Extract and strictly verify the Bearer JWT payload."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise _unauthorized("Authentication token is missing.")
    try:
        return decode_access_token(credentials.credentials, settings)
    except AuthConfigurationError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable.",
        ) from None
    except InvalidTokenError:
        raise _unauthorized("Invalid or expired access token.") from None


async def get_current_user(
    payload: dict[str, Any] = Depends(get_token_payload),
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> UserResponse:
    """Retrieve the authenticated active user profile from MongoDB."""
    user_id = str(payload["sub"])
    try:
        return await get_authenticated_user(database, user_id)
    except InvalidCredentialsError:
        raise _unauthorized("Invalid or expired access token.") from None
    except InactiveUserError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        ) from None


async def get_current_active_user(
    current_user: UserResponse = Depends(get_current_user),
) -> UserResponse:
    """Alias enforcing active-user status for protected API routes."""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        )
    return current_user
