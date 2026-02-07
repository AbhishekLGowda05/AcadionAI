"""
Database Access Layer

Manages:
- Async connection pool to Supabase PostgreSQL
- Session factory for transactional database access
- ORM base class with multi-tenancy, timestamp, and soft-delete mixins

Quick imports::

    from app.db import Base, SchoolIsolatedMixin, TimestampMixin, SoftDeleteMixin
    from app.db import get_db, init_db, close_db
"""

from app.db.base import Base, SchoolIsolatedMixin, SoftDeleteMixin, TimestampMixin
from app.db.session import close_db, get_db, init_db

__all__ = [
    # Base & mixins
    "Base",
    "SchoolIsolatedMixin",
    "TimestampMixin",
    "SoftDeleteMixin",
    # Session lifecycle
    "init_db",
    "close_db",
    "get_db",
]
