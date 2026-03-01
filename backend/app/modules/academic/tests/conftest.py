"""
Academic module test fixtures.

Each test runs inside a transaction that is rolled back — the database
is never mutated between tests.
"""

from __future__ import annotations

# ======================================================================
# 0. Load .env.test and set env vars BEFORE any app imports
# ======================================================================
import os
import datetime as dt
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

_env_test = Path(__file__).resolve().parents[5] / ".env.test"
if _env_test.exists():
    load_dotenv(_env_test, override=False)

os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
os.environ.setdefault("SUPABASE_JWT_SECRET", "super-secret-jwt-key-for-testing-only-12345")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/test_db")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")
os.environ.setdefault("ENCRYPTION_KEY", "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI=")
os.environ.setdefault("HMAC_SIGNING_SECRET", "test-hmac-secret")
os.environ["ENVIRONMENT"] = "test"

# ======================================================================
# Imports
# ======================================================================
from typing import Any, AsyncGenerator

import pytest
import pytest_asyncio
from sqlalchemy import Column, Integer, String, Table, event, text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
)

from app.db.base import Base

# --- Core models ---
from app.modules.core.models.school import School  # noqa: F401
from app.modules.core.models.academic_year import AcademicYear  # noqa: F401

# --- Academic models (ALL of them) ---
from app.modules.academic.models.stream import Stream  # noqa: F401
from app.modules.academic.models.subjects import Subject  # noqa: F401
from app.modules.academic.models.stream_subjects import StreamSubject  # noqa: F401
from app.modules.academic.models.classes import Class  # noqa: F401
from app.modules.academic.models.class_subjects import ClassSubject  # noqa: F401
from app.modules.academic.models.class_periods import ClassPeriod  # noqa: F401
from app.modules.academic.models.curriculum_structure import CurriculumStructure  # noqa: F401
from app.modules.academic.models.teaching_plan_templates import TeachingPlanTemplate  # noqa: F401
from app.modules.academic.models.teaching_plans import TeachingPlan  # noqa: F401
from app.modules.academic.models.syllabus_coverage import SyllabusCoverage  # noqa: F401
from app.modules.academic.models.exam_types import ExamType  # noqa: F401
from app.modules.academic.models.exams import Exam  # noqa: F401
from app.modules.academic.models.exam_class_mapping import ExamClassMapping  # noqa: F401
from app.modules.academic.models.marks import Mark  # noqa: F401
from app.modules.academic.models.grading_scales import GradingScale  # noqa: F401
from app.modules.academic.models.grade_definitions import GradeDefinition  # noqa: F401
from app.modules.academic.models.objective_exams import (
    QuestionBank,
    ObjectiveExam,
    ObjectiveExamQuestion,
    StudentObjectiveAnswer,
    ObjectiveExamResult,
)  # noqa: F401
from app.modules.academic.models.assessments_reports import (
    BaselineAssessment,
    BaselineAssessmentScore,
    CoScholasticArea,
    CoScholasticGrade,
    ReportCardTemplate,
    StudentReportCard,
)

# ---------------------------------------------------------------------------
# Stub tables for FK targets whose models don't exist yet
# ---------------------------------------------------------------------------

if "teachers" not in Base.metadata.tables:
    Table(
        "teachers",
        Base.metadata,
        Column("teacher_id", Integer, primary_key=True, autoincrement=True),
        Column("school_id", Integer, nullable=False),
    )

if "students" not in Base.metadata.tables:
    Table(
        "students",
        Base.metadata,
        Column("student_id", Integer, primary_key=True, autoincrement=True),
        Column("school_id", Integer, nullable=False),
    )

# ---------------------------------------------------------------------------
# Resolve test database URL: explicit TEST_DATABASE_URL > DATABASE_URL from
# .env.test (loaded above) > fail fast.
# ---------------------------------------------------------------------------
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    _db_url = os.environ.get("DATABASE_URL", "")
    if _db_url:
        if not _db_url.startswith("postgresql+asyncpg://"):
            _db_url = _db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        TEST_DATABASE_URL = _db_url

if not TEST_DATABASE_URL:
    raise RuntimeError(
        "TEST_DATABASE_URL is not set and DATABASE_URL is not available. "
        "Ensure .env.test exists with a valid DATABASE_URL, or export TEST_DATABASE_URL."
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
# DB session — SAVEPOINT-based rollback
# ======================================================================

@pytest_asyncio.fixture()
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)

    async with engine.connect() as conn:
        trans = await conn.begin()
        await conn.begin_nested()

        session = AsyncSession(bind=conn, expire_on_commit=False)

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
    ay = AcademicYear(

        school_id=school_a.school_id,
        name="2025-26",
        start_date=dt.date(2025, 4, 1),
        end_date=dt.date(2026, 3, 31),
        is_active=True,
    )
    db_session.add(ay)
    await db_session.flush()
    await db_session.refresh(ay)
    return ay


