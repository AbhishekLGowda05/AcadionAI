"""
Unit Tests — Authentication Dependencies (app/dependencies/auth.py)

Tests:
- get_current_user with valid token
- get_current_user with expired token (401)
- get_current_user with invalid token (401)
- get_current_user with missing school_id (401)
- require_role allows authorised user
- require_role blocks unauthorised user (403)
"""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.conftest import create_test_jwt


# ======================================================================
# get_current_user
# ======================================================================

@pytest.mark.asyncio
async def test_get_current_user_with_valid_token():
    """Valid JWT should return a normalised user dict."""
    from app.dependencies.auth import get_current_user

    token = create_test_jwt(
        user_id="user-123",
        school_id="school-456",
        role="teacher",
    )
    credentials = MagicMock()
    credentials.credentials = token

    user = await get_current_user(credentials)

    assert user["user_id"] == "user-123"
    assert user["school_id"] == "school-456"
    assert user["role"] == "teacher"
    assert user["is_active"] is True


@pytest.mark.asyncio
async def test_get_current_user_with_expired_token():
    """Expired JWT should raise TokenExpiredError (401)."""
    from app.core.exceptions import TokenExpiredError
    from app.dependencies.auth import get_current_user

    token = create_test_jwt(expires_in=-3600)  # expired 1 hour ago
    credentials = MagicMock()
    credentials.credentials = token

    with pytest.raises(TokenExpiredError):
        await get_current_user(credentials)


@pytest.mark.asyncio
async def test_get_current_user_with_invalid_token():
    """Garbage token should raise InvalidTokenError (401)."""
    from app.core.exceptions import InvalidTokenError
    from app.dependencies.auth import get_current_user

    credentials = MagicMock()
    credentials.credentials = "not.a.valid.jwt.token"

    with pytest.raises(InvalidTokenError):
        await get_current_user(credentials)


@pytest.mark.asyncio
async def test_get_current_user_missing_school_id():
    """JWT without school_id in app_metadata should raise AuthenticationError."""
    from app.core.exceptions import AuthenticationError
    from app.dependencies.auth import get_current_user

    token = create_test_jwt(school_id="")  # empty school_id
    credentials = MagicMock()
    credentials.credentials = token

    with pytest.raises(AuthenticationError):
        await get_current_user(credentials)


# ======================================================================
# require_role
# ======================================================================

@pytest.mark.asyncio
async def test_require_role_allows_authorised(sample_user):
    """User with matching role should pass the check."""
    from app.dependencies.auth import require_role

    checker = require_role(["teacher", "admin"])

    # Call the inner function directly with the user
    result = await checker(user=sample_user)

    assert result["user_id"] == sample_user["user_id"]
    assert result["role"] == "teacher"


@pytest.mark.asyncio
async def test_require_role_blocks_unauthorised(sample_user):
    """User without matching role should get 403."""
    from app.core.exceptions import InsufficientPermissionsError
    from app.dependencies.auth import require_role

    checker = require_role(["admin"])  # teacher is NOT in this list

    with pytest.raises(InsufficientPermissionsError):
        await checker(user=sample_user)


@pytest.mark.asyncio
async def test_require_role_admin_passes(sample_admin_user):
    """Admin user should pass admin-only check."""
    from app.dependencies.auth import require_role

    checker = require_role(["admin"])

    result = await checker(user=sample_admin_user)
    assert result["role"] == "admin"
