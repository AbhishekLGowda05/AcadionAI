"""
FastAPI Application Entry Point

Initialises the FastAPI app, registers middleware, startup/shutdown events,
configures CORS, exception handlers, and exposes a health-check endpoint.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.events import lifespan
from app.core.exceptions import AcadionAIException, RateLimitExceededError
from app.core.logging import (
    clear_request_context,
    get_logger,
    log_request,
    set_request_context,
    setup_logging,
)
from app.core.security import decode_jwt_unverified, generate_request_id

import app.db.model_registry


# ---------------------------------------------------------------------------
# Initialise logging early so startup messages are captured
# ---------------------------------------------------------------------------
setup_logging(log_level=settings.LOG_LEVEL)
logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Create FastAPI Application
# ---------------------------------------------------------------------------
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/api/docs" if settings.is_development else None,
    redoc_url="/api/redoc" if settings.is_development else None,
    openapi_url="/api/openapi.json" if settings.is_development else None,
    lifespan=lifespan,
)

# ---------------------------------------------------------------------------
# CORS Middleware
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID", "X-Response-Time", "Retry-After"],
    max_age=600,
)

# ---------------------------------------------------------------------------
# ✅ NEW: Authentication, School Context, and Rate Limiter Middleware
# ---------------------------------------------------------------------------
from app.middleware.rate_limiter import RateLimiterMiddleware
from app.middleware.school_context import SchoolContextMiddleware
from app.middleware.auth import AuthenticationMiddleware

# IMPORTANT: Register in REVERSE order (middleware execute in reverse order of registration)
# Execution order will be: Auth → School Context → Rate Limiter
app.add_middleware(RateLimiterMiddleware)      # Executes 3rd (innermost)
app.add_middleware(SchoolContextMiddleware)    # Executes 2nd
app.add_middleware(AuthenticationMiddleware)   # Executes 1st (outermost)

logger.info("Middleware stack registered: Auth → School Context → Rate Limiter")

# ---------------------------------------------------------------------------
# Request Logging & Context Middleware (Your existing implementation)
# ---------------------------------------------------------------------------
@app.middleware("http")
async def logging_and_context_middleware(request: Request, call_next):  # noqa: ANN001
    """
    Runs on EVERY request:
    1. Generate / extract request ID
    2. Decode JWT (lightweight, no verification) for logging context
    3. Log request with timing
    4. Add response headers

    NOTE: This runs AFTER the AuthenticationMiddleware, so request.state
    will already have user_id and school_id from verified JWT if on a protected route.
    """
    import time

    request_id = request.headers.get("X-Request-ID") or generate_request_id()
    start = time.monotonic()

    # Use values from request.state if already set by AuthenticationMiddleware
    school_id = getattr(request.state, "school_id", "")
    user_id = getattr(request.state, "user_id", "")

    # Fallback: Lightweight JWT decode for logging context on public routes
    if not user_id:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:]
            claims = decode_jwt_unverified(token)
            user_id = claims.get("sub", "")
            app_meta = claims.get("app_metadata", {})
            school_id = app_meta.get("school_id", "")

    set_request_context(school_id=school_id, user_id=user_id, request_id=request_id)

    try:
        response = await call_next(request)
    finally:
        duration_ms = (time.monotonic() - start) * 1000
        log_request(
            logger,
            method=request.method,
            path=request.url.path,
            status_code=getattr(response, "status_code", 500) if "response" in dir() else 500,
            duration_ms=duration_ms,
        )
        clear_request_context()

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Response-Time"] = f"{duration_ms:.0f}ms"
    return response


# ---------------------------------------------------------------------------
# Global Exception Handlers
# ---------------------------------------------------------------------------
@app.exception_handler(AcadionAIException)
async def acadion_exception_handler(request: Request, exc: AcadionAIException) -> JSONResponse:
    """Handle all custom AcadionAI exceptions with consistent JSON responses."""
    logger.warning(
        "AcadionAI exception: %s [%s]",
        exc.error_code,
        exc.message,
        extra={"details": exc.details},
    )
    response = exc.to_json_response()
    # Add Retry-After header for rate limit errors
    if isinstance(exc, RateLimitExceededError):
        response.headers["Retry-After"] = str(exc.retry_after)
    return response


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all for unhandled exceptions — return safe 500 response."""
    logger.error("Unhandled exception: %s", exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
            "status_code": 500,
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        },
    )


# ---------------------------------------------------------------------------
# Health Check (no authentication required)
# ---------------------------------------------------------------------------
@app.get("/health", tags=["System"])
async def health_check() -> dict[str, Any]:
    """
    Health check endpoint used by Render to verify the application is running.

    Performs real connectivity checks against PostgreSQL and Redis so
    Render's health probes detect degraded infrastructure.

    Returns:
        JSON with status, version, environment, and component health.
    """
    from app.db.session import check_db_health
    from app.infrastructure.redis_client import get_raw_redis

    db_healthy = await check_db_health()

    redis_healthy = False
    try:
        raw_redis = get_raw_redis()
        redis_healthy = bool(await raw_redis.ping())
    except Exception:
        redis_healthy = False

    overall = "healthy" if (db_healthy and redis_healthy) else "degraded"

    response: dict[str, Any] = {
        "status": overall,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "checks": {
            "database": "ok" if db_healthy else "fail",
            "redis": "ok" if redis_healthy else "fail",
        },
    }

    if overall == "degraded":
        logger.warning(
            "Health check degraded: db=%s redis=%s",
            "ok" if db_healthy else "fail",
            "ok" if redis_healthy else "fail",
        )

    return response


@app.get("/", tags=["System"])
async def root() -> dict[str, str]:
    """Root endpoint with basic API information."""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/api/docs" if settings.is_development else "disabled",
    }


# ---------------------------------------------------------------------------
# Include API routers
# ---------------------------------------------------------------------------
from app.api.router import api_router  # noqa: E402

app.include_router(api_router, prefix="/api")