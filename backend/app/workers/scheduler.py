"""
Worker Scheduler

Entry point for background job scheduling.

Uses APScheduler or simple cron-based triggers:
- Quota reset job: Monthly (1st of each month, midnight UTC)
- Key rotation check: Weekly
- Redis-to-DB sync: Every 15 minutes
- AI report generation: Nightly (configurable per school)
- Partition maintenance: Monthly (create next month's partitions)
- Stale cache cleanup: Daily

Each job:
1. Checks module enablement before running for a school
2. Checks quota availability before consuming AI credits
3. Logs execution to audit trail
4. Handles errors gracefully (skip school, continue to next)
"""
