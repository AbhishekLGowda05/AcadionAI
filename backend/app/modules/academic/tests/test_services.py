"""
Service tests for academic module.

Tests:
    1. Cross-entity validation (stream belongs to school before class creation)
    2. Not-found error propagation
    3. Duplicate error propagation from repository
    4. Transaction safety — failed service calls don't commit partial data
    5. Stream-Subject / Class-Subject cross-school protection

Requires a running test PostgreSQL database.
Run: ``pytest app/modules/academic/tests/test_services.py -v``
"""

from __future__ import annotations

import datetime as dt
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.modules.academic.services import (
    ClassPeriodService,
    ClassService,
    ClassSubjectService,
    StreamService,
    StreamSubjectService,
    SubjectService,
    CurriculumStructureService,
    TeachingPlanTemplateService,
    TeachingPlanService,
    SyllabusCoverageService,
    ExamTypeService,
    ExamService,
    ExamClassMappingService,
    MarkService,
    GradingScaleService,
    GradeDefinitionService,
    QuestionBankService,
    ObjectiveExamService,
    StudentObjectiveAnswerService,
    ObjectiveExamResultService,
    BaselineAssessmentService,
    BaselineAssessmentScoreService,
    CoScholasticAreaService,
    CoScholasticGradeService,
    ReportCardTemplateService,
    StudentReportCardService,
)
from app.modules.core.models.academic_year import AcademicYear
from app.modules.core.models.school import School

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
# ======================================================================
# 1. StreamService
# ======================================================================


class TestStreamService:
    """Tests for StreamService business logic."""

    @pytest.mark.asyncio
    async def test_create_and_get_stream(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StreamService(db_session)
        stream = await svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )
        assert stream.code == "SCI"

        fetched = await svc.get_stream(stream.id, school_a.school_id)
        assert fetched.id == stream.id

    @pytest.mark.asyncio
    async def test_get_stream_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StreamService(db_session)
        with pytest.raises(ResourceNotFoundError) as exc_info:
            await svc.get_stream(999999, school_a.school_id)
        assert "Stream" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_update_stream(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StreamService(db_session)
        stream = await svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )
        updated = await svc.update_stream(
            stream.id, school_a.school_id, {"name": "Science (Updated)"},
        )
        assert updated.name == "Science (Updated)"

    @pytest.mark.asyncio
    async def test_update_stream_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StreamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.update_stream(
                999999, school_a.school_id, {"name": "Ghost"},
            )

    @pytest.mark.asyncio
    async def test_update_stream_empty_updates_returns_existing(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StreamService(db_session)
        stream = await svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )
        # All None values → no actual update
        result = await svc.update_stream(
            stream.id, school_a.school_id, {"name": None},
        )
        assert result.name == "Science"

    @pytest.mark.asyncio
    async def test_delete_stream(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StreamService(db_session)
        stream = await svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )
        await svc.delete_stream(stream.id, school_a.school_id)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_stream(stream.id, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_stream_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StreamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_stream(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_create_duplicate_stream_raises(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StreamService(db_session)
        await svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )
        with pytest.raises(DuplicateResourceError):
            await svc.create_stream(
                school_a.school_id, {"name": "Science 2", "code": "SCI"},
            )

    # -- Tenant isolation at service level --

    @pytest.mark.asyncio
    async def test_get_stream_wrong_school(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        svc = StreamService(db_session)
        stream = await svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.get_stream(stream.id, school_b.school_id)


# ======================================================================
# 2. SubjectService
# ======================================================================


class TestSubjectService:
    """Tests for SubjectService business logic."""

    @pytest.mark.asyncio
    async def test_create_and_get_subject(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = SubjectService(db_session)
        subject = await svc.create_subject(
            school_a.school_id,
            {"name": "Mathematics", "short_code": "MATH", "category": "core"},
        )
        assert subject.short_code == "MATH"
        fetched = await svc.get_subject(subject.subject_id, school_a.school_id)
        assert fetched.subject_id == subject.subject_id

    @pytest.mark.asyncio
    async def test_get_subject_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = SubjectService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_subject(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_subject_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = SubjectService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_subject(999999, school_a.school_id)


# ======================================================================
# 3. StreamSubjectService
# ======================================================================


class TestStreamSubjectService:
    """Tests for StreamSubjectService cross-entity validation."""

    @pytest.mark.asyncio
    async def test_create_mapping_validates_stream_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        """Cannot link a subject to a stream from another school."""
        stream_svc = StreamService(db_session)
        subject_svc = SubjectService(db_session)
        ss_svc = StreamSubjectService(db_session)

        stream_a = await stream_svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )
        subject_b = await subject_svc.create_subject(
            school_b.school_id,
            {"name": "Physics", "short_code": "PHY", "category": "core"},
        )

        # Subject belongs to School B, stream to School A → should fail
        with pytest.raises(ResourceNotFoundError) as exc_info:
            await ss_svc.create_mapping(
                school_a.school_id,
                {"stream_id": stream_a.id, "subject_id": subject_b.subject_id},
            )
        assert "Subject" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_create_mapping_validates_subject_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        """Cannot link a stream to a subject from another school."""
        stream_svc = StreamService(db_session)
        subject_svc = SubjectService(db_session)
        ss_svc = StreamSubjectService(db_session)

        stream_b = await stream_svc.create_stream(
            school_b.school_id, {"name": "Commerce", "code": "COM"},
        )
        subject_a = await subject_svc.create_subject(
            school_a.school_id,
            {"name": "Math", "short_code": "MATH", "category": "core"},
        )

        # Stream belongs to School B → should fail when school_a is the tenant
        with pytest.raises(ResourceNotFoundError) as exc_info:
            await ss_svc.create_mapping(
                school_a.school_id,
                {"stream_id": stream_b.id, "subject_id": subject_a.subject_id},
            )
        assert "Stream" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_create_and_list_mapping(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        stream_svc = StreamService(db_session)
        subject_svc = SubjectService(db_session)
        ss_svc = StreamSubjectService(db_session)

        stream = await stream_svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )
        sub1 = await subject_svc.create_subject(
            school_a.school_id,
            {"name": "Physics", "short_code": "PHY", "category": "core"},
        )
        sub2 = await subject_svc.create_subject(
            school_a.school_id,
            {"name": "Chemistry", "short_code": "CHE", "category": "core"},
        )

        await ss_svc.create_mapping(
            school_a.school_id,
            {"stream_id": stream.id, "subject_id": sub1.subject_id},
        )
        await ss_svc.create_mapping(
            school_a.school_id,
            {"stream_id": stream.id, "subject_id": sub2.subject_id},
        )

        mappings = await ss_svc.list_by_stream(stream.id, school_a.school_id)
        assert len(mappings) == 2

    @pytest.mark.asyncio
    async def test_delete_mapping_validates_stream_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        stream_svc = StreamService(db_session)
        subject_svc = SubjectService(db_session)
        ss_svc = StreamSubjectService(db_session)

        stream_a = await stream_svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )
        subject_a = await subject_svc.create_subject(
            school_a.school_id,
            {"name": "Physics", "short_code": "PHY", "category": "core"},
        )
        await ss_svc.create_mapping(
            school_a.school_id,
            {"stream_id": stream_a.id, "subject_id": subject_a.subject_id},
        )

        # School B tries to delete School A's mapping
        with pytest.raises(ResourceNotFoundError):
            await ss_svc.delete_mapping(
                stream_a.id, subject_a.subject_id, school_b.school_id,
            )

    @pytest.mark.asyncio
    async def test_list_by_stream_validates_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        stream_svc = StreamService(db_session)
        ss_svc = StreamSubjectService(db_session)

        stream_a = await stream_svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )

        with pytest.raises(ResourceNotFoundError):
            await ss_svc.list_by_stream(stream_a.id, school_b.school_id)


# ======================================================================
# 4. ClassService
# ======================================================================


class TestClassService:
    """Tests for ClassService business logic."""

    @pytest.mark.asyncio
    async def test_create_class(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = ClassService(db_session)
        cls = await svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10,
                "section": "A",
                "max_students": 40,
            },
        )
        assert cls.class_id is not None
        assert cls.grade_level == 10

    @pytest.mark.asyncio
    async def test_create_class_validates_stream_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        """Cannot create class with a stream from another school."""
        stream_svc = StreamService(db_session)
        stream_b = await stream_svc.create_stream(
            school_b.school_id, {"name": "Commerce", "code": "COM"},
        )

        svc = ClassService(db_session)
        with pytest.raises(ResourceNotFoundError) as exc_info:
            await svc.create_class(
                school_a.school_id,
                {
                    "academic_year_id": academic_year_a.id,
                    "grade_level": 11,
                    "section": "A",
                    "stream_id": stream_b.id,
                },
            )
        assert "Stream" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_get_class_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ClassService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_class(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_update_class_validates_stream_change(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        """Changing stream_id to one from another school → fails."""
        class_svc = ClassService(db_session)
        stream_svc = StreamService(db_session)

        stream_b = await stream_svc.create_stream(
            school_b.school_id, {"name": "Commerce", "code": "COM"},
        )
        cls = await class_svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10,
                "section": "A",
            },
        )

        with pytest.raises(ResourceNotFoundError):
            await class_svc.update_class(
                cls.class_id, school_a.school_id,
                {"stream_id": stream_b.id},
            )


# ======================================================================
# 5. ClassSubjectService
# ======================================================================


class TestClassSubjectService:
    """Tests for ClassSubjectService cross-entity validation."""

    @pytest.mark.asyncio
    async def test_create_class_subject_validates_class_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        """Cannot assign a subject to a class from another school."""
        class_svc = ClassService(db_session)
        subject_svc = SubjectService(db_session)
        cs_svc = ClassSubjectService(db_session)

        cls_a = await class_svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10,
                "section": "A",
            },
        )
        subject_b = await subject_svc.create_subject(
            school_b.school_id,
            {"name": "History", "short_code": "HIS", "category": "core"},
        )

        # Subject from School B → should fail
        with pytest.raises(ResourceNotFoundError) as exc_info:
            await cs_svc.create_class_subject(
                school_a.school_id,
                {"class_id": cls_a.class_id, "subject_id": subject_b.subject_id},
            )
        assert "Subject" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_create_class_subject_validates_subject_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        """Cannot assign class from another school."""
        class_svc = ClassService(db_session)
        subject_svc = SubjectService(db_session)
        cs_svc = ClassSubjectService(db_session)

        # Create class in school B
        # (We need an academic year for school B too)
        import datetime as dt
        ay_b = AcademicYear(
            school_id=school_b.school_id,
            name="2025-26-B",
            start_date=dt.date(2025, 4, 1),
            end_date=dt.date(2026, 3, 31),
            is_active=True,
        )
        db_session.add(ay_b)
        await db_session.flush()
        await db_session.refresh(ay_b)

        cls_b = await class_svc.create_class(
            school_b.school_id,
            {
                "academic_year_id": ay_b.id,
                "grade_level": 10,
                "section": "A",
            },
        )
        subject_a = await subject_svc.create_subject(
            school_a.school_id,
            {"name": "Math", "short_code": "MATH", "category": "core"},
        )

        # Class from School B, subject from School A → tenant is School A → class not found
        with pytest.raises(ResourceNotFoundError) as exc_info:
            await cs_svc.create_class_subject(
                school_a.school_id,
                {"class_id": cls_b.class_id, "subject_id": subject_a.subject_id},
            )
        assert "Class" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_create_and_list_class_subjects(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        class_svc = ClassService(db_session)
        subject_svc = SubjectService(db_session)
        cs_svc = ClassSubjectService(db_session)

        cls = await class_svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10,
                "section": "A",
            },
        )
        sub1 = await subject_svc.create_subject(
            school_a.school_id,
            {"name": "Math", "short_code": "MATH", "category": "core"},
        )
        sub2 = await subject_svc.create_subject(
            school_a.school_id,
            {"name": "English", "short_code": "ENG", "category": "core"},
        )

        await cs_svc.create_class_subject(
            school_a.school_id,
            {"class_id": cls.class_id, "subject_id": sub1.subject_id},
        )
        await cs_svc.create_class_subject(
            school_a.school_id,
            {"class_id": cls.class_id, "subject_id": sub2.subject_id},
        )

        mappings = await cs_svc.list_by_class(cls.class_id, school_a.school_id)
        assert len(mappings) == 2

    @pytest.mark.asyncio
    async def test_delete_class_subject_validates_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        """School B cannot delete School A's class-subject mapping."""
        class_svc = ClassService(db_session)
        subject_svc = SubjectService(db_session)
        cs_svc = ClassSubjectService(db_session)

        cls = await class_svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10,
                "section": "A",
            },
        )
        subject = await subject_svc.create_subject(
            school_a.school_id,
            {"name": "Math", "short_code": "MATH", "category": "core"},
        )
        mapping = await cs_svc.create_class_subject(
            school_a.school_id,
            {"class_id": cls.class_id, "subject_id": subject.subject_id},
        )

        # School B tries to delete
        with pytest.raises(ResourceNotFoundError):
            await cs_svc.delete_class_subject(mapping.id, school_b.school_id)


