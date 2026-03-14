"""
tests/modules/auth/conftest.py

Pytest fixtures & factories for the Auth module test suite.

Mirrors the structure of app/modules/core/tests/conftest.py but scoped
to auth-specific concerns:

    Section 0  — Environment variables (must run before any app import)
    Section 1  — Mock infrastructure  (session, redis, http, sms, otp)
    Section 2  — User-context factories
    Section 3  — Auth-domain ORM factories
                   LoginAttempt, Profile (auth-view), Role, UserRole,
                   School (minimal), ResetToken payload, BulkImportJob
    Section 4  — Request-body / schema factories
                   LoginRequest, PrincipalSignupRequest,
                   ForgotPasswordRequest, VerifyOTPRequest,
                   ResetPasswordRequest, ChangePasswordRequest,
                   AdminResetPasswordRequest, CreateUserWithAuthRequest,
                   BulkImportRequest
    Section 5  — Supabase response builders
    Section 6  — Composed service fixtures
                   AuthService, OTPStore, ProfileService
    Section 7  — Async result helpers

Architecture invariants enforced here:
    1. school_id always from current_user["school_id"].
    2. Dummy email *@acadion.internal never appears in factories or
       response builders.
    3. Repositories flush(); Services commit().
    4. RedisClient methods swallow exceptions (fail-open defaults).
    5. AuthService always gets a real httpx.AsyncClient mock.
    6. All Supabase calls mocked at the httpx level.
"""

from __future__ import annotations

import datetime as dt
import os
import uuid
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import httpx
import pytest
from app.infrastructure.otp_store import OTPStore
from app.modules.auth.services import AuthService
from app.modules.core.services import ProfileService
# ======================================================================
# 0.  ENVIRONMENT — set before any app import
# ======================================================================

os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-svc-role-key")
os.environ.setdefault(
    "SUPABASE_JWT_SECRET",
    "super-secret-jwt-key-for-testing-purposes-only-12345",
)
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/test_db",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")
os.environ.setdefault(
    "ENCRYPTION_KEY",
    "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI=",
)
os.environ.setdefault("HMAC_SIGNING_SECRET", "test-hmac-secret")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("MSG91_API_KEY", "test-msg91-key")
os.environ.setdefault("MSG91_SENDER_ID", "ACADION")
os.environ.setdefault("MSG91_TEMPLATE_ID", "test-template-id")
# SMS rate-limit knobs consumed by AuthService / OTPStore
os.environ.setdefault("SMS_OTP_EXPIRY_MINUTES", "10")
os.environ.setdefault("SMS_MAX_ATTEMPTS_PER_HOUR", "5")
os.environ.setdefault("SMS_MAX_PER_SCHOOL_PER_DAY", "500")
os.environ.setdefault("SMS_DAILY_BUDGET_CAP", "10000")
os.environ.setdefault("BULK_IMPORT_BATCH_SIZE", "50")
os.environ.setdefault("BULK_IMPORT_RATE_LIMIT_SECONDS", "1")


# ======================================================================
# 1.  MOCK INFRASTRUCTURE
# ======================================================================


@pytest.fixture()
def mock_session() -> AsyncMock:
    """
    Fully mocked ``AsyncSession``.

    execute() returns an empty result-set by default.
    Every mutation method (add, commit, flush, rollback) is an AsyncMock.
    """
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.add = AsyncMock()
    session.add_all = AsyncMock()
    session.delete = AsyncMock()
    session.merge = AsyncMock()
    session.get = AsyncMock(return_value=None)

    empty_result = MagicMock()
    empty_result.scalars.return_value.all.return_value = []
    empty_result.scalars.return_value.first.return_value = None
    empty_result.scalar_one_or_none.return_value = None
    empty_result.scalar_one.return_value = None
    empty_result.scalar.return_value = 0
    empty_result.rowcount = 0
    session.execute = AsyncMock(return_value=empty_result)
    return session


