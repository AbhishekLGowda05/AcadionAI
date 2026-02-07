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

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest


# ======================================================================
# Rate Limiting (Layer 5 — Atomic Counter)
# ======================================================================

@pytest.mark.asyncio
async def test_rate_limit_first_request_starts_window(mock_redis_client):
    """First AI request should INCR (returns 1) and set TTL on the key."""
    from app.dependencies.ai_guard import _check_rate_limit

    # incr returns 1 → first request in this window
    mock_redis_client.incr = AsyncMock(return_value=1)

    await _check_rate_limit("school-123", mock_redis_client)

    mock_redis_client.incr.assert_awaited_once()
    # Should set TTL since count == 1 (first request)
    mock_redis_client.expire.assert_awaited_once()


@pytest.mark.asyncio
async def test_rate_limit_normal_request_passes(mock_redis_client):
    """Request within limit should pass without setting TTL again."""
    from app.dependencies.ai_guard import _check_rate_limit

    # incr returns 5 → 5th request, still within limit of 10
    mock_redis_client.incr = AsyncMock(return_value=5)

    await _check_rate_limit("school-123", mock_redis_client)

    mock_redis_client.incr.assert_awaited_once()
    # Should NOT set TTL since count > 1
    mock_redis_client.expire.assert_not_awaited()


@pytest.mark.asyncio
async def test_rate_limit_rejects_when_exceeded(mock_redis_client):
    """Requests over the limit should raise RateLimitExceededError."""
    from app.core.exceptions import RateLimitExceededError
    from app.dependencies.ai_guard import _check_rate_limit

    # incr returns 11 → exceeds limit of 10
    mock_redis_client.incr = AsyncMock(return_value=11)
    mock_redis_client.ttl = AsyncMock(return_value=45)

    with pytest.raises(RateLimitExceededError):
        await _check_rate_limit("school-123", mock_redis_client)


@pytest.mark.asyncio
async def test_rate_limit_fails_open_on_redis_error(mock_redis_client):
    """If Redis is down (incr returns None), allow the request (fail open)."""
    from app.dependencies.ai_guard import _check_rate_limit

    mock_redis_client.incr = AsyncMock(return_value=None)

    # Should NOT raise — fail open
    await _check_rate_limit("school-123", mock_redis_client)


# ======================================================================
# Circuit Breaker (Layer 8)
# ======================================================================

@pytest.mark.asyncio
async def test_circuit_breaker_closed_low_spend(mock_redis_client):
    """When circuit is closed and spend is low, should pass."""
    from app.dependencies.ai_guard import _check_circuit_breaker

    mock_redis_client.get = AsyncMock(return_value=None)  # No circuit state
    mock_redis_client.get_float = AsyncMock(return_value=10.0)  # Below threshold

    # Should not raise
    await _check_circuit_breaker(mock_redis_client)


@pytest.mark.asyncio
async def test_circuit_breaker_rejects_when_open(mock_redis_client):
    """When circuit state is OPEN, should reject immediately."""
    from app.core.exceptions import CircuitBreakerOpenError
    from app.dependencies.ai_guard import _check_circuit_breaker

    mock_redis_client.get = AsyncMock(return_value="OPEN")

    with pytest.raises(CircuitBreakerOpenError):
        await _check_circuit_breaker(mock_redis_client)


@pytest.mark.asyncio
async def test_circuit_breaker_trips_on_high_spend(mock_redis_client):
    """When 5-min spend exceeds threshold, should trip and reject."""
    from app.core.exceptions import CircuitBreakerOpenError
    from app.dependencies.ai_guard import _check_circuit_breaker

    mock_redis_client.get = AsyncMock(return_value=None)  # Circuit not yet open
    mock_redis_client.get_float = AsyncMock(return_value=60.0)  # Above $50 threshold

    with pytest.raises(CircuitBreakerOpenError):
        await _check_circuit_breaker(mock_redis_client)

    # Should have set circuit to OPEN
    mock_redis_client.set.assert_awaited_once()
    call_args = mock_redis_client.set.call_args
    assert call_args[0][1] == "OPEN"
