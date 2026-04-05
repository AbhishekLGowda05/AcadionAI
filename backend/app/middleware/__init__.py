# Middleware - Request processing pipeline
"""
Middleware Package

Centralized middleware registration for the FastAPI application.

Middleware execution order (CRITICAL — DO NOT CHANGE):
    1. Body Size Limit      (reject oversized payloads before any other read)
    2. CORS                 (allow cross-origin requests)
    3. Request Logging      (log all requests/responses)
    4. Authentication       (verify JWT tokens)
    5. School Context       (load school configuration)
    6. Rate Limiter         (enforce request quotas)

Each middleware dependency is clearly documented in their respective modules.

Usage::

    from app.middleware import setup_middleware

    app = FastAPI()
    setup_middleware(app)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.logging import get_logger
from app.middleware.auth import add_authentication_middleware
from app.middleware.body_size_limit import BodySizeLimitMiddleware
from app.middleware.cors import add_cors_middleware
from app.middleware.rate_limiter import add_rate_limiter_middleware
from app.middleware.request_logging import add_request_logging_middleware
from app.middleware.school_context import add_school_context_middleware

if TYPE_CHECKING:
    from fastapi import FastAPI

logger = get_logger(__name__)


def setup_middleware(app: "FastAPI") -> None:
    """
    Register all middleware in the correct order.

    Middleware are executed in REVERSE order of registration with
    ``add_middleware``::

        Register order:  BodySize → CORS → Logging → Auth → Context → RateLimiter
        Execute order:   RateLimiter → Context → Auth → Logging → CORS → BodySize

    ``BodySizeLimitMiddleware`` is registered first so it executes **last**
    in registration terms — i.e. it wraps everything else and is therefore
    the very first middleware the raw request hits.

    Args:
        app: FastAPI application instance.
    """
    logger.info("Registering middleware stack...")

    # Register in REVERSE order of desired execution.
    add_rate_limiter_middleware(app)        # Executes 1st (innermost)
    add_school_context_middleware(app)      # Executes 2nd
    add_authentication_middleware(app)      # Executes 3rd
    add_request_logging_middleware(app)     # Executes 4th
    add_cors_middleware(app)               # Executes 5th

    # Body size limit MUST be outermost — registered last, executes first.
    app.add_middleware(BodySizeLimitMiddleware)  # Executes 6th (outermost)

    logger.info("Middleware stack registered successfully")


__all__ = [
    "setup_middleware",
    "BodySizeLimitMiddleware",
    "add_cors_middleware",
    "add_request_logging_middleware",
    "add_authentication_middleware",
    "add_school_context_middleware",
    "add_rate_limiter_middleware",
]