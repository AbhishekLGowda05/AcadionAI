import pytest
from unittest.mock import MagicMock, AsyncMock
from app.workers.quota_reset import reset_monthly_quotas

@pytest.fixture
def worker_mocks(mocker, mock_db_session, mock_redis):
    # Patch DB Context
    mock_manager = MagicMock()
    mock_manager.__aenter__.return_value = mock_db_session
    mock_manager.__aexit__.return_value = None
    mocker.patch("app.workers.quota_reset.async_session_maker", return_value=mock_manager)
    
    # Patch RedisClient to return our mock
    mocker.patch("app.workers.quota_reset.RedisClient", return_value=mock_redis)
    return mock_db_session, mock_redis

@pytest.mark.asyncio
async def test_quota_reset_flow(worker_mocks):
    """Scenario: Normal reset for an active school."""
    mock_db, mock_redis = worker_mocks

    # 1. Mock: Get Active Schools
    school_row = MagicMock()
    school_row._mapping = {"id": "s1", "name": "School 1"}
    
    # 2. Mock: Check if already reset (Returns None = Not reset)
    
    # 3. Mock Redis Usage (Used 500 credits)
    mock_redis.get_int.return_value = 500

    # DB Side effects setup
    # Call 1: Get Schools
    # Call 2: Check Idempotency (fetchone)
    # Call 3: Archive Usage
    # Call 4: Update Billing Period
    
    mock_db.execute.return_value.fetchall.return_value = [school_row]
    mock_db.execute.return_value.fetchone.return_value = None # Not reset yet

    # Run
    await reset_monthly_quotas()

    # Assertions
    # 1. Verify we archived the 500 credits
    mock_redis.get_int.assert_awaited_with("school:s1:ai_used_month")
    
    # 2. Verify we reset Redis to 0
    mock_redis.set.assert_awaited_with("school:s1:ai_used_month", 0)
    
    # 3. Verify DB Commit
    mock_db.commit.assert_awaited_once()

@pytest.mark.asyncio
async def test_skip_if_already_reset(worker_mocks):
    """Scenario: School already has current billing period in DB."""
    mock_db, mock_redis = worker_mocks
    
    # Setup School
    school_row = MagicMock()
    school_row._mapping = {"id": "s1", "name": "School 1"}
    mock_db.execute.return_value.fetchall.return_value = [school_row]

    # Setup Idempotency Check: Return a date in the FUTURE (already reset)
    import datetime as dt
    future_date = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=10)
    mock_db.execute.return_value.fetchone.return_value = [future_date]

    # Run
    await reset_monthly_quotas()

    # Assertions
    # Should NOT touch Redis
    mock_redis.set.assert_not_called()