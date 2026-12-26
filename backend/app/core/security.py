"""Password hashing (Argon2id) and JWT security utilities for ScamShield AI (Task 6.3).

Security guarantees:
    - Passwords are hashed using Argon2id via `pwdlib[argon2]`.
    - Plaintext passwords and JWT secrets are never logged or returned.
    - JWT verification strictly enforces the configured symmetric algorithm,
      rejecting `'none'` and arbitrary algorithm headers.
    - Signature, expiration (`exp`), issued-at (`iat`), subject (`sub`), and
      token type (`type == 'access'`) are all required and verified.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from jwt.exceptions import PyJWTError
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import Settings

ALLOWED_JWT_ALGORITHMS = frozenset({"HS256", "HS384", "HS512"})
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
MIN_JWT_SECRET_LENGTH = 32
INSECURE_SECRET_MARKERS = (
    "replace-with",
    "changeme",
    "your-secret",
    "example-secret",
    "placeholder",
)

_password_hasher = PasswordHash((Argon2Hasher(),))
_dummy_hash_cache: str | None = None


class AuthConfigurationError(RuntimeError):
    """Raised when JWT signing/verification configuration is missing or weak."""


class InvalidTokenError(Exception):
    """Raised when a Bearer JWT is missing, malformed, tampered, or expired."""


def validate_password_input(password: str) -> str:
    """Validate password length and safety rules before hashing."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must not be empty.")
    if "\x00" in password:
        raise ValueError("Password contains invalid null characters.")
    if not password.strip():
        raise ValueError("Password must not consist solely of whitespace.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"Password must not exceed {MAX_PASSWORD_LENGTH} characters.")
    return password


def hash_password(password: str) -> str:
    """Hash a validated plaintext password using Argon2id."""
    validated = validate_password_input(password)
    return _password_hasher.hash(validated)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    if (
        not isinstance(plain_password, str)
        or not plain_password
        or len(plain_password) > MAX_PASSWORD_LENGTH
        or "\x00" in plain_password
        or not isinstance(hashed_password, str)
        or not hashed_password
    ):
        return False
    try:
        return bool(_password_hasher.verify(plain_password, hashed_password))
    except (UnknownHashError, ValueError, TypeError):
        return False


def verify_dummy_password() -> None:
    """Perform a dummy Argon2 verification to reduce user-enumeration timing signals."""
    global _dummy_hash_cache
    if _dummy_hash_cache is None:
        _dummy_hash_cache = _password_hasher.hash("scamshield-timing-mitigation-dummy-secret")
    verify_password("invalid-dummy-attempt", _dummy_hash_cache)


def validate_jwt_settings(settings: Settings) -> tuple[str, str]:
    """Validate JWT secret strength and algorithm allowlist without echoing secrets."""
    secret = (settings.JWT_SECRET_KEY or "").strip()
    algorithm = (settings.JWT_ALGORITHM or "").strip().upper()

    if algorithm not in ALLOWED_JWT_ALGORITHMS:
        raise AuthConfigurationError("Unsupported JWT algorithm configured.")
    if not secret:
        raise AuthConfigurationError(
            "JWT authentication is not configured. Set the JWT_SECRET_KEY environment variable."
        )
    lowered = secret.lower()
    if len(secret) < MIN_JWT_SECRET_LENGTH or any(
        marker in lowered for marker in INSECURE_SECRET_MARKERS
    ):
        raise AuthConfigurationError(
            "JWT_SECRET_KEY is too weak or uses an insecure placeholder."
        )
    return secret, algorithm


def create_access_token(
    subject: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a signed JWT access token and return `(token, expires_in_seconds)`."""
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("Token subject must be a non-empty string.")

    secret, algorithm = validate_jwt_settings(settings)
    now = datetime.now(timezone.utc)
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    expires_in = int(delta.total_seconds())
    payload: dict[str, Any] = {
        "sub": subject.strip(),
        "type": "access",
        "iat": now,
        "exp": now + delta,
    }
    token = jwt.encode(payload, secret, algorithm=algorithm)
    return token, expires_in


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify and decode a Bearer JWT access token strictly against configured settings."""
    if not isinstance(token, str) or not token.strip():
        raise InvalidTokenError("Invalid or expired access token.")

    secret, algorithm = validate_jwt_settings(settings)

    try:
        header = jwt.get_unverified_header(token)
        token_alg = header.get("alg")
        if not isinstance(token_alg, str) or token_alg != algorithm:
            raise InvalidTokenError("Invalid or expired access token.")

        payload = jwt.decode(
            token,
            secret,
            algorithms=[algorithm],
            options={"require": ["sub", "iat", "exp", "type"]},
        )
    except InvalidTokenError:
        raise
    except (PyJWTError, ValueError, TypeError):
        raise InvalidTokenError("Invalid or expired access token.") from None

    subject = payload.get("sub")
    if payload.get("type") != "access" or not isinstance(subject, str) or not subject.strip():
        raise InvalidTokenError("Invalid or expired access token.")

    return payload
