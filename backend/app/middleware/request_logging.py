"""
Request Logging Middleware

Logs every request with:
- Correlation ID (generated or extracted from X-Request-ID header)
- Method, path, status code, response time
- School ID and user ID (from auth context)
- Client IP and User-Agent
- Request body size (not content, for security)
- Error details (if status >= 400)

Format: JSON structured logging for Render log aggregation.
"""

from __future__ import annotations

import time
import uuid
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.logging import get_logger

logger = get_logger(__name__)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware that logs all incoming requests and outgoing responses.

    Adds correlation ID to request.state for downstream use.
    Logs are structured JSON for easy querying in log aggregation systems.
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(
        self, request: Request, call_next: Callable
    ) -> Response:
        """
        Log request/response with timing and context.

        Args:
            request: Incoming HTTP request.
            call_next: Next middleware/route handler in chain.

        Returns:
            HTTP response from downstream handler.
        """
        # ---- Generate or extract correlation ID ----
        correlation_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.correlation_id = correlation_id

        # ---- Extract client info ----
        client_ip = self._get_client_ip(request)
        user_agent = request.headers.get("User-Agent", "unknown")

        # ---- Start timing ----
        start_time = time.time()

        # ---- Log incoming request (INFO level) ----
        logger.info(
            "Incoming request",
            extra={
                "correlation_id": correlation_id,
                "method": request.method,
                "path": request.url.path,
                "query_params": dict(request.query_params),
                "client_ip": client_ip,
                "user_agent": user_agent,
            },
        )

        # ---- Process request through downstream handlers ----
        try:
            response = await call_next(request)
        except Exception as exc:
            # ---- Log unhandled exceptions (ERROR level) ----
            duration_ms = (time.time() - start_time) * 1000
            logger.error(
                "Request failed with unhandled exception",
                extra={
                    "correlation_id": correlation_id,
                    "method": request.method,
                    "path": request.url.path,
                    "client_ip": client_ip,
                    "duration_ms": round(duration_ms, 2),
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                },
                exc_info=True,  # Include stack trace
            )
            raise  # Re-raise for FastAPI's exception handler

        # ---- Calculate response time ----
        duration_ms = (time.time() - start_time) * 1000

        # ---- Extract auth context (if available) ----
        user_id = getattr(request.state, "user_id", None)
        school_id = getattr(request.state, "school_id", None)

        # ---- Determine log level based on status code ----
        if response.status_code >= 500:
            log_level = "error"
        elif response.status_code >= 400:
            log_level = "warning"
        else:
            log_level = "info"

        # ---- Log response ----
        log_method = getattr(logger, log_level)
        log_method(
            "Request completed",
            extra={
                "correlation_id": correlation_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round(duration_ms, 2),
                "client_ip": client_ip,
                "user_id": user_id,
                "school_id": school_id,
            },
        )

        # ---- Add correlation ID to response headers ----
        response.headers["X-Request-ID"] = correlation_id

        return response

    @staticmethod
    def _get_client_ip(request: Request) -> str:
        """
        Extract client IP address from request.

        Checks headers in order (for proxies/load balancers):
        1. X-Forwarded-For (most common behind proxies)
        2. X-Real-IP (nginx proxy)
        3. request.client.host (direct connection)

        Args:
            request: FastAPI request object.

        Returns:
            Client IP address as string.
        """
        # Check X-Forwarded-For header (comma-separated list, first is client)
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            # Take first IP (original client)
            client_ip = forwarded_for.split(",")[0].strip()
            return client_ip

        # Check X-Real-IP header (nginx)
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip

        # Fallback to direct connection
        if request.client:
            return request.client.host

        return "unknown"


def add_request_logging_middleware(app: ASGIApp) -> None:
    """
    Register request logging middleware with the FastAPI app.

    Args:
        app: FastAPI application instance.
    """
    app.add_middleware(RequestLoggingMiddleware)
    logger.info("Request logging middleware registered successfully")