import pytest
from unittest.mock import AsyncMock
from app.infrastructure.redis_client import RedisClient

@pytest.fixture
def redis_client():
    # We use a mock AIORedis connection
    mock_conn = AsyncMock()
    return RedisClient(mock_conn)

@pytest.mark.asyncio
async def test_set_and_get_json(redis_client):
    """
    Scenario: Set a dict, Get a dict.
    """
    # 1. Test SET
    data = {"foo": "bar"}
    # Mock the internal .set() to return True
    redis_client._client.set = AsyncMock(return_value=True)
    await redis_client.set_json("test:key", data)
    
    # Check serialization
    redis_client._client.set.assert_called_with("test:key", '{"foo": "bar"}')
    
    # 2. Test GET
    # Mock the internal .get() to return a JSON string
    redis_client._client.get = AsyncMock(return_value='{"foo": "bar"}')
    result = await redis_client.get_json("test:key")
    
    assert result == data

@pytest.mark.asyncio
async def test_get_json_miss(redis_client):
    """
    Scenario: Key does not exist.
    Expected: Returns None.
    """
    redis_client._client.get = AsyncMock(return_value=None)
    result = await redis_client.get_json("missing:key")
    assert result is None

@pytest.mark.asyncio
async def test_get_float_defaults(redis_client):
    """
    Scenario: Get float on missing key.
    Expected: Returns 0.0 (safe default).
    """
    redis_client._client.get = AsyncMock(return_value=None)
    result = await redis_client.get_float("missing:float")
    assert result == 0.0