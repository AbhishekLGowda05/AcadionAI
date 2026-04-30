"""
Authentication Middleware

Runs on EVERY request (except health check and webhook endpoints).

Responsibilities:
- Extract Bearer token from Authorization header
- Verify JWT signature using Supabase public key (ES256 via JWKS, or HS256 legacy)
- Decode claims: sub (user_id), school_id, role, email, exp
- Reject expired or malformed tokens with 401
- Validate role against the canonical ALLOWED_ROLES set
- Attach verified claims to request.state for downstream use

CRITICAL: school_id is ALWAYS extracted from the verified JWT.
Never trust school_id from request body, query params, or headers.

Exempted paths:

- /health
- /docs, /redoc, /openapi.json (API documentation)
- /api/v1/finance/webhooks/* (webhook endpoints use HMAC signature verification)
- /auth/* (login, signup, password reset)


Performance: ~1-2 ms per request (JWT verification is fast).
"""

from __future__ import annotations

from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp

from app.core.constants import ALLOWED_ROLES
from app.core.exceptions import (
    AuthenticationError,
    InvalidTokenError,
    TokenExpiredError,
)
from app.core.logging import get_logger
from app.core.security import extract_user_claims, verify_supabase_jwt

logger = get_logger(__name__)


# Paths that bypass authentication (public endpoints)
PUBLIC_PATHS = {
    "/health",
    "/",
    "/docs",
    "/api/docs",
    "/redoc",
    "/openapi.json",
}

# Auth routes that must NOT require JWT on the middleware (body-based or pre-login).
# NOTE: Do not use prefix "/api/v1/auth/" — that would exempt GET /auth/me and break
# request.state.school_id for SchoolContextMiddleware (403 + "school_id missing" warnings).
PUBLIC_AUTH_UNAUTHENTICATED_PATHS: frozenset[str] = frozenset(
    {
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/forgot-password",
        "/api/v1/auth/verify-otp",
        "/api/v1/auth/reset-password",
    }
)

# Path prefixes that bypass authentication (non-auth)
PUBLIC_PATH_PREFIXES = (

    "/api/v1/auth/",  # Login, signup, password reset
    "/api/v1/finance/webhooks/",  # Webhook handlers (use HMAC verification)

    "/static/",  # Static files (if any)
)

BYPASS_PATHS = {
    "/",
    "/health",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
}


