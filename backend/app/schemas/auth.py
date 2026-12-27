"""Pydantic v2 schemas for user authentication and public profiles (Task 6.3).

Public response schemas intentionally exclude `password` and `hashed_password`.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, validate_password_input


def normalize_email(value: str) -> str:
    """Normalize email addresses consistently (trim whitespace and lowercase)."""
    return value.strip().lower()


class UserRegister(BaseModel):
    """Request schema for POST /api/v1/auth/register."""

    name: str = Field(..., min_length=2, max_length=100, description="User display name")
    email: EmailStr = Field(..., description="Valid email address (normalized to lowercase)")
    password: str = Field(
        ...,
        min_length=MIN_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
        description="Account password (8–128 characters)",
    )

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value: object) -> object:
        if isinstance(value, str):
            trimmed = value.strip()
            if not trimmed:
                raise ValueError("Name must not be empty.")
            return trimmed
        return value

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, value: object) -> object:
        if isinstance(value, str):
            return normalize_email(value)
        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_input(value)


class UserLogin(BaseModel):
    """Request schema for POST /api/v1/auth/login."""

    email: EmailStr = Field(..., description="Registered email address")
    password: str = Field(
        ...,
        min_length=1,
        max_length=MAX_PASSWORD_LENGTH,
        description="Account password",
    )

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, value: object) -> object:
        if isinstance(value, str):
            return normalize_email(value)
        return value

    @field_validator("password")
    @classmethod
    def reject_null_byte(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Password contains invalid characters.")
        return value


class UserProfileUpdate(BaseModel):
    """Request schema for PATCH /api/v1/auth/me (full name only; rejects extra fields)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=100, description="Updated display name")

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, value: object) -> object:
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError("Name contains invalid characters.")
            trimmed = value.strip()
            if not trimmed:
                raise ValueError("Name must not be empty.")
            return trimmed
        return value


class UserResponse(BaseModel):
    """Public user profile response schema (never exposes passwords or hashes)."""

    model_config = ConfigDict(extra="ignore")

    id: str
    account_reference_id: str | None = None
    name: str
    email: EmailStr
    is_active: bool = True
    created_at: datetime
    updated_at: datetime


class TokenResponse(BaseModel):
    """Response schema for POST /api/v1/auth/login."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
