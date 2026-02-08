# Background Workers - Scheduled and triggered tasks
# Run via separate process or Render cron job configuration.
"""
Workers Package

Background jobs for AcadionAI School ERP system.

Jobs:
- quota_reset: Monthly AI quota reset (1st of month, midnight)
- key_rotation: Weekly encryption key rotation check
- usage_sync: Hourly Redis-to-database usage sync
- partition_maintenance: Monthly partition integrity verification
- report_generation: Daily AI report generation for schools

Usage:
    from app.workers.scheduler import start_scheduler, shutdown_scheduler

    # In lifespan startup:
    await start_scheduler()

    # In lifespan shutdown:
    await shutdown_scheduler()
"""

from __future__ import annotations

from app.workers.key_rotation import rotate_expired_keys
from app.workers.partition_maintenance import verify_partitions
from app.workers.quota_reset import reset_monthly_quotas
from app.workers.report_generation import generate_nightly_reports
from app.workers.scheduler import (
    get_job_status,
    get_scheduler,
    shutdown_scheduler,
    start_scheduler,
)
from app.workers.usage_sync import sync_usage_to_database

__all__ = [
    # Scheduler
    "start_scheduler",
    "shutdown_scheduler",
    "get_scheduler",
    "get_job_status",
    # Jobs
    "reset_monthly_quotas",
    "rotate_expired_keys",
    "sync_usage_to_database",
    "verify_partitions",
    "generate_nightly_reports",
]