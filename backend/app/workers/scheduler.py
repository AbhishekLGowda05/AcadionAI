
"""
Worker Scheduler — APScheduler with PostgreSQL Job Store

Entry point for all background jobs. Uses APScheduler with:
- PostgreSQL job store (persistent across restarts)
- AsyncIOScheduler (plays nice with FastAPI)
- Graceful shutdown on SIGTERM (for Render deployments)

Jobs scheduled:
- Quota reset: Monthly (1st of month, midnight UTC)
- Key rotation check: Quarterly rotation (1st, 04:00 UTC)
- Redis-to-DB sync: Every 15 minutes
- Partition maintenance: Monthly (25th, 2 AM UTC)
- AI report generation: Daily (configurable per school)

Usage:
    from app.workers.scheduler import start_scheduler, shutdown_scheduler

    # In lifespan startup:
    await start_scheduler()

    # In lifespan shutdown:
    await shutdown_scheduler()
"""

from __future__ import annotations

import signal
from typing import Any

from apscheduler.executors.asyncio import AsyncIOExecutor
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import settings
from app.core.constants import (
    CRON_CREATE_PARTITIONS,
    CRON_PUC_SESSION_GENERATION,
    CRON_RESET_MONTHLY_QUOTAS,
    CRON_ROTATE_KEYS,
    CRON_SYNC_REDIS_TO_DB,
)
from app.core.logging import get_logger

logger = get_logger(__name__)

# Global scheduler instance
_scheduler: AsyncIOScheduler | None = None


def create_scheduler() -> AsyncIOScheduler:
    """
    Create and configure APScheduler with PostgreSQL job store.

    Configuration:
    - Job store: PostgreSQL (persistent jobs survive restarts)
    - Executor: AsyncIOExecutor (async job execution)
    - Timezone: UTC (all cron schedules in UTC)
    - Coalesce: True (prevent duplicate executions if scheduler was down)
    - Max instances: 3 per job (prevent job pile-up)

    Returns:
        Configured AsyncIOScheduler instance.
    """
    # Use synchronous database URL for SQLAlchemy job store
    job_store_url = settings.sync_database_url

    logger.info("Initializing APScheduler with PostgreSQL job store")

    jobstores = {
        "default": SQLAlchemyJobStore(url=job_store_url),
    }

    executors = {
        "default": AsyncIOExecutor(),
    }

    job_defaults = {
        "coalesce": True,  # Combine missed runs into one
        "max_instances": 3,  # Max concurrent instances per job
        "misfire_grace_time": 300,  # 5 minutes grace period for late jobs
    }

    scheduler = AsyncIOScheduler(
        jobstores=jobstores,
        executors=executors,
        job_defaults=job_defaults,
        timezone="UTC",
    )

    return scheduler


def register_jobs(scheduler: AsyncIOScheduler) -> None:
    """
    Register all background jobs with the scheduler.

    Jobs are defined with cron triggers from constants.py:
    - CRON_RESET_MONTHLY_QUOTAS: "0 0 1 * *" (1st of month at midnight)
    - CRON_ROTATE_KEYS: "0 4 1 */3 *" (quarterly, 1st at 4 AM)
    - CRON_SYNC_REDIS_TO_DB: "0 * * * *" (every hour)
    - CRON_CREATE_PARTITIONS: "0 2 25 * *" (25th at 2 AM)

    Args:
        scheduler: APScheduler instance.
    """
    from app.db.session import AsyncSessionLocal
    from app.infrastructure.redis_client import get_raw_redis
    
    try:
        # Verify DB is ready
        if AsyncSessionLocal is None:
            raise RuntimeError("Database not initialized - cannot register jobs")
        
        # Verify Redis is ready
        get_raw_redis()
    except RuntimeError as exc:
        logger.error("Cannot register jobs - dependencies not ready: %s", exc)
        raise

    from app.workers.key_rotation import rotate_expired_keys
    from app.workers.partition_maintenance import verify_partitions
    from app.workers.puc_session_generation import generate_puc_sessions_daily
    from app.workers.quota_reset import reset_monthly_quotas
    from app.workers.report_generation import generate_nightly_reports
    from app.workers.usage_sync import sync_usage_to_database

    logger.info("Registering background jobs...")

    # ---- Job 1: Monthly AI quota reset ----
    scheduler.add_job(
        func=reset_monthly_quotas,
        trigger=CronTrigger.from_crontab(CRON_RESET_MONTHLY_QUOTAS),
        id="quota_reset_monthly",
        name="Monthly AI Quota Reset",
        replace_existing=True,
        max_instances=1,  # Prevent concurrent executions
    )
    logger.info("✓ Registered: Monthly quota reset (%s)", CRON_RESET_MONTHLY_QUOTAS)

    # ---- Job 2: Key rotation check ----
    scheduler.add_job(
        func=rotate_expired_keys,
        trigger=CronTrigger.from_crontab(CRON_ROTATE_KEYS),
        id="key_rotation_check",
        name="Encryption Key Rotation Check",
        replace_existing=True,
        max_instances=1,
    )
    logger.info("✓ Registered: Key rotation check (%s)", CRON_ROTATE_KEYS)

    # ---- Job 3: Redis-to-DB usage sync ----
    scheduler.add_job(
        func=sync_usage_to_database,
        trigger=CronTrigger.from_crontab(CRON_SYNC_REDIS_TO_DB),
        id="usage_sync_hourly",
        name="Redis-to-Database Usage Sync",
        replace_existing=True,
        max_instances=1,
    )
    logger.info("✓ Registered: Usage sync (%s)", CRON_SYNC_REDIS_TO_DB)

    # ---- Job 4: Partition maintenance ----
    scheduler.add_job(
        func=verify_partitions,
        trigger=CronTrigger.from_crontab(CRON_CREATE_PARTITIONS),
        id="partition_maintenance_monthly",
        name="Partition Integrity Verification",
        replace_existing=True,
        max_instances=1,
    )
    logger.info("✓ Registered: Partition maintenance (%s)", CRON_CREATE_PARTITIONS)

    # ---- Job 5: Nightly AI report generation ----
    # Run daily at 2 AM UTC (configurable per school in the job itself)
    scheduler.add_job(
        func=generate_nightly_reports,
        trigger=CronTrigger(hour=2, minute=0),
        id="ai_reports_nightly",
        name="Nightly AI Report Generation",
        replace_existing=True,
        max_instances=1,
    )
    logger.info("✓ Registered: Nightly AI reports (daily at 02:00 UTC)")

    # ---- Job 6: PUC daily session generation ----
    scheduler.add_job(
        func=generate_puc_sessions_daily,
        trigger=CronTrigger.from_crontab(CRON_PUC_SESSION_GENERATION),
        id="puc_session_generation_daily",
        name="PUC Daily Session Generation",
        replace_existing=True,
        max_instances=1,
    )
    logger.info("✓ Registered: PUC session generation (%s)", CRON_PUC_SESSION_GENERATION)

    logger.info("All background jobs registered successfully")


