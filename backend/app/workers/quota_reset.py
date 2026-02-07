"""
Quota Reset Worker

Runs monthly (1st of each month, midnight UTC).

Responsibilities:
- Reset Redis counters: school:{id}:ai_used_month → 0 for all schools
- Archive previous month's usage to ai_usage_records (if not already synced)
- Update school_ai_quotas table with new billing period
- Log reset operation to audit trail

Safety:
- Idempotent: Safe to run multiple times (checks if already reset)
- Checks school is active before resetting
"""
