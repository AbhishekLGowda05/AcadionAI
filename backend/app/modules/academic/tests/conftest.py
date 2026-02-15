"""
Academic module test fixtures.

Each test runs inside a transaction that is rolled back — the database
is never mutated between tests.
"""

from __future__ import annotations

# ======================================================================
# 0. Set env vars BEFORE any app imports
# ======================================================================
import os

os.environ["SUPABASE_URL"] = os.environ.get("SUPABASE_URL", "https://test.supabase.co")
os.environ["SUPABASE_ANON_KEY"] = os.environ.get("SUPABASE_ANON_KEY", "test-anon-key")
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
os.environ["SUPABASE_JWT_SECRET"] = os.environ.get("SUPABASE_JWT_SECRET", "super-secret-jwt-key-for-testing-only-12345")
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/test_db")
os.environ["REDIS_URL"] = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
os.environ["GEMINI_API_KEY"] = os.environ.get("GEMINI_API_KEY", "test-gemini-key")
os.environ["ENCRYPTION_KEY"] = os.environ.get("ENCRYPTION_KEY", "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI=")
os.environ["HMAC_SIGNING_SECRET"] = os.environ.get("HMAC_SIGNING_SECRET", "test-hmac-secret")
os.environ["ENVIRONMENT"] = "test"

# ======================================================================
# Imports
# ======================================================================
from typing import Any, AsyncGenerator

import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
)

from app.db.base import Base

from app.modules.core.models.school import School  # noqa: F401
from app.modules.core.models.academic_year import AcademicYear  # noqa: F401
from app.modules.academic.models.stream import Stream  # noqa: F401
from app.modules.academic.models.subjects import Subject  # noqa: F401
from app.modules.academic.models.stream_subjects import StreamSubject  # noqa: F401
from app.modules.academic.models.classes import Class  # noqa: F401
from app.modules.academic.models.class_subjects import ClassSubject  # noqa: F401
from app.modules.academic.models.class_periods import ClassPeriod  # noqa: F401

# ---------------------------------------------------------------------------
# Stub tables for FK targets whose models don't exist yet
# ---------------------------------------------------------------------------
# Class.class_teacher_id → teachers.teacher_id
# The Teacher module will be built later; for now register a minimal table
# so create_all() can resolve the FK.
from sqlalchemy import Column, Integer, String, Table

if "teachers" not in Base.metadata.tables:
    Table(
        "teachers",
        Base.metadata,
        Column("teacher_id", Integer, primary_key=True),
        Column("name", String(255), nullable=False, server_default="stub"),
    )

# ---------------------------------------------------------------------------
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/acadion_test",
)


# ======================================================================
# Session-scoped event loop
# ======================================================================

@pytest.fixture(scope="session")
def event_loop():
    import asyncio
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# ======================================================================
# One-time table creation
# ======================================================================

@pytest_asyncio.fixture(scope="session", autouse=True)
async def _create_tables():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        yield
    finally:
        await engine.dispose()


# ======================================================================
# DB session — SAVEPOINT-based rollback that survives repo commit()
# ======================================================================