@pytest.fixture()
def mock_redis() -> AsyncMock:
    """
    Fully mocked ``RedisClient``.

    All methods return safe, fail-open defaults so a Redis outage never
    crashes a request.  Tests can override individual return values with
    ``mock_redis.get.return_value = ...``.
    """
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=True)
    redis.exists = AsyncMock(return_value=False)
    redis.incr = AsyncMock(return_value=None)   # None → caller treats as 0
    redis.expire = AsyncMock(return_value=True)
    redis.ttl = AsyncMock(return_value=-2)       # -2 = key missing
    redis.getdel = AsyncMock(return_value=None)
    redis.get_json = AsyncMock(return_value=None)
    redis.set_json = AsyncMock(return_value=True)
    redis.get_int = AsyncMock(return_value=None)
    redis.setex = AsyncMock(return_value=True)
    redis.ping = AsyncMock(return_value=True)
    return redis


@pytest.fixture()
def mock_http() -> AsyncMock:
    """
    Mocked ``httpx.AsyncClient``.

    Default behaviour mirrors a successful Supabase sign-in (200).
    Override ``mock_http.post.return_value`` per test for failure paths.
    """
    client = AsyncMock(spec=httpx.AsyncClient)

    # Default sign-in / create-user success
    client.post.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "access_token": "test-access-token",
            "refresh_token": "test-refresh-token",
            "expires_in": 3600,
            "user": {"id": "00000000-0000-0000-0000-000000000001"},
        },
    )
    client.delete.return_value = MagicMock(status_code=200)
    client.patch.return_value = MagicMock(status_code=200)
    client.get.return_value = MagicMock(status_code=200, json=lambda: {})
    return client


@pytest.fixture()
def mock_sms() -> AsyncMock:
    """
    Mocked ``SMSClient``.

    Default: ``send_otp`` succeeds with a deterministic provider_ref.
    Override with ``mock_sms.send_otp.return_value = SMSSendResult(success=False)``
    for failure paths.
    """
    from app.infrastructure.sms_client import SMSSendResult

    sms = AsyncMock()
    sms.send_otp = AsyncMock(
        return_value=SMSSendResult(success=True, provider_ref="test-ref-001")
    )
    sms.send_sms = AsyncMock(
        return_value=SMSSendResult(success=True, provider_ref="test-ref-002")
    )
    return sms


@pytest.fixture()
def mock_otp_store(mock_redis: AsyncMock) -> AsyncMock:
    """
    Mocked ``OTPStore``.

    All methods return safe defaults.  Tests that need specific OTP
    behaviour override individual methods.
    """
    store = AsyncMock()
    store.store_otp = AsyncMock(return_value=True)
    store.verify_otp = AsyncMock(return_value=False)   # invalid by default
    store.consume_reset_token = AsyncMock(return_value=None)
    store.store_reset_token = AsyncMock(return_value=True)
    store.get_attempt_count = AsyncMock(return_value=0)
    store.increment_attempt_count = AsyncMock(return_value=1)
    store.get_school_daily_count = AsyncMock(return_value=0)
    store.increment_school_daily_count = AsyncMock(return_value=1)
    store.get_global_daily_count = AsyncMock(return_value=0)
    store.increment_global_daily_count = AsyncMock(return_value=1)
    # Expose the underlying redis mock so tests can spy on getdel
    store._redis = mock_redis
    return store


@pytest.fixture()
def mock_encryption() -> MagicMock:
    """
    Mocked ``EncryptionService`` — deterministic round-trip.
    """
    enc = MagicMock()
    enc.encrypt.side_effect = lambda v: f"enc:{v}"
    enc.decrypt.side_effect = lambda v: v.replace("enc:", "")
    enc.encrypt_aadhaar.side_effect = lambda v: f"enc_aadhaar:{v}"
    enc.decrypt_aadhaar.side_effect = lambda v: v.replace("enc_aadhaar:", "")
    enc.encrypt_payment_key.side_effect = lambda v: f"enc_pay:{v}"
    enc.decrypt_payment_key.side_effect = lambda v: v.replace("enc_pay:", "")
    return enc


@pytest.fixture()
def mock_storage() -> MagicMock:
    """Mocked ``StorageClient``."""
    storage = MagicMock()
    storage.upload_file = AsyncMock(return_value="https://r2.example.com/photo.jpg")
    storage.delete_file = AsyncMock(return_value=True)
    storage.generate_presigned_url = MagicMock(
        return_value="https://r2.example.com/signed/photo.jpg"
    )
    return storage


