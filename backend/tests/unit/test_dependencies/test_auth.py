import pytest
from unittest.mock import MagicMock
from fastapi.security import HTTPAuthorizationCredentials

from app.dependencies.auth import get_current_user, require_role
from app.core.exceptions import (
    AuthenticationError,
    TokenExpiredError,
    InvalidTokenError,
    InsufficientPermissionsError
)

# ======================================================================
# Local Fixtures
# ======================================================================

@pytest.fixture
def sample_user():
    return {
        "user_id": "user-123",
        "school_id": "school-456",
        "role": "teacher",
        "is_active": True
    }

@pytest.fixture
def sample_admin_user():
    return {
        "user_id": "admin-789",
        "school_id": "school-456",
        "role": "admin",
        "is_active": True
    }

# ======================================================================
# get_current_user
# ======================================================================

@pytest.mark.asyncio
async def test_get_current_user_with_valid_token(create_test_token):
    """Valid JWT should return a normalised user dict."""
    token = create_test_token(
        user_id="user-123",
        school_id="school-456",
        role="teacher",
    )
    credentials = MagicMock(spec=HTTPAuthorizationCredentials)
    credentials.credentials = token

    user = await get_current_user(credentials)

    assert user["user_id"] == "user-123"
    assert user["school_id"] == "school-456"
    assert user["role"] == "teacher"

@pytest.mark.asyncio
async def test_get_current_user_with_expired_token():
    """Expired JWT should raise TokenExpiredError (401)."""
    # We can't easily generate an expired token with the helper without modifying it,
    # so we mock the verify function OR we assume the helper creates a valid one
    # and we mock the exception. 
    # BETTER: Let's assume your verify_supabase_jwt raises the error.
    
    # Since we are mocking the dependency logic, we will rely on the fact 
    # that your code calls verify_supabase_jwt.
    
    # For this specific test, we'll mock the module imports inside the function 
    # or rely on a patched verify function if we want to be pure.
    # BUT, to keep it simple with your current setup:
    
    from unittest.mock import patch
    
    # Patch the verification function to simulate expiry
    with patch("app.dependencies.auth.verify_supabase_jwt", side_effect=TokenExpiredError):
        credentials = MagicMock(spec=HTTPAuthorizationCredentials)
        credentials.credentials = "expired.token"
        
        with pytest.raises(TokenExpiredError):
            await get_current_user(credentials)

@pytest.mark.asyncio
async def test_get_current_user_with_invalid_token():
    """Garbage token should raise InvalidTokenError (401)."""
    from unittest.mock import patch
    
    with patch("app.dependencies.auth.verify_supabase_jwt", side_effect=InvalidTokenError):
        credentials = MagicMock(spec=HTTPAuthorizationCredentials)
        credentials.credentials = "not.a.valid.jwt.token"

        with pytest.raises(InvalidTokenError):
            await get_current_user(credentials)

@pytest.mark.asyncio
async def test_get_current_user_missing_school_id(create_test_token):
    """JWT without school_id in app_metadata should raise AuthenticationError."""
    token = create_test_token(school_id="")  # empty school_id
    credentials = MagicMock(spec=HTTPAuthorizationCredentials)
    credentials.credentials = token

    with pytest.raises(AuthenticationError):
        await get_current_user(credentials)

# ======================================================================
# require_role
# ======================================================================

@pytest.mark.asyncio
async def test_require_role_allows_authorised(sample_user):
    """User with matching role should pass the check."""
    checker = require_role(["teacher", "admin"])
    result = await checker(user=sample_user)
    assert result["user_id"] == sample_user["user_id"]
    assert result["role"] == "teacher"

@pytest.mark.asyncio
async def test_require_role_blocks_unauthorised(sample_user):
    """User without matching role should get 403."""
    checker = require_role(["admin"])  # teacher is NOT in this list
    with pytest.raises(InsufficientPermissionsError):
        await checker(user=sample_user)

@pytest.mark.asyncio
async def test_require_role_admin_passes(sample_admin_user):
    """Admin user should pass admin-only check."""
    checker = require_role(["admin"])
    result = await checker(user=sample_admin_user)
    assert result["role"] == "admin"