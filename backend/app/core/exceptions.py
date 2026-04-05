"""
Custom Exception Classes — Business-Specific Errors

Hierarchy:
    AcadionAIException  (base)
    ├── AuthenticationError
    │   ├── InvalidTokenError
    │   └── TokenExpiredError
    ├── AuthorizationError
    │   ├── UnauthorizedSchoolAccessError
    │   └── InsufficientPermissionsError
    ├── ModuleNotEnabledError
    ├── FeatureNotEnabledError
    ├── QuotaExceededError
    ├── RateLimitExceededError
    ├── CircuitBreakerOpenError
    ├── ResourceNotFoundError
    │   ├── SchoolNotFoundError
    │   ├── StudentNotFoundError
    │   └── TeacherNotFoundError
    ├── InvalidDataError
    ├── DuplicateResourceError
    ├── ExternalServiceError
    ├── DatabaseError
    ├── CacheError
    └── EncryptionError

Each exception carries:
    • HTTP status code
    • Machine-readable error_code (e.g. "MODULE_NOT_ENABLED")
    • User-friendly message (safe to return to client)
    • Optional details dict (for logging, NOT exposed to users)
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import HTTPException
from fastapi.responses import JSONResponse


# ======================================================================
# Base
# ======================================================================

class AcadionAIException(Exception):
    """
    Foundation for every custom exception in the application.

    Attributes:
        message:     Human-readable description (safe for API response).
        status_code: HTTP status code to return.
        error_code:  Machine-readable identifier (e.g. "QUOTA_EXCEEDED").
        details:     Extra context for logging / debugging — **never** sent
                     to the client in the response body.
    """

    def __init__(
        self,
        message: str = "An unexpected error occurred",
        status_code: int = 500,
        error_code: str = "INTERNAL_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}

    # --- Serialisation helpers ---

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable representation (for API error responses)."""
        return {
            "error": self.error_code,
            "message": self.message,
            "status_code": self.status_code,
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        }

    def to_http_exception(self) -> HTTPException:
        """Convert to FastAPI HTTPException for raise inside routes."""
        return HTTPException(
            status_code=self.status_code,
            detail=self.to_dict(),
        )

    def to_json_response(self) -> JSONResponse:
        """Convert to a JSONResponse (useful in middleware / exception handlers)."""
        return JSONResponse(
            status_code=self.status_code,
            content=self.to_dict(),
        )


# ======================================================================
# Authentication Errors (401)
# ======================================================================

class AuthenticationError(AcadionAIException):
    """Base class for authentication failures."""

    def __init__(
        self,
        message: str = "Authentication failed",
        error_code: str = "AUTHENTICATION_FAILED",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=401,
            error_code=error_code,
            details=details,
        )


class InvalidTokenError(AuthenticationError):
    """JWT signature invalid or token malformed."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message="Invalid or expired authentication token",
            error_code="INVALID_TOKEN",
            details=details,
        )


class TokenExpiredError(AuthenticationError):
    """JWT has passed its expiration time."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message="Authentication token has expired. Please log in again.",
            error_code="TOKEN_EXPIRED",
            details=details,
        )


# ======================================================================
# Authorization Errors (403)
# ======================================================================

class AuthorizationError(AcadionAIException):
    """Base class for authorization failures."""

    def __init__(
        self,
        message: str = "You do not have permission to perform this action",
        error_code: str = "AUTHORIZATION_FAILED",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=403,
            error_code=error_code,
            details=details,
        )


