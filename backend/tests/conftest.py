"""
Pytest Configuration and Shared Fixtures

Fixtures:
- test_app: FastAPI TestClient instance
- test_db: Isolated test database session (mocked)
- mock_redis: Mocked Redis client
- auth_headers: Generate test JWT Authorization headers
- sample_user: Pre-built user context dict
- sample_school_config: Pre-built school config for testing module guards
"""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import AsyncMock

import pytest
from jose import jwt

from app.core.config import settings


# ======================================================================
# JWT Token Helpers
# ======================================================================

def create_test_jwt(
    user_id: str = "test-user-uuid",
    email: str = "teacher@school.com",
    school_id: str = "test-school-uuid",
    role: str = "teacher",
    expires_in: int = 3600,
) -> str:
    """
    Generate a valid JWT signed with the Supabase JWT secret.

    Args:
        user_id: UUID for the ``sub`` claim.
        email: User email.
        school_id: Embedded in ``app_metadata.school_id``.
        role: Embedded in ``app_metadata.role``.
        expires_in: Seconds until expiry. Use negative value for expired token.

    Returns:
        Encoded JWT string.
    """
    payload = {
        "sub": user_id,
        "email": email,
        "role": "authenticated",
        "app_metadata": {
            "school_id": school_id,
            "role": role,
        },
        "user_metadata": {},
        "exp": int(time.time()) + expires_in,
        "aud": "authenticated",
        "iss": "https://test.supabase.co/auth/v1",
    }
    return jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")


# ======================================================================
# User & School Fixtures
# ======================================================================

@pytest.fixture
def sample_user() -> dict[str, Any]:
    """Pre-built user context dict matching output of get_current_user."""
    return {
        "user_id": "test-user-uuid",
        "email": "teacher@school.com",
        "school_id": "test-school-uuid",
        "role": "teacher",
        "is_active": True,
        "exp": int(time.time()) + 3600,
    }


@pytest.fixture
def sample_admin_user() -> dict[str, Any]:
    """Pre-built admin user context."""
    return {
        "user_id": "admin-user-uuid",
        "email": "admin@school.com",
        "school_id": "test-school-uuid",
        "role": "admin",
        "is_active": True,
        "exp": int(time.time()) + 3600,
    }


@pytest.fixture
def sample_school_config() -> dict[str, Any]:
    """
    Pre-built school configuration matching the structure returned by
    module_guard._get_school_config().
    """
    return {
        "school_id": "test-school-uuid",
        "school_name": "Test Academy",
        "plan_tier": "pro",
        "is_suspended": False,
        "is_active": True,
        "modules": {
            "finance": {
                "name": "Finance",
                "enabled": True,
                "config": {},
            },
            "timetable": {
                "name": "Timetable",
                "enabled": True,
                "config": {},
            },
            "academics": {
                "name": "Academics",
                "enabled": True,
                "config": {},
            },
            "library": {
                "name": "Library",
                "enabled": False,
                "config": {},
            },
        },
        "feature_flags": {
            "ai_timetable": True,
            "ai_report_analysis": True,
            "ai_chatbot": False,
        },
    }


# ======================================================================
# JWT / Auth Header Fixtures
# ======================================================================

@pytest.fixture
def valid_jwt_token() -> str:
    """Generate a valid test JWT."""
    return create_test_jwt()


@pytest.fixture
def expired_jwt_token() -> str:
    """Generate an expired test JWT."""
    return create_test_jwt(expires_in=-3600)


@pytest.fixture
def auth_headers(valid_jwt_token: str) -> dict[str, str]:
    """Authorization headers with a valid bearer token."""
    return {"Authorization": f"Bearer {valid_jwt_token}"}


# ======================================================================
# Mock Redis Fixture
# ======================================================================

@pytest.fixture
def mock_redis_client() -> AsyncMock:
    """
    AsyncMock that mimics the RedisClient interface.

    Pre-configured with sensible defaults:
    - get_json returns None (cache miss).
    - set_json returns True (success).
    - get_int returns None.
    - get_float returns 0.0.
    - get returns None.
    - ping returns True.
    """
    redis = AsyncMock()
    redis.get_json = AsyncMock(return_value=None)
    redis.set_json = AsyncMock(return_value=True)
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.get_int = AsyncMock(return_value=None)
    redis.get_float = AsyncMock(return_value=0.0)
    redis.delete = AsyncMock(return_value=True)
    redis.exists = AsyncMock(return_value=False)
    redis.incr = AsyncMock(return_value=1)
    redis.decr = AsyncMock(return_value=0)
    redis.expire = AsyncMock(return_value=True)
    redis.ttl = AsyncMock(return_value=60)
    redis.ping = AsyncMock(return_value=True)
    return redis


# ======================================================================
# Mock Database Session Fixture
# ======================================================================

@pytest.fixture
def mock_db_session() -> AsyncMock:
    """
    AsyncMock that mimics an AsyncSession.

    Pre-configured with commit, rollback, close, and execute mocks.
    """
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.execute = AsyncMock()
    return session
