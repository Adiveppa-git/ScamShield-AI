"""Authentication API router for ScamShield AI (Task 6.3).

Endpoints mounted under `/api/v1/auth`:
    - POST /api/v1/auth/register — Register a new user account (HTTP 201 / 409)
    - POST /api/v1/auth/login    — Authenticate and issue Bearer JWT (HTTP 200 / 401)
    - GET  /api/v1/auth/me       — Return authenticated active user profile (HTTP 200 / 401 / 403)
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.asynchronous.database import AsyncDatabase

from app.api.dependencies import get_current_active_user, get_runtime_settings
from app.core.config import Settings
from app.core.security import AuthConfigurationError
from app.database.mongodb import get_database
from app.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse
from app.services.auth_service import (
    DuplicateEmailError,
    InvalidCredentialsError,
    login_user,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
    responses={
        status.HTTP_409_CONFLICT: {"description": "Email address is already registered."},
    },
)
async def register(
    payload: UserRegister,
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
) -> UserResponse:
    """Create a user account with normalized email and Argon2id password hash."""
    try:
        return await register_user(database, payload)
    except DuplicateEmailError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from None


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user and issue JWT access token",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Invalid email or password."},
    },
)
async def login(
    payload: UserLogin,
    database: AsyncDatabase[dict[str, Any]] = Depends(get_database),
    settings: Settings = Depends(get_runtime_settings),
) -> TokenResponse:
    """Verify credentials and return a signed Bearer JWT access token."""
    try:
        return await login_user(database, payload, settings)
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except AuthConfigurationError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable.",
        ) from None


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated user profile",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Missing, invalid, or expired token."},
        status.HTTP_403_FORBIDDEN: {"description": "Account is inactive."},
    },
)
async def read_current_user(
    current_user: UserResponse = Depends(get_current_active_user),
) -> UserResponse:
    """Return safe profile details for the currently authenticated active user."""
    return current_user