# ======================================================================
# 2.  USER-CONTEXT FACTORIES
# ======================================================================

_DEFAULT_SCHOOL_ID = 1
_DEFAULT_USER_ID = "00000000-0000-0000-0000-000000000001"


def make_current_user(
    *,
    user_id: str | None = None,
    school_id: int = _DEFAULT_SCHOOL_ID,
    role: str = "admin",
    is_active: bool = True,
) -> dict[str, Any]:
    """
    Build the ``current_user`` dict that ``get_current_user`` injects.

    school_id always comes from here — never from a request body.
    The dummy email is intentionally absent.
    """
    return {
        "user_id": user_id or _DEFAULT_USER_ID,
        "school_id": school_id,
        "role": role,
        "is_active": is_active,
        "exp": int(dt.datetime.now(dt.timezone.utc).timestamp()) + 3600,
    }


@pytest.fixture()
def admin_user() -> dict[str, Any]:
    """Admin current_user for school 1."""
    return make_current_user(role="admin", school_id=1)


@pytest.fixture()
def teacher_user() -> dict[str, Any]:
    """Teacher current_user for school 1."""
    return make_current_user(role="teacher", school_id=1)


@pytest.fixture()
def student_user() -> dict[str, Any]:
    """Student current_user for school 1."""
    return make_current_user(role="student", school_id=1)


@pytest.fixture()
def principal_user() -> dict[str, Any]:
    """Principal (admin) current_user for school 1."""
    return make_current_user(role="admin", school_id=1, user_id=str(uuid4()))


@pytest.fixture()
def other_school_user() -> dict[str, Any]:
    """Admin from a different school (school 999) — for cross-tenant tests."""
    return make_current_user(role="admin", school_id=999)


@pytest.fixture()
def inactive_user() -> dict[str, Any]:
    """Deactivated user — is_active=False."""
    return make_current_user(role="teacher", is_active=False)


# ======================================================================
# 3.  ORM MODEL FACTORIES
# ======================================================================


class _Attr:
    """
    Lightweight attribute-bag that behaves like an SQLAlchemy ORM instance.

    Used by all ``make_*`` factories so tests never touch real DB models.
    Supports attribute access (``obj.field``) and a minimal ``__repr__``.
    """

    def __init__(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        pairs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"{type(self).__name__}({pairs})"


# ------------------------------------------------------------------
# Profile (auth module view — username-centric, no aadhaar in response)
# ------------------------------------------------------------------

def make_profile(
    *,
    user_id: UUID | None = None,
    school_id: int = _DEFAULT_SCHOOL_ID,
    username: str = "testuser",
    first_name: str = "Alice",
    last_name: str = "Sharma",
    phone_number: str | None = "+919876543210",
    date_of_birth: dt.date | None = None,
    gender: str = "female",
    aadhaar_encrypted: bytes | None = None,
    aadhaar_last4: str | None = None,
    profile_picture_url: str | None = None,
    is_active: bool = True,
    last_login_at: dt.datetime | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
) -> _Attr:
    """
    Mock Profile ORM instance.

    ``username`` is the public identifier.  The internal dummy email
    (``{username}.{school_id}@acadion.internal``) is NEVER stored here.
    """
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        user_id=user_id or uuid4(),
        school_id=school_id,
        username=username,
        first_name=first_name,
        last_name=last_name,
        phone_number=phone_number,
        date_of_birth=date_of_birth or dt.date(2000, 1, 15),
        gender=gender,
        aadhaar_encrypted=aadhaar_encrypted,
        aadhaar_last4=aadhaar_last4,
        profile_picture_url=profile_picture_url,
        is_active=is_active,
        last_login_at=last_login_at,
        created_at=created_at or now,
        updated_at=updated_at or now,
    )


# ------------------------------------------------------------------
# School (minimal — auth module only needs school_id + name)
# ------------------------------------------------------------------

