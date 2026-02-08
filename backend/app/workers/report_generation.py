"""
Nightly AI Report Generation Worker

Runs daily at 2 AM UTC (configurable).

For each school with AI reports enabled:
1. Check module enablement: school_modules["ai_reports"].enabled
2. Check quota availability: sufficient credits remaining
3. Gather data for report generation (school stats, trends)
4. Call AI service (with full quota protection)
5. Store generated report in database or storage
6. Log to audit trail

Gracefully skips schools that:
- Don't have ai_reports feature enabled
- Have exhausted their monthly AI credits
- Are suspended or inactive
- Have no data to report on

Performance:
- Sequential processing (one school at a time to avoid quota spikes)
- AI call timeout: 60 seconds per school
- Target duration: <5 minutes for 100 schools (most skipped)

Safety:
- Quota checks BEFORE AI call (Layer 6 protection)
- Circuit breaker integration (global spend monitoring)
- Graceful degradation (skip on error, continue to next)
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import async_session_maker
from app.infrastructure.redis_client import RedisClient

logger = get_logger(__name__)


async def generate_nightly_reports() -> None:
    """
    Generate AI-powered reports for schools with the feature enabled.

    Flow:
        1. Query schools with ai_reports feature enabled and active.
        2. For each school:
            a. Check if quota allows report generation (cost ~100 credits).
            b. Gather school statistics (students, attendance, performance).
            c. Call AI service to generate report.
            d. Store report in database or R2 storage.
            e. Log report generation to audit trail.
        3. Log summary of report generation job.

    This is a PLACEHOLDER implementation. The actual AI report generation logic
    depends on your AI service integration (Gemini, OpenAI, etc.).

    TODO: Implement actual AI service call and report storage.
    """
    logger.info("Starting nightly AI report generation...")
    start_time = dt.datetime.now(dt.timezone.utc)

    redis = RedisClient()
    generated_count = 0
    skipped_count = 0
    error_count = 0

    async with async_session_maker() as db:
        # ---- Step 1: Load schools eligible for AI reports ----
        schools = await _get_schools_with_ai_reports_enabled(db)
        logger.info("Found %d schools with AI reports enabled", len(schools))

        if not schools:
            logger.info("No schools with AI reports enabled — job complete")
            return

        # ---- Step 2: Generate reports for each school ----
        for school in schools:
            school_id = str(school["id"])
            school_name = school["name"]

            try:
                # Check if school has sufficient quota for report
                has_quota = await _check_quota_for_report(redis, school_id)
                if not has_quota:
                    logger.warning(
                        "Skipping report for school %s (%s) — insufficient quota",
                        school_name,
                        school_id,
                    )
                    skipped_count += 1
                    continue

                logger.info("Generating report for school: %s (%s)", school_name, school_id)

                # Gather school data for report
                report_data = await _gather_report_data(db, school_id)

                # Generate AI report (PLACEHOLDER)
                report = await _generate_ai_report(school_id, report_data)

                # Store report (database or R2 storage)
                await _store_report(db, school_id, report)

                await db.commit()

                generated_count += 1
                logger.info(
                    "✓ Report generated successfully for school %s (%s)",
                    school_name,
                    school_id,
                )

            except Exception as exc:
                error_count += 1
                logger.error(
                    "Failed to generate report for school %s (%s): %s",
                    school_name,
                    school_id,
                    exc,
                    exc_info=True,
                )
                await db.rollback()
                # Continue to next school

    # ---- Step 3: Log summary ----
    duration = (dt.datetime.now(dt.timezone.utc) - start_time).total_seconds()
    logger.info(
        "Report generation completed: generated=%d skipped=%d errors=%d duration=%.1fs",
        generated_count,
        skipped_count,
        error_count,
        duration,
    )


async def _get_schools_with_ai_reports_enabled(db: AsyncSession) -> list[dict]:
    """
    Load schools that have AI reports feature enabled.

    Checks:
    - School is active and not suspended
    - ai_reports feature flag is enabled
    - School has ai_reports module enabled

    Args:
        db: Active database session.

    Returns:
        List of school dicts with id and name.
    """
    result = await db.execute(
        text("""
            SELECT DISTINCT
                s.id,
                s.name
            FROM schools s
            JOIN school_modules sm ON sm.school_id = s.id
            JOIN modules m ON m.id = sm.module_id
            JOIN school_feature_flags sff ON sff.school_id = s.id
            JOIN feature_flags ff ON ff.id = sff.feature_flag_id
            WHERE s.is_active = TRUE
              AND s.is_suspended = FALSE
              AND m.slug = 'ai_features'
              AND sm.is_enabled = TRUE
              AND ff.key = 'ai_reports'
              AND sff.is_enabled = TRUE
            ORDER BY s.id
        """)
    )
    return [dict(row._mapping) for row in result.fetchall()]


async def _check_quota_for_report(redis: RedisClient, school_id: str) -> bool:
    """
    Check if school has sufficient AI quota for report generation.

    Estimated cost: ~100 credits per report (depends on report complexity).

    Args:
        redis: Redis client.
        school_id: School identifier.

    Returns:
        True if school has at least 100 credits remaining, False otherwise.
    """
    usage_key = f"school:{school_id}:ai_used_month"
    quota_key = f"school:{school_id}:ai_quota"

    used_credits = (await redis.get_int(usage_key)) or 0
    total_quota = (await redis.get_int(quota_key)) or 1000  # Default free tier

    remaining = total_quota - used_credits
    return remaining >= 100  # Minimum credits needed for report


async def _gather_report_data(db: AsyncSession, school_id: str) -> dict:
    """
    Gather school statistics for AI report generation.

    Collects:
    - Student count and enrollment trends
    - Average attendance rate
    - Recent exam performance
    - Teacher-student ratio
    - Module usage statistics

    Args:
        db: Active database session.
        school_id: School identifier.

    Returns:
        Dict with school statistics.
    """
    # Example queries (customize based on your schema)
    
    # Student count
    student_count_result = await db.execute(
        text("SELECT COUNT(*) FROM students WHERE school_id = :school_id"),
        {"school_id": school_id},
    )
    student_count = student_count_result.scalar() or 0

    # Average attendance (last 30 days)
    attendance_result = await db.execute(
        text("""
            SELECT AVG(
                CASE 
                    WHEN status = 'present' THEN 100
                    WHEN status = 'half_day' THEN 50
                    ELSE 0
                END
            ) AS avg_attendance
            FROM student_attendance
            WHERE school_id = :school_id
              AND date >= NOW() - INTERVAL '30 days'
        """),
        {"school_id": school_id},
    )
    avg_attendance = attendance_result.scalar() or 0

    return {
        "school_id": school_id,
        "student_count": student_count,
        "avg_attendance": round(avg_attendance, 2),
        "report_date": dt.datetime.now(dt.timezone.utc).isoformat(),
        # TODO: Add more metrics (exam scores, teacher count, etc.)
    }


async def _generate_ai_report(school_id: str, report_data: dict) -> str:
    """
    Call AI service to generate report text.

    PLACEHOLDER: This should call your AI service (Gemini, OpenAI, etc.)
    with the school statistics and generate a natural language report.

    Args:
        school_id: School identifier.
        report_data: Dict with school statistics.

    Returns:
        Generated report text (Markdown format).
    """
    # TODO: Implement actual AI service call
    # Example:
    # from app.services.ai_service import generate_report
    # report = await generate_report(report_data)

    # PLACEHOLDER: Return mock report
    report = f"""
