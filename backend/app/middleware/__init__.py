# Middleware - Request processing pipeline
"""
Middleware Package

Centralized middleware registration for the FastAPI application.

Middleware execution order (CRITICAL — DO NOT CHANGE):
    1. CORS                    (allow cross-origin requests)
    2. Request Logging         (log all requests/responses)
    3. Authentication          (verify JWT tokens)
    4. School Context          (load school configuration)
    5. Rate Limiter            (enforce request quotas)

Each middleware dependency is clearly documented in their respective modules.

Usage:
    from app.middleware import setup_middleware

    app = FastAPI()
    setup_middleware(app)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.logging import get_logger
from app.middleware.auth import add_authentication_middleware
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

    Middleware are executed in REVERSE order of registration:
    - Last registered = First executed
    - First registered = Last executed

    Therefore, we register in REVERSE order of desired execution:
        Register:  CORS → Logging → Auth → Context → RateLimiter
        Executes:  RateLimiter → Context → Auth → Logging → CORS

    Args:
        app: FastAPI application instance.
    """
    logger.info("Registering middleware stack...")

    # Register in REVERSE order
    add_rate_limiter_middleware(app)  # Executes 1st (innermost)
    add_school_context_middleware(app)  # Executes 2nd
    add_authentication_middleware(app)  # Executes 3rd
    add_request_logging_middleware(app)  # Executes 4th
    add_cors_middleware(app)  # Executes 5th (outermost)

    logger.info("Middleware stack registered successfully")


__all__ = [
    "setup_middleware",
    "add_cors_middleware",
    "add_request_logging_middleware",
    "add_authentication_middleware",
    "add_school_context_middleware",
    "add_rate_limiter_middleware",
]