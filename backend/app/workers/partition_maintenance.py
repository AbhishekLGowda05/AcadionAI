"""
Partition Maintenance Worker

Runs monthly (25th of each month — 5 days before month end).

Responsibilities:
- Create next month's partitions for partitioned tables:
  - ai_usage_records_YYYY_MM
  - audit_logs_YYYY_MM
  - student_attendance_YYYY_MM
- Verify partition integrity (no gaps)
- Optionally detach old partitions (archival, configurable retention)

Uses raw SQL via SQLAlchemy connection (DDL not ORM-compatible).
"""
