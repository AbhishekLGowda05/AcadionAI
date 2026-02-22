"""
Core Module — Pytest Fixtures & Factories

Provides reusable fixtures for every test layer:
  - Mock DB session, Redis, encryption, storage
  - Model factories (School, Profile, Role, etc.)
  - User-context builders (admin, teacher, student)
  - Helper to build AsyncMock result sets

All fixtures are function-scoped by default.
"""

from __future__ import annotations

import datetime as dt
import os
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest

# ======================================================================
# 0.  Environment variables — MUST be set before any app import
# ======================================================================
os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-svc-key")
os.environ.setdefault(
    "SUPABASE_JWT_SECRET",
    "super-secret-jwt-key-for-testing-purposes-only-12345",
)
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/test_db",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("GEMINI_API_KEY", "test-gemini")
os.environ.setdefault(
    "ENCRYPTION_KEY", "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI="
)
os.environ.setdefault("HMAC_SIGNING_SECRET", "test-hmac-secret")
os.environ.setdefault("ENVIRONMENT", "test")


# ======================================================================
# 1.  MOCK INFRASTRUCTURE
# ======================================================================

@pytest.fixture()
def mock_session() -> AsyncMock:
    """
    Fully mocked ``AsyncSession``.

    Every DB call (add, commit, refresh, execute, flush) is an ``AsyncMock``
    that does nothing.  ``execute`` returns an empty result-set by default.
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

    # Default execute → empty result
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_result.scalars.return_value.first.return_value = None
    mock_result.scalar_one_or_none.return_value = None
    mock_result.scalar.return_value = 0
    mock_result.rowcount = 0
    session.execute = AsyncMock(return_value=mock_result)

    return session


@pytest.fixture()
def mock_redis() -> AsyncMock:
    """
    Fully mocked ``RedisClient``.

    All cache methods are safe no-ops by default.
    """
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=True)
    redis.exists = AsyncMock(return_value=False)
    redis.incr = AsyncMock(return_value=1)
    redis.expire = AsyncMock(return_value=True)
    redis.get_json = AsyncMock(return_value=None)
    redis.set_json = AsyncMock(return_value=True)
    redis.get_int = AsyncMock(return_value=None)
    redis.setex = AsyncMock(return_value=True)
    return redis


@pytest.fixture()
def mock_encryption() -> MagicMock:
    """
    Mocked ``EncryptionService``.

    ``encrypt*`` returns a deterministic token; ``decrypt*`` round-trips.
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
    storage.upload_file = AsyncMock(return_value="https://r2.example.com/file.jpg")
    storage.delete_file = AsyncMock(return_value=True)
    storage.generate_presigned_url = MagicMock(
        return_value="https://r2.example.com/signed/file.jpg"
    )
    return storage


# ======================================================================
# 2.  USER CONTEXT FACTORIES
# ======================================================================

def make_user(
    *,
    user_id: str | None = None,
    school_id: int = 1,
    role: str = "admin",
    email: str = "admin@school.test",
    is_active: bool = True,
) -> dict[str, Any]:
    """Build a ``current_user`` dict that mirrors ``extract_user_claims``."""
    return {
        "user_id": user_id or str(uuid4()),
        "email": email,
        "school_id": school_id,
        "role": role,
        "is_active": is_active,
        "exp": int(dt.datetime.now(dt.timezone.utc).timestamp()) + 3600,
    }


@pytest.fixture()
def admin_user() -> dict[str, Any]:
    """Admin user belonging to school 1."""
    return make_user(role="admin", school_id=1)


@pytest.fixture()
def teacher_user() -> dict[str, Any]:
    """Teacher user belonging to school 1."""
    return make_user(role="teacher", school_id=1)


@pytest.fixture()
def student_user() -> dict[str, Any]:
    """Student user belonging to school 1."""
    return make_user(role="student", school_id=1)


@pytest.fixture()
def other_school_user() -> dict[str, Any]:
    """Admin user belonging to school 999 (cross-tenant)."""
    return make_user(role="admin", school_id=999)


# ======================================================================
# 3.  ORM MODEL FACTORIES
# ======================================================================