@pytest_asyncio.fixture()
async def academic_year_b(db_session: AsyncSession, school_b: School) -> AcademicYear:
    ay = AcademicYear(
        school_id=school_b.school_id,
        name="2025-26",
        start_date=dt.date(2025, 4, 1),
        end_date=dt.date(2026, 3, 31),
        is_active=True,
    )
    db_session.add(ay)
    await db_session.flush()
    await db_session.refresh(ay)
    return ay


# ======================================================================
# Stub record factories
# ======================================================================
# ...existing code...

@pytest_asyncio.fixture()
def make_teacher(db_session: AsyncSession, school_a: School):
    _counter = 0

    async def _make(school_id: int | None = None, **kwargs) -> int:
        nonlocal _counter
        _counter += 1
        # Use school_a by default if not provided
        if school_id is None:
            school_id = school_a.school_id
        
        from uuid import uuid4
        user_id = str(uuid4())
        # 1. Create auth.users entry
        await db_session.execute(
            text(
                "INSERT INTO auth.users (id, email, role, aud, is_sso_user, is_anonymous) "
                "VALUES (:id, :email, 'authenticated', 'authenticated', false, false)"
            ),
            {"id": user_id, "email": f"teacher_{_counter}_{school_id}@test.com"},
        )
        # 2. Create profiles entry
        await db_session.execute(
            text(
                "INSERT INTO profiles (user_id, school_id, first_name) "
                "VALUES (:user_id, :school_id, :first_name)"
            ),
            {"user_id": user_id, "school_id": school_id, "first_name": f"Teacher{_counter}"},
        )
        # 3. Create teacher
        result = await db_session.execute(
            text(
                "INSERT INTO teachers (user_id, school_id) "
                "VALUES (:user_id, :school_id) RETURNING teacher_id"
            ),
            {"user_id": user_id, "school_id": school_id},
        )
        await db_session.flush()
        row = result.fetchone()
        return row[0]

    return _make


@pytest_asyncio.fixture()
def make_student(db_session: AsyncSession):
    _counter = 0

    async def _make(school_id: int, **kwargs) -> int:
        nonlocal _counter
        _counter += 1
        from uuid import uuid4
        user_id = str(uuid4())
        # 1. Create auth.users entry
        await db_session.execute(
            text(
                "INSERT INTO auth.users (id, email, role, aud, is_sso_user, is_anonymous) "
                "VALUES (:id, :email, 'authenticated', 'authenticated', false, false)"
            ),
            {"id": user_id, "email": f"student_{_counter}_{school_id}@test.com"},
        )
        # 2. Create profiles entry (students.user_id → profiles.user_id)
        await db_session.execute(
            text(
                "INSERT INTO profiles (user_id, school_id, first_name) "
                "VALUES (:user_id, :school_id, :first_name)"
            ),
            {"user_id": user_id, "school_id": school_id, "first_name": f"Student{_counter}"},
        )
        # 3. Create student
        result = await db_session.execute(
            text(
                "INSERT INTO students (user_id, school_id) "
                "VALUES (:user_id, :school_id) RETURNING student_id"
            ),
            {"user_id": user_id, "school_id": school_id},
        )
        await db_session.flush()
        row = result.fetchone()
        return row[0]

    return _make

# ...existing code...

# ======================================================================
# Phase 1 factories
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
def make_stream_subject(db_session: AsyncSession):
    async def _make(
        stream_id: int,
        subject_id: int,
        school_id: int,
        is_mandatory: bool = True,
        **kwargs: Any,
    ) -> StreamSubject:
        ss = StreamSubject(
            stream_id=stream_id,
            subject_id=subject_id,
            school_id=school_id,
            is_mandatory=is_mandatory,
            **kwargs,
        )
        db_session.add(ss)
        await db_session.flush()
        await db_session.refresh(ss)
        return ss

    return _make


# ======================================================================
# Phase 2 factories
# ======================================================================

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
            school_id=school_id,
            academic_year_id=academic_year_id,
            grade_level=grade_level,
            section=section,
            stream_id=stream_id,
            max_students=max_students,
            is_active=is_active,
            **kwargs,
        )
        db_session.add(cls)
        await db_session.flush()
        await db_session.refresh(cls)
        return cls

    return _make


