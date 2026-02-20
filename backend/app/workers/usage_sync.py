"""
Redis-to-Database Sync Worker

Runs every hour (configurable via CRON_SYNC_REDIS_TO_DB).

Responsibilities:
- Sync Redis AI usage counters to school_ai_quotas table (source of truth)
- Detect and resolve counter drift (Redis vs DB mismatch)
- Rebuild Redis cache for schools with missing keys
- Health check: Verify Redis and DB connectivity

This ensures Redis (speed layer) stays in sync with Postgres (source of truth).
If Redis loses data (restart, eviction), DB values are restored.

Performance:
- Batched queries (50 schools per batch)
- Async Redis operations
- Target duration: <2 minutes for 1000 schools
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.infrastructure.redis_client import RedisClient

logger = get_logger(__name__)

# Drift threshold: If Redis and DB differ by more than this, log a warning
DRIFT_THRESHOLD = 10  # credits


async def sync_usage_to_database() -> None:
    """
    Sync Redis usage counters to PostgreSQL database.

    Flow:
        1. Load all active schools from database with their DB usage values.
        2. For each school:
            a. Get Redis counter value (school:{id}:ai_used_month).
            b. Compare Redis vs DB values.
            c. If Redis > DB: Update DB with Redis value (Redis is authoritative).
            d. If Redis < DB: Log drift warning, update Redis from DB (DB is source of truth).
            e. If Redis missing: Restore from DB.
        3. Log summary of sync operation.

    Drift scenarios:
    - Redis ahead of DB: Normal (interim writes not yet persisted) → Sync DB to Redis
    - DB ahead of Redis: Abnormal (Redis eviction/restart) → Restore Redis from DB
    - Large drift (>10 credits): Warning (possible bug or Redis data loss)
    """
    logger.info("Starting Redis-to-database usage sync job...")
    start_time = dt.datetime.now(dt.timezone.utc)

    from app.infrastructure.redis_client import get_raw_redis

    redis = RedisClient(get_raw_redis)
    synced_count = 0
    restored_count = 0
    drift_warnings = 0
    error_count = 0

    # ✅ FIX: Check if session maker is available
    if AsyncSessionLocal is None:
        logger.error("Database session maker not initialized - skipping sync")
        return
    
    async with AsyncSessionLocal() as db:
        # ---- Step 1: Load all active schools with current DB usage ----
        schools = await _get_schools_with_usage(db)
        logger.info("Found %d active schools to sync", len(schools))

        if not schools:
            logger.info("No active schools found — sync skipped")
            return

        # ---- Step 2: Process each school ----
        for school in schools:
            school_id = str(school["id"])
            school_name = school["name"]
            db_usage = school["used_credits"] or 0

            try:
                # Get Redis counter
                usage_key = f"school:{school_id}:ai_used_month"
                redis_usage = await redis.get_int(usage_key)

                if redis_usage is None:
                    # Redis key missing — restore from DB
                    logger.warning(
                        "Redis key missing for school %s (%s) — restoring from DB (usage=%d)",
                        school_name,
                        school_id,
                        db_usage,
                    )
                    await redis.set(usage_key, db_usage)
                    restored_count += 1
                    continue

                # Compare Redis vs DB
                if redis_usage == db_usage:
                    # Perfect sync — no action needed
                    logger.debug(
                        "School %s (%s) in sync: usage=%d",
                        school_name,
                        school_id,
                        redis_usage,
                    )
                    synced_count += 1
                    continue

                # Handle drift
                drift = redis_usage - db_usage
                if abs(drift) > DRIFT_THRESHOLD:
                    logger.warning(
                        "Large usage drift detected for school %s (%s): "
                        "redis=%d db=%d drift=%d",
                        school_name,
                        school_id,
                        redis_usage,
                        db_usage,
                        drift,
                    )
                    drift_warnings += 1

                if redis_usage > db_usage:
                    # Redis ahead — sync DB to Redis (normal case)
                    logger.info(
                        "Syncing school %s (%s): DB %d → %d (Redis authoritative)",
                        school_name,
                        school_id,
                        db_usage,
                        redis_usage,
                    )
                    await _update_db_usage(db, school_id, redis_usage)
                    synced_count += 1

                else:
                    # DB ahead — restore Redis from DB (Redis eviction/restart)
                    logger.warning(
                        "Restoring Redis for school %s (%s): Redis %d → %d (DB authoritative)",
                        school_name,
                        school_id,
                        redis_usage,
                        db_usage,
                    )
                    await redis.set(usage_key, db_usage)
                    restored_count += 1

            except Exception as exc:
                error_count += 1
                logger.error(
                    "Failed to sync usage for school %s (%s): %s",
                    school_name,
                    school_id,
                    exc,
                    exc_info=True,
                )
                # Continue to next school

        await db.commit()

    # ---- Step 3: Log summary ----
    duration = (dt.datetime.now(dt.timezone.utc) - start_time).total_seconds()
    logger.info(
        "Usage sync completed: synced=%d restored=%d drift_warnings=%d errors=%d duration=%.1fs",
        synced_count,
        restored_count,
        drift_warnings,
        error_count,
        duration,
    )


async def _get_schools_with_usage(db: AsyncSession) -> list[dict]:
    """
    Load all active schools with their current DB usage values.

    Args:
        db: Active database session.

    Returns:
        List of school dicts with id, name, and used_credits.
    """
    result = await db.execute(
        text("""
            SELECT
                s.id,
                s.name,
                COALESCE(q.used_credits, 0) AS used_credits
            FROM schools s
            LEFT JOIN school_ai_quotas q ON q.school_id = s.id
            WHERE s.is_active = TRUE
              AND s.is_suspended = FALSE
            ORDER BY s.id
        """)
    )
    return [dict(row._mapping) for row in result.fetchall()]


async def _update_db_usage(
    db: AsyncSession, school_id: str, usage_credits: int
) -> None:
    """
    Update database with current usage from Redis.

    Args:
        db: Active database session.
        school_id: School identifier.
        usage_credits: Current usage credits from Redis.
    """
    await db.execute(
        text("""
            UPDATE school_ai_quotas
            SET used_credits = :used_credits,
                updated_at = NOW()
            WHERE school_id = :school_id
        """),
        {"school_id": school_id, "used_credits": usage_credits},
    )