"""
Auth Module Test Fixtures

Provides mocked infrastructure and pre-configured AuthService instances
for unit tests.  No real DB, Redis, or Supabase calls.
"""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from jose import jwt


# ======================================================================
# Constants
# ======================================================================

TEST_JWT_SECRET = "super-secret-jwt-key-for-testing-purposes-only-12345"
TEST_SCHOOL_ID = 42
TEST_USER_ID = str(uuid4())
TEST_USERNAME = "principal.john"
TEST_DUMMY_EMAIL = f"{TEST_USERNAME}.{TEST_SCHOOL_ID}@acadion.internal"
TEST_PASSWORD = "StrongP@ss123"
TEST_PHONE = "+919876543210"


# ======================================================================
# Infrastructure Mocks
# ======================================================================


@pytest.fixture
def mock_db():
    """Fully mocked AsyncSession."""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.add = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_result.scalars.return_value.first.return_value = None
    session.execute = AsyncMock(return_value=mock_result)
    return session


@pytest.fixture
def mock_redis():
    """Fully mocked RedisClient."""
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=True)
    redis.exists = AsyncMock(return_value=False)
    redis.incr = AsyncMock(return_value=1)
    redis.expire = AsyncMock(return_value=True)
    redis.get_json = AsyncMock(return_value=None)
    redis.set_json = AsyncMock(return_value=True)
    return redis


@pytest.fixture
def mock_sms_client():
    """Fully mocked SMSClient."""
    client = AsyncMock()
    result = MagicMock()
    result.success = True
    result.error = None
    client.send_otp = AsyncMock(return_value=result)
    return client


@pytest.fixture
def mock_otp_store():
    """Fully mocked OTPStore."""
    store = AsyncMock()
    store.get_attempt_count = AsyncMock(return_value=0)
    store.get_school_daily_count = AsyncMock(return_value=0)
    store.get_global_daily_count = AsyncMock(return_value=0)
    store.store_otp = AsyncMock()
    store.verify_otp = AsyncMock(return_value=True)
    store.increment_attempt_count = AsyncMock()
    store.increment_school_daily_count = AsyncMock()
    store.increment_global_daily_count = AsyncMock()
    store.store_reset_token = AsyncMock()
    store.consume_reset_token = AsyncMock(
        return_value={"user_id": TEST_USER_ID, "school_id": TEST_SCHOOL_ID},
    )
    return store


# ======================================================================
# Profile / Role / Audit Mock Helpers
# ======================================================================


def _make_profile(
    user_id: str = TEST_USER_ID,
    school_id: int = TEST_SCHOOL_ID,
    is_active: bool = True,
) -> MagicMock:
    """Create a fake Profile ORM object."""
    profile = MagicMock()
    profile.user_id = user_id
    profile.school_id = school_id
    profile.first_name = "John"
    profile.last_name = "Doe"
    profile.phone_number = TEST_PHONE
    profile.is_active = is_active
    profile.profile_picture_url = None
    profile.gender = "male"
    profile.date_of_birth = None
    return profile


def _make_user_role(role_name: str = "admin") -> MagicMock:
    """Create a fake UserRole with nested Role."""
    user_role = MagicMock()
    user_role.role = MagicMock()
    user_role.role.role_name = role_name
    user_role.role.role_id = 1
    return user_role


@pytest.fixture
def sample_profile():
    """Pre-built Profile mock."""
    return _make_profile()


@pytest.fixture
def sample_user_role():
    """Pre-built UserRole mock."""
    return _make_user_role()


# ======================================================================
# AuthService Factory
# ======================================================================


@pytest.fixture
def auth_service(mock_db, mock_redis, mock_sms_client, mock_otp_store):
    """
    Return an AuthService wired to all mocks.

    Patches the repositories so they don't hit a real DB.
    """
    from app.modules.auth.services.auth_service import AuthService

    svc = AuthService(
        db=mock_db,
        redis=mock_redis,
        sms_client=mock_sms_client,
        otp_store=mock_otp_store,
    )

    # Replace repos with mocks
    svc.profile_repo = AsyncMock()
    svc.role_repo = AsyncMock()
    svc.audit_repo = AsyncMock()
    svc.school_repo = AsyncMock()

    # Sensible defaults
    svc.audit_repo.count_failed_attempts = AsyncMock(return_value=0)
    svc.audit_repo.log_login_attempt = AsyncMock()
    svc.audit_repo.log_action = AsyncMock()

    return svc


# ======================================================================
# JWT Token Helper
# ======================================================================


@pytest.fixture
def create_test_token():
    """Create a valid JWT token for testing."""

    def _create(
        user_id: str = TEST_USER_ID,
        school_id: int = TEST_SCHOOL_ID,
        role: str = "admin",
        email: str = TEST_DUMMY_EMAIL,
    ) -> str:
        payload = {
            "sub": user_id,
            "email": email,
            "role": "authenticated",
            "aud": "authenticated",
            "app_metadata": {
                "school_id": school_id,
                "role": role,
            },
            "user_metadata": {},
            "exp": int(time.time()) + 3600,
        }
        return jwt.encode(payload, TEST_JWT_SECRET, algorithm="HS256")

    return _create


@pytest.fixture
def current_user() -> dict[str, Any]:
    """Pre-built current_user dict as returned by ``get_current_user``."""
    return {
        "user_id": TEST_USER_ID,
        "email": TEST_DUMMY_EMAIL,
        "school_id": TEST_SCHOOL_ID,
        "role": "admin",
        "is_active": True,
        "exp": int(time.time()) + 3600,
    }


@pytest.fixture
def admin_headers(create_test_token) -> dict[str, str]:
    """Authorization headers for an admin user."""
    return {"Authorization": f"Bearer {create_test_token(role='admin')}"}


@pytest.fixture
def teacher_headers(create_test_token) -> dict[str, str]:
    """Authorization headers for a teacher user."""
    return {"Authorization": f"Bearer {create_test_token(role='teacher')}"}
