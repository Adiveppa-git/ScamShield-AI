"""Environment-based application configuration for ScamShield AI (Task 6.1).

Uses `pydantic-settings` to load optional overrides from environment variables
or a local `.env` file. No database credentials or JWT secrets are hardcoded.
MongoDB and JWT runtime logic are intentionally deferred to Tasks 6.2 and 6.3.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed runtime settings loaded safely from environment variables."""

    APP_NAME: str = "ScamShield AI"
    APP_DESCRIPTION: str = (
        "Multi-Channel Cyber Fraud Detection and Investigation Platform — Backend API"
    )
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # Comma-separated list of explicitly allowed frontend origins (no wildcard with credentials)
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    CORS_ALLOW_CREDENTIALS: bool = True

    # MongoDB configuration (Task 6.2 — never hardcode credentials or URIs in source)
    MONGODB_URL: str = ""
    MONGODB_DATABASE: str = "scamshield_ai"
    MONGODB_SERVER_SELECTION_TIMEOUT_MS: int = 5000

    # JWT Authentication configuration (Task 6.3 — never hardcode real secrets in source)
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @field_validator("API_V1_PREFIX")
    @classmethod
    def validate_prefix(cls, value: str) -> str:
        prefix = value.strip()
        if not prefix.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'.")
        return prefix.rstrip("/") or "/api/v1"

    @field_validator("MONGODB_URL")
    @classmethod
    def normalize_mongo_url(cls, value: str) -> str:
        return value.strip()

    @field_validator("MONGODB_DATABASE")
    @classmethod
    def validate_mongo_database(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("MONGODB_DATABASE must not be empty.")
        if any(ch in name for ch in ("/", "\\", ".", '"', "$", " ")):
            raise ValueError("MONGODB_DATABASE contains invalid characters.")
        return name

    @field_validator("MONGODB_SERVER_SELECTION_TIMEOUT_MS")
    @classmethod
    def validate_mongo_timeout(cls, value: int) -> int:
        if value < 500 or value > 60000:
            raise ValueError(
                "MONGODB_SERVER_SELECTION_TIMEOUT_MS must be between 500 and 60000 ms."
            )
        return value

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def normalize_jwt_secret(cls, value: str) -> str:
        return value.strip()

    @field_validator("JWT_ALGORITHM")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        alg = value.strip().upper()
        if alg not in {"HS256", "HS384", "HS512"}:
            raise ValueError("JWT_ALGORITHM must be one of: HS256, HS384, HS512.")
        return alg

    @field_validator("ACCESS_TOKEN_EXPIRE_MINUTES")
    @classmethod
    def validate_token_expiry(cls, value: int) -> int:
        if value < 1 or value > 1440:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be between 1 and 1440.")
        return value

    @model_validator(mode="after")
    def validate_cors_security(self) -> Settings:
        origins = [item.strip() for item in self.CORS_ORIGINS.split(",") if item.strip()]
        if self.CORS_ALLOW_CREDENTIALS and "*" in origins:
            raise ValueError(
                "Wildcard CORS origin ('*') is not permitted when credentials are enabled."
            )
        insecure_markers = (
            "replace-with",
            "changeme",
            "your-secret",
            "example-secret",
            "placeholder",
        )
        secret = self.JWT_SECRET_KEY
        is_prod = self.APP_ENV.strip().lower() in {"prod", "production"}
        if secret:
            lowered = secret.lower()
            if len(secret) < 32 or any(marker in lowered for marker in insecure_markers):
                raise ValueError(
                    "JWT_SECRET_KEY is too weak or uses an insecure placeholder (minimum 32 characters)."
                )
        elif is_prod:
            raise ValueError("JWT_SECRET_KEY must be set in production environments.")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins as a cleaned list."""
        return [item.strip() for item in self.CORS_ORIGINS.split(",") if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