@pytest_asyncio.fixture()
def make_class_subject(db_session: AsyncSession):
    async def _make(
        class_id: int,
        subject_id: int,
        school_id: int,
        **kwargs: Any,
    ) -> ClassSubject:
        cs = ClassSubject(
            class_id=class_id,
            subject_id=subject_id,
            school_id=school_id,
            **kwargs,
        )
        db_session.add(cs)
        await db_session.flush()
        await db_session.refresh(cs)
        return cs

    return _make


@pytest_asyncio.fixture()
def make_class_period(db_session: AsyncSession):
    async def _make(
        class_id: int,
        school_id: int,
        day_of_week: int = 1,
        period_number: int = 1,
        start_time: dt.time | None = None,
        end_time: dt.time | None = None,
        subject_id: int | None = None,
        teacher_id: int | None = None,
        **kwargs: Any,
    ) -> ClassPeriod:
        cp = ClassPeriod(
            class_id=class_id,
            school_id=school_id,
            day_of_week=day_of_week,
            period_number=period_number,
            start_time=start_time or dt.time(9, 0),
            end_time=end_time or dt.time(9, 45),
            subject_id=subject_id,
            teacher_id=teacher_id,
            **kwargs,
        )
        db_session.add(cp)
        await db_session.flush()
        await db_session.refresh(cp)
        return cp

    return _make


