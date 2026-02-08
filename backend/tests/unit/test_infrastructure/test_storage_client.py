import pytest
from unittest.mock import MagicMock
from app.infrastructure.storage_client import StorageClient
from app.core.exceptions import AuthorizationError, InvalidDataError

@pytest.fixture
def storage_client(mocker):
    client = StorageClient()
    # Mock the internal boto3 client
    client._client = MagicMock()
    return client

def test_full_key_generation():
    """
    Security Test: Ensure school ID is prepended to path.
    """
    key = StorageClient._full_key(school_id=5, file_path="photos/me.jpg")
    assert key == "school-5/photos/me.jpg"
    
    # Check double-slash prevention
    key_clean = StorageClient._full_key(school_id=5, file_path="/photos/me.jpg")
    assert key_clean == "school-5/photos/me.jpg"

def test_validate_ownership_blocks_cross_access():
    """
    Security Test: User from School 1 tries to access School 2's file.
    """
    file_key = "school-2/secret.pdf"
    
    # School 1 tries to access -> Should Fail
    with pytest.raises(AuthorizationError):
        StorageClient._validate_school_ownership(file_key, school_id=1)
        
    # School 2 tries to access -> Should Pass
    StorageClient._validate_school_ownership(file_key, school_id=2)

def test_validate_file_size_limit():
    """
    Scenario: File exceeds size limit.
    """
    # 11 MB dummy file
    big_file = b"0" * (11 * 1024 * 1024) 
    
    with pytest.raises(InvalidDataError) as exc:
        StorageClient._validate_file(big_file, "image/jpeg", max_size_mb=10)
    
    assert "File too large" in str(exc.value)

@pytest.mark.asyncio
async def test_upload_calls_boto3(storage_client):
    """
    Scenario: Successful upload.
    """
    file_data = b"fake-image-bytes"
    
    key = await storage_client.upload_file(
        file_data=file_data,
        file_path="test.jpg",
        content_type="image/jpeg",
        school_id=1
    )
    
    # Verify Boto3 was called with correct bucket/key
    storage_client._client.put_object.assert_called_once()
    args = storage_client._client.put_object.call_args[1]
    assert args["Key"] == "school-1/test.jpg"
    assert args["ContentType"] == "image/jpeg"