def make_school(
    *,
    school_id: int = _DEFAULT_SCHOOL_ID,
    name: str = "Test School",
    board: str = "CBSE",
    address: str = "123 Main Street, Bengaluru",
    is_active: bool = True,
    is_suspended: bool = False,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
) -> _Attr:
    """Mock School ORM instance — auth module flavour (minimal fields)."""
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        school_id=school_id,
        name=name,
        board=board,
        address=address,
        is_active=is_active,
        is_suspended=is_suspended,
        created_at=created_at or now,
        updated_at=updated_at or now,
    )


# ------------------------------------------------------------------
# Role
# ------------------------------------------------------------------

def make_role(
    *,
    role_id: int = 1,
    role_name: str = "teacher",
    description: str = "Teaching staff",
    permissions: list[str] | None = None,
    is_system_role: bool = False,
    created_at: dt.datetime | None = None,
) -> _Attr:
    """Mock Role ORM instance."""
    return _Attr(
        role_id=role_id,
        role_name=role_name,
        description=description,
        permissions=permissions or [],
        is_system_role=is_system_role,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


# ------------------------------------------------------------------
# UserRole (join table — profile ↔ role)
# ------------------------------------------------------------------

def make_user_role(
    *,
    user_id: UUID | None = None,
    role_id: int = 1,
    role_name: str = "teacher",
    role: _Attr | None = None,
    assigned_by: UUID | None = None,
    assigned_at: dt.datetime | None = None,
) -> _Attr:
    """
    Mock UserRole row.

    ``role`` is the nested Role ORM object accessed via the relationship
    (``user_role.role.role_name``).
    """
    _role = role or make_role(role_id=role_id, role_name=role_name)
    return _Attr(
        user_id=user_id or uuid4(),
        role_id=role_id,
        role_name=role_name,
        role=_role,
        assigned_by=assigned_by,
        assigned_at=assigned_at or dt.datetime.now(dt.timezone.utc),
    )


# ------------------------------------------------------------------
# LoginAttempt
# ------------------------------------------------------------------

def make_login_attempt(
    *,
    id: int = 1,
    email: str = "testuser.1@acadion.internal",  # dummy email — internal only
    ip_address: str = "192.168.1.100",
    success: bool = False,
    user_agent: str | None = "pytest/1.0",
    attempt_time: dt.datetime | None = None,
) -> _Attr:
    """
    Mock LoginAttempt ORM row.

    Note: the email here IS the internal dummy email because the
    login_attempts table stores it internally.  It must never appear
    in response bodies.
    """
    return _Attr(
        id=id,
        email=email,
        ip_address=ip_address,
        success=success,
        user_agent=user_agent,
        attempt_time=attempt_time or dt.datetime.now(dt.timezone.utc),
    )


# ------------------------------------------------------------------
# AuditLog
# ------------------------------------------------------------------

def make_audit_log(
    *,
    id: int = 1,
    school_id: int = _DEFAULT_SCHOOL_ID,
    user_id: UUID | None = None,
    action: str = "LOGIN",
    table_name: str = "login_attempts",
    record_id: str | None = None,
    old_data: dict[str, Any] | None = None,
    new_data: dict[str, Any] | None = None,
    ip_address: str | None = "192.168.1.100",
    created_at: dt.datetime | None = None,
) -> _Attr:
    """Mock AuditLog ORM row."""
    return _Attr(
        id=id,
        school_id=school_id,
        user_id=user_id or uuid4(),
        action=action,
        table_name=table_name,
        record_id=record_id or str(uuid4()),
        old_data=old_data,
        new_data=new_data,
        ip_address=ip_address,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


# ------------------------------------------------------------------
# BulkImportJob (Redis payload, not an ORM row)
# ------------------------------------------------------------------

def make_bulk_import_job(
    *,
    job_id: str | None = None,
    school_id: int = _DEFAULT_SCHOOL_ID,
    status: str = "pending",
    total: int = 10,
    processed: int = 0,
    succeeded: int = 0,
    failed: int = 0,
    errors: list[dict[str, Any]] | None = None,
    submitted_by: str | None = None,
    submitted_at: str | None = None,
) -> dict[str, Any]:
    """
    Build a bulk-import job metadata dict as stored in Redis.

    This is a plain dict (not an ORM object) because it lives in Redis.
    """
    return {
        "job_id": job_id or str(uuid4()),
        "school_id": school_id,
        "status": status,
        "total": total,
        "processed": processed,
        "succeeded": succeeded,
        "failed": failed,
        "errors": errors or [],
        "submitted_by": submitted_by or str(uuid4()),
        "submitted_at": submitted_at
        or dt.datetime.now(dt.timezone.utc).isoformat(),
    }


# ======================================================================
# 4.  REQUEST-BODY / SCHEMA FACTORIES
# ======================================================================
# These return Pydantic schema instances so tests can pass them directly
# to service methods without building dicts by hand.
# ======================================================================


def make_login_request(
    *,
    username: str = "testuser",
    school_id: int = _DEFAULT_SCHOOL_ID,
    password: str = "TestP@ss123",
) -> Any:
    """Build a ``LoginRequest`` schema instance."""
    from app.modules.auth.schemas import LoginRequest

    return LoginRequest(username=username, school_id=school_id, password=password)


def make_principal_signup_request(
    *,
    username: str = "principal_alice",
    password: str = "SecureP@ss1!",
    first_name: str = "Alice",
    last_name: str = "Smith",
    phone_number: str = "+919876543210",
    school_name: str = "Greenwood International",
    board: str = "CBSE",
    address: str = "42 School Road, Bengaluru",
) -> Any:
    """Build a ``PrincipalSignupRequest`` schema instance."""
    from app.modules.auth.schemas import PrincipalSignupRequest

    return PrincipalSignupRequest(
        username=username,
        password=password,
        first_name=first_name,
        last_name=last_name,
        phone_number=phone_number,
        school_name=school_name,
        board=board,
        address=address,
    )


def make_forgot_password_request(
    *,
    username: str = "testuser",
    school_id: int = _DEFAULT_SCHOOL_ID,
) -> Any:
    """Build a ``ForgotPasswordRequest`` schema instance."""
    from app.modules.auth.schemas import ForgotPasswordRequest

    return ForgotPasswordRequest(username=username, school_id=school_id)


def make_verify_otp_request(
    *,
    username: str = "testuser",
    school_id: int = _DEFAULT_SCHOOL_ID,
    otp_code: str = "482910",
) -> Any:
    """Build a ``VerifyOTPRequest`` schema instance."""
    from app.modules.auth.schemas import VerifyOTPRequest

    return VerifyOTPRequest(
        username=username, school_id=school_id, otp_code=otp_code
    )


def make_reset_password_request(
    *,
    reset_token: str = "valid-reset-token-abc123",
    new_password: str = "NewP@ssw0rd!",
) -> Any:
    """Build a ``ResetPasswordRequest`` schema instance."""
    from app.modules.auth.schemas import ResetPasswordRequest

    return ResetPasswordRequest(reset_token=reset_token, new_password=new_password)


def make_change_password_request(
    *,
    current_password: str = "OldP@ssw0rd!",
    new_password: str = "NewP@ssw0rd!",
) -> Any:
    """Build a ``ChangePasswordRequest`` schema instance."""
    from app.modules.auth.schemas import ChangePasswordRequest

    return ChangePasswordRequest(
        current_password=current_password, new_password=new_password
    )


def make_admin_reset_password_request(
    *,
    target_user_id: UUID | None = None,
    new_password: str = "AdminSetP@ss1!",
) -> Any:
    """Build an ``AdminResetPasswordRequest`` schema instance."""
    from app.modules.auth.schemas import AdminResetPasswordRequest

    return AdminResetPasswordRequest(
        target_user_id=target_user_id or uuid4(),
        new_password=new_password,
    )


def make_refresh_request(
    *,
    refresh_token: str = "test-refresh-token",
) -> Any:
    """Build a ``RefreshRequest`` schema instance."""
    from app.modules.auth.schemas import RefreshRequest

    return RefreshRequest(refresh_token=refresh_token)


def make_create_user_with_auth_request(
    *,
    username: str = "new_teacher",
    initial_password: str = "InitP@ss1!",
    first_name: str = "Bob",
    last_name: str = "Jones",
    role_name: str = "teacher",
    phone_number: str | None = "+919988776655",
    gender: str | None = "male",
    date_of_birth: dt.date | None = None,
) -> Any:
    """Build a ``CreateUserWithAuthRequest`` schema instance."""
    from app.modules.core.schemas import CreateUserWithAuthRequest

    return CreateUserWithAuthRequest(
        username=username,
        initial_password=initial_password,
        first_name=first_name,
        last_name=last_name,
        role_name=role_name,
        phone_number=phone_number,
        gender=gender,
        date_of_birth=date_of_birth or dt.date(1990, 5, 20),
    )


def make_bulk_import_request(
    *,
    records: list[dict[str, Any]] | None = None,
) -> Any:
    """
    Build a ``BulkImportRequest`` schema instance.

    Defaults to two distinct users so duplicate-username checks pass.
    """
    from app.modules.core.schemas import BulkImportRequest

    default_records = [
        {
            "username": "bulk_user_1",
            "initial_password": "BulkP@ss1!",
            "first_name": "Bulk",
            "last_name": "One",
            "role_name": "teacher",
        },
        {
            "username": "bulk_user_2",
            "initial_password": "BulkP@ss2!",
            "first_name": "Bulk",
            "last_name": "Two",
            "role_name": "student",
        },
    ]
    return BulkImportRequest(records=records or default_records)


# ======================================================================
# 5.  SUPABASE RESPONSE BUILDERS
# ======================================================================
# All builders intentionally omit the dummy email from any top-level
# field that a service response or log line could expose.
# ======================================================================


def make_supabase_sign_in_response(
    *,
    user_id: str = _DEFAULT_USER_ID,
    access_token: str = "test-access-token",
    refresh_token: str = "test-refresh-token",
    expires_in: int = 3600,
) -> dict[str, Any]:
    """
    Mimic a successful Supabase ``POST /auth/v1/token`` response.

    The ``user.email`` field intentionally uses the internal dummy
    format — callers must never expose this in responses.
    """
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_in": expires_in,
        "token_type": "bearer",
        "user": {
            "id": user_id,
            # email is internal-only; services extract username from profile
            "email": f"testuser.1@acadion.internal",
            "app_metadata": {"school_id": _DEFAULT_SCHOOL_ID, "role": "teacher"},
            "user_metadata": {},
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        },
    }


def make_supabase_create_user_response(
    *,
    user_id: str | None = None,
    school_id: int = _DEFAULT_SCHOOL_ID,
    role: str = "admin",
) -> dict[str, Any]:
    """
    Mimic a successful Supabase Admin ``POST /auth/v1/admin/users`` response.

    Returns status_code=201 on the mock; this builder provides the JSON body.
    """
    uid = user_id or str(uuid4())
    return {
        "id": uid,
        "aud": "authenticated",
        "role": "authenticated",
        "email": f"placeholder.{school_id}@acadion.internal",  # internal only
        "email_confirmed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "app_metadata": {"school_id": school_id, "role": role},
        "user_metadata": {},
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }


def make_supabase_refresh_response(
    *,
    access_token: str = "new-access-token",
    refresh_token: str = "new-refresh-token",
    expires_in: int = 3600,
) -> dict[str, Any]:
    """Mimic a successful Supabase token-refresh response."""
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_in": expires_in,
        "token_type": "bearer",
    }


