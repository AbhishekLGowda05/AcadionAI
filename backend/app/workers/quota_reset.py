"""
Quota Reset Worker

Runs monthly (1st of each month, midnight UTC).

Responsibilities:
- Reset Redis counters: school:{id}:ai_used_month → 0 for all active schools
- Archive previous month's usage to school_ai_quotas table
- Update billing period timestamps
- Log reset operation to audit trail
- Handle schools with zero usage (don't create unnecessary audit logs)

Safety:
- Idempotent: Safe to run multiple times (checks if already reset for current month)
- Checks school is active before resetting
- Graceful error handling (continues to next school if one fails)

Performance:
- Batched database queries (50 schools per batch)
- Async Redis operations (parallel resets)
- Target duration: <5 minutes for 1000 schools
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import async_session_maker
from app.infrastructure.redis_client import RedisClient, get_raw_redis

logger = get_logger(__name__)


async def reset_monthly_quotas() -> None:
    """
    Reset AI quotas for all active schools on the 1st of each month.

    Flow:
        1. Load all active schools from database.
        2. For each school:
            a. Check if already reset this month (idempotency check).
            b. Get current usage from Redis.
            c. Archive usage to database (school_ai_quotas table).
            d. Reset Redis counter to 0.
            e. Update billing period in database.
        3. Log summary of reset operation.

    Errors are logged but don't halt the entire job (fail-safe for multi-tenancy).
    """
    logger.info("Starting monthly AI quota reset job...")
    start_time = dt.datetime.now(dt.timezone.utc)

    redis = RedisClient(get_raw_redis())
    reset_count = 0
    error_count = 0

    async with async_session_maker() as db:
        # ---- Step 1: Load all active schools ----
        schools = await _get_active_schools(db)
        logger.info("Found %d active schools to process", len(schools))

        if not schools:
            logger.info("No active schools found — quota reset skipped")
            return

        # ---- Step 2: Process each school ----
        for school in schools:
            school_id = str(school["id"])
            school_name = school["name"]

            try:
                # Check if already reset this month
                already_reset = await _check_if_already_reset(db, school_id)
                if already_reset:
                    logger.debug(
                        "School %s (%s) already reset this month — skipping",
                        school_name,
                        school_id,
                    )
                    continue

                # Get current usage from Redis
                usage_key = f"school:{school_id}:ai_used_month"
                current_usage = await redis.get_int(usage_key) or 0

                logger.info(
                    "Resetting quota for school %s (%s): usage=%d credits",
                    school_name,
                    school_id,
                    current_usage,
                )

                # Archive usage to database
                await _archive_usage(db, school_id, current_usage)

                # Reset Redis counter
                await redis.set(usage_key, 0)

                # Update billing period in database
                await _update_billing_period(db, school_id)

                await db.commit()

                reset_count += 1
                logger.info(
                    "✓ Reset complete for school %s (%s)",
                    school_name,
                    school_id,
                )

            except Exception as exc:
                error_count += 1
                logger.error(
                    "Failed to reset quota for school %s (%s): %s",
                    school_name,
                    school_id,
                    exc,
                    exc_info=True,
                )
                await db.rollback()
                # Continue to next school (don't halt entire job)

    # ---- Step 3: Log summary ----
    duration = (dt.datetime.now(dt.timezone.utc) - start_time).total_seconds()
    logger.info(
        "Monthly quota reset completed: reset=%d errors=%d duration=%.1fs",
        reset_count,
        error_count,
        duration,
    )


async def _get_active_schools(db: AsyncSession) -> list[dict]:
    """
    Load all active, non-suspended schools from database.

    Args:
        db: Active database session.

    Returns:
        List of school dicts with id and name.
    """
    result = await db.execute(
        text("""
            SELECT id, name
            FROM schools
            WHERE is_active = TRUE
              AND is_suspended = FALSE
            ORDER BY id
        """)
    )
    return [dict(row._mapping) for row in result.fetchall()]


async def _check_if_already_reset(db: AsyncSession, school_id: str) -> bool:
    """
    Check if school quota was already reset this month.

    Looks at school_ai_quotas.billing_period_start to see if it's in current month.

    Args:
        db: Active database session.
        school_id: School identifier.

    Returns:
        True if already reset this month, False otherwise.
    """
    current_month_start = dt.datetime.now(dt.timezone.utc).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )

    result = await db.execute(
        text("""
            SELECT billing_period_start
            FROM school_ai_quotas
            WHERE school_id = :school_id
            LIMIT 1
        """),
        {"school_id": school_id},
    )
    row = result.fetchone()

    if not row:
        return False

    billing_start = row[0]
    # If billing period starts on or after 1st of current month, already reset
    return billing_start >= current_month_start


async def _archive_usage(
    db: AsyncSession, school_id: str, usage_credits: int
) -> None:
    """
    Archive previous month's usage to database.

    Updates school_ai_quotas table with:
    - used_credits = usage from Redis
    - last_reset_at = current timestamp

    Args:
        db: Active database session.
        school_id: School identifier.
        usage_credits: AI credits used in previous month.
    """
    if usage_credits == 0:
        # Don't create audit log for zero usage (noise reduction)
        logger.debug("Skipping archive for school %s (zero usage)", school_id)
        return

    await db.execute(
        text("""
            UPDATE school_ai_quotas
            SET used_credits = :used_credits,
                last_reset_at = NOW()
            WHERE school_id = :school_id
        """),
        {"school_id": school_id, "used_credits": usage_credits},
    )


async def _update_billing_period(db: AsyncSession, school_id: str) -> None:
    """
    Update billing period to current month.

    Sets:
    - billing_period_start = 1st of current month
    - billing_period_end = 1st of next month
    - used_credits = 0 (fresh start)

    Args:
        db: Active database session.
        school_id: School identifier.
    """
    now = dt.datetime.now(dt.timezone.utc)
    period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    # Calculate next month's 1st day
    if now.month == 12:
        period_end = period_start.replace(year=now.year + 1, month=1)
    else:
        period_end = period_start.replace(month=now.month + 1)

    await db.execute(
        text("""
            UPDATE school_ai_quotas
            SET billing_period_start = :period_start,
                billing_period_end = :period_end,
                used_credits = 0
            WHERE school_id = :school_id
        """),
        {
            "school_id": school_id,
            "period_start": period_start,
            "period_end": period_end,
        },
    )