class _Attr:
    """Lightweight attribute-bag that behaves like an ORM instance."""

    def __init__(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        cls = type(self).__name__
        pairs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"{cls}({pairs})"


def make_school(
    *,
    school_id: int = 1,
    name: str = "Test School",
    subdomain: str = "test-school",
    email: str = "admin@testschool.edu",
    phone_number: str = "+919876543210",
    address: str = "123 Test Street",
    city: str = "Bangalore",
    state: str = "Karnataka",
    postal_code: str = "560001",
    country: str = "India",
    board: str = "CBSE",
    website: str | None = "https://testschool.edu",
    logo_url: str | None = None,
    is_active: bool = True,
    is_suspended: bool = False,
    razorpay_key_id_encrypted: bytes | None = None,
    razorpay_key_secret_encrypted: bytes | None = None,
    razorpay_webhook_secret_encrypted: bytes | None = None,
    configuration: dict | None = None,
    data_retention_policy: dict | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
    academic_years: list | None = None,
) -> _Attr:
    """Build a mock ``School`` ORM instance."""
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        school_id=school_id,
        name=name,
        subdomain=subdomain,
        email=email,
        phone_number=phone_number,
        address=address,
        city=city,
        state=state,
        postal_code=postal_code,
        country=country,
        board=board,
        website=website,
        logo_url=logo_url,
        is_active=is_active,
        is_suspended=is_suspended,
        razorpay_key_id_encrypted=razorpay_key_id_encrypted,
        razorpay_key_secret_encrypted=razorpay_key_secret_encrypted,
        razorpay_webhook_secret_encrypted=razorpay_webhook_secret_encrypted,
        configuration=configuration or {},
        data_retention_policy=data_retention_policy or {},
        created_at=created_at or now,
        updated_at=updated_at or now,
        academic_years=academic_years or [],
    )


def make_profile(
    *,
    user_id: UUID | None = None,
    school_id: int = 1,
    first_name: str = "Alice",
    last_name: str = "Sharma",
    email: str = "alice@school.test",
    phone_number: str = "+919876543210",
    date_of_birth: dt.date | None = None,
    gender: str = "female",
    aadhaar_encrypted: bytes | None = None,
    aadhaar_last4: str | None = None,
    photo_url: str | None = None,
    profile_picture_url: str | None = None,
    is_active: bool = True,
    last_login_at: dt.datetime | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
) -> _Attr:
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        user_id=user_id or uuid4(),
        school_id=school_id,
        first_name=first_name,
        last_name=last_name,
        email=email,
        phone_number=phone_number,
        date_of_birth=date_of_birth or dt.date(2005, 6, 15),
        gender=gender,
        aadhaar_encrypted=aadhaar_encrypted,
        aadhaar_last4=aadhaar_last4,
        photo_url=photo_url,
        profile_picture_url=profile_picture_url or photo_url,
        is_active=is_active,
        last_login_at=last_login_at,
        created_at=created_at or now,
        updated_at=updated_at or now,
    )