def make_supabase_error_response(
    *,
    status_code: int = 400,
    error: str = "invalid_grant",
    error_description: str = "Invalid login credentials",
) -> MagicMock:
    """Build a mock httpx Response representing a Supabase error."""
    return MagicMock(
        status_code=status_code,
        json=lambda: {"error": error, "error_description": error_description},
    )


def make_supabase_sign_in_http_mock(
    *,
    user_id: str = _DEFAULT_USER_ID,
    access_token: str = "test-access-token",
    refresh_token: str = "test-refresh-token",
) -> MagicMock:
    """
    Return an httpx response mock pre-wired for a successful sign-in.

    Use as: ``mock_http.post.return_value = make_supabase_sign_in_http_mock()``
    """
    return MagicMock(
        status_code=200,
        json=lambda: make_supabase_sign_in_response(
            user_id=user_id,
            access_token=access_token,
            refresh_token=refresh_token,
        ),
    )


def make_supabase_create_user_http_mock(
    *,
    user_id: str | None = None,
    school_id: int = _DEFAULT_SCHOOL_ID,
) -> MagicMock:
    """
    Return an httpx response mock pre-wired for a successful user creation.

    Status 201 (Admin API returns 201 on user creation).
    """
    uid = user_id or str(uuid4())
    return MagicMock(
        status_code=201,
        json=lambda: make_supabase_create_user_response(
            user_id=uid, school_id=school_id
        ),
    )