# ======================================================================
# Phase 3 factories — Curriculum & Teaching
# ======================================================================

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
    ) -> CurriculumStructure:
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
    ) -> TeachingPlanTemplate:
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
    ) -> TeachingPlan:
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
def make_syllabus_coverage(db_session: AsyncSession):
    async def _make(
        school_id: int,
        curriculum_id: int,
        class_id: int,
        teacher_id: int,
        unit_number: int = 1,
        chapter_number: int = 1,
        topic_name: str = "Test Topic",
        status: str = "not_started",
        **kwargs: Any,
    ) -> SyllabusCoverage:
        obj = SyllabusCoverage(
            school_id=school_id,
            curriculum_id=curriculum_id,
            class_id=class_id,
            teacher_id=teacher_id,
            unit_number=unit_number,
            chapter_number=chapter_number,
            topic_name=topic_name,
            status=status,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


# ======================================================================
# Phase 4 factories — Exams & Grading
# ======================================================================

@pytest_asyncio.fixture()
def make_exam_type(db_session: AsyncSession):
    _counter = 0

    async def _make(
        school_id: int,
        type_name: str = "Unit Test",
        code: str | None = None,
        **kwargs: Any,
    ) -> ExamType:
        nonlocal _counter
        _counter += 1
        if code is None:
            code = f"ET{_counter}"
        obj = ExamType(
            school_id=school_id,
            type_name=type_name,
            code=code,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


@pytest_asyncio.fixture()
def make_exam(db_session: AsyncSession):
    async def _make(
        school_id: int,
        academic_year_id: int,
        exam_type_id: int,
        exam_name: str = "Mid-term Exam",
        start_date: dt.date | None = None,
        end_date: dt.date | None = None,
        **kwargs: Any,
    ) -> Exam:
        obj = Exam(
            school_id=school_id,
            academic_year_id=academic_year_id,
            exam_type_id=exam_type_id,
            exam_name=exam_name,
            start_date=start_date or dt.date(2025, 9, 1),
            end_date=end_date or dt.date(2025, 9, 15),
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


@pytest_asyncio.fixture()
def make_exam_class_mapping(db_session: AsyncSession):
    async def _make(
        exam_id: int,
        class_id: int,
        **kwargs: Any,
    ) -> ExamClassMapping:
        obj = ExamClassMapping(
            exam_id=exam_id,
            class_id=class_id,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


@pytest_asyncio.fixture()
def make_mark(db_session: AsyncSession):
    async def _make(
        school_id: int,
        student_id: int,
        exam_id: int,
        subject_id: int,
        marks_obtained: float = 85.0,
        max_marks: float = 100.0,
        **kwargs: Any,
    ) -> Mark:
        obj = Mark(
            school_id=school_id,
            student_id=student_id,
            exam_id=exam_id,
            subject_id=subject_id,
            marks_obtained=marks_obtained,
            max_marks=max_marks,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


@pytest_asyncio.fixture()
def make_grading_scale(db_session: AsyncSession):
    async def _make(
        school_id: int,
        name: str = "CBSE Scale",
        academic_year_id: int | None = None,
        is_active: bool = True,
        **kwargs: Any,
    ) -> GradingScale:
        obj = GradingScale(
            school_id=school_id,
            name=name,
            academic_year_id=academic_year_id,
            is_active=is_active,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


@pytest_asyncio.fixture()
def make_grade_definition(db_session: AsyncSession):
    async def _make(
        school_id: int,
        grade_name: str = "A+",
        min_percentage: float = 90.0,
        max_percentage: float = 100.0,
        grade_point: float = 10.0,
        academic_year_id: int | None = None,
        **kwargs: Any,
    ) -> GradeDefinition:
        obj = GradeDefinition(
            school_id=school_id,
            grade_name=grade_name,
            min_percentage=min_percentage,
            max_percentage=max_percentage,
            grade_point=grade_point,
            academic_year_id=academic_year_id,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


# ======================================================================
# Phase 5 factories — Objective Exams
# ======================================================================

@pytest_asyncio.fixture()
def make_question(db_session: AsyncSession):
    async def _make(
        school_id: int,
        subject_id: int,
        question_text: str = "What is 2+2?",
        question_type: str = "mcq",
        complexity_level: str = "easy",
        topic_tags: list[str] | None = None,
        **kwargs: Any,
    ) -> QuestionBank:
        obj = QuestionBank(
            school_id=school_id,
            subject_id=subject_id,
            question_text=question_text,
            question_type=question_type,
            complexity_level=complexity_level,
            topic_tags=topic_tags,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


@pytest_asyncio.fixture()
def make_objective_exam(db_session: AsyncSession, make_subject, make_class, academic_year_a):
    async def _make(
        school_id: int,
        title: str = "Quiz 1",
        exam_key: str | None = None,
        academic_year_id: int | None = None,
        subject_id: int | None = None,
        class_id: int | None = None,
        exam_date: Any | None = None,
        **kwargs: Any,
    ) -> ObjectiveExam:
        if subject_id is None:
            sub = await make_subject(school_id=school_id, name=f"Sub-{uuid4().hex[:6]}", short_code=f"S{uuid4().hex[:4]}")
            subject_id = sub.subject_id
        if class_id is None:
            cls_ = await make_class(school_id=school_id, academic_year_id=academic_year_a.id, section=f"X{uuid4().hex[:2]}")
            class_id = cls_.class_id
        if exam_date is None:
            exam_date = dt.date.today()
        obj = ObjectiveExam(
            school_id=school_id,
            title=title,
            exam_key=exam_key or f"EK-{uuid4().hex[:8]}",
            academic_year_id=academic_year_id,
            subject_id=subject_id,
            class_id=class_id,
            exam_date=exam_date,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


# ======================================================================
# Phase 6 factories — Assessments & Reports
# ======================================================================

@pytest_asyncio.fixture()
def make_baseline_assessment(db_session: AsyncSession):
    async def _make(
        school_id: int,
        academic_year_id: int,
        name: str = "Baseline Test",
        grade_level: int = 10,
        subject_id: int | None = None,
        **kwargs: Any,
    ) -> BaselineAssessment:
        obj = BaselineAssessment(
            school_id=school_id,
            academic_year_id=academic_year_id,
            name=name,
            grade_level=grade_level,
            subject_id=subject_id,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


@pytest_asyncio.fixture()
def make_co_scholastic_area(db_session: AsyncSession):
    async def _make(
        school_id: int,
        academic_year_id: int,
        area_name: str = "Art & Craft",
        area_type: str = "activity",
        display_order: int = 1,
        is_active: bool = True,
        **kwargs: Any,
    ) -> CoScholasticArea:
        obj = CoScholasticArea(
            school_id=school_id,
            academic_year_id=academic_year_id,
            area_name=area_name,
            area_type=area_type,
            display_order=display_order,
            is_active=is_active,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make


@pytest_asyncio.fixture()
def make_report_card_template(db_session: AsyncSession):
    async def _make(
        school_id: int,
        name: str = "Default RC Template",
        template_data: dict | None = None,
        is_default: bool = False,
        is_active: bool = True,
        **kwargs: Any,
    ) -> ReportCardTemplate:
        obj = ReportCardTemplate(
            school_id=school_id,
            name=name,
            layout_config=template_data or {"sections": []},
            is_default=is_default,
            is_active=is_active,
            **kwargs,
        )
        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)
        return obj

    return _make

@pytest_asyncio.fixture()
def make_student_report_card(db_session: AsyncSession):

    async def _make(
        school_id: int,
        student_id: int,
        class_id: int,
        academic_year_id: int,
        exam_id: int,
        total_marks_obtained: float = 450,
        total_max_marks: float = 500,
        **kwargs
    ):

        obj = StudentReportCard(
            school_id=school_id,
            student_id=student_id,
            class_id=class_id,
            academic_year_id=academic_year_id,
            exam_id=exam_id,
            total_marks_obtained=total_marks_obtained,   # ✅ FIX
            total_max_marks=total_max_marks,             # ✅ FIX
            **kwargs
        )

        db_session.add(obj)
        await db_session.flush()
        await db_session.refresh(obj)

        return obj

    return _make
