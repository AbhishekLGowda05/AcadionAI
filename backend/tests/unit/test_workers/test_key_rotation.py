import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from app.workers.key_rotation import rotate_expired_keys

@pytest.fixture
def mock_db_context(mocker, mock_db_session):
    """
    Patches async_session_maker to yield our mock_db_session.
    This effectively bypasses the real DB connection.
    """
    mock_manager = MagicMock()
    mock_manager.__aenter__.return_value = mock_db_session
    mock_manager.__aexit__.return_value = None
    
    # Patch the specific import in key_rotation.py
    mocker.patch("app.workers.key_rotation.async_session_maker", return_value=mock_manager)
    return mock_db_session

@pytest.mark.asyncio
async def test_no_keys_due(mock_db_context):
    """Scenario: No keys are expired. Job should exit early."""
    # Mock return value of _get_keys_due_for_rotation (via db.execute)
    mock_result = MagicMock()
    mock_result.fetchall.return_value = [] # Empty list
    mock_db_context.execute.return_value = mock_result

    await rotate_expired_keys()

    # Should execute SELECT query but no UPDATEs
    assert mock_db_context.execute.call_count == 1
    mock_db_context.commit.assert_not_called()

@pytest.mark.asyncio
async def test_rotate_single_key(mock_db_context):
    """Scenario: One key is due. Should generate new key and update DB."""
    # 1. Setup Mock Data
    key_record = MagicMock()
    key_record._mapping = {
        "id": "key-1", 
        "key_name": "Service Key", 
        "service_name": "payment-service"
    }
    
    mock_result = MagicMock()
    mock_result.fetchall.return_value = [key_record]
    mock_db_context.execute.return_value = mock_result

    # 2. Run Worker
    await rotate_expired_keys()

    # 3. Verify Logic
    # Call 1: Select keys
    # Call 2: Update key (The Rotation)
    assert mock_db_context.execute.call_count == 2
    
    # Verify Commit was called
    mock_db_context.commit.assert_awaited_once()

    # Verify the SQL update contained the key_id
    update_call = mock_db_context.execute.call_args_list[1]
    sql_params = update_call[0][1] # Get params dict
    assert sql_params["key_id"] == "key-1"
    assert "new_key" in sql_params

@pytest.mark.asyncio
async def test_rotation_error_handling(mock_db_context):
    """Scenario: DB Error during rotation. Should rollback and continue."""
    # 1. Setup Mock Data
    key_record = MagicMock()
    key_record._mapping = {"id": "key-1", "key_name": "Key", "service_name": "Svc"}
    
    mock_result = MagicMock()
    mock_result.fetchall.return_value = [key_record]
    
    # First execute (SELECT) works, Second execute (UPDATE) raises error
    mock_db_context.execute.side_effect = [mock_result, Exception("DB Down")]

    # 2. Run Worker
    await rotate_expired_keys()

    # 3. Verify Rollback
    mock_db_context.rollback.assert_awaited_once()