async def start_scheduler() -> None:
    """
    Start the APScheduler and register all jobs.

    Should be called during application startup (in lifespan context).
    Sets up graceful shutdown handlers for SIGTERM/SIGINT.
    """
    global _scheduler

    if _scheduler is not None:
        logger.warning("Scheduler already running — skipping initialization")
        return

    logger.info("Starting background job scheduler...")

    # Create and configure scheduler
    _scheduler = create_scheduler()

    # Register all jobs
    register_jobs(_scheduler)

    # Start the scheduler
    _scheduler.start()

    logger.info("✅ Scheduler started successfully with %d jobs", len(_scheduler.get_jobs()))

    # Register graceful shutdown handlers
    _setup_signal_handlers()


async def shutdown_scheduler() -> None:
    """
    Gracefully shut down the scheduler.

    Should be called during application shutdown (in lifespan context).
    Waits for running jobs to complete (up to 30 seconds grace period).
    """
    global _scheduler

    if _scheduler is None:
        logger.warning("Scheduler not running — nothing to shut down")
        return

    logger.info("Shutting down scheduler gracefully...")

    # Shut down with grace period (wait for running jobs)
    _scheduler.shutdown(wait=True)

    logger.info("✅ Scheduler shut down successfully")
    _scheduler = None


def _setup_signal_handlers() -> None:
    """
    Register signal handlers for graceful shutdown.

    Handles:
    - SIGTERM: Render sends this on deployment/restart
    - SIGINT: Ctrl+C in development

    On signal receipt we only log the signal. The actual cleanup is handled by
    the FastAPI lifespan shutdown path (``shutdown_scheduler()`` in
    ``app.core.events``).  Calling ``sys.exit()`` or
    ``_scheduler.shutdown()`` inside a signal handler causes race conditions
    with the async event loop and results in ``RuntimeError: Event loop is
    closed`` and ``SystemExit`` tracebacks.
    """
    import asyncio

    def handle_shutdown_signal(signum: int, frame: Any) -> None:  # noqa: ARG001
        """Signal handler — log only, let the event loop shut down cleanly."""
        signal_name = signal.Signals(signum).name
        logger.info("Received %s — initiating graceful shutdown", signal_name)

        # Ask the running event loop to stop; uvicorn will then trigger
        # the lifespan shutdown path which calls shutdown_scheduler().
        try:
            loop = asyncio.get_running_loop()
            loop.call_soon_threadsafe(loop.stop)
        except RuntimeError:
            # No running loop — nothing to stop
            pass

    # Register handlers
    signal.signal(signal.SIGTERM, handle_shutdown_signal)
    signal.signal(signal.SIGINT, handle_shutdown_signal)

    logger.info("✓ Graceful shutdown handlers registered (SIGTERM, SIGINT)")


def get_scheduler() -> AsyncIOScheduler | None:
    """
    Get the current scheduler instance.

    Returns:
        AsyncIOScheduler if running, None otherwise.
    """
    return _scheduler


def get_job_status() -> dict[str, Any]:
    """
    Get current status of all scheduled jobs.

    Returns:
        Dict with job names, next run times, and state.
    """
    if _scheduler is None:
        return {"status": "not_running", "jobs": []}

    jobs = _scheduler.get_jobs()
    job_info = []

    for job in jobs:
        job_info.append(
            {
                "id": job.id,
                "name": job.name,
                "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
                "trigger": str(job.trigger),
            }
        )

    return {
        "status": "running",
        "job_count": len(jobs),
        "jobs": job_info,
    }