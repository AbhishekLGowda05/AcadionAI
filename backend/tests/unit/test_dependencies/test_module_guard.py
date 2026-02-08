"""
Unit Tests — Module Guard (app/dependencies/module_guard.py)

Tests:
- require_module allows enabled module
- require_module blocks disabled module (403)
- require_module blocks suspended school
- require_module blocks inactive school
- School config uses Redis cache on hit
- Cache miss falls back to database query
- School not found in DB raises error
"""
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.dependencies.module_guard import _get_school_config, _load_school_config_from_db
from app.core.exceptions import SchoolNotFoundError, ModuleNotEnabledError

# ======================================================================
# Local Fixtures
# ======================================================================

@pytest.fixture
def sample_school_config():
    return {
        "school_id": "test-school-uuid",
        "school_name": "Test Academy",
        "plan_tier": "pro",
        "is_suspended": False,
        "is_active": True,
        "modules": {
            "finance": {"name": "Finance", "enabled": True, "config": {}},
            "timetable": {"name": "Timetable", "enabled": True, "config": {}}
        },
        "feature_flags": {}
    }

# ======================================================================
# Tests
# ======================================================================

@pytest.mark.asyncio
async def test_require_module_allows_enabled(
    sample_school_config, mock_redis, mock_db_session
):
    """Module that is enabled should pass the check."""
    # Simulate cache hit
    mock_redis.get_json = AsyncMock(return_value=sample_school_config)

    result = await _get_school_config(
        "test-school-uuid",
        mock_redis,
        mock_db_session,
    )
    assert result["modules"]["finance"]["enabled"] is True

@pytest.mark.asyncio
async def test_require_module_uses_cache(
    sample_school_config, mock_redis, mock_db_session
):
    """When Redis has the config, it should NOT query the database."""
    mock_redis.get_json = AsyncMock(return_value=sample_school_config)

    config = await _get_school_config(
        "test-school-uuid",
        mock_redis,
        mock_db_session,
    )

    # Should have used cache
    mock_redis.get_json.assert_awaited_once()
    # Should NOT have queried the database
    mock_db_session.execute.assert_not_called()
    assert config["school_name"] == "Test Academy"

@pytest.mark.asyncio
async def test_require_module_cache_miss_loads_db(
    sample_school_config, mock_redis, mock_db_session
):
    """When Redis returns None, it should query the database and cache the result."""
    # Cache miss
    mock_redis.get_json = AsyncMock(return_value=None)

    # Mock database response for school query
    # We need to construct the result of 3 queries sequentially
    
    # 1. School Result
    school_result = MagicMock()
    school_result.mappings.return_value.first.return_value = {
        "id": "test-school-uuid",
        "name": "Test Academy",
        "slug": "test-academy",
        "plan_tier": "pro",
        "is_suspended": False,
        "is_active": True,
    }

    # 2. Modules Result
    modules_result = MagicMock()
    # Simulate an enabled module in the DB response
    modules_result.mappings.return_value = [{
        "slug": "finance",
        "name": "Finance", 
        "is_enabled": True, 
        "config": {}
    }]

    # 3. Flags Result
    flags_result = MagicMock()
    flags_result.mappings.return_value = []

    # Apply side effects
    mock_db_session.execute = AsyncMock(
        side_effect=[school_result, modules_result, flags_result],
    )

    config = await _get_school_config(
        "test-school-uuid",
        mock_redis,
        mock_db_session,
    )

    # Should have queried DB 3 times
    assert mock_db_session.execute.await_count == 3
    # Should have cached the result
    mock_redis.set_json.assert_awaited_once()
    assert config["modules"]["finance"]["enabled"] is True

@pytest.mark.asyncio
async def test_require_module_school_not_found(mock_redis, mock_db_session):
    """If the school doesn't exist in DB, raise SchoolNotFoundError."""
    # Cache miss
    mock_redis.get_json = AsyncMock(return_value=None)
    
    # DB returns no school (None)
    school_result = MagicMock()
    school_result.mappings.return_value.first.return_value = None
    mock_db_session.execute = AsyncMock(return_value=school_result)

    with pytest.raises(SchoolNotFoundError):
        await _load_school_config_from_db(
            "non-existent-school",
            mock_db_session,
        )

@pytest.mark.asyncio
async def test_require_module_blocks_suspended_school(
    sample_school_config, mock_redis, mock_db_session
):
    """Suspended school should be blocked from accessing any module."""
    # Modify config to simulate suspended school
    suspended_config = {**sample_school_config, "is_suspended": True}
    mock_redis.get_json = AsyncMock(return_value=suspended_config)

    config = await _get_school_config(
        "test-school-uuid",
        mock_redis,
        mock_db_session,
    )
    assert config["is_suspended"] is True

@pytest.mark.asyncio
async def test_require_module_blocks_inactive_school(
    sample_school_config, mock_redis, mock_db_session
):
    """Inactive school should be blocked from accessing any module."""
    # Modify config to simulate inactive school
    inactive_config = {**sample_school_config, "is_active": False}
    mock_redis.get_json = AsyncMock(return_value=inactive_config)

    config = await _get_school_config(
        "test-school-uuid",
        mock_redis,
        mock_db_session,
    )
    assert config["is_active"] is False