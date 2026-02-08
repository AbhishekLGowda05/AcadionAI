"""
Unit Tests for Rate Limit Middleware.
Verifies token bucket enforcement via Redis.
"""
import pytest
from unittest.mock import AsyncMock, patch
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from app.middleware.rate_limiter import RateLimiterMiddleware
from app.core.exceptions import RateLimitExceededError

@pytest.fixture
def mock_redis_in_middleware(mocker):
    """Patches the RedisClient instantiation INSIDE the middleware."""
    mock_redis_instance = AsyncMock()
    # Ensure RedisClient() returns our mock instance
    mocker.patch("app.middleware.rate_limiter.RedisClient", return_value=mock_redis_instance)
    return mock_redis_instance

@pytest.fixture
def rate_limit_client(mock_redis_in_middleware):
    app = FastAPI()
    app.add_middleware(RateLimiterMiddleware)
    
    @app.get("/api/v1/general")
    def general(request: Request): return "ok"
    
    @app.get("/api/v1/ai/generate")
    def ai_endpoint(request: Request): return "ai"
    
    @app.post("/auth/login")
    def login(request: Request): return "login"

    # We need a dummy middleware to inject school_id into state
    # because RateLimiter expects it to be there.
    @app.middleware("http")
    async def inject_school_id(request: Request, call_next):
        request.state.school_id = "school-123"
        return await call_next(request)

    return TestClient(app)

def test_general_rate_limit(rate_limit_client, mock_redis_in_middleware):
    """Scenario: Normal API access increments school counter."""
    mock_redis_in_middleware.incr.return_value = 1
    
    rate_limit_client.get("/api/v1/general")
    
    mock_redis_in_middleware.incr.assert_awaited_with("school:school-123:rate_limit_count")

def test_ai_rate_limit(rate_limit_client, mock_redis_in_middleware):
    """Scenario: AI Endpoint uses specific AI counter."""
    mock_redis_in_middleware.incr.return_value = 1
    
    rate_limit_client.get("/api/v1/ai/generate")
    
    mock_redis_in_middleware.incr.assert_awaited_with("school:school-123:ai_rate_limit_count")

def test_auth_rate_limit_by_ip(rate_limit_client, mock_redis_in_middleware):
    """Scenario: Login endpoint uses IP-based key."""
    mock_redis_in_middleware.incr.return_value = 1
    
    rate_limit_client.post("/auth/login", headers={"X-Forwarded-For": "10.0.0.1"})
    
    # Verify key contains IP
    args = mock_redis_in_middleware.incr.await_args[0][0]
    assert "ip:10.0.0.1" in args

def test_rate_limit_exceeded(rate_limit_client, mock_redis_in_middleware):
    """Scenario: Counter exceeds limit."""
    mock_redis_in_middleware.incr.return_value = 9999
    mock_redis_in_middleware.ttl.return_value = 45
    
    with pytest.raises(RateLimitExceededError):
        rate_limit_client.get("/api/v1/general")

def test_redis_failure_fails_open(rate_limit_client, mock_redis_in_middleware):
    """Scenario: Redis is down (returns None). Request should succeed."""
    mock_redis_in_middleware.incr.return_value = None
    
    response = rate_limit_client.get("/api/v1/general")
    assert response.status_code == 200