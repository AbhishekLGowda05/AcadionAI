"""
Redis-to-Database Sync Worker

Runs every 15 minutes.

Responsibilities:
- Sync Redis AI usage counters to school_ai_quotas table (source of truth)
- Detect and resolve counter drift (Redis vs DB mismatch)
- Rebuild Redis cache for schools with missing keys
- Health check: Verify Redis and DB connectivity

This ensures Redis (speed layer) stays in sync with Postgres (source of truth).
If Redis loses data (restart, eviction), DB values are restored.
"""