# ======================================================================
# 6. ClassPeriodService
# ======================================================================


class TestClassPeriodService:
    """Tests for ClassPeriodService."""

    @pytest.mark.asyncio
    async def test_create_and_get_period(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        import datetime as dt

        svc = ClassPeriodService(db_session)
        period = await svc.create_period(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "name": "Period 1",
                "ordering": 1,
                "start_time": dt.time(8, 0),
                "end_time": dt.time(8, 45),
                "type": "academic",
            },
        )
        assert period.period_id is not None

        fetched = await svc.get_period(period.period_id, school_a.school_id)
        assert fetched.name == "Period 1"

    @pytest.mark.asyncio
    async def test_get_period_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ClassPeriodService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_period(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_get_period_wrong_school(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        import datetime as dt

        svc = ClassPeriodService(db_session)
        period = await svc.create_period(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "name": "Period 1",
                "ordering": 1,
                "start_time": dt.time(8, 0),
                "end_time": dt.time(8, 45),
                "type": "academic",
            },
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.get_period(period.period_id, school_b.school_id)

    @pytest.mark.asyncio
    async def test_delete_period_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ClassPeriodService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_period(999999, school_a.school_id)


# ======================================================================
# 7. Transaction Safety
# ======================================================================


class TestTransactionSafety:
    """Verify that failed service calls don't leave partial data."""

    @pytest.mark.asyncio
    async def test_failed_mapping_does_not_persist(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        """
        If stream-subject creation fails (e.g. subject not found),
        verify the stream still exists and nothing is partially committed.
        """
        stream_svc = StreamService(db_session)
        ss_svc = StreamSubjectService(db_session)

        stream = await stream_svc.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )

        # Try to map a non-existent subject
        with pytest.raises(ResourceNotFoundError):
            await ss_svc.create_mapping(
                school_a.school_id,
                {"stream_id": stream.id, "subject_id": 999999},
            )

        # Stream should still be accessible
        fetched = await stream_svc.get_stream(stream.id, school_a.school_id)
        assert fetched is not None
        assert fetched.id == stream.id

# ======================================================================
# 7. CurriculumStructureService
# ======================================================================


class TestCurriculumStructureService:
    """Tests for CurriculumStructureService business logic."""

    @pytest.mark.asyncio
    async def test_create_curriculum_validates_subject_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        """Cannot create a curriculum with a subject from another school."""
        sub_svc = SubjectService(db_session)
        subject_b = await sub_svc.create_subject(
            school_b.school_id,
            {"name": "Physics", "short_code": "PHY", "category": "core"},
        )
        svc = CurriculumStructureService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_curriculum(
                school_a.school_id,
                {
                    "academic_year_id": academic_year_a.id,
                    "grade_level": 10,
                    "subject_id": subject_b.subject_id,
                    "curriculum_name": "Test",
                    "structure_data": {"units": []},
                },
            )

    @pytest.mark.asyncio
    async def test_create_and_get_curriculum(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        svc = CurriculumStructureService(db_session)
        cur = await svc.create_curriculum(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10,
                "subject_id": sub.subject_id,
                "curriculum_name": "CBSE Maths",
                "structure_data": {"units": [{"title": "Algebra"}]},
            },
        )
        fetched = await svc.get_curriculum(cur.id, school_a.school_id)
        assert fetched.id == cur.id

    @pytest.mark.asyncio
    async def test_get_curriculum_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = CurriculumStructureService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_curriculum(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_update_curriculum_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = CurriculumStructureService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.update_curriculum(
                999999, school_a.school_id, {"curriculum_name": "Ghost"},
            )

    @pytest.mark.asyncio
    async def test_update_empty_returns_existing(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        svc = CurriculumStructureService(db_session)
        cur = await svc.create_curriculum(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10,
                "subject_id": sub.subject_id,
                "curriculum_name": "CBSE Maths",
                "structure_data": {"units": []},
            },
        )
        result = await svc.update_curriculum(
            cur.id, school_a.school_id, {"curriculum_name": None},
        )
        assert result.curriculum_name == "CBSE Maths"

    @pytest.mark.asyncio
    async def test_delete_curriculum_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = CurriculumStructureService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_curriculum(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        svc = CurriculumStructureService(db_session)
        cur = await svc.create_curriculum(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10,
                "subject_id": sub.subject_id,
                "curriculum_name": "Test",
                "structure_data": {"units": []},
            },
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.get_curriculum(cur.id, school_b.school_id)


# ======================================================================
# 8. TeachingPlanTemplateService
# ======================================================================


class TestTeachingPlanTemplateService:

    @pytest.mark.asyncio
    async def test_create_template_validates_subject_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        sub_svc = SubjectService(db_session)
        subject_b = await sub_svc.create_subject(
            school_b.school_id,
            {"name": "Physics", "short_code": "PHY", "category": "core"},
        )
        svc = TeachingPlanTemplateService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_template(
                school_a.school_id,
                {
                    "template_name": "T1",
                    "subject_id": subject_b.subject_id,
                    "template_structure": {"sections": []},
                },
            )

    @pytest.mark.asyncio
    async def test_create_template_without_subject(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = TeachingPlanTemplateService(db_session)
        tpl = await svc.create_template(
            school_a.school_id,
            {"template_name": "General", "template_structure": {"sections": []}},
        )
        assert tpl.id is not None

    @pytest.mark.asyncio
    async def test_get_template_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = TeachingPlanTemplateService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_template(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_template_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = TeachingPlanTemplateService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_template(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        svc = TeachingPlanTemplateService(db_session)
        tpl = await svc.create_template(
            school_a.school_id,
            {"template_name": "T1", "template_structure": {"sections": []}},
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.get_template(tpl.id, school_b.school_id)


# ======================================================================
# 9. TeachingPlanService
# ======================================================================


class TestTeachingPlanService:

    @pytest.mark.asyncio
    async def test_create_plan_validates_subject_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_teacher,
    ) -> None:
        sub_svc = SubjectService(db_session)
        subject_b = await sub_svc.create_subject(
            school_b.school_id,
            {"name": "Hist", "short_code": "HIS", "category": "core"},
        )
        tid = await make_teacher()
        svc = TeachingPlanService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_plan(
                school_a.school_id,
                {
                    "teacher_id": tid,
                    "academic_year_id": academic_year_a.id,
                    "subject_id": subject_b.subject_id,
                    "plan_title": "T1",
                },
            )

    @pytest.mark.asyncio
    async def test_create_plan_validates_class_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        academic_year_b: AcademicYear,
        make_subject,
        make_class,
        make_teacher,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        cls_b = await make_class(
            school_id=school_b.school_id,
            academic_year_id=academic_year_b.id,
        )
        tid = await make_teacher()
        svc = TeachingPlanService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_plan(
                school_a.school_id,
                {
                    "teacher_id": tid,
                    "academic_year_id": academic_year_a.id,
                    "subject_id": sub.subject_id,
                    "plan_title": "T1",
                    "class_id": cls_b.class_id,
                },
            )

    @pytest.mark.asyncio
    async def test_create_plan_validates_status(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_teacher,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        tid = await make_teacher()
        svc = TeachingPlanService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_plan(
                school_a.school_id,
                {
                    "teacher_id": tid,
                    "academic_year_id": academic_year_a.id,
                    "subject_id": sub.subject_id,
                    "plan_title": "T1",
                    "status": "invalid_status",
                },
            )

    @pytest.mark.asyncio
    async def test_update_plan_validates_status(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_teacher,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        tid = await make_teacher()
        svc = TeachingPlanService(db_session)
        plan = await svc.create_plan(
            school_a.school_id,
            {
                "teacher_id": tid,
                "academic_year_id": academic_year_a.id,
                "subject_id": sub.subject_id,
                "plan_title": "T1",
            },
        )
        with pytest.raises(InvalidDataError):
            await svc.update_plan(
                plan.id, school_a.school_id, {"status": "bogus"},
            )

    @pytest.mark.asyncio
    async def test_update_plan_validates_review_status(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_teacher,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        tid = await make_teacher()
        svc = TeachingPlanService(db_session)
        plan = await svc.create_plan(
            school_a.school_id,
            {
                "teacher_id": tid,
                "academic_year_id": academic_year_a.id,
                "subject_id": sub.subject_id,
                "plan_title": "T1",
            },
        )
        with pytest.raises(InvalidDataError):
            await svc.update_plan(
                plan.id, school_a.school_id,
                {"supervisor_review_status": "invalid"},
            )

    @pytest.mark.asyncio
    async def test_get_plan_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = TeachingPlanService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_plan(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_plan_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = TeachingPlanService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_plan(999999, school_a.school_id)


# ======================================================================
# 10. SyllabusCoverageService
# ======================================================================


class TestSyllabusCoverageService:

    @pytest.mark.asyncio
    async def test_create_coverage_validates_curriculum_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_curriculum,
        make_class,
        make_teacher,
    ) -> None:
        sub = await make_subject(school_id=school_b.school_id, short_code="PHY")
        cur_b = await make_curriculum(
            school_id=school_b.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        cls_a = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        tid = await make_teacher()
        svc = SyllabusCoverageService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_coverage(
                school_a.school_id,
                {
                    "curriculum_id": cur_b.id,
                    "class_id": cls_a.class_id,
                    "teacher_id": tid,
                    "unit_number": 1,
                    "chapter_number": 1,
                    "topic_name": "Test",
                },
            )

    @pytest.mark.asyncio
    async def test_create_coverage_validates_class_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        academic_year_b: AcademicYear,
        make_subject,
        make_curriculum,
        make_class,
        make_teacher,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        cur = await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        cls_b = await make_class(
            school_id=school_b.school_id,
            academic_year_id=academic_year_b.id,
        )
        tid = await make_teacher()
        svc = SyllabusCoverageService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_coverage(
                school_a.school_id,
                {
                    "curriculum_id": cur.id,
                    "class_id": cls_b.class_id,
                    "teacher_id": tid,
                    "unit_number": 1,
                    "chapter_number": 1,
                    "topic_name": "Test",
                },
            )

    @pytest.mark.asyncio
    async def test_create_coverage_validates_status(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_curriculum,
        make_class,
        make_teacher,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        cur = await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        tid = await make_teacher()
        svc = SyllabusCoverageService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_coverage(
                school_a.school_id,
                {
                    "curriculum_id": cur.id,
                    "class_id": cls.class_id,
                    "teacher_id": tid,
                    "unit_number": 1,
                    "chapter_number": 1,
                    "topic_name": "Test",
                    "status": "invalid_status",
                },
            )

    @pytest.mark.asyncio
    async def test_update_coverage_validates_status(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_curriculum,
        make_class,
        make_teacher,
        make_syllabus_coverage,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        cur = await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        tid = await make_teacher()
        cov = await make_syllabus_coverage(
            school_id=school_a.school_id,
            curriculum_id=cur.id,
            class_id=cls.class_id,
            teacher_id=tid,
        )
        svc = SyllabusCoverageService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.update_coverage(
                cov.id, school_a.school_id, {"status": "bogus"},
            )

    @pytest.mark.asyncio
    async def test_list_by_curriculum_validates_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_curriculum,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        cur = await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        svc = SyllabusCoverageService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.list_by_curriculum(cur.id, school_b.school_id)

    @pytest.mark.asyncio
    async def test_get_coverage_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = SyllabusCoverageService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_coverage(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_coverage_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = SyllabusCoverageService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_coverage(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_get_coverage_summary(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_curriculum,
        make_class,
        make_teacher,
        make_syllabus_coverage,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        cur = await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        tid = await make_teacher()
        await make_syllabus_coverage(
            school_id=school_a.school_id, curriculum_id=cur.id,
            class_id=cls.class_id, teacher_id=tid,
            topic_name="T1", status="completed",
        )
        await make_syllabus_coverage(
            school_id=school_a.school_id, curriculum_id=cur.id,
            class_id=cls.class_id, teacher_id=tid,
            topic_name="T2", status="not_started", chapter_number=2,
        )
        svc = SyllabusCoverageService(db_session)
        summary = await svc.get_coverage_summary(
            cur.id, school_a.school_id, cls.class_id,
        )
        assert summary["total"] == 2
        assert summary["completed"] == 1
        assert summary["completion_rate"] == 50.0


# ======================================================================
# 11. ExamTypeService
# ======================================================================


class TestExamTypeService:

    @pytest.mark.asyncio
    async def test_create_and_get_exam_type(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ExamTypeService(db_session)
        et = await svc.create_exam_type(
            school_a.school_id, {"type_name": "Unit Test", "code": "UT"},
        )
        fetched = await svc.get_exam_type(et.exam_type_id, school_a.school_id)
        assert fetched.type_name == "Unit Test"

    @pytest.mark.asyncio
    async def test_get_exam_type_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ExamTypeService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_exam_type(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_update_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ExamTypeService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.update_exam_type(
                999999, school_a.school_id, {"type_name": "X"},
            )

    @pytest.mark.asyncio
    async def test_delete_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ExamTypeService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_exam_type(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        svc = ExamTypeService(db_session)
        et = await svc.create_exam_type(
            school_a.school_id, {"type_name": "UT", "code": "UT"},
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.get_exam_type(et.exam_type_id, school_b.school_id)


# ======================================================================
# 12. ExamService
# ======================================================================


class TestExamService:

    @pytest.mark.asyncio
    async def test_create_exam_validates_exam_type_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        et_svc = ExamTypeService(db_session)
        et_b = await et_svc.create_exam_type(
            school_b.school_id, {"type_name": "UT", "code": "UT"},
        )
        svc = ExamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_exam(
                school_a.school_id,
                {
                    "academic_year_id": academic_year_a.id,
                    "exam_type_id": et_b.exam_type_id,
                    "exam_name": "Test",
                    "start_date": dt.date(2025, 9, 1),
                    "end_date": dt.date(2025, 9, 15),
                },
            )

    @pytest.mark.asyncio
    async def test_create_exam_validates_date_order(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        svc = ExamService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_exam(
                school_a.school_id,
                {
                    "academic_year_id": academic_year_a.id,
                    "exam_type_id": et.exam_type_id,
                    "exam_name": "Test",
                    "start_date": dt.date(2025, 9, 15),
                    "end_date": dt.date(2025, 9, 1),
                },
            )

    @pytest.mark.asyncio
    async def test_create_exam_validates_class_ids_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        academic_year_b: AcademicYear,
        make_exam_type,
        make_class,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        cls_b = await make_class(
            school_id=school_b.school_id,
            academic_year_id=academic_year_b.id,
        )
        svc = ExamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_exam(
                school_a.school_id,
                {
                    "academic_year_id": academic_year_a.id,
                    "exam_type_id": et.exam_type_id,
                    "exam_name": "Test",
                    "start_date": dt.date(2025, 9, 1),
                    "end_date": dt.date(2025, 9, 15),
                    "class_ids": [cls_b.class_id],
                },
            )

    @pytest.mark.asyncio
    async def test_create_exam_with_class_ids(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_class,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        svc = ExamService(db_session)
        exam = await svc.create_exam(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "exam_type_id": et.exam_type_id,
                "exam_name": "Mid-term",
                "start_date": dt.date(2025, 9, 1),
                "end_date": dt.date(2025, 9, 15),
            },
            class_ids=[cls.class_id],
        )
        assert exam.id is not None

    @pytest.mark.asyncio
    async def test_publish_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        svc = ExamService(db_session)
        exam = await svc.create_exam(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "exam_type_id": et.exam_type_id,
                "exam_name": "Mid-term",
                "start_date": dt.date(2025, 9, 1),
                "end_date": dt.date(2025, 9, 15),
            },
        )
        published = await svc.publish_exam(exam.id, school_a.school_id)
        assert published.is_published is True

    @pytest.mark.asyncio
    async def test_get_exam_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ExamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_exam(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_exam_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ExamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_exam(999999, school_a.school_id)


# ======================================================================
# 13. ExamClassMappingService
# ======================================================================


class TestExamClassMappingService:

    @pytest.mark.asyncio
    async def test_add_mapping_validates_exam_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
        make_class,
    ) -> None:
        et = await make_exam_type(school_id=school_b.school_id, type_name="UT")
        exam_b = await make_exam(
            school_id=school_b.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        cls_a = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        svc = ExamClassMappingService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.add_mapping(
                school_a.school_id,
                {"exam_id": exam_b.id, "class_id": cls_a.class_id},
            )

    @pytest.mark.asyncio
    async def test_add_mapping_validates_class_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        academic_year_b: AcademicYear,
        make_exam_type,
        make_exam,
        make_class,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        cls_b = await make_class(
            school_id=school_b.school_id,
            academic_year_id=academic_year_b.id,
        )
        svc = ExamClassMappingService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.add_mapping(
                school_a.school_id,
                {"exam_id": exam.id, "class_id": cls_b.class_id},
            )

    @pytest.mark.asyncio
    async def test_remove_mapping_validates_exam_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
        make_class,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        ecm_svc = ExamClassMappingService(db_session)
        await ecm_svc.add_mapping(
            school_a.school_id,
            {"exam_id": exam.id, "class_id": cls.class_id},
        )
        with pytest.raises(ResourceNotFoundError):
            await ecm_svc.remove_mapping(
                exam.id, cls.class_id, school_b.school_id,
            )


# ======================================================================
# 14. MarkService
# ======================================================================


class TestMarkService:

    @pytest.mark.asyncio
    async def test_create_mark_validates_exam_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
        make_subject,
        make_student,
    ) -> None:
        et = await make_exam_type(school_id=school_b.school_id, type_name="UT")
        exam_b = await make_exam(
            school_id=school_b.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        sid = await make_student(school_id=school_a.school_id)
        svc = MarkService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_mark(
                school_a.school_id,
                {
                    "student_id": sid,
                    "exam_id": exam_b.id,
                    "subject_id": sub.subject_id,
                    "marks_obtained": 85.0,
                    "max_marks": 100.0,
                },
            )

    @pytest.mark.asyncio
    async def test_create_mark_validates_subject_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
        make_subject,
        make_student,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sub_b = await make_subject(school_id=school_b.school_id, short_code="PHY")
        sid = await make_student(school_id=school_a.school_id)
        svc = MarkService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_mark(
                school_a.school_id,
                {
                    "student_id": sid,
                    "exam_id": exam.id,
                    "subject_id": sub_b.subject_id,
                    "marks_obtained": 85.0,
                    "max_marks": 100.0,
                },
            )

    @pytest.mark.asyncio
    async def test_create_mark_validates_marks_not_exceed_max(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
        make_subject,
        make_student,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        sid = await make_student(school_id=school_a.school_id)
        svc = MarkService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_mark(
                school_a.school_id,
                {
                    "student_id": sid,
                    "exam_id": exam.id,
                    "subject_id": sub.subject_id,
                    "marks_obtained": 110.0,
                    "max_marks": 100.0,
                },
            )

    @pytest.mark.asyncio
    async def test_create_mark_validates_entry_mode(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
        make_subject,
        make_student,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        sid = await make_student(school_id=school_a.school_id)
        svc = MarkService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_mark(
                school_a.school_id,
                {
                    "student_id": sid,
                    "exam_id": exam.id,
                    "subject_id": sub.subject_id,
                    "marks_obtained": 85.0,
                    "max_marks": 100.0,
                    "entry_mode": "invalid_mode",
                },
            )

    @pytest.mark.asyncio
    async def test_get_mark_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = MarkService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_mark(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_mark_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = MarkService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_mark(999999, school_a.school_id)


# ======================================================================
# 15. GradingScaleService
# ======================================================================


class TestGradingScaleService:

    @pytest.mark.asyncio
    async def test_create_scale_validates_scale_type(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = GradingScaleService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_scale(
                school_a.school_id,
                {"name": "Test", "scale_type": "invalid_type"},
            )

    @pytest.mark.asyncio
    async def test_create_valid_scale(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = GradingScaleService(db_session)
        scale = await svc.create_scale(
            school_a.school_id,
            {"name": "CBSE", "scale_type": "percentage"},
        )
        assert scale.id is not None

    @pytest.mark.asyncio
    async def test_update_scale_validates_scale_type(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = GradingScaleService(db_session)
        scale = await svc.create_scale(
            school_a.school_id, {"name": "CBSE"},
        )
        with pytest.raises(InvalidDataError):
            await svc.update_scale(
                scale.id, school_a.school_id, {"scale_type": "bogus"},
            )

    @pytest.mark.asyncio
    async def test_get_scale_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = GradingScaleService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_scale(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_scale_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = GradingScaleService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_scale(999999, school_a.school_id)


# ======================================================================
# 16. GradeDefinitionService
# ======================================================================


class TestGradeDefinitionService:

    @pytest.mark.asyncio
    async def test_create_validates_min_max(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = GradeDefinitionService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_definition(
                school_a.school_id,
                {
                    "grade_name": "A1",
                    "min_percentage": 100.0,
                    "max_percentage": 90.0,
                    "grade_point": 10.0,
                },
            )

    @pytest.mark.asyncio
    async def test_create_valid_definition(
        self, db_session: AsyncSession, school_a: School, make_grading_scale,
    ) -> None:
        scale = await make_grading_scale(school_id=school_a.school_id)
        svc = GradeDefinitionService(db_session)
        gd = await svc.create_definition(
            school_a.school_id,
            {
                "grade_name": "A1",
                "min_percentage": 91.0,
                "max_percentage": 100.0,
                "grade_point": 10.0,
                "scale_id": scale.id,
            },
        )
        assert gd.id is not None

    @pytest.mark.asyncio
    async def test_resolve_grade_not_found(
        self, db_session: AsyncSession, school_a: School, make_grading_scale,
    ) -> None:
        scale = await make_grading_scale(school_id=school_a.school_id)
        svc = GradeDefinitionService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.resolve_grade(school_a.school_id, 50.0, scale_id=scale.id)

    @pytest.mark.asyncio
    async def test_resolve_grade_success(
        self, db_session: AsyncSession, school_a: School, make_grading_scale,
    ) -> None:
        scale = await make_grading_scale(school_id=school_a.school_id)
        svc = GradeDefinitionService(db_session)
        await svc.create_definition(
            school_a.school_id,
            {
                "grade_name": "A1",
                "min_percentage": 91.0,
                "max_percentage": 100.0,
                "grade_point": 10.0,
                "scale_id": scale.id,
            },
        )
        result = await svc.resolve_grade(school_a.school_id, 95.0, scale_id=scale.id)
        assert result.grade_name == "A1"

    @pytest.mark.asyncio
    async def test_get_definition_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = GradeDefinitionService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_definition(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_definition_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = GradeDefinitionService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_definition(999999, school_a.school_id)


# ======================================================================
# 17. QuestionBankService
# ======================================================================


class TestQuestionBankService:

    @pytest.mark.asyncio
    async def test_create_question_validates_subject_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        sub_svc = SubjectService(db_session)
        sub_b = await sub_svc.create_subject(
            school_b.school_id,
            {"name": "Physics", "short_code": "PHY", "category": "core"},
        )
        svc = QuestionBankService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_question(
                school_a.school_id,
                {
                    "subject_id": sub_b.subject_id,
                    "question_text": "Q?",
                    "question_type": "mcq",
                    "complexity_level": "easy",
                    "options": ["A", "B", "C", "D"],
                },
            )

    @pytest.mark.asyncio
    async def test_create_question_validates_complexity(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        svc = QuestionBankService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_question(
                school_a.school_id,
                {
                    "subject_id": sub.subject_id,
                    "question_text": "Q?",
                    "question_type": "mcq",
                    "complexity_level": "impossible",
                    "options": ["A", "B"],
                },
            )

    @pytest.mark.asyncio
    async def test_create_question_validates_question_type(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        svc = QuestionBankService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_question(
                school_a.school_id,
                {
                    "subject_id": sub.subject_id,
                    "question_text": "Q?",
                    "question_type": "essay",
                    "complexity_level": "easy",
                },
            )

    @pytest.mark.asyncio
    async def test_mcq_requires_options(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        svc = QuestionBankService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_question(
                school_a.school_id,
                {
                    "subject_id": sub.subject_id,
                    "question_text": "Q?",
                    "question_type": "mcq",
                    "complexity_level": "easy",
                    # No options!
                },
            )

    @pytest.mark.asyncio
    async def test_list_questions_validates_complexity_filter(
        self,
        db_session: AsyncSession,
        school_a: School,
    ) -> None:
        svc = QuestionBankService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.list_questions(
                school_a.school_id, complexity_level="impossible",
            )

    @pytest.mark.asyncio
    async def test_bulk_create_validates_each_question(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        svc = QuestionBankService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.bulk_create_questions(
                school_a.school_id,
                [
                    {
                        "subject_id": sub.subject_id,
                        "question_text": "Q1",
                        "question_type": "mcq",
                        "complexity_level": "impossible",
                    },
                ],
            )

    @pytest.mark.asyncio
    async def test_get_question_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = QuestionBankService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_question(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_question_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = QuestionBankService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_question(999999, school_a.school_id)


# ======================================================================
# 18. ObjectiveExamService
# ======================================================================


class TestObjectiveExamService:

    @pytest.mark.asyncio
    async def test_create_exam_validates_duration(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ObjectiveExamService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_exam(
                school_a.school_id,
                {
                    "title": "Quiz",
                    "exam_key": f"EK-{uuid4().hex[:8]}",
                    "duration_minutes": -5,
                },
            )

    @pytest.mark.asyncio
    async def test_create_exam_validates_question_ids_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_subject,
        make_question,
    ) -> None:
        sub_b = await make_subject(school_id=school_b.school_id, short_code="PHY")
        q_b = await make_question(
            school_id=school_b.school_id, subject_id=sub_b.subject_id,
        )
        svc = ObjectiveExamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_exam(
                school_a.school_id,
                {
                    "title": "Quiz",
                    "exam_key": f"EK-{uuid4().hex[:8]}",
                    "question_ids": [q_b.question_id],
                },
            )

    @pytest.mark.asyncio
    async def test_create_exam_with_questions(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_class,
        make_question,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        cls = await make_class(school_id=school_a.school_id, academic_year_id=academic_year_a.id)
        q1 = await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id,
            question_text="Q1",
        )
        q2 = await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id,
            question_text="Q2",
        )
        svc = ObjectiveExamService(db_session)
        exam = await svc.create_exam(
            school_a.school_id,
            {
                "title": "Quiz",
                "exam_key": f"EK-{uuid4().hex[:8]}",
                "subject_id": sub.subject_id,
                "class_id": cls.class_id,
                "exam_date": dt.date.today(),
                "question_ids": [q1.question_id, q2.question_id],
            },
        )
        assert exam.exam_id is not None

    @pytest.mark.asyncio
    async def test_publish_exam_requires_questions(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_class,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="PH")
        cls = await make_class(school_id=school_a.school_id, academic_year_id=academic_year_a.id)
        svc = ObjectiveExamService(db_session)
        exam = await svc.create_exam(
            school_a.school_id,
            {
                "title": "Empty Quiz",
                "exam_key": f"EK-{uuid4().hex[:8]}",
                "subject_id": sub.subject_id,
                "class_id": cls.class_id,
                "exam_date": dt.date.today(),
            },
        )
        with pytest.raises(InvalidDataError):
            await svc.publish_exam(exam.exam_id, school_a.school_id)

    @pytest.mark.asyncio
    async def test_add_question_validates_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_class,
        make_question,
    ) -> None:
        sub_a = await make_subject(school_id=school_a.school_id, short_code="MA")
        cls_a = await make_class(school_id=school_a.school_id, academic_year_id=academic_year_a.id)
        sub_b = await make_subject(school_id=school_b.school_id, short_code="PHY")
        q_b = await make_question(
            school_id=school_b.school_id, subject_id=sub_b.subject_id,
        )
        svc = ObjectiveExamService(db_session)
        exam = await svc.create_exam(
            school_a.school_id,
            {
                "title": "Quiz",
                "exam_key": f"EK-{uuid4().hex[:8]}",
                "subject_id": sub_a.subject_id,
                "class_id": cls_a.class_id,
                "exam_date": dt.date.today(),
            },
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.add_question(
                exam.exam_id, school_a.school_id, q_b.question_id,
            )

    @pytest.mark.asyncio
    async def test_remove_question_not_found(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_class,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="CH")
        cls = await make_class(school_id=school_a.school_id, academic_year_id=academic_year_a.id)
        svc = ObjectiveExamService(db_session)
        exam = await svc.create_exam(
            school_a.school_id,
            {
                "title": "Quiz",
                "exam_key": f"EK-{uuid4().hex[:8]}",
                "subject_id": sub.subject_id,
                "class_id": cls.class_id,
                "exam_date": dt.date.today(),
            },
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.remove_question(exam.exam_id, school_a.school_id, 999999)

    @pytest.mark.asyncio
    async def test_get_exam_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ObjectiveExamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_exam(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_get_by_exam_key_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ObjectiveExamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_by_exam_key("nonexistent-key", school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_exam_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ObjectiveExamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_exam(999999, school_a.school_id)


# ======================================================================
# 19. StudentObjectiveAnswerService
# ======================================================================


class TestStudentObjectiveAnswerService:

    @pytest.mark.asyncio
    async def test_submit_answer_validates_exam_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_objective_exam,
        make_student,
    ) -> None:
        exam_b = await make_objective_exam(school_id=school_b.school_id)
        sid = await make_student(school_id=school_a.school_id)
        svc = StudentObjectiveAnswerService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.submit_answer(
                school_a.school_id,
                {
                    "exam_id": exam_b.exam_id,
                    "student_id": sid,
                    "question_id": 1,
                    "selected_option": "A",
                },
            )

    @pytest.mark.asyncio
    async def test_list_by_student_exam_validates_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_objective_exam,
        make_student,
    ) -> None:
        exam_b = await make_objective_exam(school_id=school_b.school_id)
        sid = await make_student(school_id=school_a.school_id)
        svc = StudentObjectiveAnswerService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.list_by_student_exam(
                school_a.school_id, sid, exam_b.exam_id,
            )

    @pytest.mark.asyncio
    async def test_bulk_submit_validates_exam_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_objective_exam,
        make_student,
    ) -> None:
        exam_b = await make_objective_exam(school_id=school_b.school_id)
        sid = await make_student(school_id=school_a.school_id)
        svc = StudentObjectiveAnswerService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.bulk_submit_answers(
                school_a.school_id, exam_b.exam_id, sid, [],
            )


# ======================================================================
# 20. ObjectiveExamResultService
# ======================================================================


class TestObjectiveExamResultService:

    @pytest.mark.asyncio
    async def test_create_result_validates_exam_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_objective_exam,
        make_student,
    ) -> None:
        exam_b = await make_objective_exam(school_id=school_b.school_id)
        sid = await make_student(school_id=school_a.school_id)
        svc = ObjectiveExamResultService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_result(
                school_a.school_id,
                {
                    "exam_id": exam_b.exam_id,
                    "student_id": sid,
                    "total_questions": 20,
                    "correct_answers": 15,
                    "marks_obtained": 75.0,
                },
            )

    @pytest.mark.asyncio
    async def test_get_result_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ObjectiveExamResultService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_result(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_get_student_result_not_found(
        self,
        db_session: AsyncSession,
        school_a: School,
    ) -> None:
        svc = ObjectiveExamResultService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_student_result(
                school_a.school_id, 999999, 999999,
            )

    @pytest.mark.asyncio
    async def test_list_by_exam_validates_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_objective_exam,
    ) -> None:
        exam_b = await make_objective_exam(school_id=school_b.school_id)
        svc = ObjectiveExamResultService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.list_by_exam(school_a.school_id, exam_b.exam_id)

    @pytest.mark.asyncio
    async def test_compute_ranks_validates_exam(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ObjectiveExamResultService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.compute_ranks(school_a.school_id, 999999)

    @pytest.mark.asyncio
    async def test_delete_result_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ObjectiveExamResultService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_result(999999, school_a.school_id)


# ======================================================================
# 21. BaselineAssessmentService
# ======================================================================


class TestBaselineAssessmentService:

    @pytest.mark.asyncio
    async def test_create_validates_grade_level(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = BaselineAssessmentService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_assessment(
                school_a.school_id,
                {
                    "academic_year_id": academic_year_a.id,
                    "name": "Test",
                    "grade_level": -1,
                },
            )

    @pytest.mark.asyncio
    async def test_create_and_get_assessment(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = BaselineAssessmentService(db_session)
        ba = await svc.create_assessment(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "name": "Baseline 2025",
                "grade_level": 10,
            },
        )
        fetched = await svc.get_assessment(ba.id, school_a.school_id)
        assert fetched.id == ba.id

    @pytest.mark.asyncio
    async def test_get_assessment_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = BaselineAssessmentService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_assessment(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_update_assessment_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = BaselineAssessmentService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.update_assessment(
                999999, school_a.school_id, {"name": "Ghost"},
            )

    @pytest.mark.asyncio
    async def test_delete_assessment_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = BaselineAssessmentService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_assessment(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = BaselineAssessmentService(db_session)
        ba = await svc.create_assessment(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "name": "BA",
                "grade_level": 10,
            },
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.get_assessment(ba.id, school_b.school_id)


# ======================================================================
# 22. BaselineAssessmentScoreService
# ======================================================================


class TestBaselineAssessmentScoreService:

    @pytest.mark.asyncio
    async def test_create_score_validates_baseline_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_baseline_assessment,
        make_student,
    ) -> None:
        ba_b = await make_baseline_assessment(
            school_id=school_b.school_id,
            academic_year_id=academic_year_a.id,
        )
        sid = await make_student(school_id=school_a.school_id)
        svc = BaselineAssessmentScoreService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_score(
                school_a.school_id,
                {"baseline_id": ba_b.id, "student_id": sid, "score": 70.0},
            )

    @pytest.mark.asyncio
    async def test_create_score_validates_proficiency(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_baseline_assessment,
        make_student,
    ) -> None:
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sid = await make_student(school_id=school_a.school_id)
        svc = BaselineAssessmentScoreService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_score(
                school_a.school_id,
                {
                    "baseline_id": ba.id,
                    "student_id": sid,
                    "score": 70.0,
                    "proficiency_level": "super_genius",
                },
            )

    @pytest.mark.asyncio
    async def test_update_score_validates_proficiency(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_baseline_assessment,
        make_student,
    ) -> None:
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sid = await make_student(school_id=school_a.school_id)
        svc = BaselineAssessmentScoreService(db_session)
        score = await svc.create_score(
            school_a.school_id,
            {"baseline_id": ba.id, "student_id": sid, "skill_area": "Reading", "score": 70.0},
        )
        with pytest.raises(InvalidDataError):
            await svc.update_score(
                score.id, school_a.school_id,
                {"proficiency_level": "invalid"},
            )

    @pytest.mark.asyncio
    async def test_list_by_baseline_validates_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_baseline_assessment,
    ) -> None:
        ba_b = await make_baseline_assessment(
            school_id=school_b.school_id,
            academic_year_id=academic_year_a.id,
        )
        svc = BaselineAssessmentScoreService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.list_by_baseline(school_a.school_id, ba_b.id)

    @pytest.mark.asyncio
    async def test_get_score_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = BaselineAssessmentScoreService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_score(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_score_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = BaselineAssessmentScoreService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_score(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_bulk_create_validates_baseline(
        self,
        db_session: AsyncSession,
        school_a: School,
    ) -> None:
        svc = BaselineAssessmentScoreService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.bulk_create_scores(school_a.school_id, 999999, [])

    @pytest.mark.asyncio
    async def test_get_proficiency_distribution_validates_baseline(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = BaselineAssessmentScoreService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_proficiency_distribution(school_a.school_id, 999999)


# ======================================================================
# 23. CoScholasticAreaService
# ======================================================================


class TestCoScholasticAreaService:

    @pytest.mark.asyncio
    async def test_create_area_validates_area_type(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = CoScholasticAreaService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_area(
                school_a.school_id,
                {
                    "academic_year_id": academic_year_a.id,
                    "area_name": "Test",
                    "area_type": "invalid_type",
                    "display_order": 1,
                },
            )

    @pytest.mark.asyncio
    async def test_create_valid_area(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = CoScholasticAreaService(db_session)
        area = await svc.create_area(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "area_name": "Art",
                "area_type": "activity",
                "display_order": 1,
            },
        )
        assert area.id is not None

    @pytest.mark.asyncio
    async def test_list_areas_validates_area_type(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = CoScholasticAreaService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.list_areas(school_a.school_id, area_type="bogus")

    @pytest.mark.asyncio
    async def test_update_area_validates_area_type(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = CoScholasticAreaService(db_session)
        area = await svc.create_area(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "area_name": "Art",
                "area_type": "activity",
                "display_order": 1,
            },
        )
        with pytest.raises(InvalidDataError):
            await svc.update_area(
                area.id, school_a.school_id, {"area_type": "bogus"},
            )

    @pytest.mark.asyncio
    async def test_get_area_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = CoScholasticAreaService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_area(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_area_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = CoScholasticAreaService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_area(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = CoScholasticAreaService(db_session)
        area = await svc.create_area(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "area_name": "Art",
                "area_type": "activity",
                "display_order": 1,
            },
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.get_area(area.id, school_b.school_id)


# ======================================================================
# 24. CoScholasticGradeService
# ======================================================================


class TestCoScholasticGradeService:

    @pytest.mark.asyncio
    async def test_create_grade_validates_area_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
        make_student,
    ) -> None:
        area_b = await make_co_scholastic_area(
            school_id=school_b.school_id,
            academic_year_id=academic_year_a.id,
        )
        sid = await make_student(school_id=school_a.school_id)
        svc = CoScholasticGradeService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_grade(
                school_a.school_id,
                {
                    "co_scholastic_area_id": area_b.id,
                    "student_id": sid,
                    "academic_year_id": academic_year_a.id,
                    "grade_obtained": "A",
                },
            )

    @pytest.mark.asyncio
    async def test_get_grade_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = CoScholasticGradeService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_grade(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_update_grade_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = CoScholasticGradeService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.update_grade(
                999999, school_a.school_id, {"grade_obtained": "B"},
            )

    @pytest.mark.asyncio
    async def test_delete_grade_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = CoScholasticGradeService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_grade(999999, school_a.school_id)


# ======================================================================
# 25. ReportCardTemplateService
# ======================================================================


class TestReportCardTemplateService:

    @pytest.mark.asyncio
    async def test_create_and_get_template(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ReportCardTemplateService(db_session)
        tpl = await svc.create_template(
            school_a.school_id,
            {"name": "CBSE RC", "layout_config": {"sections": []}},
        )
        fetched = await svc.get_template(tpl.id, school_a.school_id)
        assert fetched.name == "CBSE RC"

    @pytest.mark.asyncio
    async def test_get_default_template_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ReportCardTemplateService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_default_template(school_a.school_id)

    @pytest.mark.asyncio
    async def test_set_default(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ReportCardTemplateService(db_session)
        t1 = await svc.create_template(
            school_a.school_id,
            {"name": "T1", "layout_config": {"sections": []}, "is_default": True},
        )
        t2 = await svc.create_template(
            school_a.school_id,
            {"name": "T2", "layout_config": {"sections": []}},
        )
        await svc.set_default(t2.id, school_a.school_id)
        default = await svc.get_default_template(school_a.school_id)
        assert default.id == t2.id

    @pytest.mark.asyncio
    async def test_set_default_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ReportCardTemplateService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.set_default(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_get_template_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ReportCardTemplateService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_template(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_delete_template_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = ReportCardTemplateService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_template(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        svc = ReportCardTemplateService(db_session)
        tpl = await svc.create_template(
            school_a.school_id,
            {"name": "RC", "layout_config": {"sections": []}},
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.get_template(tpl.id, school_b.school_id)


# ======================================================================
# 26. StudentReportCardService
# ======================================================================


class TestStudentReportCardService:

    @pytest.mark.asyncio
    async def test_create_report_validates_percentage(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_exam_type,
        make_exam,
        make_student,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        et = await make_exam_type(school_id=school_a.school_id, type_name="FE")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        svc = StudentReportCardService(db_session)
        with pytest.raises(InvalidDataError):
            await svc.create_report(
                school_a.school_id,
                {
                    "student_id": sid,
                    "exam_id": exam.id,
                    "class_id": cls.class_id,
                    "academic_year_id": academic_year_a.id,
                    "total_max_marks": 500.0,
                    "total_marks_obtained": 600.0,
                    "percentage": 120.0,
                },
            )

    @pytest.mark.asyncio
    async def test_create_report_validates_template_ownership(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_class,
        make_exam_type,
        make_exam,
        make_student,
        make_report_card_template,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        et = await make_exam_type(school_id=school_a.school_id, type_name="FE")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        tpl_b = await make_report_card_template(school_id=school_b.school_id)
        svc = StudentReportCardService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_report(
                school_a.school_id,
                {
                    "student_id": sid,
                    "exam_id": exam.id,
                    "class_id": cls.class_id,
                    "academic_year_id": academic_year_a.id,
                    "total_max_marks": 500.0,
                    "total_marks_obtained": 420.0,
                    "percentage": 84.0,
                    "template_id": tpl_b.id,
                },
            )

    @pytest.mark.asyncio
    async def test_update_report_validates_percentage(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_exam_type,
        make_exam,
        make_student,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        et = await make_exam_type(school_id=school_a.school_id, type_name="FE")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        svc = StudentReportCardService(db_session)
        report = await svc.create_report(
            school_a.school_id,
            {
                "student_id": sid,
                "exam_id": exam.id,
                "class_id": cls.class_id,
                "academic_year_id": academic_year_a.id,
                "total_max_marks": 500.0,
                "total_marks_obtained": 420.0,
                "percentage": 84.0,
            },
        )
        with pytest.raises(InvalidDataError):
            await svc.update_report(
                report.id, school_a.school_id, {"percentage": 150.0},
            )

    @pytest.mark.asyncio
    async def test_get_report_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StudentReportCardService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_report(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_get_by_student_exam_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StudentReportCardService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_by_student_exam(school_a.school_id, 999999, 999999)

    @pytest.mark.asyncio
    async def test_delete_report_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        svc = StudentReportCardService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.delete_report(999999, school_a.school_id)


# ======================================================================
# Extended Transaction Safety
# ======================================================================


class TestExtendedTransactionSafety:
    """Verify cross-entity failures don't leave partial data across all services."""

    @pytest.mark.asyncio
    async def test_exam_creation_with_invalid_class_rolls_back(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        svc = ExamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_exam(
                school_a.school_id,
                {
                    "academic_year_id": academic_year_a.id,
                    "exam_type_id": et.exam_type_id,
                    "exam_name": "Test",
                    "start_date": dt.date(2025, 9, 1),
                    "end_date": dt.date(2025, 9, 15),
                    "class_ids": [999999],
                },
            )
        # Exam should NOT have been created
        exams = await svc.list_exams(school_a.school_id)
        assert not any(e.exam_name == "Test" for e in exams)

    @pytest.mark.asyncio
    async def test_objective_exam_with_invalid_questions_rolls_back(
        self,
        db_session: AsyncSession,
        school_a: School,
    ) -> None:
        svc = ObjectiveExamService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.create_exam(
                school_a.school_id,
                {
                    "title": "Ghost Quiz",
                    "exam_key": f"EK-{uuid4().hex[:8]}",
                    "question_ids": [999999],
                },
            )
        exams = await svc.list_exams(school_a.school_id)
        assert not any(e.title == "Ghost Quiz" for e in exams)

    @pytest.mark.asyncio
    async def test_mark_creation_failure_preserves_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
        make_subject,
        make_student,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        sid = await make_student(school_id=school_a.school_id)
        mark_svc = MarkService(db_session)

        # Try creating a mark with invalid marks (> max)
        with pytest.raises(InvalidDataError):
            await mark_svc.create_mark(
                school_a.school_id,
                {
                    "student_id": sid,
                    "exam_id": exam.id,
                    "subject_id": sub.subject_id,
                    "marks_obtained": 200.0,
                    "max_marks": 100.0,
                },
            )

        # Exam should still exist
        exam_svc = ExamService(db_session)
        fetched = await exam_svc.get_exam(exam.id, school_a.school_id)
        assert fetched is not None


# ======================================================================
# TASK 0-4 — New service method tests
# ======================================================================


class TestSubjectServiceNewMethods:
    """Tests for SubjectService.list_classes_for_subject & bulk_create_subjects."""

    # -- list_classes_for_subject --

    @pytest.mark.asyncio
    async def test_list_classes_for_subject_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        sub_svc = SubjectService(db_session)
        cls_svc = ClassService(db_session)
        cs_svc = ClassSubjectService(db_session)

        sub = await sub_svc.create_subject(
            school_a.school_id,
            {"name": "Physics", "short_code": "PHY", "category": "core"},
        )
        cls = await cls_svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10, "section": "A",
            },
        )
        await cs_svc.create_class_subject(
            school_a.school_id,
            {"class_id": cls.class_id, "subject_id": sub.subject_id},
        )
        rows = await sub_svc.list_classes_for_subject(
            sub.subject_id, school_a.school_id,
        )
        assert len(rows) >= 1

    @pytest.mark.asyncio
    async def test_list_classes_for_subject_not_found(
        self,
        db_session: AsyncSession,
        school_a: School,
    ) -> None:
        svc = SubjectService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.list_classes_for_subject(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_list_classes_for_subject_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
    ) -> None:
        svc = SubjectService(db_session)
        sub = await svc.create_subject(
            school_a.school_id,
            {"name": "History", "short_code": "HIS", "category": "core"},
        )
        # School B tries to access school A's subject
        with pytest.raises(ResourceNotFoundError):
            await svc.list_classes_for_subject(sub.subject_id, school_b.school_id)

    # -- bulk_create_subjects --

    @pytest.mark.asyncio
    async def test_bulk_create_subjects_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
    ) -> None:
        svc = SubjectService(db_session)
        subjects = await svc.bulk_create_subjects(
            school_a.school_id,
            [
                {"name": "Geography", "short_code": "GEO", "category": "core"},
                {"name": "Music", "short_code": "MUS", "category": "elective"},
            ],
        )
        assert len(subjects) == 2

    @pytest.mark.asyncio
    async def test_bulk_create_subjects_duplicate(
        self,
        db_session: AsyncSession,
        school_a: School,
    ) -> None:
        svc = SubjectService(db_session)
        await svc.create_subject(
            school_a.school_id,
            {"name": "Math", "short_code": "MATH", "category": "core"},
        )
        with pytest.raises(DuplicateResourceError):
            await svc.bulk_create_subjects(
                school_a.school_id,
                [
                    {"name": "English", "short_code": "ENG", "category": "core"},
                    {"name": "Math Dup", "short_code": "MATH", "category": "core"},
                ],
            )


class TestClassServiceNewMethods:
    """Tests for ClassService.list_students_in_class, get_class_summary, bulk_create_classes."""

    # -- list_students_in_class --

    @pytest.mark.asyncio
    async def test_list_students_in_class_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_student,
    ) -> None:
        svc = ClassService(db_session)
        cls = await svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10, "section": "A",
            },
        )
        sid = await make_student(school_id=school_a.school_id)
        await db_session.execute(
            text("UPDATE students SET current_class_id = :cid WHERE student_id = :sid"),
            {"cid": cls.class_id, "sid": sid},
        )
        await db_session.flush()

        rows = await svc.list_students_in_class(
            cls.class_id, school_a.school_id,
        )
        assert len(rows) == 1

    @pytest.mark.asyncio
    async def test_list_students_in_class_not_found(
        self,
        db_session: AsyncSession,
        school_a: School,
    ) -> None:
        svc = ClassService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.list_students_in_class(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_list_students_in_class_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = ClassService(db_session)
        cls_a = await svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 11, "section": "A",
            },
        )
        # School B tries to access school A's class
        with pytest.raises(ResourceNotFoundError):
            await svc.list_students_in_class(cls_a.class_id, school_b.school_id)

    # -- get_class_summary --

    @pytest.mark.asyncio
    async def test_get_class_summary_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = ClassService(db_session)
        cls = await svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10, "section": "A",
            },
        )
        summary = await svc.get_class_summary(cls.class_id, school_a.school_id)
        assert "name" in summary
        assert "student_count" in summary

    @pytest.mark.asyncio
    async def test_get_class_summary_not_found(
        self,
        db_session: AsyncSession,
        school_a: School,
    ) -> None:
        svc = ClassService(db_session)
        with pytest.raises(ResourceNotFoundError):
            await svc.get_class_summary(999999, school_a.school_id)

    @pytest.mark.asyncio
    async def test_get_class_summary_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = ClassService(db_session)
        cls_a = await svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 12, "section": "A",
            },
        )
        with pytest.raises(ResourceNotFoundError):
            await svc.get_class_summary(cls_a.class_id, school_b.school_id)

    # -- bulk_create_classes --

    @pytest.mark.asyncio
    async def test_bulk_create_classes_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = ClassService(db_session)
        classes = await svc.bulk_create_classes(
            school_a.school_id,
            [
                {
                    "academic_year_id": academic_year_a.id,
                    "grade_level": 8, "section": "A", "max_students": 40,
                },
                {
                    "academic_year_id": academic_year_a.id,
                    "grade_level": 8, "section": "B", "max_students": 35,
                },
            ],
        )
        assert len(classes) == 2


class TestExamServiceKPI:
    """Tests for ExamService.get_exams_kpi."""

    @pytest.mark.asyncio
    async def test_get_exams_kpi_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        svc = ExamService(db_session)
        await svc.create_exam(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "exam_type_id": et.exam_type_id,
                "exam_name": "Quiz 1",
                "start_date": dt.date(2025, 9, 1),
                "end_date": dt.date(2025, 9, 2),
            },
        )
        kpi = await svc.get_exams_kpi(school_a.school_id, academic_year_a.id)
        assert kpi["total_exams"] >= 1

    @pytest.mark.asyncio
    async def test_get_exams_kpi_no_exams(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = ExamService(db_session)
        kpi = await svc.get_exams_kpi(school_a.school_id, academic_year_a.id)
        assert kpi["total_exams"] == 0

    @pytest.mark.asyncio
    async def test_get_exams_kpi_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_exam_type,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        svc = ExamService(db_session)
        await svc.create_exam(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "exam_type_id": et.exam_type_id,
                "exam_name": "Quiz 1",
                "start_date": dt.date(2025, 9, 1),
                "end_date": dt.date(2025, 9, 2),
            },
        )
        kpi = await svc.get_exams_kpi(school_b.school_id, academic_year_a.id)
        assert kpi["total_exams"] == 0


class TestMarkServiceNewMethods:
    """Tests for MarkService new analytics/aggregation methods."""

    # -- Helper --

    async def _setup(
        self, db_session, school_a, academic_year_a,
        make_exam_type, make_subject, make_student,
    ):
        """Create exam, class, students, marks via services."""
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        sub = await make_subject(school_id=school_a.school_id, short_code="MA")

        exam_svc = ExamService(db_session)
        exam = await exam_svc.create_exam(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "exam_type_id": et.exam_type_id,
                "exam_name": "Mid-term",
                "start_date": dt.date(2025, 9, 1),
                "end_date": dt.date(2025, 9, 15),
            },
        )

        cls_svc = ClassService(db_session)
        cls = await cls_svc.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10, "section": "A",
            },
        )

        s1 = await make_student(school_id=school_a.school_id)
        s2 = await make_student(school_id=school_a.school_id)
        await db_session.execute(
            text("UPDATE students SET current_class_id = :cid WHERE student_id = :sid"),
            {"cid": cls.class_id, "sid": s1},
        )
        await db_session.execute(
            text("UPDATE students SET current_class_id = :cid WHERE student_id = :sid"),
            {"cid": cls.class_id, "sid": s2},
        )
        await db_session.flush()

        mark_svc = MarkService(db_session)
        await mark_svc.create_mark(
            school_a.school_id,
            {
                "student_id": s1, "exam_id": exam.id,
                "subject_id": sub.subject_id,
                "marks_obtained": 90.0, "max_marks": 100.0,
            },
        )
        await mark_svc.create_mark(
            school_a.school_id,
            {
                "student_id": s2, "exam_id": exam.id,
                "subject_id": sub.subject_id,
                "marks_obtained": 70.0, "max_marks": 100.0,
            },
        )
        return {
            "exam": exam, "cls": cls, "sub": sub,
            "s1": s1, "s2": s2,
        }

    # -- get_marks_entry_status --

    @pytest.mark.asyncio
    async def test_marks_entry_status(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_subject,
        make_student,
    ) -> None:
        data = await self._setup(
            db_session, school_a, academic_year_a,
            make_exam_type, make_subject, make_student,
        )
        svc = MarkService(db_session)
        status = await svc.get_marks_entry_status(
            data["exam"].id, data["cls"].class_id, school_a.school_id,
        )
        assert status["expected_count"] == 2
        assert status["entered_count"] == 2

    # -- compute_class_ranklist --

    @pytest.mark.asyncio
    async def test_compute_class_ranklist(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_subject,
        make_student,
    ) -> None:
        data = await self._setup(
            db_session, school_a, academic_year_a,
            make_exam_type, make_subject, make_student,
        )
        svc = MarkService(db_session)
        ranklist = await svc.compute_class_ranklist(
            data["exam"].id, data["cls"].class_id, school_a.school_id,
        )
        assert len(ranklist) == 2
        assert ranklist[0]["student_id"] == data["s1"]

    # -- get_marks_kpi --

    @pytest.mark.asyncio
    async def test_marks_kpi(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_subject,
        make_student,
    ) -> None:
        await self._setup(
            db_session, school_a, academic_year_a,
            make_exam_type, make_subject, make_student,
        )
        svc = MarkService(db_session)
        kpi = await svc.get_marks_kpi(school_a.school_id, academic_year_a.id)
        assert kpi["total_entries"] == 2
        assert kpi["school_average"] > 0

    @pytest.mark.asyncio
    async def test_marks_kpi_empty(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        svc = MarkService(db_session)
        kpi = await svc.get_marks_kpi(school_a.school_id, academic_year_a.id)
        assert kpi["total_entries"] == 0

    # -- get_class_exam_performance --

    @pytest.mark.asyncio
    async def test_class_exam_performance(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_subject,
        make_student,
    ) -> None:
        data = await self._setup(
            db_session, school_a, academic_year_a,
            make_exam_type, make_subject, make_student,
        )
        svc = MarkService(db_session)
        perf = await svc.get_class_exam_performance(
            school_a.school_id, academic_year_a.id, data["cls"].class_id,
        )
        assert len(perf) >= 1

    # -- get_student_subject_progression --

    @pytest.mark.asyncio
    async def test_student_subject_progression(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_subject,
        make_student,
    ) -> None:
        data = await self._setup(
            db_session, school_a, academic_year_a,
            make_exam_type, make_subject, make_student,
        )
        svc = MarkService(db_session)
        prog = await svc.get_student_subject_progression(
            school_a.school_id, data["s1"], data["sub"].subject_id,
        )
        assert len(prog) >= 1
        assert prog[0]["marks_obtained"] == 90.0

    # -- get_class_subject_trend --

    @pytest.mark.asyncio
    async def test_class_subject_trend(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_subject,
        make_student,
    ) -> None:
        data = await self._setup(
            db_session, school_a, academic_year_a,
            make_exam_type, make_subject, make_student,
        )
        svc = MarkService(db_session)
        trend = await svc.get_class_subject_trend(
            school_a.school_id, data["cls"].class_id, data["sub"].subject_id,
        )
        assert len(trend) >= 1
        assert trend[0]["class_avg"] == 80.0  # avg(90, 70)

    # -- get_student_exam_marks --

    @pytest.mark.asyncio
    async def test_student_exam_marks(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_subject,
        make_student,
    ) -> None:
        data = await self._setup(
            db_session, school_a, academic_year_a,
            make_exam_type, make_subject, make_student,
        )
        svc = MarkService(db_session)
        marks = await svc.get_student_exam_marks(
            school_a.school_id, data["s1"], data["exam"].id,
        )
        assert len(marks) == 1
        assert marks[0]["marks_obtained"] == 90.0

    @pytest.mark.asyncio
    async def test_student_exam_marks_empty(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_student,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam_svc = ExamService(db_session)
        exam = await exam_svc.create_exam(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "exam_type_id": et.exam_type_id,
                "exam_name": "Quiz",
                "start_date": dt.date(2025, 9, 1),
                "end_date": dt.date(2025, 9, 2),
            },
        )
        sid = await make_student(school_id=school_a.school_id)
        svc = MarkService(db_session)
        marks = await svc.get_student_exam_marks(
            school_a.school_id, sid, exam.id,
        )
        assert marks == []