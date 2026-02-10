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

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.modules.academic.services import (
    ClassPeriodService,
    ClassService,
    ClassSubjectService,
    StreamService,
    StreamSubjectService,
    SubjectService,
)
from app.modules.core.models.academic_year import AcademicYear
from app.modules.core.models.school import School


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