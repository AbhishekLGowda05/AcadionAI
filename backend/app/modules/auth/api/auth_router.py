"""
Auth Router — 13 endpoints covering authentication & user provisioning.

Public (no JWT):
    POST /auth/login
    POST /auth/refresh
    POST /auth/signup/principal
    POST /auth/forgot-password
    POST /auth/verify-otp
    POST /auth/reset-password

Authenticated (require JWT):
    POST /auth/logout
    GET  /auth/me
    POST /auth/change-password

Admin-only:
    POST /auth/admin/reset-password
    POST /auth/admin/users
    POST /auth/admin/users/bulk-import
    GET  /auth/admin/users/bulk-import/{job_id}
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response  # required for status_code=204 routes

from app.core.logging import get_logger
from app.core.exceptions import RateLimitExceededError
from app.core.security import generate_request_id
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.events import get_http_client
from app.infrastructure import sms_client as _sms_client_singleton
from app.infrastructure.otp_store import OTPStore
from app.infrastructure.redis_client import RedisClient, get_redis
from app.modules.auth.schemas import (
    AdminResetPasswordRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LoginResponse,
    MeResponse,
    PrincipalSignupRequest,
    RefreshRequest,
    ResetPasswordRequest,
    TokenPair,
    VerifyOTPRequest,
    VerifyOTPResponse,
)
from app.modules.auth.services import AuthService
from app.modules.core.schemas import (
    BulkImportJobResponse,
    BulkImportRequest,
    BulkImportStatusResponse,
    CreateUserWithAuthRequest,
    ProfileResponse,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/auth", tags=["Auth"])

# -- Reusable role dependencies -------------------------------------------
_admin = Depends(require_role(["admin"]))


# ======================================================================
# Helpers
# ======================================================================


def _extract_request_context(request: Request) -> tuple[str, str]:
    """Extract IP address and request ID from the incoming request."""
    ip_address = request.client.host if request.client else "unknown"
    request_id = request.headers.get("X-Request-ID") or generate_request_id()
    return ip_address, request_id


async def _get_auth_service(
    redis: RedisClient = Depends(get_redis),
    db: Any = Depends(get_db),
) -> AuthService:
    """FastAPI dependency that builds an AuthService per-request."""
    otp_store = OTPStore(redis)
    return AuthService(
        db=db,
        redis=redis,
        sms_client=_sms_client_singleton,
        otp_store=otp_store,
        http_client=get_http_client(),
    )


# ######################################################################
#                          PUBLIC ENDPOINTS
# ######################################################################


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Authenticate with username + password",
)
async def login(
    body: LoginRequest,
    request: Request,
    service: AuthService = Depends(_get_auth_service),
) -> LoginResponse:
    """Authenticate a user and return token pair + user info."""
    ip, rid = _extract_request_context(request)
    return await service.login(body, ip_address=ip, request_id=rid)


@router.post(
    "/refresh",
    response_model=TokenPair,
    summary="Refresh an expired access token",
)
async def refresh_token(
    body: RefreshRequest,
    service: AuthService = Depends(_get_auth_service),
) -> TokenPair:
    """Exchange a refresh token for a new token pair."""
    return await service.refresh_token(body)


_SIGNUP_RATE_LIMIT_MAX = 3        # max attempts per IP
_SIGNUP_RATE_LIMIT_WINDOW = 3600  # 1-hour window in seconds


@router.post(
    "/signup/principal",
    response_model=LoginResponse,
    status_code=201,
    summary="Principal self-registration (creates school + admin)",
)
async def principal_signup(
    body: PrincipalSignupRequest,
    request: Request,
    redis: RedisClient = Depends(get_redis),
    service: AuthService = Depends(_get_auth_service),
) -> LoginResponse:
    """Atomic school + principal creation with auto-login."""
    ip, rid = _extract_request_context(request)

    # Strict per-IP rate limit: 3 requests per hour
    rate_key = f"ip:{ip}:signup_principal_rate"
    current_count = await redis.incr(rate_key)
    if current_count is not None:
        if current_count == 1:
            await redis.expire(rate_key, _SIGNUP_RATE_LIMIT_WINDOW)
        if current_count > _SIGNUP_RATE_LIMIT_MAX:
            remaining_ttl = await redis.ttl(rate_key)
            raise RateLimitExceededError(
                retry_after=max(remaining_ttl, 1) if remaining_ttl > 0 else _SIGNUP_RATE_LIMIT_WINDOW,
            )

    return await service.principal_signup(body, ip_address=ip, request_id=rid)


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    summary="Initiate phone-based OTP password reset",
)
async def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    service: AuthService = Depends(_get_auth_service),
) -> ForgotPasswordResponse:
    """Send a 6-digit OTP via SMS. Always returns 200 to prevent user enumeration."""
    ip, _rid = _extract_request_context(request)
    return await service.forgot_password(body, ip_address=ip)


@router.post(
    "/verify-otp",
    response_model=VerifyOTPResponse,
    summary="Verify 6-digit OTP and receive reset token",
)
async def verify_otp(
    body: VerifyOTPRequest,
    service: AuthService = Depends(_get_auth_service),
) -> VerifyOTPResponse:
    """Verify the OTP code and return a single-use password reset token."""
    return await service.verify_otp(body)


@router.post(
    "/reset-password",
    status_code=204,
    response_model=None,
    response_class=Response,  # no body on 204 — required by FastAPI >= 0.103
    summary="Set a new password using the reset token",
)
async def reset_password(
    body: ResetPasswordRequest,
    request: Request,
    service: AuthService = Depends(_get_auth_service),
) -> None:
    """Consume the reset token and set a new password."""
    ip, rid = _extract_request_context(request)
    await service.reset_password(body, ip_address=ip, request_id=rid)


# ######################################################################
#                      AUTHENTICATED ENDPOINTS
# ######################################################################


@router.post(
    "/logout",
    status_code=204,
    response_model=None,
    response_class=Response,  # no body on 204 — required by FastAPI >= 0.103
    summary="Invalidate the current session",
)
async def logout(
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    service: AuthService = Depends(_get_auth_service),
) -> None:
    """Invalidate the user's session and clear cache."""
    ip, rid = _extract_request_context(request)
    await service.logout(user, ip_address=ip, request_id=rid)


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Get the current user profile",
)
async def get_me(
    user: dict[str, Any] = Depends(get_current_user),
    service: AuthService = Depends(_get_auth_service),
) -> MeResponse:
    """Return the authenticated user's profile (cached 300s)."""
    return await service.get_me(user)


