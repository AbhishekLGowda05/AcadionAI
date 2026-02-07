"""
Database Session Dependency

Re-exported from ``app.db.session`` for cleaner imports in route files.

Usage::

    from app.dependencies.database import get_db

    @router.get("/students")
    async def list_students(db: AsyncSession = Depends(get_db)):
        ...
"""

from app.db.session import get_db

__all__ = ["get_db"]
