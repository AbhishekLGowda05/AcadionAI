"""
Academic module test fixtures.

Provides an isolated async PostgreSQL session for integration tests.
Each test runs inside a transaction that is ROLLED BACK — the database
is never mutated between tests.

Requirements:
    A test database must be running.  Set ``TEST_DATABASE_URL`` env var or
    fall back to the default local connection string.

Fixtures provided:
    - ``db_session`` — scoped async session (rolled back after each test)
    - ``school_a`` / ``school_b`` — two tenant schools for isolation tests
    - ``academic_year_a`` — academic year for school A
    - ``make_stream`` / ``make_subject`` / ``make_class`` — factory helpers
"""

from __future__ import annotations

import os
from typing import Any, AsyncGenerator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.db.base import Base

# ---------------------------------------------------------------------------
# Import ALL models so Base.metadata knows about every table.
# Without this, create_all() silently creates nothing.
# ---------------------------------------------------------------------------
from app.modules.core.models.school import School  # noqa: F401
from app.modules.core.models.academic_year import AcademicYear  # noqa: F401
from app.modules.academic.models.stream import Stream  # noqa: F401
from app.modules.academic.models.subjects import Subject  # noqa: F401
from app.modules.academic.models.stream_subjects import StreamSubject  # noqa: F401
from app.modules.academic.models.classes import Class  # noqa: F401
from app.modules.academic.models.class_subjects import ClassSubject  # noqa: F401
from app.modules.academic.models.class_periods import ClassPeriod  # noqa: F401

# ---------------------------------------------------------------------------
# Test database URL — override with TEST_DATABASE_URL env var
# ---------------------------------------------------------------------------
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/acadion_test",
)


# ======================================================================
# Engine & Session (module-scoped — created once per test module)
# ======================================================================

@pytest_asyncio.fixture(scope="module")
async def engine():
    """Create the async engine and all tables, tear down after the module."""
    _engine = create_async_engine(TEST_DATABASE_URL, echo=False)

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield _engine

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await _engine.dispose()


@pytest_asyncio.fixture()
async def db_session(engine) -> AsyncGenerator[AsyncSession, None]:
    """
    Yield a transactional session that is ROLLED BACK after each test.

    This means every test starts with a clean slate — no cross-test pollution.
    """
    async with engine.connect() as conn:
        txn = await conn.begin()
        session_factory = async_sessionmaker(
            bind=conn,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        async with session_factory() as session:
            yield session

        await txn.rollback()


# ======================================================================
# Tenant fixtures — two schools for isolation testing
# ======================================================================

@pytest_asyncio.fixture()
async def school_a(db_session: AsyncSession) -> School:
    """School A — primary test tenant."""
    school = School(
        name="Test School Alpha",
        is_active=True,
    )
    db_session.add(school)
    await db_session.flush()
    await db_session.refresh(school)
    return school


@pytest_asyncio.fixture()
async def school_b(db_session: AsyncSession) -> School:
    """School B — secondary tenant for isolation tests."""
    school = School(
        name="Test School Beta",
        is_active=True,
    )
    db_session.add(school)
    await db_session.flush()
    await db_session.refresh(school)
    return school


@pytest_asyncio.fixture()
async def academic_year_a(db_session: AsyncSession, school_a: School) -> AcademicYear:
    """Academic year for School A."""
    import datetime as dt

    ay = AcademicYear(
        school_id=school_a.id,
        name="2025-26",
        start_date=dt.date(2025, 4, 1),
        end_date=dt.date(2026, 3, 31),
        is_current=True,
    )
    db_session.add(ay)
    await db_session.flush()
    await db_session.refresh(ay)
    return ay


# ======================================================================
# Factory helpers — create entities with sensible defaults
# ======================================================================

@pytest_asyncio.fixture()
def make_stream(db_session: AsyncSession):
    """
    Factory fixture to create streams with defaults.

    Usage::

        stream = await make_stream(school_id=school_a.id, code="SCI")
    """

    async def _make(
        school_id: int,
        name: str = "Science",
        code: str = "SCI",
        description: str | None = None,
        is_active: bool = True,
        **kwargs: Any,
    ) -> Stream:
        stream = Stream(
            school_id=school_id,
            name=name,
            code=code,
            description=description,
            is_active=is_active,
            **kwargs,
        )
        db_session.add(stream)
        await db_session.flush()
        await db_session.refresh(stream)
        return stream

    return _make


@pytest_asyncio.fixture()
def make_subject(db_session: AsyncSession):
    """
    Factory fixture to create subjects with defaults.

    Usage::

        subject = await make_subject(school_id=school_a.id, short_code="MATH")
    """

    async def _make(
        school_id: int,
        name: str = "Mathematics",
        short_code: str = "MATH",
        category: str = "core",
        is_compulsory: bool = True,
        is_active: bool = True,
        **kwargs: Any,
    ) -> Subject:
        subject = Subject(
            school_id=school_id,
            name=name,
            short_code=short_code,
            category=category,
            is_compulsory=is_compulsory,
            is_active=is_active,
            **kwargs,
        )
        db_session.add(subject)
        await db_session.flush()
        await db_session.refresh(subject)
        return subject

    return _make


@pytest_asyncio.fixture()
def make_class(db_session: AsyncSession):
    """
    Factory fixture to create classes with defaults.

    Usage::

        cls = await make_class(school_id=school_a.id, academic_year_id=ay.id)
    """

    async def _make(
        school_id: int,
        academic_year_id: int,
        grade_level: int = 10,
        section: str = "A",
        stream_id: int | None = None,
        max_strength: int = 40,
        is_active: bool = True,
        **kwargs: Any,
    ) -> Class:
        cls = Class(
            school_id=school_id,
            academic_year_id=academic_year_id,
            grade_level=grade_level,
            section=section,
            stream_id=stream_id,
            max_strength=max_strength,
            is_active=is_active,
            **kwargs,
        )
        db_session.add(cls)
        await db_session.flush()
        await db_session.refresh(cls)
        return cls

    return _make