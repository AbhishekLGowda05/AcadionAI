"""
Database Session Management — Connection Pool & Session Factory

Manages the async SQLAlchemy engine and session lifecycle for the AcadionAI backend.

Architecture:
    ``events.py`` creates the engine during startup and stores it on ``app.state``.
    This module provides:
    - ``init_db()``: create the async engine + session factory (called by events.py)
    - ``close_db()``: dispose the engine gracefully (called by events.py)
    - ``get_db()``: FastAPI dependency that yields a scoped ``AsyncSession``

    Every route that needs the database simply declares::

        async def my_route(db: AsyncSession = Depends(get_db)):
            ...

Transaction semantics:
    - On **success** (no exception): session is committed.
    - On **failure** (any exception): session is rolled back.
    - **Always**: session is closed and connection returned to the pool.

Connection pool settings come from ``app.core.config.settings`` and are tuned for
the Render starter plan (0.5 CPU / 512 MB RAM) with Supabase Transaction pooler.

Supabase note:
    The Transaction pooler (port 6543) does NOT support ``SET`` / prepared statements.
    ``pool_pre_ping=True`` sends a lightweight ``SELECT 1`` before each checkout to
    detect stale connections recycled by Supabase's PgBouncer.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


# ======================================================================
# Module-level state
# ======================================================================

engine: AsyncEngine | None = None
AsyncSessionLocal: async_sessionmaker[AsyncSession] | None = None


# ======================================================================
# Lifecycle — called by events.py
# ======================================================================

async def init_db() -> AsyncEngine:
    """
    Create the async SQLAlchemy engine and session factory.

    Called once during application startup (see ``events.py``).

    Returns:
        The newly created :class:`AsyncEngine`.

    Raises:
        SystemExit: If the engine cannot be created (fail-fast).
    """
    global engine, AsyncSessionLocal  # noqa: PLW0603

    try:
        # Build the connection URL with the asyncpg driver
        database_url = settings.async_database_url

        engine = create_async_engine(
            database_url,
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
            pool_timeout=settings.DB_POOL_TIMEOUT,
            pool_recycle=settings.DB_POOL_RECYCLE,
            pool_pre_ping=True,
            echo=settings.APP_DEBUG,
        )

        # Session factory — bound to the engine
        AsyncSessionLocal = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )

        logger.info(
            "Database engine created (pool_size=%d, max_overflow=%d, "
            "pool_recycle=%ds, pool_timeout=%ds)",
            settings.DB_POOL_SIZE,
            settings.DB_MAX_OVERFLOW,
            settings.DB_POOL_RECYCLE,
            settings.DB_POOL_TIMEOUT,
        )
        return engine

    except Exception as exc:
        logger.critical(
            "Failed to create database engine: %s",
            exc,
            exc_info=True,
        )
        raise SystemExit(
            f"Database initialisation failed — cannot start application: {exc}"
        ) from exc


async def close_db() -> None:
    """
    Gracefully dispose the connection pool.

    Called during application shutdown (see ``events.py``).
    Waits for active connections to complete before closing.
    """
    global engine, AsyncSessionLocal  # noqa: PLW0603

    if engine is not None:
        try:
            await engine.dispose()
            logger.info("Database connection pool disposed")
        except Exception as exc:
            logger.warning("Error disposing database engine: %s", exc)
        finally:
            engine = None
            AsyncSessionLocal = None
    else:
        logger.debug("close_db called but no engine was initialised")


# ======================================================================
# FastAPI Dependency — get_db()
# ======================================================================

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Provide a scoped database session to a route handler.

    This is the **primary** database dependency injected into every route
    that needs to read or write data.

    Transaction behaviour:
        - On success (no exception raised): the session is **committed**.
        - On failure (any exception): the session is **rolled back**.
        - Always: the session is **closed** and its connection returned to the pool.

    Usage::

        from app.db.session import get_db

        @app.get("/students")
        async def list_students(db: AsyncSession = Depends(get_db)):
            result = await db.execute(select(Student))
            return result.scalars().all()

    Yields:
        :class:`AsyncSession` — a transactional database session.

    Raises:
        RuntimeError: If called before ``init_db()`` has been run.
    """
    if AsyncSessionLocal is None:
        raise RuntimeError(
            "Database session factory not initialised. "
            "Ensure init_db() has been called during application startup."
        )

    session: AsyncSession = AsyncSessionLocal()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


# ======================================================================
# Health check helper
# ======================================================================

async def check_db_health() -> bool:
    """
    Execute ``SELECT 1`` to verify the database is reachable.

    Used by the health-check endpoint and startup validation.

    Returns:
        ``True`` if healthy, ``False`` otherwise.
    """
    if engine is None:
        return False
    try:
        from sqlalchemy import text

        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.error("Database health-check failed: %s", exc)
        return False


# Make async_session_maker an alias that always points to the current AsyncSessionLocal
def async_session_maker():
    """Alias for AsyncSessionLocal that always returns the current instance."""
    if AsyncSessionLocal is None:
        raise RuntimeError(
            "Database session factory not initialised. "
            "Ensure init_db() has been called during application startup."
        )
    return AsyncSessionLocal()