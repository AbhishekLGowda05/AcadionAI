"""
Auth Schemas — Request & Response Contracts for Authentication Endpoints

CRITICAL INVARIANT: No field named ``email`` exists in any schema in this
file — not in requests, not in responses, not in nested models.  The dummy
email ``{username}.{school_id}@acadion.internal`` is an internal
implementation detail and must **never** leak to clients.
"""

from __future__ import annotations

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# ======================================================================
# Password Validation
# ======================================================================

_PASSWORD_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r".{8,}"),       "at least 8 characters"),
    (re.compile(r"[A-Z]"),       "at least one uppercase letter"),
    (re.compile(r"[a-z]"),       "at least one lowercase letter"),
    (re.compile(r"\d"),          "at least one digit"),
    (re.compile(r"[^A-Za-z0-9]"), "at least one special character"),
]


def _validate_strong_password(v: str) -> str:
    """Raise ValueError listing every unmet password rule."""
    failures = [msg for pattern, msg in _PASSWORD_RULES if not pattern.search(v)]
    if failures:
        raise ValueError("Password must contain " + ", ".join(failures))
    return v

# ======================================================================
# Request Schemas
# ======================================================================


class LoginRequest(BaseModel):
    """Client login payload — username + school + password."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(
        ...,
        min_length=3,
        max_length=50,
        pattern=r"^[a-z0-9_]+$",
        description="Lowercase alphanumeric login identifier",
    )
    school_id: int = Field(..., description="School the user belongs to")
    password: str = Field(..., min_length=8, max_length=128)


class RefreshRequest(BaseModel):
    """Payload to refresh an expired access token."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(..., min_length=1, max_length=2048)


class ForgotPasswordRequest(BaseModel):
    """
    Initiate a phone-based OTP password reset.

    No email field.  No phone field.  The server looks up the phone
    number internally from the profile.
    """

    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=3, max_length=50)
    school_id: int = Field(...)


class VerifyOTPRequest(BaseModel):
    """Submit the 6-digit OTP received via SMS."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=3, max_length=50)
    school_id: int = Field(...)
    otp_code: str = Field(
        ...,
        min_length=6,
        max_length=6,
        pattern=r"^\d{6}$",
        description="Exactly 6 digits",
    )


class ResetPasswordRequest(BaseModel):
    """Set a new password using the one-time reset token from verify-otp."""

    model_config = ConfigDict(extra="forbid")

    reset_token: str = Field(..., min_length=1, max_length=2048)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def new_password_strength(cls, v: str) -> str:
        return _validate_strong_password(v)


class ChangePasswordRequest(BaseModel):
    """
    Change password for the currently authenticated user.

    The caller must supply their current password for verification.
    """

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def new_password_strength(cls, v: str) -> str:
        return _validate_strong_password(v)

    @model_validator(mode="after")
    def passwords_must_differ(self) -> "ChangePasswordRequest":
        if self.current_password == self.new_password:
            msg = "New password must be different from the current password"
            raise ValueError(msg)
        return self


class PrincipalSignupRequest(BaseModel):
    """
    Self-service school + principal registration.

    This is the only unauthenticated user-creation endpoint.
    """

    model_config = ConfigDict(extra="forbid")

    school_name: str = Field(..., min_length=2, max_length=200)
    board: Literal["CBSE", "ICSE", "State", "IB", "IGCSE"] = Field(...)
    address: str | None = Field(default=None, max_length=500)
    username: str = Field(
        ...,
        min_length=3,
        max_length=50,
        pattern=r"^[a-z0-9_]+$",
    )
    password: str = Field(..., min_length=8, max_length=128)
    first_name: str = Field(..., max_length=100)
    last_name: str = Field(..., max_length=100)
    phone_number: str = Field(..., max_length=20, description="Required for principal")

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        return _validate_strong_password(v)

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        cleaned = v.strip().replace(" ", "").replace("-", "")
        if len(cleaned) < 10 or len(cleaned) > 15:
            msg = "Phone number must be 10–15 digits"
            raise ValueError(msg)
        return v


class AdminResetPasswordRequest(BaseModel):
    """Admin resets another user's password within the same school."""

    model_config = ConfigDict(extra="forbid")

    target_user_id: UUID = Field(
        ...,
        description="UUID of the user whose password is being reset",
    )
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def new_password_strength(cls, v: str) -> str:
        return _validate_strong_password(v)


# ======================================================================
# Response Schemas
# ======================================================================


class TokenPair(BaseModel):
    """JWT access + refresh token pair returned on login/refresh."""

    model_config = ConfigDict(from_attributes=True)

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Access token TTL in seconds")


class AuthUserInfo(BaseModel):
    """
    Safe user identity returned alongside tokens.

    No ``email`` field — username is the public identifier.
    """

    model_config = ConfigDict(from_attributes=True)

    user_id: str
    username: str
    first_name: str | None = None
    last_name: str | None = None
    role: str
    school_id: int
    is_active: bool


class LoginResponse(BaseModel):
    """Successful login response — tokens + user info."""

    model_config = ConfigDict(from_attributes=True)

    token: TokenPair
    user: AuthUserInfo


class MeResponse(BaseModel):
    """
    Current authenticated user's profile.

    No ``email`` field.
    """

    model_config = ConfigDict(from_attributes=True)

    user_id: str
    username: str
    first_name: str | None = None
    last_name: str | None = None
    role: str
    school_id: int
    is_active: bool
    phone_number: str | None = None
    profile_picture_url: str | None = None


class ForgotPasswordResponse(BaseModel):
    """
    Always the same message — prevents user enumeration.

    Never returns 404, never reveals whether the user exists.
    """

    message: str = Field(
        default=(
            "If a matching account was found, an OTP has been sent "
            "to the registered phone number."
        ),
    )


class VerifyOTPResponse(BaseModel):
    """Returns a single-use reset token after successful OTP verification."""

    reset_token: str
    expires_in_seconds: int = 900