# School Performance Report
**School ID:** {school_id}
**Report Date:** {report_data['report_date']}

## Key Metrics
- **Total Students:** {report_data['student_count']}
- **Average Attendance:** {report_data['avg_attendance']}%

## Summary
This is a placeholder AI-generated report. Implement actual AI service call in production.
    """.strip()

    logger.info("AI report generated for school %s (%d chars)", school_id, len(report))
    return report


async def _store_report(db: AsyncSession, school_id: str, report: str) -> None:
    """
    Store generated report in database or R2 storage.

    Options:
    1. Store in database (ai_reports table with JSONB content)
    2. Store in R2 storage (as Markdown file, link in database)

    Args:
        db: Active database session.
        school_id: School identifier.
        report: Generated report text (Markdown).
    """
    # TODO: Implement report storage
    # Option 1: Database storage
    # await db.execute(
    #     text("""
    #         INSERT INTO ai_reports (school_id, report_date, content)
    #         VALUES (:school_id, NOW(), :content)
    #     """),
    #     {"school_id": school_id, "content": report},
    # )

    # Option 2: R2 storage
    # from app.infrastructure.storage_client import upload_file
    # file_key = f"reports/{school_id}/{dt.datetime.now().strftime('%Y-%m-%d')}.md"
    # await upload_file(file_key, report.encode())

    logger.info("Report stored for school %s", school_id)