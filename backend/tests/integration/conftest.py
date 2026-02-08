import pytest
import asyncio
import os
from typing import AsyncGenerator
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
import redis.asyncio as aioredis

from app.main import app
from app.db.session import get_db

# ======================================================================
# 1. Configuration & Safety Checks
# ======================================================================

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL is not set. Don't run against production!")

TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL")
if not TEST_REDIS_URL:
    raise RuntimeError("TEST_REDIS_URL is not set.")

# Force app to use test redis
os.environ["REDIS_URL"] = TEST_REDIS_URL

# ======================================================================
# 2. Database Setup (Supabase / RLS Compatible)
# ======================================================================

integration_engine = create_async_engine(TEST_DATABASE_URL, echo=False, future=True)

TestingSessionLocal = sessionmaker(
    bind=integration_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the session."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Yields a DB session inside an EXPLICIT transaction.
    Crucial for Supabase RLS: 'SET LOCAL' params will persist for this session.
    Rolls back at the end to keep the DB clean.
    """
    async with integration_engine.connect() as connection:
        # EXPLICIT BEGIN: This starts the transaction block.
        # RLS variables set via 'SET LOCAL' are scoped to this transaction.
        transaction = await connection.begin()
        
        session = TestingSessionLocal(bind=connection)
        yield session
        
        await session.close()
        # ROLLBACK: Revert all changes (including RLS variable sets)
        await transaction.rollback()

# ======================================================================
# 3. Redis Setup
# ======================================================================

@pytest.fixture
async def redis_client():
    """
    Redis client per test.
    Connection pooling makes this cheap.
    Safe teardown with pytest-asyncio.
    """
    client = aioredis.from_url(
        TEST_REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
    )
    try:
        yield client
    finally:
        try:
            await client.aclose()
        except RuntimeError:
            # Event loop already closed — safe during pytest shutdown
            pass

# ======================================================================
# 4. HTTP Client
# ======================================================================

@pytest.fixture
async def integration_client(db_session) -> AsyncGenerator[AsyncClient, None]:
    """
    An HTTP client that uses the rollback-enabled db_session.
    """
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    
    # Reset Redis state for the app context to ensure fresh dependency injection
    app.state.redis = None 
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()