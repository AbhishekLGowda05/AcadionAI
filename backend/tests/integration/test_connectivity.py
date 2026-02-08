import pytest
from sqlalchemy import text
from app.infrastructure.redis_client import RedisClient

@pytest.mark.asyncio
async def test_supabase_connection(db_session):
    """
    Verify we can reach the REAL Supabase database.
    """
    # 1. Simple Select
    result = await db_session.execute(text("SELECT 1"))
    assert result.scalar() == 1
    
    # 2. Check if schema exists (Supabase check)
    result = await db_session.execute(text("""
        SELECT EXISTS (
            SELECT FROM information_schema.tables 
            WHERE  table_schema = 'public'
            AND    table_name   = 'schools'
        );
    """))
    assert result.scalar() is True, "The 'schools' table missing. Is the Test DB migrated?"

@pytest.mark.asyncio
async def test_redis_integration(redis_client):
    """
    Verify we can talk to the Docker Redis instance using our wrapper.
    """
    # Wrap the raw aioredis client in our application's wrapper
    client = RedisClient(redis_client)
    
    # Test Round Trip
    key = "integration_test_ping"
    await client.set(key, "pong")
    val = await client.get(key)
    
    assert val == "pong"
    
    # Cleanup (Clean up strictly what we created)
    await client.delete(key)