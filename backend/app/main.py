"""FastAPI application entry point for ScamShield AI (Tasks 6.1–6.4).

Provides:
    - Clean lifespan startup/shutdown hooks managing async PyMongo and ML models.
    - Idempotent creation of `users` and `analysis_history` collections and indexes.
    - One-time startup loading of email, message, and URL ML detection pipelines.
    - Environment-configured CORS middleware (explicit origins, no wildcard + creds).
    - Centralized, safe JSON error handling (HTTP, validation, internal errors).
    - `GET /health` liveness endpoint (independent of MongoDB and ML models).
    - `GET /health/database` readiness endpoint verifying live MongoDB connectivity.
    - `/api/v1` router mounting authentication (Task 6.3) and detection (Task 6.4).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import api_v1_router
from app.core.config import Settings, get_settings
from app.database.mongodb import (
    check_database_health,
    close_mongo_client,
    connect_to_mongodb,
    ensure_collections_and_indexes,
)
from app.services.auth_service import backfill_missing_account_reference_ids
from app.services.model_loader import load_all_models

logger = logging.getLogger("scamshield_ai")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

HTTP_STATUS_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMIT_EXCEEDED",
    500: "INTERNAL_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


def _error_payload(code: str, message: str, details: list[dict[str, str]] | None = None) -> dict:
    """Build consistent JSON error envelope matching docs/api-design.md."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details if details is not None else [],
        }
    }


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        logger.info("Starting %s v%s (env=%s)", cfg.APP_NAME, cfg.APP_VERSION, cfg.APP_ENV)
        client = None
        try:
            client, database = await connect_to_mongodb(cfg)
            app_instance.state.mongo_client = client
            app_instance.state.mongo_db = database
            await ensure_collections_and_indexes(database)
            backfilled = await backfill_missing_account_reference_ids(database)
            if backfilled:
                logger.info("Backfilled account reference IDs for %d existing user(s).", backfilled)
            app_instance.state.ml_models = load_all_models(
                message_model_version=cfg.MESSAGE_MODEL_VERSION
            )
            yield
        except Exception:
            await close_mongo_client(client)
            app_instance.state.mongo_client = None
            app_instance.state.mongo_db = None
            app_instance.state.ml_models = None
            raise
        else:
            await close_mongo_client(app_instance.state.mongo_client)
            app_instance.state.mongo_client = None
            app_instance.state.mongo_db = None
            app_instance.state.ml_models = None
        finally:
            logger.info("Shutting down %s v%s", cfg.APP_NAME, cfg.APP_VERSION)

    application = FastAPI(
        title=cfg.APP_NAME,
        description=cfg.APP_DESCRIPTION,
        version=cfg.APP_VERSION,
        debug=cfg.DEBUG,
        lifespan=lifespan,
    )
    application.state.settings = cfg
    application.state.mongo_client = None
    application.state.mongo_db = None
    application.state.ml_models = None

    # Explicit CORS allowlist from environment configuration (never "*" with credentials)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=cfg.CORS_ALLOW_CREDENTIALS,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )

    # Defensive HTTP security headers (Milestone 9, Task 9.4)
    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.path.startswith(cfg.API_V1_PREFIX):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    # Centralized HTTP exception handler
    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        code = HTTP_STATUS_CODES.get(exc.status_code, "HTTP_ERROR")
        message = str(exc.detail) if exc.detail else "Request failed."
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(code=code, message=message),
            headers=exc.headers,
        )

    # Centralized request validation error handler (safe summary, no internal paths/traces)
    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(part) for part in err.get("loc", []) if part != "body") or "request",
                "issue": str(err.get("msg", "Invalid value.")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_error_payload(
                code="VALIDATION_ERROR",
                message="Request validation failed.",
                details=details,
            ),
        )

    # Centralized fallback handler for unexpected internal errors (never leaks stack traces)
    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.exception("Unhandled exception during %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                code="INTERNAL_ERROR",
                message="An unexpected internal server error occurred.",
            ),
        )

    # Task 6.1 root health-check endpoint (independent of MongoDB, auth, and ML models)
    @application.get("/health", tags=["Health"], summary="Service health check")
    async def health_check() -> dict[str, str]:
        return {
            "status": "healthy",
            "application": cfg.APP_NAME,
            "version": cfg.APP_VERSION,
        }

    # Task 6.2 MongoDB readiness endpoint (never exposes credentials, URIs, or stack traces)
    @application.get(
        "/health/database",
        tags=["Health"],
        summary="Database connectivity health check",
        responses={
            status.HTTP_503_SERVICE_UNAVAILABLE: {
                "description": "Database connection is unavailable.",
            }
        },
    )
    async def database_health_check(request: Request) -> JSONResponse:
        client = getattr(request.app.state, "mongo_client", None)
        is_connected = await check_database_health(client)
        if not is_connected:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "status": "unavailable",
                    "database": "disconnected",
                    "message": "Database connection is unavailable.",
                },
            )
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "healthy",
                "database": "connected",
            },
        )

    # Mount modular API v1 router (endpoints added in Tasks 6.3–6.5)
    application.include_router(api_v1_router, prefix=cfg.API_V1_PREFIX)

    return application


app = create_app()
