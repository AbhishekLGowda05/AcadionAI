import pytest
from unittest.mock import MagicMock
from app.workers.scheduler import create_scheduler, register_jobs, start_scheduler

@pytest.fixture
def mock_apscheduler(mocker):
    """Mocks the internal AsyncIOScheduler to prevent real execution."""
    mock_class = MagicMock()
    mocker.patch("app.workers.scheduler.AsyncIOScheduler", return_value=mock_class)
    mocker.patch("app.workers.scheduler.SQLAlchemyJobStore") # Prevent DB connect
    return mock_class

def test_create_scheduler(mock_apscheduler):
    """Scenario: Initialize scheduler with correct config."""
    scheduler = create_scheduler()
    assert scheduler is mock_apscheduler

def test_register_jobs_adds_all_tasks(mock_apscheduler):
    """Scenario: Register jobs adds the 5 required tasks."""
    register_jobs(mock_apscheduler)
    
    # We expect 5 calls to add_job
    assert mock_apscheduler.add_job.call_count == 5
    
    # Check if specific IDs are present
    calls = mock_apscheduler.add_job.call_args_list
    job_ids = [call[1]['id'] for call in calls]
    
    assert "quota_reset_monthly" in job_ids
    assert "key_rotation_check" in job_ids
    assert "usage_sync_hourly" in job_ids
    assert "partition_maintenance_monthly" in job_ids
    assert "ai_reports_nightly" in job_ids

@pytest.mark.asyncio
async def test_start_scheduler_idempotency(mock_apscheduler, mocker):
    """Scenario: Calling start twice should not start two schedulers."""
    # Patch the global _scheduler variable
    mocker.patch("app.workers.scheduler._scheduler", None)
    
    # First Start
    await start_scheduler()
    mock_apscheduler.start.assert_called_once()
    
    # Simulate it's already set
    mocker.patch("app.workers.scheduler._scheduler", mock_apscheduler)
    
    # Second Start
    await start_scheduler()
    # Should still be 1 (not called again)
    mock_apscheduler.start.assert_called_once()