def make_role(
    *,
    role_id: int = 1,
    role_name: str = "teacher",
    description: str = "Teaching staff",
    permissions: list | None = None,
    is_system_role: bool = False,
    created_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        role_id=role_id,
        role_name=role_name,
        description=description,
        permissions=permissions or [],
        is_system_role=is_system_role,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_user_role(
    *,
    user_id: UUID | None = None,
    role_id: int = 1,
    role_name: str = "teacher",
    assigned_by: UUID | None = None,
    assigned_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        user_id=user_id or uuid4(),
        role_id=role_id,
        role_name=role_name,
        assigned_by=assigned_by,
        assigned_at=assigned_at or dt.datetime.now(dt.timezone.utc),
    )


def make_academic_year(
    *,
    id: int = 1,
    school_id: int = 1,
    name: str = "2025-26",
    start_date: dt.date | None = None,
    end_date: dt.date | None = None,
    is_active: bool = True,
    meta_data: dict | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        name=name,
        start_date=start_date or dt.date(2025, 4, 1),
        end_date=end_date or dt.date(2026, 3, 31),
        is_active=is_active,
        meta_data=meta_data or {},
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
        updated_at=updated_at or dt.datetime.now(dt.timezone.utc),
    )


def make_admin_access(
    *,
    access_id: int = 1,
    user_id: UUID | None = None,
    school_id: int = 1,
    granted_by: UUID | None = None,
    granted_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        access_id=access_id,
        user_id=user_id or uuid4(),
        school_id=school_id,
        granted_by=granted_by,
        granted_at=granted_at or dt.datetime.now(dt.timezone.utc),
    )


def make_module(
    *,
    id: int = 1,
    name: str = "AI Assistant",
    slug: str = "ai-assistant",
    description: str = "AI-powered helper",
    is_ai_powered: bool = True,
    default_enabled: bool = False,
    base_cost_monthly: Decimal = Decimal("49.99"),
    created_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        name=name,
        slug=slug,
        description=description,
        is_ai_powered=is_ai_powered,
        default_enabled=default_enabled,
        base_cost_monthly=base_cost_monthly,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_school_module(
    *,
    id: int = 1,
    school_id: int = 1,
    module_id: int = 1,
    enabled: bool = True,
    plan: str = "pro",
    settings: dict | None = None,
    enabled_at: dt.datetime | None = None,
    expires_at: dt.datetime | None = None,
    auto_renew: bool = True,
    enabled_by: UUID | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
    module: _Attr | None = None,
) -> _Attr:
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        id=id,
        school_id=school_id,
        module_id=module_id,
        enabled=enabled,
        plan=plan,
        settings=settings or {},
        enabled_at=enabled_at or now,
        expires_at=expires_at,
        auto_renew=auto_renew,
        enabled_by=enabled_by or uuid4(),
        created_at=created_at or now,
        updated_at=updated_at or now,
        module=module,
    )


def make_feature_flag(
    *,
    id: int = 1,
    module_id: int = 1,
    flag: str = "ai_summarise",
    description: str = "AI text summarisation",
    default_enabled: bool = False,
    requires_credits: bool = True,
    estimated_cost_per_use: Decimal = Decimal("0.02"),
    created_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        module_id=module_id,
        flag=flag,
        description=description,
        default_enabled=default_enabled,
        requires_credits=requires_credits,
        estimated_cost_per_use=estimated_cost_per_use,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_school_feature_flag(
    *,
    id: int = 1,
    school_id: int = 1,
    feature_flag_id: int = 1,
    enabled: bool = True,
    manually_disabled: bool = False,
    disabled_reason: str | None = None,
    enabled_by: UUID | None = None,
    updated_at: dt.datetime | None = None,
    feature_flag: _Attr | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        feature_flag_id=feature_flag_id,
        enabled=enabled,
        manually_disabled=manually_disabled,
        disabled_reason=disabled_reason,
        enabled_by=enabled_by or uuid4(),
        updated_at=updated_at or dt.datetime.now(dt.timezone.utc),
        feature_flag=feature_flag,
    )


def make_ai_quota(
    *,
    id: int = 1,
    school_id: int = 1,
    ai_credits_monthly: int = 1000,
    ai_requests_per_minute: int = 5,
    concurrent_agent_jobs: int = 2,
    monthly_limit_usd: Decimal = Decimal("100.00"),
    usage_alert_threshold_pct: int = 80,
    reset_day: int = 1,
    auto_disable_on_limit: bool = True,
    credits_used_current_month: int = 0,
    usd_spent_current_month: float = 0.0,
    last_reset_at: dt.datetime | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
) -> _Attr:
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        id=id,
        school_id=school_id,
        ai_credits_monthly=ai_credits_monthly,
        ai_requests_per_minute=ai_requests_per_minute,
        concurrent_agent_jobs=concurrent_agent_jobs,
        monthly_limit_usd=monthly_limit_usd,
        usage_alert_threshold_pct=usage_alert_threshold_pct,
        reset_day=reset_day,
        auto_disable_on_limit=auto_disable_on_limit,
        credits_used_current_month=credits_used_current_month,
        usd_spent_current_month=usd_spent_current_month,
        last_reset_at=last_reset_at or now,
        created_at=created_at or now,
        updated_at=updated_at or now,
    )


def make_ai_usage_record(
    *,
    id: int = 1,
    school_id: int = 1,
    user_id: UUID | None = None,
    feature: str = "ai_summarise",
    feature_flag_id: int | None = 1,
    credits_used: int = 1,
    estimated_cost_usd: Decimal = Decimal("0.002"),
    actual_cost_usd: float | None = None,
    provider: str | None = "google",
    model: str | None = "gemini-pro",
    prompt_tokens: int | None = 100,
    completion_tokens: int | None = 50,
    total_tokens: int | None = 150,
    latency_ms: int | None = 200,
    request_id: UUID | None = None,
    ip_address: str | None = "127.0.0.1",
    status: str = "success",
    error_message: str | None = None,
    input_tokens: int = 100,
    output_tokens: int = 50,
    created_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        user_id=user_id or uuid4(),
        feature=feature,
        feature_flag_id=feature_flag_id,
        credits_used=credits_used,
        estimated_cost_usd=estimated_cost_usd,
        actual_cost_usd=actual_cost_usd,
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        latency_ms=latency_ms,
        request_id=request_id,
        ip_address=ip_address,
        status=status,
        error_message=error_message,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_audit_log(
    *,
    id: int = 1,
    school_id: int = 1,
    user_id: UUID | None = None,
    action: str = "CREATE",
    table_name: str = "schools",
    record_id: str | None = None,
    old_data: dict | None = None,
    new_data: dict | None = None,
    changes: dict | None = None,
    ip_address: str | None = "127.0.0.1",
    user_agent: str | None = None,
    request_id: UUID | None = None,
    created_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        user_id=user_id or uuid4(),
        action=action,
        table_name=table_name,
        record_id=record_id or str(uuid4()),
        old_data=old_data,
        new_data=new_data,
        changes=changes,
        ip_address=ip_address,
        user_agent=user_agent,
        request_id=request_id,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_login_attempt(
    *,
    id: int = 1,
    email: str = "user@school.test",
    ip_address: str = "192.168.1.1",
    success: bool = False,
    user_agent: str | None = "TestAgent/1.0",
    attempt_time: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        email=email,
        ip_address=ip_address,
        success=success,
        user_agent=user_agent,
        attempt_time=attempt_time or dt.datetime.now(dt.timezone.utc),
    )


def make_service_api_key(
    *,
    id: int = 1,
    school_id: int | None = 1,
    key_name: str = "OpenRouter API",
    key_type: str = "openrouter",
    api_key_encrypted: bytes = b"enc_key",
    api_secret_encrypted: bytes | None = None,
    webhook_secret_encrypted: bytes | None = None,
    active_key: bytes = b"enc_key",
    previous_key: bytes | None = None,
    is_active: bool = True,
    last_rotated_at: dt.datetime | None = None,
    rotation_schedule_days: int = 90,
    created_by: UUID | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
) -> _Attr:
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        id=id,
        school_id=school_id,
        key_name=key_name,
        key_type=key_type,
        api_key_encrypted=api_key_encrypted,
        api_secret_encrypted=api_secret_encrypted,
        webhook_secret_encrypted=webhook_secret_encrypted,
        active_key=active_key,
        previous_key=previous_key,
        is_active=is_active,
        last_rotated_at=last_rotated_at or now,
        rotation_schedule_days=rotation_schedule_days,
        created_by=created_by or uuid4(),
        created_at=created_at or now,
        updated_at=updated_at or now,
    )


def make_school_setting(
    *,
    id: int = 1,
    school_id: int = 1,
    setting_key: str = "theme",
    setting_value: Any = None,
    is_encrypted: bool = False,
    updated_by: UUID | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
) -> _Attr:
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        id=id,
        school_id=school_id,
        setting_key=setting_key,
        setting_value=setting_value if setting_value is not None else {"value": "dark"},
        is_encrypted=is_encrypted,
        updated_by=updated_by or uuid4(),
        created_at=created_at or now,
        updated_at=updated_at or now,
    )


def make_user_preference(
    *,
    user_id: UUID | None = None,
    preferences: dict | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
) -> _Attr:
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        user_id=user_id or uuid4(),
        preferences=preferences or {
            "theme": "light",
            "language": "en",
            "timezone": "Asia/Kolkata",
            "notifications": True,
        },
        created_at=created_at or now,
        updated_at=updated_at or now,
    )


