"""
Key Rotation Worker

Runs weekly (configurable via CRON_ROTATE_KEYS).

Responsibilities:
- Check service_api_keys table for keys past rotation_due_date
- For each key due for rotation:
  1. Generate new key
  2. Move current active_key → previous_key
  3. Set new key as active_key
  4. Update rotation timestamp
- 24-hour overlap: verification accepts either key during transition
- Log rotation to audit trail
- Alert if rotation fails

Scope: Internal service tokens and agent signing secrets ONLY.
Does NOT rotate:
- Supabase JWT keys (managed by Supabase)
- School-specific Razorpay keys (managed by schools)
- OpenRouter API key (manual rotation)
- Encryption keys (separate process)

Key rotation policy:
- Default: Every 90 days (configurable per key)
- Grace period: 24 hours (both old and new keys accepted)
- Notification: Alert admin 7 days before rotation due

Performance:
- Lightweight job (typically <10 keys to rotate)
- Target duration: <30 seconds
"""

from __future__ import annotations

import datetime as dt
import secrets

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import KEY_ROTATION_INTERVAL_DAYS
from app.core.logging import get_logger
from app.db.session import async_session_maker

logger = get_logger(__name__)


async def rotate_expired_keys() -> None:
    """
    Check for keys past rotation_due_date and rotate them.

    Flow:
        1. Query service_api_keys for keys where rotation_due_date <= NOW().
        2. For each key:
            a. Generate new random key (64 bytes, URL-safe base64).
            b. Move active_key → previous_key.
            c. Set new key as active_key.
            d. Update rotation timestamps.
            e. Log rotation to audit trail.
        3. Log summary of rotation operation.

    Keys are rotated atomically per row (transaction per key for safety).
    """
    logger.info("Starting key rotation check...")
    start_time = dt.datetime.now(dt.timezone.utc)

    rotated_count = 0
    error_count = 0

    async with async_session_maker() as db:
        # ---- Step 1: Find keys due for rotation ----
        keys_due = await _get_keys_due_for_rotation(db)
        logger.info("Found %d keys due for rotation", len(keys_due))

        if not keys_due:
            logger.info("No keys due for rotation — check complete")
            return

        # ---- Step 2: Rotate each key ----
        for key_record in keys_due:
            key_id = key_record["id"]
            key_name = key_record["key_name"]
            service_name = key_record["service_name"]

            try:
                logger.info(
                    "Rotating key: %s (service=%s id=%s)",
                    key_name,
                    service_name,
                    key_id,
                )

                # Generate new key
                new_key = _generate_secure_key()

                # Rotate key (active → previous, new → active)
                await _rotate_key(db, key_id, new_key)

                await db.commit()

                rotated_count += 1
                logger.info(
                    "✓ Key rotated successfully: %s (service=%s)",
                    key_name,
                    service_name,
                )

            except Exception as exc:
                error_count += 1
                logger.error(
                    "Failed to rotate key %s (service=%s id=%s): %s",
                    key_name,
                    service_name,
                    key_id,
                    exc,
                    exc_info=True,
                )
                await db.rollback()
                # Continue to next key

    # ---- Step 3: Log summary ----
    duration = (dt.datetime.now(dt.timezone.utc) - start_time).total_seconds()
    logger.info(
        "Key rotation check completed: rotated=%d errors=%d duration=%.1fs",
        rotated_count,
        error_count,
        duration,
    )


async def _get_keys_due_for_rotation(db: AsyncSession) -> list[dict]:
    """
    Query service_api_keys for keys past rotation_due_date.

    Only selects keys where:
    - is_active = TRUE (don't rotate disabled keys)
    - rotation_due_date <= NOW() (overdue for rotation)
    - key_type = 'internal' (only internal service tokens)

    Args:
        db: Active database session.

    Returns:
        List of key records with id, key_name, service_name.
    """
    result = await db.execute(
        text("""
            SELECT
                id,
                key_name,
                service_name,
                rotation_due_date
            FROM service_api_keys
            WHERE is_active = TRUE
              AND key_type = 'internal'
              AND rotation_due_date <= NOW()
            ORDER BY rotation_due_date ASC
        """)
    )
    return [dict(row._mapping) for row in result.fetchall()]


def _generate_secure_key() -> str:
    """
    Generate a cryptographically secure random key.

    Uses secrets module (not random) for CSPRNG.

    Returns:
        64-byte random key encoded as URL-safe base64 string.
    """
    # Generate 64 bytes (512 bits) of random data
    random_bytes = secrets.token_bytes(64)

    # Encode as URL-safe base64 (suitable for API keys)
    key = secrets.token_urlsafe(64)

    return key


async def _rotate_key(db: AsyncSession, key_id: str, new_key: str) -> None:
    """
    Rotate a key atomically.

    Updates:
    - previous_key = current active_key
    - active_key = new_key
    - last_rotated_at = NOW()
    - rotation_due_date = NOW() + KEY_ROTATION_INTERVAL_DAYS

    Args:
        db: Active database session.
        key_id: Key record identifier.
        new_key: Newly generated secure key.
    """
    next_rotation = dt.datetime.now(dt.timezone.utc) + dt.timedelta(
        days=KEY_ROTATION_INTERVAL_DAYS
    )

    await db.execute(
        text("""
            UPDATE service_api_keys
            SET previous_key = active_key,
                active_key = :new_key,
                last_rotated_at = NOW(),
                rotation_due_date = :next_rotation,
                updated_at = NOW()
            WHERE id = :key_id
        """),
        {
            "key_id": key_id,
            "new_key": new_key,
            "next_rotation": next_rotation,
        },
    )

    # TODO: Log to audit trail
    # await _log_key_rotation(db, key_id, "Key rotated successfully")


async def check_rotation_warnings() -> list[dict]:
    """
    Check for keys approaching rotation deadline (7 days warning).

    Can be called periodically to send admin notifications.

    Returns:
        List of keys due for rotation within 7 days.
    """
    warning_date = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=7)

    async with async_session_maker() as db:
        result = await db.execute(
            text("""
                SELECT
                    id,
                    key_name,
                    service_name,
                    rotation_due_date
                FROM service_api_keys
                WHERE is_active = TRUE
                  AND key_type = 'internal'
                  AND rotation_due_date <= :warning_date
                  AND rotation_due_date > NOW()
                ORDER BY rotation_due_date ASC
            """),
            {"warning_date": warning_date},
        )
        return [dict(row._mapping) for row in result.fetchall()]
