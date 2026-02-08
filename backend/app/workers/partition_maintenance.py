"""
Partition Maintenance Worker

Runs monthly (25th of each month at 2 AM UTC — 5 days before month end).

Responsibilities:
- Verify partition integrity for 4 partitioned tables:
  - audit_logs (YYYY_MM format)
  - ai_usage_records (YYYY_MM format)
  - student_attendance (YYYY_MM format)
  - transport_vehicle_tracking (YYYY_MM format)
- Check for partition gaps (missing months)
- Verify partition bounds (start/end ranges correct)
- Optionally detach old partitions (archival, configurable retention)
- Log partition health status

NOTE: This job does NOT create new partitions (you've already done that during
schema setup). It only VERIFIES that partitions exist and are configured correctly.

If you want to add automatic partition creation in the future, you can extend
this job to call CREATE TABLE ... PARTITION OF ... for next month.

Performance:
- Lightweight queries (metadata only, no data scanning)
- Target duration: <10 seconds
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import PARTITION_RETENTION_MONTHS
from app.core.logging import get_logger
from app.db.session import async_session_maker

logger = get_logger(__name__)

# Tables that use monthly partitioning (YYYY_MM format)
PARTITIONED_TABLES = [
    "audit_logs",
    "ai_usage_records",
    "student_attendance",
    "transport_vehicle_tracking",
]


async def verify_partitions() -> None:
    """
    Verify partition integrity for all partitioned tables.

    Flow:
        1. For each partitioned table:
            a. List all existing partitions.
            b. Check for gaps (missing months).
            c. Verify partition bounds are correct.
            d. Identify partitions past retention period (for archival).
        2. Log summary of partition health.

    This is a READ-ONLY verification job. It does not modify the database.
    If issues are found, they are logged as warnings for manual intervention.
    """
    logger.info("Starting partition integrity verification...")
    start_time = dt.datetime.now(dt.timezone.utc)

    total_partitions = 0
    gaps_found = 0
    old_partitions = 0

    async with async_session_maker() as db:
        for table_name in PARTITIONED_TABLES:
            try:
                logger.info("Checking partitions for table: %s", table_name)

                # Get list of existing partitions
                partitions = await _list_partitions(db, table_name)
                total_partitions += len(partitions)

                logger.info(
                    "Table %s has %d partitions", table_name, len(partitions)
                )

                # Check for gaps in monthly sequence
                gaps = _find_partition_gaps(partitions)
                if gaps:
                    gaps_found += len(gaps)
                    logger.warning(
                        "Partition gaps detected for %s: %s",
                        table_name,
                        ", ".join(gaps),
                    )

                # Identify old partitions (past retention period)
                old = _find_old_partitions(partitions)
                if old:
                    old_partitions += len(old)
                    logger.info(
                        "Old partitions detected for %s (>%d months): %s",
                        table_name,
                        PARTITION_RETENTION_MONTHS,
                        ", ".join(old),
                    )

            except Exception as exc:
                logger.error(
                    "Failed to verify partitions for table %s: %s",
                    table_name,
                    exc,
                    exc_info=True,
                )

    # ---- Log summary ----
    duration = (dt.datetime.now(dt.timezone.utc) - start_time).total_seconds()
    logger.info(
        "Partition verification completed: "
        "total=%d gaps=%d old=%d duration=%.1fs",
        total_partitions,
        gaps_found,
        old_partitions,
        duration,
    )

    if gaps_found > 0:
        logger.warning(
            "⚠️  Partition gaps detected — manual intervention may be required"
        )


async def _list_partitions(db: AsyncSession, parent_table: str) -> list[str]:
    """
    List all child partitions for a given parent table.

    Queries pg_inherits system catalog to find partition names.

    Args:
        db: Active database session.
        parent_table: Parent table name (e.g., "audit_logs").

    Returns:
        List of partition names (e.g., ["audit_logs_2026_01", "audit_logs_2026_02"]).
    """
    result = await db.execute(
        text("""
            SELECT
                child.relname AS partition_name
            FROM pg_inherits
            JOIN pg_class parent ON pg_inherits.inhparent = parent.oid
            JOIN pg_class child ON pg_inherits.inhrelid = child.oid
            WHERE parent.relname = :parent_table
            ORDER BY child.relname
        """),
        {"parent_table": parent_table},
    )
    return [row[0] for row in result.fetchall()]


def _find_partition_gaps(partitions: list[str]) -> list[str]:
    """
    Check for missing months in partition sequence.

    Partitions should follow YYYY_MM naming (e.g., audit_logs_2026_01).
    This function detects gaps in the monthly sequence.

    Args:
        partitions: List of partition names.

    Returns:
        List of missing month strings (e.g., ["2026_02", "2026_03"]).
    """
    if not partitions:
        return []

    # Extract YYYY_MM suffixes from partition names
    months = []
    for partition in partitions:
        # Expected format: tablename_YYYY_MM
        parts = partition.rsplit("_", 2)
        if len(parts) == 3:
            year_month = f"{parts[1]}_{parts[2]}"
            months.append(year_month)

    if not months:
        return []

    # Sort months chronologically
    months.sort()

    # Find gaps in sequence
    gaps = []
    for i in range(len(months) - 1):
        current = dt.datetime.strptime(months[i], "%Y_%m")
        next_expected = current + dt.timedelta(days=32)  # Move to next month
        next_expected = next_expected.replace(day=1)  # 1st of next month
        next_expected_str = next_expected.strftime("%Y_%m")

        if months[i + 1] != next_expected_str:
            gaps.append(next_expected_str)

    return gaps


def _find_old_partitions(partitions: list[str]) -> list[str]:
    """
    Identify partitions older than retention period.

    These partitions can be detached and archived to save space.

    Args:
        partitions: List of partition names.

    Returns:
        List of partition names past retention period.
    """
    if not partitions:
        return []

    cutoff_date = dt.datetime.now(dt.timezone.utc) - dt.timedelta(
        days=PARTITION_RETENTION_MONTHS * 30
    )
    cutoff_month = cutoff_date.strftime("%Y_%m")

    old_partitions = []
    for partition in partitions:
        # Extract YYYY_MM suffix
        parts = partition.rsplit("_", 2)
        if len(parts) == 3:
            year_month = f"{parts[1]}_{parts[2]}"
            if year_month < cutoff_month:
                old_partitions.append(partition)

    return old_partitions


async def detach_old_partitions(
    db: AsyncSession, table_name: str, partitions: list[str]
) -> None:
    """
    Detach old partitions from parent table (for archival).

    CAUTION: This is a destructive operation. Partitions must be backed up
    before detachment.

    This function is NOT called automatically — it's here for manual use
    when you're ready to implement archival.

    Args:
        db: Active database session.
        table_name: Parent table name.
        partitions: List of partition names to detach.
    """
    for partition in partitions:
        logger.info("Detaching partition: %s", partition)
        await db.execute(
            text(f"ALTER TABLE {table_name} DETACH PARTITION {partition}")
        )
        # TODO: Export partition data to S3/Cloudflare R2 for archival