class UnauthorizedSchoolAccessError(AuthorizationError):
    """User tried to access data belonging to a different school."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        # Intentionally vague — do NOT reveal the resource exists elsewhere
        super().__init__(
            message="You do not have permission to access this resource",
            error_code="UNAUTHORIZED_SCHOOL_ACCESS",
            details=details,
        )


class InsufficientPermissionsError(AuthorizationError):
    """User's role lacks the required permission."""

    def __init__(
        self,
        required_role: str | None = None,
        user_role: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = {**(details or {})}
        if required_role:
            merged["required_role"] = required_role
        if user_role:
            merged["user_role"] = user_role
        super().__init__(
            message="Your role does not have permission for this action",
            error_code="INSUFFICIENT_PERMISSIONS",
            details=merged,
        )


# ======================================================================
# Module & Feature Access Errors (403)
# ======================================================================

class ModuleNotEnabledError(AuthorizationError):
    """School has not enabled the requested module."""

    def __init__(
        self,
        module_name: str,
        school_plan: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = {"module": module_name, **(details or {})}
        if school_plan:
            merged["current_plan"] = school_plan
        super().__init__(
            message=f"{module_name} module is not enabled for this school",
            error_code="MODULE_NOT_ENABLED",
            details=merged,
        )


class FeatureNotEnabledError(AuthorizationError):
    """Feature requires a higher plan tier."""

    def __init__(
        self,
        feature_name: str,
        required_plan: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = {"feature": feature_name, **(details or {})}
        if required_plan:
            merged["required_plan"] = required_plan
            msg = f"{feature_name} requires {required_plan} plan"
        else:
            msg = f"{feature_name} is not enabled for this school"
        super().__init__(
            message=msg,
            error_code="FEATURE_NOT_ENABLED",
            details=merged,
        )


# ======================================================================
# AI Quota & Rate Limiting Errors
# ======================================================================

class QuotaExceededError(AcadionAIException):
    """School has exhausted its monthly AI budget."""

    def __init__(
        self,
        current_usage: float,
        monthly_limit: float,
        reset_date: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = {
            "current_usage_usd": current_usage,
            "monthly_limit_usd": monthly_limit,
            **(details or {}),
        }
        if reset_date:
            merged["reset_date"] = reset_date
        super().__init__(
            message=(
                f"Monthly AI quota exceeded. "
                f"Used: ${current_usage:.2f}, Limit: ${monthly_limit:.2f}"
            ),
            status_code=402,
            error_code="QUOTA_EXCEEDED",
            details=merged,
        )


class RateLimitExceededError(AcadionAIException):
    """Too many requests within the sliding window."""

    def __init__(
        self,
        retry_after: int = 60,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = {"retry_after_seconds": retry_after, **(details or {})}
        super().__init__(
            message=f"Rate limit exceeded. Try again in {retry_after} seconds",
            status_code=429,
            error_code="RATE_LIMIT_EXCEEDED",
            details=merged,
        )
        self.retry_after = retry_after


class CircuitBreakerOpenError(AcadionAIException):
    """Emergency AI shutdown is active — high spend detected."""

    def __init__(
        self,
        recovery_seconds: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = {**(details or {})}
        if recovery_seconds is not None:
            merged["estimated_recovery_seconds"] = recovery_seconds
        # Intentionally vague user-facing message
        super().__init__(
            message="AI services are temporarily unavailable. Please try again later.",
            status_code=503,
            error_code="CIRCUIT_BREAKER_OPEN",
            details=merged,
        )


# ======================================================================
# Resource Not Found (404)
# ======================================================================

class ResourceNotFoundError(AcadionAIException):
    """Generic resource not found."""

    def __init__(
        self,
        resource_type: str = "Resource",
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = {"resource_type": resource_type, **(details or {})}
        if resource_id:
            merged["resource_id"] = resource_id  # For logging only
        super().__init__(
            message=f"{resource_type} not found",
            status_code=404,
            error_code="RESOURCE_NOT_FOUND",
            details=merged,
        )


class SchoolNotFoundError(ResourceNotFoundError):
    def __init__(self, school_id: str | None = None) -> None:
        super().__init__(
            resource_type="School",
            resource_id=school_id,
        )


class StudentNotFoundError(ResourceNotFoundError):
    def __init__(self, student_id: str | None = None) -> None:
        super().__init__(
            resource_type="Student",
            resource_id=student_id,
        )


class TeacherNotFoundError(ResourceNotFoundError):
    def __init__(self, teacher_id: str | None = None) -> None:
        super().__init__(
            resource_type="Teacher",
            resource_id=teacher_id,
        )


# ======================================================================
# Validation Errors
# ======================================================================

class InvalidDataError(AcadionAIException):
    """Request body / query params failed validation."""

    def __init__(
        self,
        message: str = "Invalid data provided",
        field_errors: dict[str, str] | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = {**(details or {})}
        if field_errors:
            merged["field_errors"] = field_errors
        super().__init__(
            message=message,
            status_code=422,
            error_code="INVALID_DATA",
            details=merged,
        )


class DuplicateResourceError(AcadionAIException):
    """Trying to create a resource that already exists."""

    def __init__(
        self,
        resource_type: str = "Resource",
        conflicting_field: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = {"resource_type": resource_type, **(details or {})}
        if conflicting_field:
            merged["conflicting_field"] = conflicting_field
        super().__init__(
            message=f"{resource_type} already exists",
            status_code=409,
            error_code="DUPLICATE_RESOURCE",
            details=merged,
        )


# ======================================================================
# External Service Errors
# ======================================================================

class ExternalServiceError(AcadionAIException):
    """Third-party API (Gemini, R2, etc.) failed."""

    def __init__(
        self,
        service_name: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = {"service": service_name, **(details or {})}
        super().__init__(
            message=f"External service unavailable: {service_name}",
            status_code=502,
            error_code="EXTERNAL_SERVICE_ERROR",
            details=merged,
        )


class DatabaseError(AcadionAIException):
    """Database operation failed (never expose raw SQL errors)."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message="Database operation failed",
            status_code=500,
            error_code="DATABASE_ERROR",
            details=details,
        )


class CacheError(AcadionAIException):
    """Redis / cache layer failure (app should degrade gracefully)."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message="Cache service unavailable",
            status_code=500,
            error_code="CACHE_ERROR",
            details=details,
        )


class EncryptionError(AcadionAIException):
    """Encryption or decryption of sensitive data failed."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message="Data encryption operation failed",
            status_code=500,
            error_code="ENCRYPTION_ERROR",
            details=details,
        )


class PaymentWebhookVerificationError(AcadionAIException):
    """Razorpay / payment webhook signature verification failed."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message="Payment webhook verification failed",
            status_code=400,
            error_code="PAYMENT_WEBHOOK_VERIFICATION_FAILED",
            details=details,
        )


class AuditLogError(AcadionAIException):
    """Failed to write an audit log entry (non-fatal but logged)."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message="Audit log operation failed",
            status_code=500,
            error_code="AUDIT_LOG_ERROR",
            details=details,
        )

class SchoolSuspendedError(AcadionAIException):
    """School account has been suspended."""

    def __init__(self, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message="Your school account has been suspended. Please contact support.",
            status_code=403,
            error_code="SCHOOL_SUSPENDED",
            details=details,
        )