# ======================================================================
# 6.  COMPOSED SERVICE FIXTURES
# ======================================================================


@pytest.fixture()
def real_otp_store(mock_redis: AsyncMock) -> "OTPStore":
    """
    A real ``OTPStore`` instance backed by the mock Redis client.

    Use when you need to test OTPStore internals (hash storage, getdel
    atomicity).  For service-layer tests, prefer ``mock_otp_store``.
    """
    from app.infrastructure.otp_store import OTPStore

    return OTPStore(mock_redis)


@pytest.fixture()
def auth_service(
    mock_session: AsyncMock,
    mock_redis: AsyncMock,
    mock_sms: AsyncMock,
    mock_http: AsyncMock,
) -> AuthService:
    """
    A fully wired ``AuthService`` with all external dependencies mocked.

    Repositories are replaced with ``AsyncMock`` instances so no DB
    queries are executed.  All Supabase calls go through ``mock_http``.

    Invariants:
        - ``db.commit()`` is asserted by service tests (not repo tests).
        - ``http_client`` is always a proper mock (never None).
        - ``school_id`` comes from ``current_user["school_id"]``.
    """
    

    otp = OTPStore(mock_redis)
    service = AuthService(
        db=mock_session,
        redis=mock_redis,
        sms_client=mock_sms,
        otp_store=otp,
        http_client=mock_http,
    )

    # Wire repository mocks — shared session, no real queries
    service.profile_repo = AsyncMock()
    service.role_repo = AsyncMock()
    service.audit_repo = AsyncMock()
    service.school_repo = AsyncMock()

    # Sensible defaults — override per test as needed
    service.audit_repo.count_failed_attempts = AsyncMock(return_value=0)
    service.audit_repo.log_login_attempt = AsyncMock()
    service.audit_repo.log_action = AsyncMock()
    service.role_repo.get_role_by_name = AsyncMock(
        return_value=make_role(role_id=1, role_name="admin")
    )
    service.role_repo.assign_role = AsyncMock()
    service.role_repo.get_user_roles = AsyncMock(
        return_value=[make_user_role(role_name="teacher")]
    )

    return service


