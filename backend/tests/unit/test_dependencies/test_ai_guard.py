"""
Unit Tests — AI Guard (app/dependencies/ai_guard.py)

Tests:
- Rate limiting with atomic counter (INCR-based)
- Rate limiting rejects when count exceeds limit
- Rate limiting handles Redis failure gracefully (fail open)
- Circuit breaker trips at spend threshold
- Circuit breaker rejects when already open
- Circuit breaker passes when spend is low
"""
import pytest
from unittest.mock import AsyncMock, MagicMock

# Import the internal functions to test logic in isolation
from app.dependencies.ai_guard import (
    _check_rate_limit,
    _check_circuit_breaker,
    ai_quota_guard
)
from app.core.exceptions import (
    RateLimitExceededError,
    CircuitBreakerOpenError,
    FeatureNotEnabledError
)
# We import constants to ensure our tests align with real config
from app.core.constants import (
    RATE_LIMIT_MAX_AI_REQUESTS,
    CIRCUIT_BREAKER_PANIC_THRESHOLD_USD
)

# ======================================================================
# 1. Rate Limiting Tests (Layer 5)
# ======================================================================

@pytest.mark.asyncio
async def test_rate_limit_first_request(mock_redis):
    """
    Scenario: First request in the window.
    Expected: Increments counter to 1 and sets expiry (TTL).
    """
    # Redis returns 1 (first hit)
    mock_redis.incr = AsyncMock(return_value=1)
    
    await _check_rate_limit("school-123", mock_redis)
    
    # Verify INCR was called
    mock_redis.incr.assert_called_with("school:school-123:ai_rate_limit_count")
    # Verify EXPIRE was called (only on first request)
    mock_redis.expire.assert_called_once()

@pytest.mark.asyncio
async def test_rate_limit_exceeded(mock_redis):
    """
    Scenario: Request count exceeds the MAX limit.
    Expected: Raises RateLimitExceededError with retry_after header.
    """
    # Redis returns Limit + 1
    mock_redis.incr = AsyncMock(return_value=RATE_LIMIT_MAX_AI_REQUESTS + 1)
    # Redis returns remaining TTL of 30 seconds
    mock_redis.ttl = AsyncMock(return_value=30)
    
    with pytest.raises(RateLimitExceededError) as exc:
        await _check_rate_limit("school-123", mock_redis)
    
    assert exc.value.retry_after == 30

@pytest.mark.asyncio
async def test_rate_limit_fail_open(mock_redis):
    """
    Scenario: Redis is down (returns None).
    Expected: Logs warning but ALLOWS request (Fail Open).
    """
    mock_redis.incr = AsyncMock(return_value=None)
    
    # Should NOT raise exception
    await _check_rate_limit("school-123", mock_redis)

# ======================================================================
# 2. Circuit Breaker Tests (Layer 8)
# ======================================================================

@pytest.mark.asyncio
async def test_circuit_breaker_trips_on_high_spend(mock_redis):
    """
    Scenario: 5-minute spend exceeds panic threshold.
    Expected: Sets Circuit to OPEN and raises Error.
    """
    # Circuit state is initially closed (None)
    mock_redis.get = AsyncMock(return_value=None)
    # Spend is HIGH ($1000)
    mock_redis.get_float = AsyncMock(return_value=CIRCUIT_BREAKER_PANIC_THRESHOLD_USD + 100.0)
    
    with pytest.raises(CircuitBreakerOpenError):
        await _check_circuit_breaker(mock_redis)
        
    # Verify we locked the circuit
    mock_redis.set.assert_called_with(
        "global:circuit_breaker:state", 
        "OPEN", 
        ttl=pytest.approx(600, abs=10) # Checks roughly 600s TTL
    )

@pytest.mark.asyncio
async def test_circuit_breaker_already_open(mock_redis):
    """
    Scenario: Circuit state is explicitly "OPEN".
    Expected: Rejects immediately without checking spend.
    """
    mock_redis.get = AsyncMock(return_value="OPEN")
    
    with pytest.raises(CircuitBreakerOpenError):
        await _check_circuit_breaker(mock_redis)
    
    # Verify we didn't bother checking spend (optimization)
    mock_redis.get_float.assert_not_called()

# ======================================================================
# 3. Integration Guard Tests (The Full Dependency)
# ======================================================================

@pytest.mark.asyncio
async def test_ai_guard_blocks_disabled_feature(mock_redis):
    """
    Scenario: School exists but 'ai_timetable' feature flag is False.
    """
    # 1. Setup Context (Simulating output of require_module)
    ctx = {
        "user": {"school_id": "s1", "user_id": "u1"},
        "school_config": {
            "is_suspended": False,
            "feature_flags": {
                "ai_timetable": False  # <--- DISABLED
            }
        },
        "module_config": {}
    }
    
    # 2. Instantiate the guard
    guard_dependency = ai_quota_guard("timetable", "ai_timetable")
    
    # 3. Call it
    with pytest.raises(FeatureNotEnabledError):
        await guard_dependency(ctx=ctx, redis=mock_redis)

@pytest.mark.asyncio
async def test_ai_guard_passes_valid_request(mock_redis):
    """
    Scenario: All checks pass (Feature Enabled, Not Suspended, Limit OK).
    """
    # 1. Setup Valid Context
    ctx = {
        "user": {"school_id": "s1", "user_id": "u1"},
        "school_config": {
            "is_suspended": False,
            "feature_flags": {
                "ai_timetable": True  # <--- ENABLED
            }
        },
        "module_config": {}
    }
    
    # 2. Redis Mocks (Limit OK, Circuit OK)
    mock_redis.incr = AsyncMock(return_value=1)
    mock_redis.get = AsyncMock(return_value=None)
    mock_redis.get_float = AsyncMock(return_value=0.0)
    
    # 3. Run
    guard_dependency = ai_quota_guard("timetable", "ai_timetable")
    result = await guard_dependency(ctx=ctx, redis=mock_redis)
    
    # 4. Assert we got the context back
    assert result == ctx