"""PUC Daily Session Generation Worker.

Runs daily at 01:00 UTC (configured in scheduler.py).

For each school with the PUC module enabled and an active academic year,
generates instructional sessions for the next 7 days from the current
schedule. Session generation is idempotent — re-running skips already-
generated sessions.

Full-day holidays defined in puc_calendar_events are automatically skipped
by the session generation service.

Errors for individual schools are logged and do not halt the job — all
other schools continue to be processed (fail-safe for multi-tenancy).

Manual fallback: POST /api/v1/puc/schedule/generate-sessions
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import text

from app.core.logging import get_logger
from app.db.session import async_session_maker
from app.modules.puc.services.schedule_service import PucSessionGenerationService

logger = get_logger(__name__)

# How many days ahead to generate sessions on each daily run.
GENERATION_LOOKAHEAD_DAYS = 7


async def generate_puc_sessions_daily() -> None:
    """Generate PUC sessions for the next 7 days across all PUC-enabled schools."""
    logger.info("PUC::Worker::generate_puc_sessions_daily starting...")
    start_time = dt.datetime.now(dt.timezone.utc)

    async with async_session_maker() as db:
        schools = await _get_puc_schools_with_active_year(db)
        logger.info(
            "PUC::Worker::generate_puc_sessions_daily found %d school(s) to process",
            len(schools),
        )

        created_total = 0
        skipped_total = 0
        error_count = 0

        today = dt.date.today()
        end_date = today + dt.timedelta(days=GENERATION_LOOKAHEAD_DAYS)

        for school in schools:
            school_id: int = school["school_id"]
            academic_year_id: int = school["academic_year_id"]

            try:
                svc = PucSessionGenerationService(db)
                result = await svc.generate_sessions(
                    school_id=school_id,
                    academic_year_id=academic_year_id,
                    start_date=today,
                    end_date=end_date,
                )
                created_total += result.created_count
                skipped_total += result.skipped_count
                logger.info(
                    "PUC::Worker school_id=%d created=%d skipped=%d",
                    school_id,
                    result.created_count,
                    result.skipped_count,
                )
            except Exception:
                error_count += 1
                logger.exception(
                    "PUC::Worker::generate_puc_sessions_daily failed "
                    "school_id=%d academic_year_id=%d",
                    school_id,
                    academic_year_id,
                )
                # Continue to next school — do not abort the entire job.
                continue

    duration = (dt.datetime.now(dt.timezone.utc) - start_time).total_seconds()
    logger.info(
        "PUC::Worker::generate_puc_sessions_daily done in %.1fs "
        "created=%d skipped=%d errors=%d",
        duration,
        created_total,
        skipped_total,
        error_count,
    )


async def _get_puc_schools_with_active_year(db) -> list[dict]:
    """Return school_id + academic_year_id for all PUC-enabled schools
    that have a current (is_current=TRUE) academic year.

    Uses raw SQL to avoid circular module imports between workers and
    module-level models. The query is read-only and school-agnostic.
    """
    result = await db.execute(
        text("""
            SELECT
                sm.school_id,
                ay.id AS academic_year_id
            FROM school_modules sm
            JOIN modules m
                ON m.id = sm.module_id
               AND m.code = 'puc'
            JOIN academic_years ay
                ON ay.school_id = sm.school_id
               AND ay.is_current = TRUE
            WHERE sm.is_enabled = TRUE
        """)
    )
    return [dict(row._mapping) for row in result.fetchall()]