@pytest_asyncio.fixture()
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Each test gets a session bound to a connection inside an outer
    transaction.  A SAVEPOINT is used so that when repository code
    calls ``session.commit()``, it only releases the savepoint (not
    the real transaction).  After each commit a NEW savepoint is
    started automatically, so teardown always has something to roll
    back to.
    """
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)

    async with engine.connect() as conn:
        # Outer transaction — rolled back at the end
        trans = await conn.begin()

        # Start a savepoint
        nested = await conn.begin_nested()

        session = AsyncSession(bind=conn, expire_on_commit=False)

        # KEY FIX: Every time a savepoint ends (commit or rollback),
        # immediately start a new one so the outer transaction is
        # never committed and teardown always works.
        @event.listens_for(session.sync_session, "after_transaction_end")
        def restart_savepoint(session_sync, transaction):
            if transaction.nested and not transaction._parent.nested:
                session_sync.begin_nested()

        yield session

        await session.close()

        if trans.is_active:
            await trans.rollback()

    await engine.dispose()


# ======================================================================
# Tenant fixtures
# ======================================================================

@pytest_asyncio.fixture()
async def school_a(db_session: AsyncSession) -> School:
    school = School(name="Test School Alpha", is_active=True)
    db_session.add(school)
    await db_session.flush()
    await db_session.refresh(school)
    return school


@pytest_asyncio.fixture()
async def school_b(db_session: AsyncSession) -> School:
    school = School(name="Test School Beta", is_active=True)
    db_session.add(school)
    await db_session.flush()
    await db_session.refresh(school)
    return school


@pytest_asyncio.fixture()
async def academic_year_a(db_session: AsyncSession, school_a: School) -> AcademicYear:
    import datetime as dt

    ay = AcademicYear(
        school_id=school_a.school_id,
        name="2025-26",
        start_date=dt.date(2025, 4, 1),
        end_date=dt.date(2026, 3, 31),
        is_active=True,  # FIX: was is_current which doesn't exist on the model
    )
    db_session.add(ay)
    await db_session.flush()
    await db_session.refresh(ay)
    return ay


# ======================================================================
# Factory helpers
# ======================================================================

@pytest_asyncio.fixture()
def make_stream(db_session: AsyncSession):
    async def _make(
        school_id: int,
        name: str = "Science",
        code: str = "SCI",
        description: str | None = None,
        is_active: bool = True,
        **kwargs: Any,
    ) -> Stream:
        stream = Stream(
            school_id=school_id, name=name, code=code,
            description=description, is_active=is_active, **kwargs,
        )
        db_session.add(stream)
        await db_session.flush()
        await db_session.refresh(stream)
        return stream
    return _make


@pytest_asyncio.fixture()
def make_subject(db_session: AsyncSession):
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
            school_id=school_id, name=name, short_code=short_code,
            category=category, is_compulsory=is_compulsory,
            is_active=is_active, **kwargs,
        )
        db_session.add(subject)
        await db_session.flush()
        await db_session.refresh(subject)
        return subject
    return _make


@pytest_asyncio.fixture()
def make_class(db_session: AsyncSession):
    async def _make(
        school_id: int,
        academic_year_id: int,
        grade_level: int = 10,
        section: str = "A",
        stream_id: int | None = None,
        max_students: int = 40,
        is_active: bool = True,
        **kwargs: Any,
    ) -> Class:
        cls = Class(
            school_id=school_id, academic_year_id=academic_year_id,
            grade_level=grade_level, section=section,
            stream_id=stream_id, max_students=max_students,
            is_active=is_active, **kwargs,
        )
        db_session.add(cls)
        await db_session.flush()
        await db_session.refresh(cls)
        return cls
    return _make



@pytest_asyncio.fixture()
def make_curriculum(db_session: AsyncSession):
    async def _make(
        school_id: int,
        academic_year_id: int,
        subject_id: int,
        grade_level: int = 10,
        curriculum_name: str = "Default Curriculum",
        structure_data: dict | None = None,
        is_active: bool = True,
        **kwargs: Any,
    ):
        from app.modules.academic.models.curriculum_structure import CurriculumStructure

        obj = CurriculumStructure(
            school_id=school_id,
            academic_year_id=academic_year_id,
            grade_level=grade_level,
            subject_id=subject_id,
            curriculum_name=curriculum_name,
            structure_data=structure_data or {"units": []},
            is_active=is_active,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj
    return _make


@pytest_asyncio.fixture()
def make_template(db_session: AsyncSession):
    async def _make(
        school_id: int,
        template_name: str = "Default Template",
        template_structure: dict | None = None,
        subject_id: int | None = None,
        is_active: bool = True,
        **kwargs: Any,
    ):
        from app.modules.academic.models.teaching_plan_templates import TeachingPlanTemplate

        obj = TeachingPlanTemplate(
            school_id=school_id,
            template_name=template_name,
            subject_id=subject_id,
            template_structure=template_structure or {"sections": []},
            is_active=is_active,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj
    return _make


@pytest_asyncio.fixture()
def make_teaching_plan(db_session: AsyncSession):
    async def _make(
        school_id: int,
        teacher_id: int,
        academic_year_id: int,
        subject_id: int,
        plan_title: str = "Default Plan",
        class_id: int | None = None,
        **kwargs: Any,
    ):
        from app.modules.academic.models.teaching_plans import TeachingPlan

        obj = TeachingPlan(
            school_id=school_id,
            teacher_id=teacher_id,
            academic_year_id=academic_year_id,
            subject_id=subject_id,
            plan_title=plan_title,
            class_id=class_id,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj
    return _make


@pytest_asyncio.fixture()
def make_teacher(db_session: AsyncSession):
    """Create a stub teacher row for FK satisfaction."""
    async def _make(name: str = "Test Teacher"):
        from sqlalchemy import text

        result = await db_session.execute(
            text("INSERT INTO teachers (name) VALUES (:name) RETURNING teacher_id"),
            {"name": name},
        )
        await db_session.flush()
        row = result.fetchone()
        return row[0]  # returns teacher_id
    return _make