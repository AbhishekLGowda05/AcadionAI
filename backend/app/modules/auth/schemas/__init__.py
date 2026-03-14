"""
Auth Module — Pydantic Schemas (API Contracts)

Re-exports all auth-domain schemas for convenient imports::

    from app.modules.auth.schemas import LoginRequest, LoginResponse
"""

from app.modules.auth.schemas.auth_schemas import (
    AdminResetPasswordRequest,
    AuthUserInfo,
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

__all__ = [
    "LoginRequest",
    "RefreshRequest",
    "ForgotPasswordRequest",
    "VerifyOTPRequest",
    "ResetPasswordRequest",
    "ChangePasswordRequest",
    "PrincipalSignupRequest",
    "AdminResetPasswordRequest",
    "TokenPair",
    "AuthUserInfo",
    "LoginResponse",
    "MeResponse",
    "ForgotPasswordResponse",
    "VerifyOTPResponse",
]
