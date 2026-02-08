"""
CORS Middleware Configuration

Configures Cross-Origin Resource Sharing:
- Allowed origins from environment variable (strict in production)
- Allowed methods: GET, POST, PUT, PATCH, DELETE, OPTIONS
- Allowed headers: Authorization, Content-Type, X-Request-ID
- Credentials: True (for cookie-based auth if needed)
- Max age: 600 seconds (preflight cache)

Security considerations:
- Production: Strict origin whitelist from environment variable
- Development: Allow localhost for frontend development
- Credentials: Enabled for cookie-based sessions (if needed)
- Methods: RESTful verbs only
- Headers: Authorization, Content-Type, and custom headers

Environment variables:
- ALLOWED_ORIGINS: Comma-separated list of allowed origins
  Example: "https://app.acadionai.com,https://admin.acadionai.com"
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def add_cors_middleware(app: FastAPI) -> None:
    """
    Add CORS middleware to the FastAPI application.

    Allowed origins are loaded from settings.ALLOWED_ORIGINS (comma-separated).
    In production, this MUST be a strict whitelist of frontend domains.
    In development, localhost variants are acceptable.

    Args:
        app: FastAPI application instance.
    """
    # Parse allowed origins from config
    allowed_origins = settings.cors_origins

    # Validate configuration
    if not allowed_origins:
        logger.warning(
            "ALLOWED_ORIGINS is empty — CORS will block all cross-origin requests"
        )
        allowed_origins = []
    elif settings.is_production:
        # Production: Validate that no wildcard origins are present
        if "*" in allowed_origins:
            raise ValueError(
                "Wildcard CORS origin (*) is not allowed in production. "
                "Set ALLOWED_ORIGINS to specific domains."
            )
        logger.info(
            "CORS configured for production with %d allowed origins",
            len(allowed_origins),
        )
    else:
        logger.info(
            "CORS configured for %s environment with origins: %s",
            settings.APP_ENV,
            ", ".join(allowed_origins),
        )

    # Add CORS middleware with configuration
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,  # Required for cookies/Authorization header
        allow_methods=[
            "GET",
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
            "OPTIONS",
        ],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-ID",  # Correlation ID for request tracing
            "X-School-ID",  # Optional: Client-side school context (NOT trusted)
            "Accept",
            "Accept-Language",
            "Origin",
        ],
        expose_headers=[
            "X-Request-ID",  # Allow frontend to read correlation ID
            "X-RateLimit-Remaining",  # Rate limit info
            "X-RateLimit-Reset",  # Rate limit reset timestamp
        ],
        max_age=600,  # Preflight cache duration (10 minutes)
    )

    logger.info("CORS middleware registered successfully")