@pytest.fixture()
def profile_service(
    mock_session: AsyncMock,
    mock_redis: AsyncMock,
    mock_encryption: MagicMock,
    mock_storage: MagicMock,
) -> ProfileService:
    """
    A fully wired ``ProfileService`` with all external dependencies mocked.

    Repositories are replaced with ``AsyncMock`` instances.
    """
    

    service = ProfileService(
        session=mock_session,
        redis=mock_redis,
        encryption=mock_encryption,
        storage=mock_storage,
    )
    service.profile_repo = AsyncMock()
    service.audit_repo = AsyncMock()
    service.audit_repo.log_action = AsyncMock()
    service.settings_repo = AsyncMock()
    return service


# ======================================================================
# 7.  ASYNC RESULT HELPERS
# ======================================================================


def mock_execute_result(
    *,
    scalars_all: list[Any] | None = None,
    scalars_first: Any = None,
    scalar_one_or_none: Any = None,
    scalar_one: Any = None,
    scalar: Any = 0,
    rowcount: int = 0,
) -> MagicMock:
    """
    Build a ``session.execute()`` return value.

    Usage::

        session.execute = AsyncMock(
            return_value=mock_execute_result(
                scalar_one_or_none=make_profile()
            )
        )
    """
    result = MagicMock()
    result.scalars.return_value.all.return_value = scalars_all or []
    result.scalars.return_value.first.return_value = scalars_first
    result.scalar_one_or_none.return_value = scalar_one_or_none
    result.scalar_one.return_value = scalar_one if scalar_one is not None else scalar
    result.scalar.return_value = scalar
    result.rowcount = rowcount
    return result


