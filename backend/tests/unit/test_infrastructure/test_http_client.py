import pytest
import httpx
from unittest.mock import AsyncMock, MagicMock
from app.infrastructure.http_client import HttpClient
from app.core.exceptions import ExternalServiceError

@pytest.fixture
def mock_httpx_client(mocker):
    """
    Mocks the internal httpx.AsyncClient so we don't make real network calls.
    """
    mock_ac = AsyncMock(spec=httpx.AsyncClient)
    
    # CHANGE IS HERE: We patch 'httpx.AsyncClient' globally instead of the local path
    # This bypasses the namespace shadowing issue in app.infrastructure
    mocker.patch("httpx.AsyncClient", return_value=mock_ac)
    
    return mock_ac

@pytest.mark.asyncio
async def test_http_get_success(mock_httpx_client):
    client = HttpClient()
    await client.connect()
    
    # Setup Mock Response
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"status": "ok"}
    mock_httpx_client.get.return_value = mock_resp
    
    # Run
    result = await client.get("https://api.example.com/users")
    assert result == {"status": "ok"}
    mock_httpx_client.get.assert_awaited_once()

@pytest.mark.asyncio
async def test_http_retry_on_500_error(mock_httpx_client):
    """
    Scenario: Server returns 500. Client should retry.
    """
    client = HttpClient(max_retries=2) # 2 retries = 3 total attempts
    await client.connect()
    
    # Setup Mock: Fail 500
    mock_resp = MagicMock()
    mock_resp.status_code = 500
    mock_httpx_client.post.return_value = mock_resp
    
    # Run
    with pytest.raises(ExternalServiceError):
        await client.post_with_retry("https://api.example.com/fail", data={})
        
    # Check it tried 3 times (1 initial + 2 retries)
    assert mock_httpx_client.post.await_count == 3

@pytest.mark.asyncio
async def test_http_no_retry_on_400_error(mock_httpx_client):
    """
    Scenario: Server returns 400 (Bad Request). Client should NOT retry.
    """
    client = HttpClient(max_retries=2)
    await client.connect()
    
    # Setup Mock: Fail 400
    mock_resp = MagicMock()
    mock_resp.status_code = 400
    mock_httpx_client.post.return_value = mock_resp
    
    # Run
    with pytest.raises(ExternalServiceError):
        await client.post_with_retry("https://api.example.com/bad-req", data={})
        
    # Check it tried only ONCE
    assert mock_httpx_client.post.await_count == 1