"""
Audit Log Repository

Queries for:
- Audit log insertion (partitioned table)
- Audit log search (by school, user, action, date range)
- Compliance report generation queries

Uses partitioned table (by month) for performance at scale.
"""
