import pytest
from unittest.mock import MagicMock
from app.workers.partition_maintenance import verify_partitions, _find_partition_gaps

@pytest.fixture
def mock_db_context(mocker, mock_db_session):
    mock_manager = MagicMock()
    mock_manager.__aenter__.return_value = mock_db_session
    mock_manager.__aexit__.return_value = None
    mocker.patch("app.workers.partition_maintenance.async_session_maker", return_value=mock_manager)
    return mock_db_session

def test_find_partition_gaps_logic():
    """Unit test for the gap detection logic (Pure Python)."""
    # Case 1: Perfect sequence
    partitions = ["audit_2026_01", "audit_2026_02", "audit_2026_03"]
    assert _find_partition_gaps(partitions) == []

    # Case 2: Missing February
    partitions = ["audit_2026_01", "audit_2026_03"]
    # Expect 2026_02 to be flagged
    assert "2026_02" in _find_partition_gaps(partitions)

@pytest.mark.asyncio
async def test_verify_partitions_flow(mock_db_context):
    """Scenario: Run verification, db returns empty list."""
    # Mock DB returning empty partitions
    mock_db_context.execute.return_value.fetchall.return_value = []
    
    await verify_partitions()
    
    # Should check 4 tables (audit, ai, attendance, transport)
    # So 4 SELECT queries
    assert mock_db_context.execute.call_count == 4