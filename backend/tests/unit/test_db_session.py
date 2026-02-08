"""
Unit Tests — Database Session Layer (app/db/session.py)

Tests:
- init_db creates engine and session factory
- close_db disposes engine cleanly
- get_db provides a session and commits on success
- get_db rolls back on exception
- get_db always closes the session
- get_db raises RuntimeError if called before init_db
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ======================================================================
# init_db / close_db lifecycle
# ======================================================================

@pytest.mark.asyncio
async def test_init_db_creates_engine_and_session_factory():
    """init_db should create the engine and session factory globals."""
    from app.db import session as session_module

    mock_engine = MagicMock()

    with patch(
        "app.db.session.create_async_engine",
        return_value=mock_engine,
    ):
        result = await session_module.init_db()

    assert result is mock_engine
    assert session_module.engine is mock_engine
    assert session_module.AsyncSessionLocal is not None

    # Cleanup
    session_module.engine = None
    session_module.AsyncSessionLocal = None


@pytest.mark.asyncio
async def test_init_db_fails_fast_on_error():
    """init_db should raise SystemExit if engine creation fails."""
    from app.db import session as session_module

    with patch(
        "app.db.session.create_async_engine",
        side_effect=Exception("Connection refused"),
    ):
        with pytest.raises(SystemExit):
            await session_module.init_db()

    # Cleanup
    session_module.engine = None
    session_module.AsyncSessionLocal = None


@pytest.mark.asyncio
async def test_close_db_disposes_engine():
    """close_db should call engine.dispose() and reset globals."""
    from app.db import session as session_module

    mock_engine = AsyncMock()
    session_module.engine = mock_engine
    session_module.AsyncSessionLocal = MagicMock()

    await session_module.close_db()

    mock_engine.dispose.assert_awaited_once()
    assert session_module.engine is None
    assert session_module.AsyncSessionLocal is None


@pytest.mark.asyncio
async def test_close_db_handles_no_engine_gracefully():
    """close_db should not raise if engine is None."""
    from app.db import session as session_module

    session_module.engine = None
    session_module.AsyncSessionLocal = None

    # Should not raise
    await session_module.close_db()


# ======================================================================
# get_db dependency
# ======================================================================

@pytest.mark.asyncio
async def test_get_db_raises_if_not_initialised():
    """get_db should raise RuntimeError before init_db is called."""
    from app.db import session as session_module

    original = session_module.AsyncSessionLocal
    session_module.AsyncSessionLocal = None

    try:
        gen = session_module.get_db()
        with pytest.raises(RuntimeError, match="session factory not initialised"):
            await gen.__anext__()
    finally:
        session_module.AsyncSessionLocal = original


@pytest.mark.asyncio
async def test_get_db_commits_on_success():
    """get_db should commit the session when no exception is raised."""
    from app.db import session as session_module

    mock_session = AsyncMock()
    mock_factory = MagicMock(return_value=mock_session)

    original = session_module.AsyncSessionLocal
    session_module.AsyncSessionLocal = mock_factory

    try:
        gen = session_module.get_db()
        session = await gen.__anext__()
        assert session is mock_session

        # Simulate successful route handler completion
        try:
            await gen.__anext__()
        except StopAsyncIteration:
            pass

        mock_session.commit.assert_awaited_once()
        mock_session.rollback.assert_not_awaited()
        mock_session.close.assert_awaited_once()
    finally:
        session_module.AsyncSessionLocal = original


@pytest.mark.asyncio
async def test_get_db_rollback_on_error():
    """get_db should rollback the session when an exception is raised."""
    from app.db import session as session_module

    mock_session = AsyncMock()
    mock_factory = MagicMock(return_value=mock_session)

    original = session_module.AsyncSessionLocal
    session_module.AsyncSessionLocal = mock_factory

    try:
        gen = session_module.get_db()
        session = await gen.__anext__()
        assert session is mock_session

        # Simulate an error in the route handler
        with pytest.raises(ValueError, match="test error"):
            await gen.athrow(ValueError("test error"))

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()
        mock_session.close.assert_awaited_once()
    finally:
        session_module.AsyncSessionLocal = original


@pytest.mark.asyncio
async def test_get_db_always_closes_session():
    """Session must always be closed, even if commit fails."""
    from app.db import session as session_module

    mock_session = AsyncMock()
    mock_session.commit = AsyncMock(side_effect=Exception("commit failed"))
    mock_factory = MagicMock(return_value=mock_session)

    original = session_module.AsyncSessionLocal
    session_module.AsyncSessionLocal = mock_factory

    try:
        gen = session_module.get_db()
        _session = await gen.__anext__()

        with pytest.raises(Exception, match="commit failed"):
            try:
                await gen.__anext__()
            except StopAsyncIteration:
                pass

        mock_session.close.assert_awaited_once()
    finally:
        session_module.AsyncSessionLocal = original

# ======================================================================
# Health Check (Added)
# ======================================================================

@pytest.mark.asyncio
async def test_check_db_health():
    """check_db_health should return True if SELECT 1 succeeds."""
    from app.db import session as session_module
    
    # 1. Mock the engine and connection
    mock_engine = MagicMock()
    mock_conn = AsyncMock()
    
    # Setup the context manager flow: engine.connect() -> conn
    # __aenter__ is used for 'async with'
    mock_engine.connect.return_value.__aenter__.return_value = mock_conn
    mock_engine.connect.return_value.__aexit__.return_value = None
    
    # Patch the engine module-level variable
    with patch.object(session_module, "engine", mock_engine):
        # Run
        is_healthy = await session_module.check_db_health()
        
        # Verify
        assert is_healthy is True
        
        # Verify it ran SELECT 1
        # call_args[0] is args, [0][0] is the first positional arg
        actual_arg = mock_conn.execute.call_args[0][0]
        
        # Check the .text attribute of the SQLAlchemy TextClause object
        assert actual_arg.text == "SELECT 1"
