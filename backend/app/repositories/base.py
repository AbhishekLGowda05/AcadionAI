"""
Base Repository

Abstract base class for all repositories providing:
- Common CRUD operations (get_by_id, get_all, create, update, soft_delete)
- Automatic school_id filtering on all queries
- Pagination helpers
- Prepared statement usage (SQL injection prevention)
- EXPLAIN ANALYZE wrapper for query performance debugging

All subclasses inherit school_id scoping — no query can accidentally leak cross-school data.
"""