def make_school_config_cache(
    *,
    school_id: int = 1,
    config_json: dict | None = None,
    config_version: str = "2025-01-01T00:00:00",
    last_updated: dt.datetime | None = None,
    cache_invalidated_at: dt.datetime | None = None,
    created_at: dt.datetime | None = None,
    updated_at: dt.datetime | None = None,
) -> _Attr:
    now = dt.datetime.now(dt.timezone.utc)
    return _Attr(
        school_id=school_id,
        config_json=config_json or {"theme": "light", "modules": []},
        config_version=config_version,
        last_updated=last_updated or now,
        cache_invalidated_at=cache_invalidated_at,
        created_at=created_at or now,
        updated_at=updated_at or now,
    )


# ======================================================================
# 4.  ASYNC RESULT BUILDER
# ======================================================================

def mock_execute_result(
    *,
    scalars_all: list | None = None,
    scalars_first: Any = None,
    scalar_one_or_none: Any = None,
    scalar_one: Any = None,
    scalar: Any = 0,
    rowcount: int = 0,
) -> MagicMock:
    """Build a ``session.execute()`` return value."""
    result = MagicMock()
    result.scalars.return_value.all.return_value = scalars_all or []
    result.scalars.return_value.first.return_value = scalars_first
    result.scalar_one_or_none.return_value = scalar_one_or_none
    result.scalar_one.return_value = scalar_one if scalar_one is not None else scalar
    result.scalar.return_value = scalar
    result.rowcount = rowcount
    return result
