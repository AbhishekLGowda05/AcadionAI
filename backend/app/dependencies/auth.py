"""
Authentication & Role-Based Access Control Dependencies

Two FastAPI dependencies:
- ``get_current_user()``: Extracts and verifies the JWT from the Authorization
  header, returning a normalised user dict with ``user_id``, ``school_id``, ``role``.
- ``require_role(allowed_roles)``: Factory that returns a dependency which first
  authenticates the user (via ``get_current_user``) then checks that the user's role
  is in the allow-list.

Security invariants:
    1. ``school_id`` is extracted from the verified JWT's ``app_metadata`` — NEVER
       from request body, query params, or any user-controlled source.
    2. Invalid / expired tokens fail fast with a 401.
    3. Role mismatches fail with a 403.
    4. All authentication events are logged (success at DEBUG, failure at WARNING).

Usage::

    from app.dependencies.auth import get_current_user, require_role

    # Any authenticated user
    @app.get("/me")
    async def me(user: dict = Depends(get_current_user)):
        return user

    # Admin-only
    @app.delete("/schools/{id}")
    async def delete_school(user: dict = Depends(require_role(["admin"]))):
        ...

    # Teacher or admin
    @app.post("/grades")
    async def post_grade(user: dict = Depends(require_role(["admin", "teacher"]))):
        ...
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import Depends, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.exceptions import (
    AuthenticationError,
    InsufficientPermissionsError,
    InvalidTokenError,
    TokenExpiredError,
)
from app.core.logging import get_logger
from app.core.security import extract_user_claims, verify_supabase_jwt
from app.infrastructure.redis_client import RedisClient, get_redis

logger = get_logger(__name__)

# Reusable HTTPBearer scheme — produces a 403 automatically if the header is missing.
_bearer_scheme = HTTPBearer(auto_error=True)


# ======================================================================
# get_current_user — Primary authentication dependency
# ======================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(_bearer_scheme),
    redis: RedisClient = Depends(get_redis),
) -> dict[str, Any]:
    """
    Verify the JWT in the ``Authorization: Bearer <token>`` header.

    Steps:
        1. Extract raw token from the ``HTTPBearer`` security scheme.
        2. Call ``verify_supabase_jwt()`` — validates HS256 signature + expiry.
        3. Normalise claims via ``extract_user_claims()`` into a flat dict.
        4. Validate that critical claims (``user_id``, ``school_id``) are present.
        5. Check Redis for deactivation flag and role overrides.

    Returns:
        Normalised user dict::

            {
                "user_id": "uuid-string",
                "email": "user@school.com",
                "school_id": "school-uuid",
                "role": "teacher",
                "is_active": True,
                "exp": 1738392847,
            }

    Raises:
        TokenExpiredError (401): Token's ``exp`` claim is in the past.
        InvalidTokenError (401): Signature invalid or JWT malformed.
        AuthenticationError (401): Missing critical claims or account deactivated.
    """
    token = credentials.credentials

    # Step 1 — Verify signature + expiry  (raises TokenExpiredError / InvalidTokenError)
    try:
        payload = verify_supabase_jwt(token)
    except (TokenExpiredError, InvalidTokenError):
        # Re-raise known auth errors directly
        raise
    except Exception as exc:
        logger.warning("JWT verification failed with unexpected error: %s", exc)
        raise InvalidTokenError(details={"reason": str(exc)}) from exc

    # Step 2 — Normalise claims
    user = extract_user_claims(payload)

    # Step 3 — Validate critical fields are present
    if not user.get("user_id"):
        logger.warning("JWT missing 'sub' claim")
        raise AuthenticationError(
            message="Token is missing required user identity",
            error_code="MISSING_USER_ID",
        )

    if user.get("school_id") is None and user.get("role") != "super_admin":
        logger.warning(
            "JWT missing school_id in app_metadata (user_id=%s)",
            user.get("user_id"),
        )
        raise AuthenticationError(
            message="Token is missing school association",
            error_code="MISSING_SCHOOL_ID",
        )

    logger.debug(
        "Authenticated user_id=%s school_id=%s role=%s",
        user["user_id"],
        user["school_id"],
        user["role"],
    )

    # Step 5 — Redis-backed deactivation check (written when admin deactivates user)
    is_active_flag = await redis.get(f"user:{user['user_id']}:is_active")
    if is_active_flag == "0":
        logger.warning(
            "Deactivated user attempted access: user_id=%s",
            user["user_id"],
        )
        raise AuthenticationError(
            message="Account has been deactivated.",
            error_code="ACCOUNT_DEACTIVATED",
        )

    # Step 6 — Redis-backed role override (written when admin changes user's role)
    role_override = await redis.get(f"user:{user['user_id']}:role_override")
    if role_override is not None and role_override != user["role"]:
        logger.debug(
            "Role override applied for user_id=%s: %s → %s",
            user["user_id"],
            user["role"],
            role_override,
        )
        user["role"] = role_override

    return user


# ======================================================================
# require_role — Role-based access control factory
# ======================================================================

def require_role(allowed_roles: list[str]) -> Callable:
    """
    Dependency factory for role-based access control.

    Creates a FastAPI dependency that:
        1. Authenticates the user (calls ``get_current_user``).
        2. Checks that ``user["role"]`` is in *allowed_roles*.
        3. Returns the user dict on success, raises 403 on failure.

    Args:
        allowed_roles: List of role slugs that may access the endpoint.
            Valid values: ``"admin"``, ``"teacher"``, ``"student"``, ``"staff"``.

    Returns:
        An async dependency function suitable for ``Depends()``.

    Example::

        @app.get("/admin/panel")
        async def admin_panel(user: dict = Depends(require_role(["admin"]))):
            ...
    """

    async def _role_checker(
        user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        if user["role"] not in allowed_roles:
            logger.warning(
                "Role check failed: user_id=%s role=%s required=%s",
                user["user_id"],
                user["role"],
                allowed_roles,
            )
            raise InsufficientPermissionsError(
                required_role=", ".join(allowed_roles),
                user_role=user["role"],
            )

        logger.debug(
            "Role check passed: user_id=%s role=%s",
            user["user_id"],
            user["role"],
        )
        return user

    return _role_checker