class AuthenticationMiddleware(BaseHTTPMiddleware):
    """
    Middleware that verifies JWT tokens on protected routes.

    Flow:
        1. Check if path is public → skip authentication.
        2. Extract Bearer token from Authorization header.
        3. Verify JWT signature and expiry.
        4. Extract user claims (user_id, school_id, role).
        5. Attach claims to request.state for downstream use.
        6. If any step fails → return 401 Unauthorized.

    After this middleware, all protected routes can safely access:
        - request.state.user_id
        - request.state.school_id
        - request.state.role
        - request.state.email
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(
        self, request: Request, call_next: Callable
    ) -> Response:
        """
        Verify JWT token if request is to a protected endpoint.

        Args:
            request: Incoming HTTP request.
            call_next: Next middleware/route handler in chain.

        Returns:
            HTTP response from downstream handler.

        Raises:
            AuthenticationError (401): If token is missing, invalid, or expired.
        """
        path = request.url.path

        if request.method == "OPTIONS":
            return await call_next(request)

        if path in BYPASS_PATHS or path.startswith("/static"):
            return await call_next(request)

        # CORS preflight: no Authorization header (browser-controlled). Must pass through to CORSMiddleware.
        if request.method == "OPTIONS":
            return await call_next(request)

        # ---- Step 1: Check if path is public ----
        if self._is_public_path(request.url.path):
            logger.debug("Public path accessed: %s", request.url.path)
            return await call_next(request)

        # ---- Step 2: Extract Authorization header ----
        auth_header = request.headers.get("Authorization")
        if not auth_header:
            logger.warning(
                "Missing Authorization header on protected path: %s",
                request.url.path,
            )
            return JSONResponse(
                status_code=401,
                content={"detail": "Authorization header is required", "error_code": "MISSING_AUTH_HEADER"},
            )

        # ---- Step 3: Parse Bearer token ----
        if not auth_header.startswith("Bearer "):
            logger.warning(
                "Invalid Authorization header format (expected 'Bearer <token>')"
            )
            return JSONResponse(
                status_code=401,
                content={"detail": "Authorization header must use Bearer scheme", "error_code": "INVALID_AUTH_SCHEME"},
            )

        token = auth_header[7:]  # Remove "Bearer " prefix

        # ---- Step 4: Verify JWT signature and expiry ----
        try:
            payload = await verify_supabase_jwt(token)
        except TokenExpiredError:
            logger.warning("Expired JWT token presented")
            return JSONResponse(
                status_code=401,
                content={"detail": "Token has expired", "error_code": "TOKEN_EXPIRED"},
            )
        except InvalidTokenError:
            logger.warning("Invalid JWT token signature")
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid token", "error_code": "INVALID_TOKEN"},
            )
        except Exception as exc:
            logger.error(
                "Unexpected error during JWT verification: %s",
                exc,
                exc_info=True,
            )
            return JSONResponse(
                status_code=401,
                content={"detail": "Token verification failed", "error_code": "INVALID_TOKEN"},
            )

        # ---- Step 5: Extract user claims ----
        try:
            user = extract_user_claims(payload)
        except InvalidTokenError:
            logger.warning("JWT claims extraction failed — missing or invalid claims")
            return JSONResponse(
                status_code=401,
                content={"detail": "Token contains invalid claims", "error_code": "INVALID_TOKEN"},
            )
        except Exception as exc:
            logger.error("Unexpected error extracting JWT claims: %s", exc, exc_info=True)
            return JSONResponse(
                status_code=401,
                content={"detail": "Token verification failed", "error_code": "INVALID_TOKEN"},
            )

        # ---- Step 6: Validate critical claims are present ----
        if not user.get("user_id"):
            logger.warning("JWT missing 'sub' claim")
            return JSONResponse(
                status_code=401,
                content={"detail": "Token is missing required user identity", "error_code": "MISSING_USER_ID"},
            )

        if user.get("school_id") is None and user.get("role") != "super_admin":
            logger.warning(
                "JWT missing school_id in app_metadata (user_id=%s)",
                user.get("user_id"),
            )
            return JSONResponse(
                status_code=401,
                content={"detail": "Token is missing school association", "error_code": "MISSING_SCHOOL_ID"},
            )

        # ---- Step 6b: Validate role against canonical ALLOWED_ROLES ----
        user_role = user.get("role", "")
        if user_role not in ALLOWED_ROLES:
            logger.warning(
                "JWT contains non-canonical role '%s' for user_id=%s — rejecting",
                user_role,
                user.get("user_id"),
            )
            return JSONResponse(
                status_code=401,
                content={"detail": "Token contains an invalid role", "error_code": "INVALID_ROLE"},
            )

        # ---- Step 7: Attach claims to request.state ----
        request.state.user_id = user["user_id"]
        request.state.school_id = user["school_id"]
        request.state.role = user.get("role", "unknown")
        request.state.email = user.get("email")
        request.state.is_active = user.get("is_active", True)

        logger.debug(
            "Authenticated user_id=%s school_id=%s role=%s path=%s",
            user["user_id"],
            user["school_id"],
            user["role"],
            request.url.path,
        )

        # ---- Step 8: Continue to next middleware/handler ----
        return await call_next(request)

    @staticmethod
    def _is_public_path(path: str) -> bool:
        """
        Check if a path is public (bypasses authentication).

        Args:
            path: Request URL path.

        Returns:
            True if path is public, False if authentication required.
        """
        # Exact match for public paths
        if path in PUBLIC_PATHS:
            return True

        # Explicit unauthenticated auth endpoints (login, refresh, password reset)
        if path in PUBLIC_AUTH_UNAUTHENTICATED_PATHS:
            return True

        # Prefix match for public path groups
        if path.startswith(PUBLIC_PATH_PREFIXES):
            return True

        return False


def add_authentication_middleware(app: ASGIApp) -> None:
    """
    Register authentication middleware with the FastAPI app.

    This middleware MUST run AFTER:
        - CORS middleware (so preflight requests work)
        - Request logging middleware (so all requests are logged)

    This middleware MUST run BEFORE:
        - School context middleware (needs user_id/school_id)
        - Rate limiter middleware (needs school_id)

    Args:
        app: FastAPI application instance.
    """
    app.add_middleware(AuthenticationMiddleware)
    logger.info("Authentication middleware registered successfully")