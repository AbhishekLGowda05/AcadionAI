"""
Unit Tests for Rate Limit Middleware.
Verifies token bucket enforcement via Redis.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from app.middleware.rate_limiter import RateLimiterMiddleware
from app.core.exceptions import RateLimitExceededError


@pytest.fixture
def mock_redis_in_middleware(mocker):
    """Patches RedisClient; wires _client.pipeline used by rate limiter."""
    mock_pipe = AsyncMock()
    mock_pipe.__aenter__ = AsyncMock(return_value=mock_pipe)
    mock_pipe.__aexit__ = AsyncMock(return_value=None)
    mock_pipe.execute = AsyncMock(return_value=[1])

    mock_raw = AsyncMock()
    mock_raw.pipeline = MagicMock(return_value=mock_pipe)

    mock_wrapper = MagicMock()
    mock_wrapper._client = mock_raw
    mock_wrapper.ttl = AsyncMock(return_value=45)

    mocker.patch("app.middleware.rate_limiter.RedisClient", return_value=mock_wrapper)
    mock_wrapper._rate_limit_pipe = mock_pipe
    return mock_wrapper

@pytest.fixture
def rate_limit_client(mock_redis_in_middleware):
    app = FastAPI()
    app.add_middleware(RateLimiterMiddleware)
    
    @app.get("/api/v1/general")
    def general(request: Request): return "ok"
    
    @app.get("/api/v1/ai/generate")
    def ai_endpoint(request: Request): return "ai"
    
    @app.post("/api/v1/auth/login")
    def login(request: Request):
        return "login"

    # We need a dummy middleware to inject school_id into state
    # because RateLimiter expects it to be there.
    @app.middleware("http")
    async def inject_school_id(request: Request, call_next):
        request.state.school_id = "school-123"
        return await call_next(request)

    return TestClient(app)


@pytest.fixture
def rate_limit_client_no_school(mock_redis_in_middleware):
    app = FastAPI()
    app.add_middleware(RateLimiterMiddleware)

    @app.get("/api/v1/general")
    def general(request: Request):
        return "ok"

    @app.get("/api/v1/ai/generate")
    def ai_endpoint(request: Request):
        return "ai"

    return TestClient(app)


def test_general_rate_limit(rate_limit_client, mock_redis_in_middleware):
    """Scenario: Normal API access increments school counter."""
    rate_limit_client.get("/api/v1/general")

    mock_redis_in_middleware._rate_limit_pipe.incr.assert_called_with(
        "school:school-123:rate_limit_count"
    )


def test_ai_rate_limit(rate_limit_client, mock_redis_in_middleware):
    """Scenario: AI Endpoint uses specific AI counter."""
    rate_limit_client.get("/api/v1/ai/generate")

    mock_redis_in_middleware._rate_limit_pipe.incr.assert_called_with(
        "school:school-123:ai_rate_limit_count"
    )


def test_general_rate_limit_fallback_without_school(
    rate_limit_client_no_school, mock_redis_in_middleware
):
    rate_limit_client_no_school.get("/api/v1/general")

    key = mock_redis_in_middleware._rate_limit_pipe.incr.call_args[0][0]
    assert key.endswith(":general_fallback_rate_limit_count")
    assert key.startswith("ip:")


def test_ai_rate_limit_fallback_without_school(
    rate_limit_client_no_school, mock_redis_in_middleware
):
    rate_limit_client_no_school.get("/api/v1/ai/generate")

    key = mock_redis_in_middleware._rate_limit_pipe.incr.call_args[0][0]
    assert key.endswith(":ai_fallback_rate_limit_count")
    assert key.startswith("ip:")


def test_auth_rate_limit_by_ip(rate_limit_client, mock_redis_in_middleware):
    """Scenario: Login endpoint uses IP-based key."""
    rate_limit_client.post("/api/v1/auth/login")

    key = mock_redis_in_middleware._rate_limit_pipe.incr.call_args[0][0]
    assert key.endswith(":auth_rate_limit_count")
    assert key.startswith("ip:")


def test_rate_limit_exceeded(rate_limit_client, mock_redis_in_middleware):
    """Scenario: Counter exceeds limit."""
    mock_redis_in_middleware._rate_limit_pipe.execute.return_value = [9999]

    with pytest.raises(RateLimitExceededError):
        rate_limit_client.get("/api/v1/general")


def test_redis_failure_fails_open(rate_limit_client, mock_redis_in_middleware):
    """Scenario: Pipeline returns None count. Request should succeed."""
    mock_redis_in_middleware._rate_limit_pipe.execute.return_value = [None]

    response = rate_limit_client.get("/api/v1/general")
    assert response.status_code == 200