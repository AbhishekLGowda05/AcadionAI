"""
Database session factory — standalone, no FastAPI dependency.

Creates an async SQLAlchemy engine + session directly from DATABASE_URL.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker


def create_session_factory(database_url: str) -> sessionmaker:
    """
    Build an async session factory from a DATABASE_URL.

    Usage::

        SessionFactory = create_session_factory(database_url)
        async with SessionFactory() as session:
            ...
    """
    engine = create_async_engine(
        database_url,
        echo=False,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        pool_recycle=300,
    )
    return sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
