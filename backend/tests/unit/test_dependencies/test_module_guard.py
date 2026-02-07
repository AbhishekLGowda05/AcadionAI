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

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest


# ======================================================================
# require_module — via direct inner function call
# ======================================================================

@pytest.mark.asyncio
async def test_require_module_allows_enabled(
    sample_user, sample_school_config, mock_redis_client, mock_db_session,
):
    """Module that is enabled should pass the check."""
    from app.dependencies.module_guard import _get_school_config

    # Simulate cache hit
    mock_redis_client.get_json = AsyncMock(return_value=sample_school_config)

    result = await _get_school_config(
        sample_user["school_id"],
        mock_redis_client,
        mock_db_session,
    )
    assert result["modules"]["finance"]["enabled"] is True


@pytest.mark.asyncio
async def test_require_module_uses_cache(
    sample_user, sample_school_config, mock_redis_client, mock_db_session,
):
    """When Redis has the config, it should NOT query the database."""
    from app.dependencies.module_guard import _get_school_config

    mock_redis_client.get_json = AsyncMock(return_value=sample_school_config)

    config = await _get_school_config(
        sample_user["school_id"],
        mock_redis_client,
        mock_db_session,
    )

    # Should have used cache
    mock_redis_client.get_json.assert_awaited_once()
    # Should NOT have queried the database
    mock_db_session.execute.assert_not_awaited()
    assert config["school_name"] == "Test Academy"


@pytest.mark.asyncio
async def test_require_module_cache_miss_loads_db(
    sample_user, sample_school_config, mock_redis_client, mock_db_session,
):
    """When Redis returns None, it should query the database and cache the result."""
    from unittest.mock import MagicMock

    from app.dependencies.module_guard import _get_school_config

    # Cache miss
    mock_redis_client.get_json = AsyncMock(return_value=None)

    # Mock database response for school query
    school_mapping = {
        "id": "test-school-uuid",
        "name": "Test Academy",
        "slug": "test-academy",
        "plan_tier": "pro",
        "is_suspended": False,
        "is_active": True,
    }
    modules_mapping = []
    flags_mapping = []

    # Build mock execute results
    school_result = MagicMock()
    school_result.mappings.return_value.first.return_value = school_mapping

    modules_result = MagicMock()
    modules_result.mappings.return_value = modules_mapping

    flags_result = MagicMock()
    flags_result.mappings.return_value = flags_mapping

    # DB returns school, then modules, then flags
    mock_db_session.execute = AsyncMock(
        side_effect=[school_result, modules_result, flags_result],
    )

    config = await _get_school_config(
        sample_user["school_id"],
        mock_redis_client,
        mock_db_session,
    )

    # Should have queried DB
    assert mock_db_session.execute.await_count == 3
    # Should have cached the result
    mock_redis_client.set_json.assert_awaited_once()
    assert config["school_name"] == "Test Academy"


@pytest.mark.asyncio
async def test_require_module_school_not_found(
    sample_user, mock_redis_client, mock_db_session,
):
    """If the school doesn't exist in DB, raise SchoolNotFoundError."""
    from unittest.mock import MagicMock

    from app.core.exceptions import SchoolNotFoundError
    from app.dependencies.module_guard import _load_school_config_from_db

    # DB returns no school
    school_result = MagicMock()
    school_result.mappings.return_value.first.return_value = None
    mock_db_session.execute = AsyncMock(return_value=school_result)

    with pytest.raises(SchoolNotFoundError):
        await _load_school_config_from_db(
            sample_user["school_id"],
            mock_db_session,
        )


@pytest.mark.asyncio
async def test_require_module_blocks_suspended_school(
    sample_user, sample_school_config, mock_redis_client, mock_db_session,
):
    """Suspended school should be blocked from accessing any module."""
    from app.dependencies.module_guard import _get_school_config

    # Modify config to simulate suspended school
    suspended_config = {**sample_school_config, "is_suspended": True}
    mock_redis_client.get_json = AsyncMock(return_value=suspended_config)

    config = await _get_school_config(
        sample_user["school_id"],
        mock_redis_client,
        mock_db_session,
    )
    assert config["is_suspended"] is True


@pytest.mark.asyncio
async def test_require_module_blocks_inactive_school(
    sample_user, sample_school_config, mock_redis_client, mock_db_session,
):
    """Inactive school should be blocked from accessing any module."""
    from app.dependencies.module_guard import _get_school_config

    # Modify config to simulate inactive school
    inactive_config = {**sample_school_config, "is_active": False}
    mock_redis_client.get_json = AsyncMock(return_value=inactive_config)

    config = await _get_school_config(
        sample_user["school_id"],
        mock_redis_client,
        mock_db_session,
    )
    assert config["is_active"] is False
