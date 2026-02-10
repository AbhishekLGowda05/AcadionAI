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
import os
import pytest
import time
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock
from httpx import AsyncClient, ASGITransport
from jose import jwt

# ======================================================================
# 0. CRITICAL: PRE-LOAD FAKE ENV VARS
# ======================================================================
# We must set these BEFORE importing app.main, or Pydantic will crash.
os.environ["SUPABASE_URL"] = "https://test-project.supabase.co"
os.environ["SUPABASE_ANON_KEY"] = "test-anon-key"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-service-role-key"
# Must be at least 32 chars for HS256
os.environ["SUPABASE_JWT_SECRET"] = "super-secret-jwt-key-for-testing-purposes-only-12345"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@localhost:5432/test_db"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["GEMINI_API_KEY"] = "test-gemini-key"
os.environ["ENCRYPTION_KEY"] = "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI="
os.environ["HMAC_SIGNING_SECRET"] = "test-hmac-secret"
os.environ["ENVIRONMENT"] = "test"

# ======================================================================
# NOW it is safe to import your app
# ======================================================================
from app.main import app
from app.core.config import settings

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Attempt to handle different import paths for get_db
try:
    from app.dependencies.database import get_db
except ImportError:
    from app.db.session import get_db

# ======================================================================
# 1. MOCK INFRASTRUCTURE (The "Fake Backend")
# ======================================================================

@pytest.fixture
def mock_db_session():
    """
    A completely fake DB session.
    It intercepts any DB call (add, commit, refresh, execute) and does nothing.
    """
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.refresh = AsyncMock()
    session.add = AsyncMock()
    # Mock 'execute' to return an empty iterable (like an empty SELECT result)
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_result.scalars.return_value.first.return_value = None
    session.execute = AsyncMock(return_value=mock_result)
    return session

@pytest.fixture
def mock_redis():
    """
    A completely fake Redis client.
    Intercepts get/set calls so we don't need a real Redis server running.
    """
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=True)
    redis.exists = AsyncMock(return_value=False)
    redis.incr = AsyncMock(return_value=1)
    redis.expire = AsyncMock(return_value=True)
    # If you use the 'json' methods in your RedisClient:
    redis.get_json = AsyncMock(return_value=None)
    redis.set_json = AsyncMock(return_value=True)
    return redis

# ======================================================================
# 2. THE TEST CLIENT (Injects the Mocks)
# ======================================================================

@pytest.fixture(scope="module")
async def client(mock_db_session) -> AsyncGenerator[AsyncClient, None]:
    """
    The FastAPI TestClient.
    We force it to use our Fake DB instead of trying to connect to a real one.
    """
    # Override the database dependency
    async def override_get_db():
        yield mock_db_session

    app.dependency_overrides[get_db] = override_get_db
    
    # NOTE: If you have a specific override for Redis, add it here.
    # Example: app.dependency_overrides[get_redis_client] = lambda: mock_redis

    # Create the client
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    
    # Clean up after tests
    app.dependency_overrides.clear()

# ======================================================================
# 3. AUTH & DATA HELPERS (For Logic Tests)
# ======================================================================

@pytest.fixture
def create_test_token():
    """
    Creates a valid JWT string signed with your test secret.
    Use this to 'fake' being logged in as a specific user.
    """
    def _create(user_id="test-user-id", school_id="test-school-id", role="teacher"):
        payload = {
            "sub": user_id,
            "role": "authenticated",
            "aud": "authenticated",
            "app_metadata": {
                "school_id": school_id,
                "role": role,
            },
            "user_metadata": {},
            "exp": int(time.time()) + 3600,
        }
        return jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")
    return _create

@pytest.fixture
def teacher_headers(create_test_token):
    """Headers for a generic Teacher user."""
    return {"Authorization": f"Bearer {create_test_token(role='teacher')}"}

@pytest.fixture
def admin_headers(create_test_token):
    """Headers for a generic Admin user."""
    return {"Authorization": f"Bearer {create_test_token(role='admin')}"}