@router.post(
    "/change-password",
    status_code=204,
    response_model=None,
    response_class=Response,  # no body on 204 — required by FastAPI >= 0.103
    summary="Change the current user's password",
)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    service: AuthService = Depends(_get_auth_service),
) -> None:
    """Change the authenticated user's password after re-authentication."""
    ip, rid = _extract_request_context(request)
    await service.change_password(body, user, ip_address=ip, request_id=rid)


# ######################################################################
#                        ADMIN ENDPOINTS
# ######################################################################


@router.post(
    "/admin/reset-password",
    status_code=204,
    response_model=None,
    response_class=Response,  # no body on 204 — required by FastAPI >= 0.103
    summary="Admin: reset another user's password",
)
async def admin_reset_password(
    body: AdminResetPasswordRequest,
    request: Request,
    user: dict[str, Any] = _admin,
    service: AuthService = Depends(_get_auth_service),
) -> None:
    """Reset a user's password (admin only, same school)."""
    ip, rid = _extract_request_context(request)
    await service.admin_reset_user_password(body, user, ip_address=ip, request_id=rid)


@router.post(
    "/admin/users",
    response_model=ProfileResponse,
    status_code=201,
    summary="Admin: create a single user with auth",
)
async def admin_create_user(
    body: CreateUserWithAuthRequest,
    request: Request,
    user: dict[str, Any] = _admin,
    service: AuthService = Depends(_get_auth_service),
) -> ProfileResponse:
    """Create a single user (auth + profile + role). Admin only."""
    ip, rid = _extract_request_context(request)
    return await service.create_single_user(body, user, ip_address=ip, request_id=rid)


@router.post(
    "/admin/users/bulk-import",
    response_model=BulkImportJobResponse,
    status_code=202,
    summary="Admin: start a bulk user import job",
)
async def admin_bulk_import(
    body: BulkImportRequest,
    request: Request,
    user: dict[str, Any] = _admin,
    service: AuthService = Depends(_get_auth_service),
) -> BulkImportJobResponse:
    """Validate records and queue a background import. Returns job_id for polling."""
    ip, rid = _extract_request_context(request)
    return await service.start_bulk_import(body, user, ip_address=ip, request_id=rid)


@router.get(
    "/admin/users/bulk-import/{job_id}",
    response_model=BulkImportStatusResponse,
    summary="Admin: poll bulk import job status",
)
async def admin_bulk_import_status(
    job_id: str,
    user: dict[str, Any] = _admin,
    service: AuthService = Depends(_get_auth_service),
) -> BulkImportStatusResponse:
    """Return current progress of a bulk import job."""
    return await service.get_bulk_import_status(job_id, user)