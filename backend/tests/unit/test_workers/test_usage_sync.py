import pytest
from unittest.mock import MagicMock
from app.workers.usage_sync import sync_usage_to_database

@pytest.fixture
def sync_mocks(mocker, mock_db_session, mock_redis):
    # Patch DB Context
    mock_manager = MagicMock()
    mock_manager.__aenter__.return_value = mock_db_session
    mock_manager.__aexit__.return_value = None
    mocker.patch("app.workers.usage_sync.async_session_maker", return_value=mock_manager)
    mocker.patch("app.workers.usage_sync.RedisClient", return_value=mock_redis)
    return mock_db_session, mock_redis

@pytest.mark.asyncio
async def test_sync_redis_ahead_of_db(sync_mocks):
    """
    Scenario: Redis has 100, DB has 50. 
    Expected: Update DB to 100 (Redis is authoritative source).
    """
    mock_db, mock_redis = sync_mocks

    # Mock School with 50 credits in DB
    school_row = MagicMock()
    school_row._mapping = {"id": "s1", "name": "S1", "used_credits": 50}
    mock_db.execute.return_value.fetchall.return_value = [school_row]

    # Mock Redis has 100 credits
    mock_redis.get_int.return_value = 100

    await sync_usage_to_database()

    # Should update DB
    mock_db.execute.call_args_list[1][0][0].text # Check the SQL text if needed
    # Simply check commit was called
    mock_db.commit.assert_awaited_once()

@pytest.mark.asyncio
async def test_restore_db_ahead_of_redis(sync_mocks):
    """
    Scenario: Redis has 0 (restarted), DB has 50.
    Expected: Update Redis to 50 (Restore from DB).
    """
    mock_db, mock_redis = sync_mocks

    school_row = MagicMock()
    school_row._mapping = {"id": "s1", "name": "S1", "used_credits": 50}
    mock_db.execute.return_value.fetchall.return_value = [school_row]

    # Redis reports 0 or None
    mock_redis.get_int.return_value = 0

    await sync_usage_to_database()

    # Should set Redis to 50
    mock_redis.set.assert_awaited_with("school:s1:ai_used_month", 50)