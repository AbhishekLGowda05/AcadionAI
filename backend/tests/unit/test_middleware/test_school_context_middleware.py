"""
Unit Tests for School Context Middleware.
Verifies automatic loading of tenant configuration.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from app.middleware.school_context import SchoolContextMiddleware
from app.core.exceptions import SchoolSuspendedError

@pytest.fixture
def mock_redis_context(mocker):
    mock = AsyncMock()
    mocker.patch("app.middleware.school_context.RedisClient", return_value=mock)
    return mock

@pytest.fixture
def context_client(mock_redis_context):
    app = FastAPI()
    app.add_middleware(SchoolContextMiddleware)
    
    @app.get("/context")
    def get_context(request: Request):
        return request.state.school_config
    
    # Inject school_id (Simulating Auth)
    @app.middleware("http")
    async def inject_auth(request: Request, call_next):
        request.state.school_id = "school-1"
        return await call_next(request)
        
    return TestClient(app)

def test_cache_hit_loads_config(context_client, mock_redis_context):
    """Scenario: Config found in Redis."""
    fake_config = {"school_id": "school-1", "plan_tier": "pro", "is_active": True}
    mock_redis_context.get_json.return_value = fake_config
    
    response = context_client.get("/context")
    
    assert response.status_code == 200
    assert response.json() == fake_config
    # Ensure DB was NOT called (we implicitly test this by not mocking the DB and ensuring no crash)

def test_suspended_school_raises_error(context_client, mock_redis_context):
    """Scenario: Config loaded, but school is suspended."""
    fake_config = {"school_id": "school-1", "is_active": True, "is_suspended": True}
    mock_redis_context.get_json.return_value = fake_config
    
    with pytest.raises(SchoolSuspendedError):
        context_client.get("/context")