def make_profile_response_dict(
    *,
    user_id: str | None = None,
    school_id: int = _DEFAULT_SCHOOL_ID,
    username: str = "testuser",
    first_name: str = "Alice",
    last_name: str = "Sharma",
    role: str = "teacher",
    is_active: bool = True,
    phone_number: str | None = "+919876543210",
    profile_picture_url: str | None = None,
) -> dict[str, Any]:
    """
    Build a plain dict that mirrors ``MeResponse`` / ``ProfileResponse``.

    Used to pre-seed ``mock_redis.get_json`` in get_me cache-hit tests.
    The dummy email is intentionally absent.
    """
    return {
        "user_id": user_id or _DEFAULT_USER_ID,
        "username": username,
        "first_name": first_name,
        "last_name": last_name,
        "role": role,
        "school_id": school_id,
        "is_active": is_active,
        "phone_number": phone_number,
        "profile_picture_url": profile_picture_url,
    }


# ======================================================================
# 8.  PYTEST FIXTURES — SCHEMA SHORTCUTS
#     (wrap the factory functions so tests can inject directly)
# ======================================================================


@pytest.fixture()
def login_request():
    """Default LoginRequest fixture."""
    return make_login_request()


@pytest.fixture()
def principal_signup_request():
    """Default PrincipalSignupRequest fixture."""
    return make_principal_signup_request()


@pytest.fixture()
def forgot_password_request():
    """Default ForgotPasswordRequest fixture."""
    return make_forgot_password_request()


@pytest.fixture()
def verify_otp_request():
    """Default VerifyOTPRequest fixture (OTP code = 482910)."""
    return make_verify_otp_request()


@pytest.fixture()
def reset_password_request():
    """Default ResetPasswordRequest fixture."""
    return make_reset_password_request()


@pytest.fixture()
def change_password_request():
    """Default ChangePasswordRequest fixture."""
    return make_change_password_request()


@pytest.fixture()
def admin_reset_password_request():
    """Default AdminResetPasswordRequest fixture."""
    return make_admin_reset_password_request()


@pytest.fixture()
def refresh_request():
    """Default RefreshRequest fixture."""
    return make_refresh_request()


@pytest.fixture()
def create_user_with_auth_request():
    """Default CreateUserWithAuthRequest fixture."""
    return make_create_user_with_auth_request()


@pytest.fixture()
def bulk_import_request():
    """Default BulkImportRequest fixture (2 users, no duplicates)."""
    return make_bulk_import_request()


# ======================================================================
# 9.  ORM INSTANCE FIXTURES — handy single-object fixtures
# ======================================================================


@pytest.fixture()
def active_profile():
    """Active Profile ORM mock — default school, username=testuser."""
    return make_profile()


@pytest.fixture()
def inactive_profile():
    """Inactive (deactivated) Profile ORM mock."""
    return make_profile(is_active=False)


@pytest.fixture()
def profile_no_phone():
    """Profile with no phone number — forgot_password returns silently."""
    return make_profile(phone_number=None)


@pytest.fixture()
def admin_role():
    """Admin Role ORM mock."""
    return make_role(role_id=1, role_name="admin", is_system_role=True)


@pytest.fixture()
def teacher_role():
    """Teacher Role ORM mock."""
    return make_role(role_id=2, role_name="teacher")


@pytest.fixture()
def admin_user_role(admin_role):
    """UserRole row linking default user to admin role."""
    return make_user_role(role_id=1, role_name="admin", role=admin_role)


@pytest.fixture()
def teacher_user_role(teacher_role):
    """UserRole row linking default user to teacher role."""
    return make_user_role(role_id=2, role_name="teacher", role=teacher_role)


@pytest.fixture()
def sample_school():
    """Minimal School ORM mock."""
    return make_school()


@pytest.fixture()
def sample_bulk_import_job():
    """A bulk import job dict in 'pending' state."""
    return make_bulk_import_job()