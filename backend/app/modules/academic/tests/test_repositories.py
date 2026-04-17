"""
Repository tests for academic module.

Tests:
    1. Tenant isolation — School A cannot see School B's data
    2. Uniqueness constraints — duplicates rejected within same school
    3. Cross-school duplication — same values allowed across schools
    4. CRUD correctness — create, read, update, delete
    5. Bulk operations — multi-insert works and fails atomically
    6. Composite-key entities — StreamSubject, ClassSubject

Requires a running test PostgreSQL database.
Run: ``pytest app/modules/academic/tests/test_repositories.py -v``
"""

from __future__ import annotations

import datetime as dt
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateResourceError
from app.modules.academic.repositories import (
    ClassPeriodRepository,
    ClassRepository,
    ClassSubjectRepository,
    StreamRepository,
    StreamSubjectRepository,
    SubjectRepository,
    TeachingPlanTemplateRepository,
    TeachingPlanRepository,
    SyllabusCoverageRepository,
    ExamTypeRepository,
    ExamRepository,
    ExamClassMappingRepository,
    MarkRepository,
    GradingScaleRepository,
    GradeDefinitionRepository,
    QuestionBankRepository,
    ObjectiveExamRepository,
    ObjectiveExamQuestionRepository,
    ObjectiveExamResultRepository,
    BaselineAssessmentRepository,
    CurriculumStructureRepository,
    BaselineAssessmentScoreRepository,
    CoScholasticAreaRepository,
    CoScholasticGradeRepository,
    ReportCardTemplateRepository,
    StudentReportCardRepository,
)
from app.modules.core.models.school import School
from app.modules.core.models.academic_year import AcademicYear


# ======================================================================
# 1. Stream Repository
# ======================================================================


class TestStreamRepository:
    """Tests for StreamRepository."""

    # ------------------------------------------------------------------
    # CRUD basics
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_create_stream(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = StreamRepository(db_session)
        stream = await repo.create_stream(
            school_a.school_id, {"name": "Science", "code": "SCI"},
        )
        assert stream.id is not None
        assert stream.school_id == school_a.school_id
        assert stream.name == "Science"
        assert stream.code == "SCI"

    @pytest.mark.asyncio
    async def test_get_stream(
        self, db_session: AsyncSession, school_a: School, make_stream,
    ) -> None:
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        repo = StreamRepository(db_session)
        fetched = await repo.get_stream(stream.id, school_a.school_id)
        assert fetched is not None
        assert fetched.id == stream.id

    @pytest.mark.asyncio
    async def test_get_stream_returns_none_for_missing(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = StreamRepository(db_session)
        result = await repo.get_stream(999999, school_a.school_id)
        assert result is None

    @pytest.mark.asyncio
    async def test_update_stream(
        self, db_session: AsyncSession, school_a: School, make_stream,
    ) -> None:
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        repo = StreamRepository(db_session)
        updated = await repo.update_stream(
            stream.id, school_a.school_id, {"name": "Science (Updated)"},
        )
        assert updated is not None
        assert updated.name == "Science (Updated)"

    @pytest.mark.asyncio
    async def test_delete_stream(
        self, db_session: AsyncSession, school_a: School, make_stream,
    ) -> None:
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        repo = StreamRepository(db_session)
        deleted = await repo.delete_stream(stream.id, school_a.school_id)
        assert deleted is True
        # Verify it's gone
        assert await repo.get_stream(stream.id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_delete_stream_returns_false_for_missing(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = StreamRepository(db_session)
        assert await repo.delete_stream(999999, school_a.school_id) is False

    @pytest.mark.asyncio
    async def test_list_streams(
        self, db_session: AsyncSession, school_a: School, make_stream,
    ) -> None:
        await make_stream(school_id=school_a.school_id, code="SCI", name="Science")
        await make_stream(school_id=school_a.school_id, code="COM", name="Commerce")
        repo = StreamRepository(db_session)
        streams = await repo.list_streams(school_a.school_id)
        assert len(streams) >= 2
        names = {s.name for s in streams}
        assert "Science" in names
        assert "Commerce" in names

    @pytest.mark.asyncio
    async def test_list_streams_filter_active(
        self, db_session: AsyncSession, school_a: School, make_stream,
    ) -> None:
        await make_stream(school_id=school_a.school_id, code="SCI", is_active=True)
        await make_stream(school_id=school_a.school_id, code="OLD", is_active=False)
        repo = StreamRepository(db_session)
        active = await repo.list_streams(school_a.school_id, is_active=True)
        assert all(s.is_active for s in active)

    @pytest.mark.asyncio
    async def test_count_streams(
        self, db_session: AsyncSession, school_a: School, make_stream,
    ) -> None:
        await make_stream(school_id=school_a.school_id, code="SCI")
        await make_stream(school_id=school_a.school_id, code="COM")
        repo = StreamRepository(db_session)
        count = await repo.count_streams(school_a.school_id)
        assert count >= 2

    @pytest.mark.asyncio
    async def test_exists_stream(
        self, db_session: AsyncSession, school_a: School, make_stream,
    ) -> None:
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        repo = StreamRepository(db_session)
        assert await repo.exists_stream(stream.id, school_a.school_id) is True
        assert await repo.exists_stream(999999, school_a.school_id) is False

    @pytest.mark.asyncio
    async def test_get_by_code(
        self, db_session: AsyncSession, school_a: School, make_stream,
    ) -> None:
        await make_stream(school_id=school_a.school_id, code="SCI")
        repo = StreamRepository(db_session)
        result = await repo.get_by_code(school_a.school_id, "SCI")
        assert result is not None
        assert result.code == "SCI"

    # ------------------------------------------------------------------
    # Tenant isolation
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_tenant_isolation_get(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_stream,
    ) -> None:
        """School B cannot read School A's streams."""
        stream_a = await make_stream(school_id=school_a.school_id, code="SCI")
        repo = StreamRepository(db_session)
        # School B tries to fetch School A's stream
        result = await repo.get_stream(stream_a.id, school_b.school_id)
        assert result is None

    @pytest.mark.asyncio
    async def test_tenant_isolation_list(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_stream,
    ) -> None:
        """School B's list should not include School A's streams."""
        await make_stream(school_id=school_a.school_id, code="SCI")
        await make_stream(school_id=school_b.school_id, code="ART")
        repo = StreamRepository(db_session)
        streams_b = await repo.list_streams(school_b.school_id)
        school_ids = {s.school_id for s in streams_b}
        assert school_a.school_id not in school_ids

    @pytest.mark.asyncio
    async def test_tenant_isolation_update(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_stream,
    ) -> None:
        """School B cannot update School A's stream."""
        stream_a = await make_stream(school_id=school_a.school_id, code="SCI")
        repo = StreamRepository(db_session)
        result = await repo.update_stream(
            stream_a.id, school_b.school_id, {"name": "Hacked"},
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_tenant_isolation_delete(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_stream,
    ) -> None:
        """School B cannot delete School A's stream."""
        stream_a = await make_stream(school_id=school_a.school_id, code="SCI")
        repo = StreamRepository(db_session)
        result = await repo.delete_stream(stream_a.id, school_b.school_id)
        assert result is False
        # Confirm it still exists for School A
        assert await repo.get_stream(stream_a.id, school_a.school_id) is not None

    # ------------------------------------------------------------------
    # Uniqueness
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_duplicate_code_same_school_rejected(
        self, db_session: AsyncSession, school_a: School, make_stream,
    ) -> None:
        """Same stream code within the same school → DuplicateResourceError."""
        await make_stream(school_id=school_a.school_id, code="SCI")
        repo = StreamRepository(db_session)
        with pytest.raises(DuplicateResourceError):
            await repo.create_stream(
                school_a.school_id, {"name": "Science 2", "code": "SCI"},
            )

    @pytest.mark.asyncio
    async def test_duplicate_code_different_school_allowed(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_stream,
    ) -> None:
        """Same stream code across different schools → allowed."""
        await make_stream(school_id=school_a.school_id, code="SCI")
        repo = StreamRepository(db_session)
        stream_b = await repo.create_stream(
            school_b.school_id, {"name": "Science", "code": "SCI"},
        )
        assert stream_b.school_id == school_b.school_id
        assert stream_b.code == "SCI"


# ======================================================================
# 2. Subject Repository
# ======================================================================


class TestSubjectRepository:
    """Tests for SubjectRepository."""

    @pytest.mark.asyncio
    async def test_create_subject(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = SubjectRepository(db_session)
        subject = await repo.create_subject(
            school_a.school_id,
            {"name": "Mathematics", "short_code": "MATH", "category": "core"},
        )
        assert subject.subject_id is not None
        assert subject.school_id == school_a.school_id

    @pytest.mark.asyncio
    async def test_get_subject(
        self, db_session: AsyncSession, school_a: School, make_subject,
    ) -> None:
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = SubjectRepository(db_session)
        fetched = await repo.get_subject(subject.subject_id, school_a.school_id)
        assert fetched is not None
        assert fetched.subject_id == subject.subject_id

    @pytest.mark.asyncio
    async def test_get_by_short_code(
        self, db_session: AsyncSession, school_a: School, make_subject,
    ) -> None:
        await make_subject(school_id=school_a.school_id, short_code="PHY", name="Physics")
        repo = SubjectRepository(db_session)
        result = await repo.get_by_short_code(school_a.school_id, "PHY")
        assert result is not None
        assert result.short_code == "PHY"

    @pytest.mark.asyncio
    async def test_list_subjects_with_filters(
        self, db_session: AsyncSession, school_a: School, make_subject,
    ) -> None:
        await make_subject(
            school_id=school_a.school_id, short_code="MATH",
            category="core", is_compulsory=True,
        )
        await make_subject(
            school_id=school_a.school_id, short_code="ART", name="Art",
            category="elective", is_compulsory=False,
        )
        repo = SubjectRepository(db_session)
        core_subjects = await repo.list_subjects(
            school_a.school_id, category="core",
        )
        assert all(s.category == "core" for s in core_subjects)

    @pytest.mark.asyncio
    async def test_update_subject(
        self, db_session: AsyncSession, school_a: School, make_subject,
    ) -> None:
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = SubjectRepository(db_session)
        updated = await repo.update_subject(
            subject.subject_id, school_a.school_id, {"name": "Advanced Mathematics"},
        )
        assert updated is not None
        assert updated.name == "Advanced Mathematics"

    @pytest.mark.asyncio
    async def test_delete_subject(
        self, db_session: AsyncSession, school_a: School, make_subject,
    ) -> None:
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = SubjectRepository(db_session)
        assert await repo.delete_subject(subject.subject_id, school_a.school_id) is True
        assert await repo.get_subject(subject.subject_id, school_a.school_id) is None

    # -- Tenant isolation --

    @pytest.mark.asyncio
    async def test_tenant_isolation_get(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_subject,
    ) -> None:
        subject_a = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = SubjectRepository(db_session)
        assert await repo.get_subject(subject_a.subject_id, school_b.school_id) is None

    @pytest.mark.asyncio
    async def test_tenant_isolation_update(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_subject,
    ) -> None:
        subject_a = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = SubjectRepository(db_session)
        result = await repo.update_subject(
            subject_a.subject_id, school_b.school_id, {"name": "Hacked"},
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_tenant_isolation_delete(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_subject,
    ) -> None:
        subject_a = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = SubjectRepository(db_session)
        assert await repo.delete_subject(subject_a.subject_id, school_b.school_id) is False
        assert await repo.get_subject(subject_a.subject_id, school_a.school_id) is not None

    # -- Uniqueness --

    @pytest.mark.asyncio
    async def test_duplicate_short_code_same_school_rejected(
        self, db_session: AsyncSession, school_a: School, make_subject,
    ) -> None:
        await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = SubjectRepository(db_session)
        with pytest.raises(DuplicateResourceError):
            await repo.create_subject(
                school_a.school_id,
                {"name": "Math 2", "short_code": "MATH", "category": "core"},
            )

    @pytest.mark.asyncio
    async def test_duplicate_short_code_different_school_allowed(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_subject,
    ) -> None:
        await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = SubjectRepository(db_session)
        subject_b = await repo.create_subject(
            school_b.school_id,
            {"name": "Mathematics", "short_code": "MATH", "category": "core"},
        )
        assert subject_b.school_id == school_b.school_id

    # -- Bulk --

    @pytest.mark.asyncio
    async def test_bulk_create_subjects(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = SubjectRepository(db_session)
        subjects = await repo.bulk_create_subjects(
            school_a.school_id,
            [
                {"name": "Physics", "short_code": "PHY", "category": "core"},
                {"name": "Chemistry", "short_code": "CHE", "category": "core"},
            ],
        )
        assert len(subjects) == 2
        codes = {s.short_code for s in subjects}
        assert codes == {"PHY", "CHE"}

    @pytest.mark.asyncio
    async def test_bulk_create_duplicate_rolls_back(
        self, db_session: AsyncSession, school_a: School, make_subject,
    ) -> None:
        await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = SubjectRepository(db_session)
        with pytest.raises(DuplicateResourceError):
            await repo.bulk_create_subjects(
                school_a.school_id,
                [
                    {"name": "English", "short_code": "ENG", "category": "core"},
                    {"name": "Math Dup", "short_code": "MATH", "category": "core"},
                ],
            )


# ======================================================================
# 3. StreamSubject Repository
# ======================================================================


class TestStreamSubjectRepository:
    """Tests for StreamSubjectRepository (composite-key entity)."""

    @pytest.mark.asyncio
    async def test_create_mapping(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_stream,
        make_subject,
    ) -> None:
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        subject = await make_subject(school_id=school_a.school_id, short_code="PHY")
        repo = StreamSubjectRepository(db_session)
        mapping = await repo.create_mapping(
            {"stream_id": stream.id, "subject_id": subject.subject_id},
        )
        assert mapping.stream_id == stream.id
        assert mapping.subject_id == subject.subject_id

    @pytest.mark.asyncio
    async def test_get_mapping(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_stream,
        make_subject,
    ) -> None:
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        subject = await make_subject(school_id=school_a.school_id, short_code="PHY")
        repo = StreamSubjectRepository(db_session)
        await repo.create_mapping(
            {"stream_id": stream.id, "subject_id": subject.subject_id},
        )
        fetched = await repo.get_mapping(stream.id, subject.subject_id, school_a.school_id)
        assert fetched is not None

    @pytest.mark.asyncio
    async def test_list_by_stream(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_stream,
        make_subject,
    ) -> None:
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        sub1 = await make_subject(school_id=school_a.school_id, short_code="PHY")
        sub2 = await make_subject(school_id=school_a.school_id, short_code="CHE")
        repo = StreamSubjectRepository(db_session)
        await repo.create_mapping(
            {"stream_id": stream.id, "subject_id": sub1.subject_id},
        )
        await repo.create_mapping(
            {"stream_id": stream.id, "subject_id": sub2.subject_id},
        )
        mappings = await repo.list_by_stream(stream.id, school_a.school_id)
        assert len(mappings) == 2

    @pytest.mark.asyncio
    async def test_delete_mapping(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_stream,
        make_subject,
    ) -> None:
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        subject = await make_subject(school_id=school_a.school_id, short_code="PHY")
        repo = StreamSubjectRepository(db_session)
        await repo.create_mapping(
            {"stream_id": stream.id, "subject_id": subject.subject_id},
        )
        deleted = await repo.delete_mapping(stream.id, subject.subject_id, school_a.school_id)
        assert deleted is True
        assert await repo.get_mapping(stream.id, subject.subject_id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_duplicate_mapping_rejected(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_stream,
        make_subject,
    ) -> None:
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        subject = await make_subject(school_id=school_a.school_id, short_code="PHY")
        repo = StreamSubjectRepository(db_session)
        await repo.create_mapping(
            {"stream_id": stream.id, "subject_id": subject.subject_id},
        )
        with pytest.raises(DuplicateResourceError):
            await repo.create_mapping(
                {"stream_id": stream.id, "subject_id": subject.subject_id},
            )

    @pytest.mark.asyncio
    async def test_exists_mapping(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_stream,
        make_subject,
    ) -> None:
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        subject = await make_subject(school_id=school_a.school_id, short_code="PHY")
        repo = StreamSubjectRepository(db_session)
        assert await repo.exists_mapping(stream.id, subject.subject_id, school_a.school_id) is False
        await repo.create_mapping(
            {"stream_id": stream.id, "subject_id": subject.subject_id},
        )
        assert await repo.exists_mapping(stream.id, subject.subject_id, school_a.school_id) is True


# ======================================================================
# 4. Class Repository
# ======================================================================


class TestClassRepository:
    """Tests for ClassRepository."""

    @pytest.mark.asyncio
    async def test_create_class(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        repo = ClassRepository(db_session)
        cls = await repo.create_class(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10,
                "section": "A",
                "max_students": 40,
            },
        )
        assert cls.class_id is not None
        assert cls.school_id == school_a.school_id
        assert cls.grade_level == 10
        assert cls.section == "A"

    @pytest.mark.asyncio
    async def test_get_class(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = ClassRepository(db_session)
        fetched = await repo.get_class(cls.class_id, school_a.school_id)
        assert fetched is not None
        assert fetched.class_id == cls.class_id

    @pytest.mark.asyncio
    async def test_list_classes_filters(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            grade_level=10, section="A",
        )
        await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            grade_level=11, section="A",
        )
        repo = ClassRepository(db_session)
        grade_10 = await repo.list_classes(
            school_a.school_id, grade_level=10,
        )
        assert all(c.grade_level == 10 for c in grade_10)

    @pytest.mark.asyncio
    async def test_update_class(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = ClassRepository(db_session)
        updated = await repo.update_class(
            cls.class_id, school_a.school_id, {"max_students": 50},
        )
        assert updated is not None
        assert updated.max_students == 50

    @pytest.mark.asyncio
    async def test_delete_class(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = ClassRepository(db_session)
        assert await repo.delete_class(cls.class_id, school_a.school_id) is True
        assert await repo.get_class(cls.class_id, school_a.school_id) is None

    # -- Tenant isolation --

    @pytest.mark.asyncio
    async def test_tenant_isolation_get(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        cls_a = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = ClassRepository(db_session)
        assert await repo.get_class(cls_a.class_id, school_b.school_id) is None

    @pytest.mark.asyncio
    async def test_tenant_isolation_update(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        cls_a = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = ClassRepository(db_session)
        result = await repo.update_class(
            cls_a.class_id, school_b.school_id, {"max_students": 99},
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_tenant_isolation_delete(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        cls_a = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = ClassRepository(db_session)
        assert await repo.delete_class(cls_a.class_id, school_b.school_id) is False

    # -- Increment strength --

    @pytest.mark.asyncio
    async def test_increment_strength(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        original_strength = cls.current_strength or 0 
        repo = ClassRepository(db_session)
        await repo.increment_strength(
            cls.class_id, school_a.school_id, 5,
        )
        # Re-fetch to verify
        updated = await repo.get_class(cls.class_id, school_a.school_id)
        assert updated is not None
        assert updated.current_strength == original_strength + 5


# ======================================================================
# 5. ClassSubject Repository
# ======================================================================


class TestClassSubjectRepository:
    """Tests for ClassSubjectRepository."""

    @pytest.mark.asyncio
    async def test_create_class_subject(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_subject,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = ClassSubjectRepository(db_session)
        mapping = await repo.create_class_subject(
            {"class_id": cls.class_id, "subject_id": subject.subject_id},
        )
        assert mapping.id is not None
        assert mapping.class_id == cls.class_id
        assert mapping.subject_id == subject.subject_id

    @pytest.mark.asyncio
    async def test_list_by_class(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_subject,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sub1 = await make_subject(school_id=school_a.school_id, short_code="MATH")
        sub2 = await make_subject(school_id=school_a.school_id, short_code="ENG", name="English")
        repo = ClassSubjectRepository(db_session)
        await repo.create_class_subject(
            {"class_id": cls.class_id, "subject_id": sub1.subject_id},
        )
        await repo.create_class_subject(
            {"class_id": cls.class_id, "subject_id": sub2.subject_id},
        )
        mappings = await repo.list_by_class(cls.class_id, school_a.school_id)
        assert len(mappings) == 2

    @pytest.mark.asyncio
    async def test_duplicate_class_subject_rejected(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_subject,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = ClassSubjectRepository(db_session)
        await repo.create_class_subject(
            {"class_id": cls.class_id, "subject_id": subject.subject_id},
        )
        with pytest.raises(DuplicateResourceError):
            await repo.create_class_subject(
                {"class_id": cls.class_id, "subject_id": subject.subject_id},
            )

    @pytest.mark.asyncio
    async def test_update_class_subject(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_subject,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = ClassSubjectRepository(db_session)
        mapping = await repo.create_class_subject(
            {"class_id": cls.class_id, "subject_id": subject.subject_id},
        )
        updated = await repo.update_class_subject(
            mapping.id, {"is_elective": True},
        )
        assert updated is not None
        assert updated.is_elective is True

    @pytest.mark.asyncio
    async def test_delete_class_subject(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_subject,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = ClassSubjectRepository(db_session)
        mapping = await repo.create_class_subject(
            {"class_id": cls.class_id, "subject_id": subject.subject_id},
        )
        assert await repo.delete_class_subject(mapping.id) is True
        assert await repo.get_class_subject(mapping.id, school_id=school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_count_by_class(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_subject,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sub1 = await make_subject(school_id=school_a.school_id, short_code="MATH")
        sub2 = await make_subject(school_id=school_a.school_id, short_code="ENG", name="English")
        repo = ClassSubjectRepository(db_session)
        await repo.create_class_subject(
            {"class_id": cls.class_id, "subject_id": sub1.subject_id},
        )
        await repo.create_class_subject(
            {"class_id": cls.class_id, "subject_id": sub2.subject_id},
        )
        assert await repo.count_by_class(cls.class_id, school_a.school_id) == 2


# ======================================================================
# 6. ClassPeriod Repository
# ======================================================================


class TestClassPeriodRepository:
    """Tests for ClassPeriodRepository."""

    @pytest.mark.asyncio
    async def test_create_period(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        import datetime as dt

        repo = ClassPeriodRepository(db_session)
        period = await repo.create_period(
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
        assert period.school_id == school_a.school_id
        assert period.ordering == 1

    @pytest.mark.asyncio
    async def test_get_period(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        import datetime as dt

        repo = ClassPeriodRepository(db_session)
        period = await repo.create_period(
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
        fetched = await repo.get_period(period.period_id, school_a.school_id)
        assert fetched is not None
        assert fetched.name == "Period 1"

    @pytest.mark.asyncio
    async def test_list_periods_ordered(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        import datetime as dt

        repo = ClassPeriodRepository(db_session)
        await repo.create_period(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "name": "Period 2",
                "ordering": 2,
                "start_time": dt.time(9, 0),
                "end_time": dt.time(9, 45),
                "type": "academic",
            },
        )
        await repo.create_period(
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
        periods = await repo.list_periods(school_a.school_id)
        assert periods[0].ordering < periods[1].ordering

    @pytest.mark.asyncio
    async def test_get_max_ordering(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        import datetime as dt

        repo = ClassPeriodRepository(db_session)
        # No periods yet
        max_ord = await repo.get_max_ordering(school_a.school_id, academic_year_a.id)
        assert max_ord == 0

        await repo.create_period(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "name": "Period 1",
                "ordering": 5,
                "start_time": dt.time(8, 0),
                "end_time": dt.time(8, 45),
                "type": "academic",
            },
        )
        max_ord = await repo.get_max_ordering(school_a.school_id, academic_year_a.id)
        assert max_ord == 5

    # -- Tenant isolation --

    @pytest.mark.asyncio
    async def test_tenant_isolation_get(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        import datetime as dt

        repo = ClassPeriodRepository(db_session)
        period = await repo.create_period(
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
        assert await repo.get_period(period.period_id, school_b.school_id) is None

    @pytest.mark.asyncio
    async def test_tenant_isolation_delete(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
    ) -> None:
        import datetime as dt

        repo = ClassPeriodRepository(db_session)
        period = await repo.create_period(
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
        assert await repo.delete_period(period.period_id, school_b.school_id) is False
        assert await repo.get_period(period.period_id, school_a.school_id) is not None

# ...existing code (TestClassPeriodRepository ends above)...


# ======================================================================
# 7. CurriculumStructure Repository
# ======================================================================


class TestCurriculumStructureRepository:
    """Tests for CurriculumStructureRepository."""

    @pytest.mark.asyncio
    async def test_create_curriculum(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
    ) -> None:
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = CurriculumStructureRepository(db_session)
        cur = await repo.create_curriculum(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "grade_level": 10,
                "subject_id": subject.subject_id,
                "curriculum_name": "CBSE Maths 10",
                "structure_data": {"units": [{"title": "Algebra", "hours": 20}]},
            },
        )
        assert cur.id is not None
        assert cur.school_id == school_a.school_id
        assert cur.curriculum_name == "CBSE Maths 10"

    @pytest.mark.asyncio
    async def test_get_curriculum(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_curriculum,
    ) -> None:
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        cur = await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=subject.subject_id,
        )
        repo = CurriculumStructureRepository(db_session)
        fetched = await repo.get_curriculum(cur.id, school_a.school_id)
        assert fetched is not None
        assert fetched.id == cur.id

    @pytest.mark.asyncio
    async def test_get_curriculum_not_found(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = CurriculumStructureRepository(db_session)
        assert await repo.get_curriculum(999999, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_list_curricula(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_curriculum,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="M1")
        await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
            curriculum_name="Cur 1",
        )
        await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
            curriculum_name="Cur 2",
            grade_level=11,
        )
        repo = CurriculumStructureRepository(db_session)
        results = await repo.list_curricula(school_a.school_id)
        assert len(results) >= 2

    @pytest.mark.asyncio
    async def test_list_curricula_filter_grade(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_curriculum,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
            grade_level=10,
        )
        await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
            grade_level=12,
            curriculum_name="G12",
        )
        repo = CurriculumStructureRepository(db_session)
        results = await repo.list_curricula(school_a.school_id, grade_level=10)
        assert all(r.grade_level == 10 for r in results)

    @pytest.mark.asyncio
    async def test_update_curriculum(
        self,
        db_session: AsyncSession,
        school_a: School,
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
        repo = CurriculumStructureRepository(db_session)
        updated = await repo.update_curriculum(
            cur.id, school_a.school_id, {"curriculum_name": "Updated Name"},
        )
        assert updated is not None
        assert updated.curriculum_name == "Updated Name"

    @pytest.mark.asyncio
    async def test_delete_curriculum(
        self,
        db_session: AsyncSession,
        school_a: School,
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
        repo = CurriculumStructureRepository(db_session)
        assert await repo.delete_curriculum(cur.id, school_a.school_id) is True
        assert await repo.get_curriculum(cur.id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_tenant_isolation(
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
        repo = CurriculumStructureRepository(db_session)
        assert await repo.get_curriculum(cur.id, school_b.school_id) is None
        assert await repo.delete_curriculum(cur.id, school_b.school_id) is False


# ======================================================================
# 8. TeachingPlanTemplate Repository
# ======================================================================


class TestTeachingPlanTemplateRepository:

    @pytest.mark.asyncio
    async def test_create_template(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = TeachingPlanTemplateRepository(db_session)
        tpl = await repo.create_template(
            school_a.school_id,
            {"template_name": "Weekly Plan", "template_structure": {"sections": []}},
        )
        assert tpl.id is not None
        assert tpl.school_id == school_a.school_id

    @pytest.mark.asyncio
    async def test_get_template(
        self, db_session: AsyncSession, school_a: School, make_template,
    ) -> None:
        tpl = await make_template(school_id=school_a.school_id, template_name="T1")
        repo = TeachingPlanTemplateRepository(db_session)
        fetched = await repo.get_template(tpl.id, school_a.school_id)
        assert fetched is not None
        assert fetched.template_name == "T1"

    @pytest.mark.asyncio
    async def test_list_templates(
        self, db_session: AsyncSession, school_a: School, make_template,
    ) -> None:
        await make_template(school_id=school_a.school_id, template_name="T1")
        await make_template(school_id=school_a.school_id, template_name="T2")
        repo = TeachingPlanTemplateRepository(db_session)
        results = await repo.list_templates(school_a.school_id)
        assert len(results) >= 2

    @pytest.mark.asyncio
    async def test_update_template(
        self, db_session: AsyncSession, school_a: School, make_template,
    ) -> None:
        tpl = await make_template(school_id=school_a.school_id)
        repo = TeachingPlanTemplateRepository(db_session)
        updated = await repo.update_template(
            tpl.id, school_a.school_id, {"template_name": "Updated"},
        )
        assert updated is not None
        assert updated.template_name == "Updated"

    @pytest.mark.asyncio
    async def test_delete_template(
        self, db_session: AsyncSession, school_a: School, make_template,
    ) -> None:
        tpl = await make_template(school_id=school_a.school_id)
        repo = TeachingPlanTemplateRepository(db_session)
        assert await repo.delete_template(tpl.id, school_a.school_id) is True
        assert await repo.get_template(tpl.id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_template,
    ) -> None:
        tpl = await make_template(school_id=school_a.school_id)
        repo = TeachingPlanTemplateRepository(db_session)
        assert await repo.get_template(tpl.id, school_b.school_id) is None


# ======================================================================
# 9. TeachingPlan Repository
# ======================================================================


class TestTeachingPlanRepository:

    @pytest.mark.asyncio
    async def test_create_plan(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_teacher,
    ) -> None:
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        teacher_id = await make_teacher(school_id=school_a.school_id)
        repo = TeachingPlanRepository(db_session)
        plan = await repo.create_plan(
            school_a.school_id,
            {
                "teacher_id": teacher_id,
                "academic_year_id": academic_year_a.id,
                "subject_id": subject.subject_id,
                "plan_title": "Term 1 Plan",
            },
        )
        assert plan.id is not None
        assert plan.school_id == school_a.school_id

    @pytest.mark.asyncio
    async def test_get_plan(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_teacher,
        make_teaching_plan,
    ) -> None:
        subject = await make_subject(school_id=school_a.school_id, short_code="MATH")
        teacher_id = await make_teacher(school_id=school_a.school_id)
        plan = await make_teaching_plan(
            school_id=school_a.school_id,
            teacher_id=teacher_id,
            academic_year_id=academic_year_a.id,
            subject_id=subject.subject_id,
        )
        repo = TeachingPlanRepository(db_session)
        fetched = await repo.get_plan(plan.id, school_a.school_id)
        assert fetched is not None

    @pytest.mark.asyncio
    async def test_list_plans_filter_teacher(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_teacher,
        make_teaching_plan,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        t1 = await make_teacher(school_id=school_a.school_id)
        t2 = await make_teacher(school_id=school_a.school_id)
        await make_teaching_plan(
            school_id=school_a.school_id, teacher_id=t1,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id, plan_title="P1",
        )
        await make_teaching_plan(
            school_id=school_a.school_id, teacher_id=t2,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id, plan_title="P2",
        )
        repo = TeachingPlanRepository(db_session)
        results = await repo.list_plans(school_a.school_id, teacher_id=t1)
        assert all(r.teacher_id == t1 for r in results)

    @pytest.mark.asyncio
    async def test_update_plan(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_teacher,
        make_teaching_plan,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        tid = await make_teacher(school_id=school_a.school_id)
        plan = await make_teaching_plan(
            school_id=school_a.school_id, teacher_id=tid,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        repo = TeachingPlanRepository(db_session)
        updated = await repo.update_plan(
            plan.id, school_a.school_id, {"plan_title": "Revised Plan"},
        )
        assert updated is not None
        assert updated.plan_title == "Revised Plan"

    @pytest.mark.asyncio
    async def test_delete_plan(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_teacher,
        make_teaching_plan,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        tid = await make_teacher(school_id=school_a.school_id)
        plan = await make_teaching_plan(
            school_id=school_a.school_id, teacher_id=tid,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        repo = TeachingPlanRepository(db_session)
        assert await repo.delete_plan(plan.id, school_a.school_id) is True
        assert await repo.get_plan(plan.id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_teacher,
        make_teaching_plan,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        tid = await make_teacher(school_id=school_a.school_id)
        plan = await make_teaching_plan(
            school_id=school_a.school_id, teacher_id=tid,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        repo = TeachingPlanRepository(db_session)
        assert await repo.get_plan(plan.id, school_b.school_id) is None


# ======================================================================
# 10. SyllabusCoverage Repository
# ======================================================================


class TestSyllabusCoverageRepository:

    @pytest.mark.asyncio
    async def test_create_coverage(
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
        tid = await make_teacher(school_id=school_a.school_id)
        repo = SyllabusCoverageRepository(db_session)
        cov = await repo.create_coverage(
            school_a.school_id,
            {
                "curriculum_id": cur.id,
                "class_id": cls.class_id,
                "teacher_id": tid,
                "unit_number": 1,
                "chapter_number": 1,
                "topic_name": "Linear Equations",
                "status": "not_started",
            },
        )
        assert cov.id is not None
        assert cov.school_id == school_a.school_id

    @pytest.mark.asyncio
    async def test_list_by_curriculum(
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
        tid = await make_teacher(school_id=school_a.school_id)
        await make_syllabus_coverage(
            school_id=school_a.school_id, curriculum_id=cur.id,
            class_id=cls.class_id, teacher_id=tid,
            unit_number=1, chapter_number=1, topic_name="Topic A",
        )
        await make_syllabus_coverage(
            school_id=school_a.school_id, curriculum_id=cur.id,
            class_id=cls.class_id, teacher_id=tid,
            unit_number=1, chapter_number=2, topic_name="Topic B",
        )
        repo = SyllabusCoverageRepository(db_session)
        results = await repo.list_by_curriculum(cur.id, school_a.school_id)
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_update_coverage_status(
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
        tid = await make_teacher(school_id=school_a.school_id)
        cov = await make_syllabus_coverage(
            school_id=school_a.school_id, curriculum_id=cur.id,
            class_id=cls.class_id, teacher_id=tid,
        )
        repo = SyllabusCoverageRepository(db_session)
        updated = await repo.update_coverage(
            cov.id, school_a.school_id, {"status": "completed"},
        )
        assert updated is not None
        assert updated.status == "completed"

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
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
        tid = await make_teacher(school_id=school_a.school_id)
        cov = await make_syllabus_coverage(
            school_id=school_a.school_id, curriculum_id=cur.id,
            class_id=cls.class_id, teacher_id=tid,
        )
        repo = SyllabusCoverageRepository(db_session)
        assert await repo.get_coverage(cov.id, school_b.school_id) is None


# ======================================================================
# 11. ExamType Repository
# ======================================================================


class TestExamTypeRepository:

    @pytest.mark.asyncio
    async def test_create_exam_type(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = ExamTypeRepository(db_session)
        et = await repo.create_exam_type(
            school_a.school_id, {"type_name": "Unit Test", "code": "UT"},
        )
        assert et.exam_type_id is not None
        assert et.type_name == "Unit Test"

    @pytest.mark.asyncio
    async def test_get_exam_type(
        self, db_session: AsyncSession, school_a: School, make_exam_type,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        repo = ExamTypeRepository(db_session)
        fetched = await repo.get_exam_type(et.exam_type_id, school_a.school_id)
        assert fetched is not None

    @pytest.mark.asyncio
    async def test_get_by_name(
        self, db_session: AsyncSession, school_a: School, make_exam_type,
    ) -> None:
        await make_exam_type(school_id=school_a.school_id, type_name="Mid-term")
        repo = ExamTypeRepository(db_session)
        result = await repo.get_by_name(school_a.school_id, "Mid-term")
        assert result is not None
        assert result.type_name == "Mid-term"

    @pytest.mark.asyncio
    async def test_list_exam_types(
        self, db_session: AsyncSession, school_a: School, make_exam_type,
    ) -> None:
        await make_exam_type(school_id=school_a.school_id, type_name="UT")
        await make_exam_type(school_id=school_a.school_id, type_name="MT")
        repo = ExamTypeRepository(db_session)
        results = await repo.list_exam_types(school_a.school_id)
        assert len(results) >= 2

    @pytest.mark.asyncio
    async def test_update_exam_type(
        self, db_session: AsyncSession, school_a: School, make_exam_type,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        repo = ExamTypeRepository(db_session)
        updated = await repo.update_exam_type(
            et.exam_type_id, school_a.school_id, {"type_name": "Unit Test 1"},
        )
        assert updated is not None
        assert updated.type_name == "Unit Test 1"

    @pytest.mark.asyncio
    async def test_delete_exam_type(
        self, db_session: AsyncSession, school_a: School, make_exam_type,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        repo = ExamTypeRepository(db_session)
        assert await repo.delete_exam_type(et.exam_type_id, school_a.school_id) is True
        assert await repo.get_exam_type(et.exam_type_id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_exam_type,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        repo = ExamTypeRepository(db_session)
        assert await repo.get_exam_type(et.exam_type_id, school_b.school_id) is None


# ======================================================================
# 12. Exam Repository
# ======================================================================


class TestExamRepository:

    @pytest.mark.asyncio
    async def test_create_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        repo = ExamRepository(db_session)
        exam = await repo.create_exam(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "exam_type_id": et.exam_type_id,
                "exam_name": "Mid-term 2025",
                "start_date": dt.date(2025, 9, 1),
                "end_date": dt.date(2025, 9, 15),
            },
        )
        assert exam.id is not None

    @pytest.mark.asyncio
    async def test_get_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        repo = ExamRepository(db_session)
        fetched = await repo.get_exam(exam.id, school_a.school_id)
        assert fetched is not None

    @pytest.mark.asyncio
    async def test_list_exams_filter_type(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
    ) -> None:
        et1 = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        et2 = await make_exam_type(school_id=school_a.school_id, type_name="FE")
        await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et1.exam_type_id, exam_name="E1",
        )
        await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et2.exam_type_id, exam_name="E2",
        )
        repo = ExamRepository(db_session)
        results = await repo.list_exams(
            school_a.school_id, exam_type_id=et1.exam_type_id,
        )
        assert all(r.exam_type_id == et1.exam_type_id for r in results)

    @pytest.mark.asyncio
    async def test_update_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        repo = ExamRepository(db_session)
        updated = await repo.update_exam(
            exam.id, school_a.school_id, {"exam_name": "Final Exam"},
        )
        assert updated is not None
        assert updated.exam_name == "Final Exam"

    @pytest.mark.asyncio
    async def test_delete_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        repo = ExamRepository(db_session)
        assert await repo.delete_exam(exam.id, school_a.school_id) is True
        assert await repo.get_exam(exam.id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        repo = ExamRepository(db_session)
        assert await repo.get_exam(exam.id, school_b.school_id) is None


# ======================================================================
# 13. ExamClassMapping Repository
# ======================================================================


class TestExamClassMappingRepository:

    @pytest.mark.asyncio
    async def test_create_mapping(
        self,
        db_session: AsyncSession,
        school_a: School,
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
        repo = ExamClassMappingRepository(db_session)
        mapping = await repo.create_mapping(
            {"exam_id": exam.id, "class_id": cls.class_id},
        )
        assert mapping.id is not None

    @pytest.mark.asyncio
    async def test_list_by_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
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
        c1 = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            section="A",
        )
        c2 = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            section="B",
        )
        repo = ExamClassMappingRepository(db_session)
        await repo.create_mapping({"exam_id": exam.id, "class_id": c1.class_id})
        await repo.create_mapping({"exam_id": exam.id, "class_id": c2.class_id})
        results = await repo.list_by_exam(exam.id, school_a.school_id)
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_delete_mapping(
        self,
        db_session: AsyncSession,
        school_a: School,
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
        repo = ExamClassMappingRepository(db_session)
        await repo.create_mapping({"exam_id": exam.id, "class_id": cls.class_id})
        assert await repo.delete_mapping(exam.id, cls.class_id, school_a.school_id) is True
        assert await repo.get_by_exam_class(exam.id, cls.class_id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_duplicate_mapping_rejected(
        self,
        db_session: AsyncSession,
        school_a: School,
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
        repo = ExamClassMappingRepository(db_session)
        await repo.create_mapping({"exam_id": exam.id, "class_id": cls.class_id})
        with pytest.raises(DuplicateResourceError):
            await repo.create_mapping({"exam_id": exam.id, "class_id": cls.class_id})


# ======================================================================
# 14. Mark Repository
# ======================================================================


class TestMarkRepository:

    @pytest.mark.asyncio
    async def test_create_mark(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_student,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        student_id = await make_student(school_id=school_a.school_id)
        repo = MarkRepository(db_session)
        mark = await repo.create_mark(
            school_a.school_id,
            {
                "student_id": student_id,
                "exam_id": exam.id,
                "subject_id": sub.subject_id,
                "marks_obtained": 85.0,
                "max_marks": 100.0,
            },
        )
        assert mark.id is not None

    @pytest.mark.asyncio
    async def test_get_by_student_exam_subject(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_student,
        make_mark,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        await make_mark(
            school_id=school_a.school_id, student_id=sid,
            exam_id=exam.id, subject_id=sub.subject_id,
        )
        repo = MarkRepository(db_session)
        result = await repo.get_by_student_exam_subject(
            sid, exam.id, sub.subject_id, school_a.school_id,
        )
        assert result is not None

    @pytest.mark.asyncio
    async def test_list_by_student_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_student,
        make_mark,
    ) -> None:
        s1 = await make_subject(school_id=school_a.school_id, short_code="M1")
        s2 = await make_subject(school_id=school_a.school_id, short_code="M2", name="Sci")
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        await make_mark(
            school_id=school_a.school_id, student_id=sid,
            exam_id=exam.id, subject_id=s1.subject_id,
        )
        await make_mark(
            school_id=school_a.school_id, student_id=sid,
            exam_id=exam.id, subject_id=s2.subject_id, marks_obtained=70.0,
        )
        repo = MarkRepository(db_session)
        results = await repo.list_by_student_exam(sid, exam.id, school_a.school_id)
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_student,
        make_mark,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        mark = await make_mark(
            school_id=school_a.school_id, student_id=sid,
            exam_id=exam.id, subject_id=sub.subject_id,
        )
        repo = MarkRepository(db_session)
        assert await repo.get_mark(mark.id, school_b.school_id) is None


# ======================================================================
# 15. GradingScale Repository
# ======================================================================


class TestGradingScaleRepository:

    @pytest.mark.asyncio
    async def test_create_scale(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = GradingScaleRepository(db_session)
        scale = await repo.create_scale(
            school_a.school_id, {"name": "CBSE 10-point"},
        )
        assert scale.id is not None

    @pytest.mark.asyncio
    async def test_get_scale(
        self, db_session: AsyncSession, school_a: School, make_grading_scale,
    ) -> None:
        scale = await make_grading_scale(school_id=school_a.school_id)
        repo = GradingScaleRepository(db_session)
        fetched = await repo.get_scale(scale.id, school_a.school_id)
        assert fetched is not None

    @pytest.mark.asyncio
    async def test_list_scales(
        self, db_session: AsyncSession, school_a: School, make_grading_scale,
    ) -> None:
        await make_grading_scale(school_id=school_a.school_id, name="S1")
        await make_grading_scale(school_id=school_a.school_id, name="S2")
        repo = GradingScaleRepository(db_session)
        results = await repo.list_scales(school_a.school_id)
        assert len(results) >= 2

    @pytest.mark.asyncio
    async def test_update_scale(
        self, db_session: AsyncSession, school_a: School, make_grading_scale,
    ) -> None:
        scale = await make_grading_scale(school_id=school_a.school_id)
        repo = GradingScaleRepository(db_session)
        updated = await repo.update_scale(
            scale.id, school_a.school_id, {"name": "Updated Scale"},
        )
        assert updated is not None
        assert updated.name == "Updated Scale"

    @pytest.mark.asyncio
    async def test_delete_scale(
        self, db_session: AsyncSession, school_a: School, make_grading_scale,
    ) -> None:
        scale = await make_grading_scale(school_id=school_a.school_id)
        repo = GradingScaleRepository(db_session)
        assert await repo.delete_scale(scale.id, school_a.school_id) is True

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_grading_scale,
    ) -> None:
        scale = await make_grading_scale(school_id=school_a.school_id)
        repo = GradingScaleRepository(db_session)
        assert await repo.get_scale(scale.id, school_b.school_id) is None


# ======================================================================
# 16. GradeDefinition Repository
# ======================================================================


class TestGradeDefinitionRepository:

    @pytest.mark.asyncio
    async def test_create_definition(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = GradeDefinitionRepository(db_session)
        gd = await repo.create_definition(
            school_a.school_id,
            {
                "grade_name": "A1",
                "min_percentage": 91.0,
                "max_percentage": 100.0,
                "grade_point": 10.0,
            },
        )
        assert gd.id is not None

    @pytest.mark.asyncio
    async def test_resolve_grade(
        self, db_session: AsyncSession, school_a: School,
        make_grading_scale, make_grade_definition,
    ) -> None:
        scale = await make_grading_scale(school_id=school_a.school_id)
        await make_grade_definition(
            school_id=school_a.school_id,
            grade_name="A1", min_percentage=91.0, max_percentage=100.0,
            scale_id=scale.id,
        )
        await make_grade_definition(
            school_id=school_a.school_id,
            grade_name="A2", min_percentage=81.0, max_percentage=90.0,
            grade_point=9.0, scale_id=scale.id,
        )
        repo = GradeDefinitionRepository(db_session)
        result = await repo.resolve_grade(school_a.school_id, 95.0, scale_id=scale.id)
        assert result is not None
        assert result.grade_name == "A1"

    @pytest.mark.asyncio
    async def test_list_definitions(
        self, db_session: AsyncSession, school_a: School, make_grade_definition,
    ) -> None:
        await make_grade_definition(
            school_id=school_a.school_id,
            grade_name="A1", min_percentage=91.0, max_percentage=100.0,
        )
        await make_grade_definition(
            school_id=school_a.school_id,
            grade_name="B1", min_percentage=71.0, max_percentage=80.0,
            grade_point=7.0,
        )
        repo = GradeDefinitionRepository(db_session)
        results = await repo.list_definitions(school_a.school_id)
        assert len(results) >= 2
        # Should be ordered by min_percentage DESC
        assert results[0].min_percentage >= results[1].min_percentage

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_grade_definition,
    ) -> None:
        gd = await make_grade_definition(school_id=school_a.school_id)
        repo = GradeDefinitionRepository(db_session)
        assert await repo.get_definition(gd.id, school_b.school_id) is None


# ======================================================================
# 17. QuestionBank Repository
# ======================================================================


class TestQuestionBankRepository:

    @pytest.mark.asyncio
    async def test_create_question(
        self, db_session: AsyncSession, school_a: School, make_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = QuestionBankRepository(db_session)
        q = await repo.create_question(
            school_a.school_id,
            {
                "subject_id": sub.subject_id,
                "question_text": "What is 2+2?",
                "question_type": "mcq",
                "complexity_level": "easy",
            },
        )
        assert q.question_id is not None

    @pytest.mark.asyncio
    async def test_list_questions_filter_complexity(
        self, db_session: AsyncSession, school_a: School, make_subject, make_question,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id,
            question_text="Q1", complexity_level="easy",
        )
        await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id,
            question_text="Q2", complexity_level="hard",
        )
        repo = QuestionBankRepository(db_session)
        easy = await repo.list_questions(
            school_a.school_id, complexity_level="easy",
        )
        assert all(q.complexity_level == "easy" for q in easy)

    @pytest.mark.asyncio
    async def test_bulk_create_questions(
        self, db_session: AsyncSession, school_a: School, make_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        repo = QuestionBankRepository(db_session)
        questions = await repo.bulk_create_questions(
            school_a.school_id,
            [
                {
                    "subject_id": sub.subject_id,
                    "question_text": "Q1",
                    "question_type": "mcq",
                    "complexity_level": "easy",
                },
                {
                    "subject_id": sub.subject_id,
                    "question_text": "Q2",
                    "question_type": "mcq",
                    "complexity_level": "medium",
                },
            ],
        )
        assert len(questions) == 2

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_subject,
        make_question,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        q = await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id,
        )
        repo = QuestionBankRepository(db_session)
        assert await repo.get_question(q.question_id, school_b.school_id) is None


# ======================================================================
# 18. ObjectiveExam Repository
# ======================================================================


class TestObjectiveExamRepository:

    @pytest.mark.asyncio
    async def test_create_exam(
        self, db_session: AsyncSession, school_a: School,
        academic_year_a: AcademicYear, make_subject, make_class,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="OE")
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = ObjectiveExamRepository(db_session)
        exam = await repo.create_exam(
            school_a.school_id,
            {
                "title": "Quiz 1",
                "exam_key": f"EK-{uuid4().hex[:8]}",
                "subject_id": sub.subject_id,
                "class_id": cls.class_id,
                "exam_date": dt.date.today(),
            },
        )
        assert exam.exam_id is not None

    @pytest.mark.asyncio
    async def test_get_by_exam_key(
        self, db_session: AsyncSession, school_a: School, make_objective_exam,
    ) -> None:
        key = f"EK-{uuid4().hex[:8]}"
        await make_objective_exam(school_id=school_a.school_id, exam_key=key)
        repo = ObjectiveExamRepository(db_session)
        result = await repo.get_by_exam_key(key, school_a.school_id)
        assert result is not None
        assert result.exam_key == key

    @pytest.mark.asyncio
    async def test_list_exams(
        self, db_session: AsyncSession, school_a: School, make_objective_exam,
    ) -> None:
        await make_objective_exam(school_id=school_a.school_id, title="Q1")
        await make_objective_exam(school_id=school_a.school_id, title="Q2")
        repo = ObjectiveExamRepository(db_session)
        results = await repo.list_exams(school_a.school_id)
        assert len(results) >= 2

    @pytest.mark.asyncio
    async def test_update_exam(
        self, db_session: AsyncSession, school_a: School, make_objective_exam,
    ) -> None:
        exam = await make_objective_exam(school_id=school_a.school_id)
        repo = ObjectiveExamRepository(db_session)
        updated = await repo.update_exam(
            exam.exam_id, school_a.school_id, {"title": "Updated Quiz"},
        )
        assert updated is not None
        assert updated.title == "Updated Quiz"

    @pytest.mark.asyncio
    async def test_delete_exam(
        self, db_session: AsyncSession, school_a: School, make_objective_exam,
    ) -> None:
        exam = await make_objective_exam(school_id=school_a.school_id)
        repo = ObjectiveExamRepository(db_session)
        assert await repo.delete_exam(exam.exam_id, school_a.school_id) is True

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_objective_exam,
    ) -> None:
        exam = await make_objective_exam(school_id=school_a.school_id)
        repo = ObjectiveExamRepository(db_session)
        assert await repo.get_exam(exam.exam_id, school_b.school_id) is None


# ======================================================================
# 19. ObjectiveExamQuestion Repository
# ======================================================================


class TestObjectiveExamQuestionRepository:

    @pytest.mark.asyncio
    async def test_create_link(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_subject,
        make_question,
        make_objective_exam,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        q = await make_question(school_id=school_a.school_id, subject_id=sub.subject_id)
        exam = await make_objective_exam(school_id=school_a.school_id)
        repo = ObjectiveExamQuestionRepository(db_session)
        link = await repo.create_link(
            {"exam_id": exam.exam_id, "question_id": q.question_id, "question_order": 1},
        )
        assert link.id is not None

    @pytest.mark.asyncio
    async def test_list_by_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_subject,
        make_question,
        make_objective_exam,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        q1 = await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id,
            question_text="Q1",
        )
        q2 = await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id,
            question_text="Q2",
        )
        exam = await make_objective_exam(school_id=school_a.school_id)
        repo = ObjectiveExamQuestionRepository(db_session)
        await repo.create_link(
            {"exam_id": exam.exam_id, "question_id": q1.question_id, "question_order": 1},
        )
        await repo.create_link(
            {"exam_id": exam.exam_id, "question_id": q2.question_id, "question_order": 2},
        )
        results = await repo.list_by_exam(exam.exam_id, school_a.school_id)
        assert len(results) == 2
        assert results[0].question_order < results[1].question_order

    @pytest.mark.asyncio
    async def test_delete_link(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_subject,
        make_question,
        make_objective_exam,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        q = await make_question(school_id=school_a.school_id, subject_id=sub.subject_id)
        exam = await make_objective_exam(school_id=school_a.school_id)
        repo = ObjectiveExamQuestionRepository(db_session)
        await repo.create_link(
            {"exam_id": exam.exam_id, "question_id": q.question_id, "question_order": 1},
        )
        assert await repo.delete_link(exam.exam_id, q.question_id, school_a.school_id) is True
        assert await repo.get_by_exam_question(exam.exam_id, q.question_id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_count_by_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_subject,
        make_question,
        make_objective_exam,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        q1 = await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id, question_text="Q1",
        )
        q2 = await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id, question_text="Q2",
        )
        exam = await make_objective_exam(school_id=school_a.school_id)
        repo = ObjectiveExamQuestionRepository(db_session)
        await repo.create_link(
            {"exam_id": exam.exam_id, "question_id": q1.question_id, "question_order": 1},
        )
        await repo.create_link(
            {"exam_id": exam.exam_id, "question_id": q2.question_id, "question_order": 2},
        )
        assert await repo.count_by_exam(exam.exam_id, school_a.school_id) == 2

    @pytest.mark.asyncio
    async def test_delete_all_by_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_subject,
        make_question,
        make_objective_exam,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        q1 = await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id, question_text="Q1",
        )
        q2 = await make_question(
            school_id=school_a.school_id, subject_id=sub.subject_id, question_text="Q2",
        )
        exam = await make_objective_exam(school_id=school_a.school_id)
        repo = ObjectiveExamQuestionRepository(db_session)
        await repo.create_link(
            {"exam_id": exam.exam_id, "question_id": q1.question_id, "question_order": 1},
        )
        await repo.create_link(
            {"exam_id": exam.exam_id, "question_id": q2.question_id, "question_order": 2},
        )
        deleted = await repo.delete_all_by_exam(exam.exam_id, school_a.school_id)
        assert deleted == 2
        assert await repo.count_by_exam(exam.exam_id, school_a.school_id) == 0


# ======================================================================
# 20. ObjectiveExamResult Repository
# ======================================================================


class TestObjectiveExamResultRepository:

    @pytest.mark.asyncio
    async def test_create_result(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_objective_exam,
        make_student,
    ) -> None:
        exam = await make_objective_exam(school_id=school_a.school_id)
        sid = await make_student(school_id=school_a.school_id)
        repo = ObjectiveExamResultRepository(db_session)
        result = await repo.create_result(
            school_a.school_id,
            {
                "exam_id": exam.exam_id,
                "student_id": sid,
                "total_questions": 20,
                "correct_answers": 15,
                "marks_obtained": 75.0,
            },
        )
        assert result.id is not None

    @pytest.mark.asyncio
    async def test_get_by_student_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_objective_exam,
        make_student,
    ) -> None:
        exam = await make_objective_exam(school_id=school_a.school_id)
        sid = await make_student(school_id=school_a.school_id)
        repo = ObjectiveExamResultRepository(db_session)
        await repo.create_result(
            school_a.school_id,
            {
                "exam_id": exam.exam_id,
                "student_id": sid,
                "total_questions": 20,
                "correct_answers": 15,
                "marks_obtained": 75.0,
            },
        )
        found = await repo.get_by_student_exam(exam.exam_id, sid, school_a.school_id)
        assert found is not None

    @pytest.mark.asyncio
    async def test_list_by_exam(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_objective_exam,
        make_student,
    ) -> None:
        exam = await make_objective_exam(school_id=school_a.school_id)
        s1 = await make_student(school_id=school_a.school_id)
        s2 = await make_student(school_id=school_a.school_id)
        repo = ObjectiveExamResultRepository(db_session)
        await repo.create_result(
            school_a.school_id,
            {"exam_id": exam.exam_id, "student_id": s1,
             "total_questions": 20, "correct_answers": 18, "marks_obtained": 90.0},
        )
        await repo.create_result(
            school_a.school_id,
            {"exam_id": exam.exam_id, "student_id": s2,
             "total_questions": 20, "correct_answers": 10, "marks_obtained": 50.0},
        )
        results = await repo.list_by_exam(school_a.school_id, exam.exam_id)
        assert len(results) == 2
        # Should be ordered by marks_obtained DESC
        assert results[0].marks_obtained >= results[1].marks_obtained

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_objective_exam,
        make_student,
    ) -> None:
        exam = await make_objective_exam(school_id=school_a.school_id)
        sid = await make_student(school_id=school_a.school_id)
        repo = ObjectiveExamResultRepository(db_session)
        res = await repo.create_result(
            school_a.school_id,
            {"exam_id": exam.exam_id, "student_id": sid,
             "total_questions": 20, "correct_answers": 15, "marks_obtained": 75.0},
        )
        assert await repo.get_result(res.id, school_b.school_id) is None


# ======================================================================
# 22. BaselineAssessment Repository
# ======================================================================


class TestBaselineAssessmentRepository:

    @pytest.mark.asyncio
    async def test_create_assessment(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        repo = BaselineAssessmentRepository(db_session)
        ba = await repo.create_assessment(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "name": "Baseline 2025",
                "grade_level": 10,
            },
        )
        assert ba.id is not None

    @pytest.mark.asyncio
    async def test_get_assessment(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_baseline_assessment,
    ) -> None:
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = BaselineAssessmentRepository(db_session)
        fetched = await repo.get_assessment(ba.id, school_a.school_id)
        assert fetched is not None

    @pytest.mark.asyncio
    async def test_list_assessments(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_baseline_assessment,
    ) -> None:
        await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            name="BA1",
        )
        await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            name="BA2",
        )
        repo = BaselineAssessmentRepository(db_session)
        results = await repo.list_assessments(school_a.school_id)
        assert len(results) >= 2

    @pytest.mark.asyncio
    async def test_delete_assessment(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_baseline_assessment,
    ) -> None:
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = BaselineAssessmentRepository(db_session)
        assert await repo.delete_assessment(ba.id, school_a.school_id) is True

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_baseline_assessment,
    ) -> None:
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = BaselineAssessmentRepository(db_session)
        assert await repo.get_assessment(ba.id, school_b.school_id) is None


# ======================================================================
# 24. CoScholasticArea Repository
# ======================================================================


class TestCoScholasticAreaRepository:

    @pytest.mark.asyncio
    async def test_create_area(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        repo = CoScholasticAreaRepository(db_session)
        area = await repo.create_area(
            school_a.school_id,
            {
                "academic_year_id": academic_year_a.id,
                "area_name": "Art & Craft",
                "area_type": "activity",
                "display_order": 1,
            },
        )
        assert area.id is not None

    @pytest.mark.asyncio
    async def test_list_areas_filter_type(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
    ) -> None:
        await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            area_name="Art", area_type="activity",
        )
        await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            area_name="Discipline", area_type="behavior", display_order=2,
        )
        repo = CoScholasticAreaRepository(db_session)
        activities = await repo.list_areas(
            school_a.school_id, area_type="activity",
        )
        assert all(a.area_type == "activity" for a in activities)

    @pytest.mark.asyncio
    async def test_update_area(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
    ) -> None:
        area = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = CoScholasticAreaRepository(db_session)
        updated = await repo.update_area(
            area.id, school_a.school_id, {"area_name": "Music"},
        )
        assert updated is not None
        assert updated.area_name == "Music"

    @pytest.mark.asyncio
    async def test_delete_area(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
    ) -> None:
        area = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = CoScholasticAreaRepository(db_session)
        assert await repo.delete_area(area.id, school_a.school_id) is True

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
    ) -> None:
        area = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = CoScholasticAreaRepository(db_session)
        assert await repo.get_area(area.id, school_b.school_id) is None

# ...existing code (TestBaselineAssessmentRepository ends above)...


# ======================================================================
# 23. BaselineAssessmentScore Repository
# ======================================================================


class TestBaselineAssessmentScoreRepository:

    @pytest.mark.asyncio
    async def test_create_score(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_baseline_assessment,
        make_student,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = BaselineAssessmentScoreRepository(db_session)
        score = await repo.create_score(
            school_a.school_id,
            {
                "baseline_id": ba.id,
                "student_id": sid,
                "skill_area": "Mathematics",
                "score": 72.0,
            },
        )
        assert score.id is not None
        assert score.school_id == school_a.school_id

    @pytest.mark.asyncio
    async def test_get_score(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_baseline_assessment,
        make_student,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = BaselineAssessmentScoreRepository(db_session)
        score = await repo.create_score(
            school_a.school_id,
            {
                "baseline_id": ba.id,
                "student_id": sid,
                "skill_area": "Mathematics",
                "score": 72.0,
            },
        )
        fetched = await repo.get_score(score.id, school_a.school_id)
        assert fetched is not None

    @pytest.mark.asyncio
    async def test_list_by_assessment(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_baseline_assessment,
        make_student,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        s1 = await make_student(school_id=school_a.school_id)
        s2 = await make_student(school_id=school_a.school_id)
        repo = BaselineAssessmentScoreRepository(db_session)
        await repo.create_score(
            school_a.school_id,
            {"baseline_id": ba.id, "student_id": s1,
             "skill_area": "Mathematics", "score": 72.0},
        )
        await repo.create_score(
            school_a.school_id,
            {"baseline_id": ba.id, "student_id": s2,
             "skill_area": "Mathematics", "score": 65.0},
        )
        results = await repo.list_by_baseline(school_a.school_id, ba.id)
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_list_by_student(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_baseline_assessment,
        make_student,
    ) -> None:
        sub1 = await make_subject(school_id=school_a.school_id, short_code="M1")
        sub2 = await make_subject(
            school_id=school_a.school_id, short_code="M2", name="Science",
        )
        ba1 = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            name="BA Math", subject_id=sub1.subject_id,
        )
        ba2 = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            name="BA Sci", subject_id=sub2.subject_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = BaselineAssessmentScoreRepository(db_session)
        await repo.create_score(
            school_a.school_id,
            {"baseline_id": ba1.id, "student_id": sid,
             "skill_area": "Mathematics", "score": 80.0},
        )
        await repo.create_score(
            school_a.school_id,
            {"baseline_id": ba2.id, "student_id": sid,
             "skill_area": "Science", "score": 60.0},
        )
        results = await repo.list_by_student(school_a.school_id, sid)
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_update_score(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_baseline_assessment,
        make_student,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = BaselineAssessmentScoreRepository(db_session)
        score = await repo.create_score(
            school_a.school_id,
            {"baseline_id": ba.id, "student_id": sid,
             "skill_area": "Mathematics", "score": 72.0},
        )
        updated = await repo.update_score(
            score.id, school_a.school_id, {"score": 85.0},
        )
        assert updated is not None
        assert updated.score == 85.0

    @pytest.mark.asyncio
    async def test_delete_score(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_baseline_assessment,
        make_student,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = BaselineAssessmentScoreRepository(db_session)
        score = await repo.create_score(
            school_a.school_id,
            {"baseline_id": ba.id, "student_id": sid,
             "skill_area": "Mathematics", "score": 72.0},
        )
        assert await repo.delete_score(score.id, school_a.school_id) is True
        assert await repo.get_score(score.id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_baseline_assessment,
        make_student,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="MATH")
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=sub.subject_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = BaselineAssessmentScoreRepository(db_session)
        score = await repo.create_score(
            school_a.school_id,
            {"baseline_id": ba.id, "student_id": sid,
             "skill_area": "Mathematics", "score": 72.0},
        )
        assert await repo.get_score(score.id, school_b.school_id) is None


# ...existing code (TestCoScholasticAreaRepository)...


# ======================================================================
# 25. CoScholasticGrade Repository
# ======================================================================


class TestCoScholasticGradeRepository:

    @pytest.mark.asyncio
    async def test_create_grade(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
        make_student,
    ) -> None:
        area = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = CoScholasticGradeRepository(db_session)
        grade = await repo.create_grade(
            school_a.school_id,
            {
                "co_scholastic_area_id": area.id,
                "student_id": sid,
                "academic_year_id": academic_year_a.id,
                "grade_obtained": "A",
            },
        )
        assert grade.id is not None
        assert grade.school_id == school_a.school_id

    @pytest.mark.asyncio
    async def test_get_grade(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
        make_student,
    ) -> None:
        area = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = CoScholasticGradeRepository(db_session)
        grade = await repo.create_grade(
            school_a.school_id,
            {
                "co_scholastic_area_id": area.id,
                "student_id": sid,
                "academic_year_id": academic_year_a.id,
                "grade_obtained": "A",
            },
        )
        fetched = await repo.get_grade(grade.id, school_a.school_id)
        assert fetched is not None
        assert fetched.grade_obtained == "A"

    @pytest.mark.asyncio
    async def test_list_by_student(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
        make_student,
    ) -> None:
        area1 = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            area_name="Art",
        )
        area2 = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            area_name="Music", display_order=2,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = CoScholasticGradeRepository(db_session)
        await repo.create_grade(
            school_a.school_id,
            {"co_scholastic_area_id": area1.id, "student_id": sid,
             "academic_year_id": academic_year_a.id,
             "grade_obtained": "A"},
        )
        await repo.create_grade(
            school_a.school_id,
            {"co_scholastic_area_id": area2.id, "student_id": sid,
             "academic_year_id": academic_year_a.id,
             "grade_obtained": "B"},
        )
        results = await repo.list_by_student(school_a.school_id, sid)
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_list_by_area(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
        make_exam_type,
        make_exam,
        make_student,
    ) -> None:
        area = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        et = await make_exam_type(school_id=school_a.school_id, type_name="CS-Exam")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        s1 = await make_student(school_id=school_a.school_id)
        s2 = await make_student(school_id=school_a.school_id)
        repo = CoScholasticGradeRepository(db_session)
        await repo.create_grade(
            school_a.school_id,
            {"co_scholastic_area_id": area.id, "student_id": s1,
             "academic_year_id": academic_year_a.id,
             "exam_id": exam.id,
             "grade_obtained": "A"},
        )
        await repo.create_grade(
            school_a.school_id,
            {"co_scholastic_area_id": area.id, "student_id": s2,
             "academic_year_id": academic_year_a.id,
             "exam_id": exam.id,
             "grade_obtained": "B"},
        )
        results = await repo.list_by_exam(school_a.school_id, exam.id, area_id=area.id)
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_update_grade(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
        make_student,
    ) -> None:
        area = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = CoScholasticGradeRepository(db_session)
        grade = await repo.create_grade(
            school_a.school_id,
            {"co_scholastic_area_id": area.id, "student_id": sid,
             "academic_year_id": academic_year_a.id,
             "grade_obtained": "B"},
        )
        updated = await repo.update_grade(
            grade.id, school_a.school_id, {"grade_obtained": "A"},
        )
        assert updated is not None
        assert updated.grade_obtained == "A"

    @pytest.mark.asyncio
    async def test_delete_grade(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
        make_student,
    ) -> None:
        area = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = CoScholasticGradeRepository(db_session)
        grade = await repo.create_grade(
            school_a.school_id,
            {"co_scholastic_area_id": area.id, "student_id": sid,
             "academic_year_id": academic_year_a.id,
             "grade_obtained": "A"},
        )
        assert await repo.delete_grade(grade.id, school_a.school_id) is True
        assert await repo.get_grade(grade.id, school_a.school_id) is None

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_co_scholastic_area,
        make_student,
    ) -> None:
        area = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = CoScholasticGradeRepository(db_session)
        grade = await repo.create_grade(
            school_a.school_id,
            {"co_scholastic_area_id": area.id, "student_id": sid,
             "academic_year_id": academic_year_a.id,
             "grade_obtained": "A"},
        )
        assert await repo.get_grade(grade.id, school_b.school_id) is None


# ======================================================================
# 26. ReportCardTemplate Repository
# ======================================================================


class TestReportCardTemplateRepository:

    @pytest.mark.asyncio
    async def test_create_template(
        self, db_session: AsyncSession, school_a: School,
    ) -> None:
        repo = ReportCardTemplateRepository(db_session)
        tpl = await repo.create_template(
            school_a.school_id,
            {"name": "CBSE RC", "layout_config": {"sections": []}, "is_default": True},
        )
        assert tpl.id is not None

    @pytest.mark.asyncio
    async def test_get_default_template(
        self, db_session: AsyncSession, school_a: School, make_report_card_template,
    ) -> None:
        await make_report_card_template(
            school_id=school_a.school_id, name="Default", is_default=True,
        )
        await make_report_card_template(
            school_id=school_a.school_id, name="Alt", is_default=False,
        )
        repo = ReportCardTemplateRepository(db_session)
        default = await repo.get_default_template(school_a.school_id)
        assert default is not None
        assert default.is_default is True

    @pytest.mark.asyncio
    async def test_set_default(
        self, db_session: AsyncSession, school_a: School, make_report_card_template,
    ) -> None:
        t1 = await make_report_card_template(
            school_id=school_a.school_id, name="T1", is_default=True,
        )
        t2 = await make_report_card_template(
            school_id=school_a.school_id, name="T2", is_default=False,
        )
        repo = ReportCardTemplateRepository(db_session)
        await repo.set_default(t2.id, school_a.school_id)

        # t2 should now be default
        new_default = await repo.get_default_template(school_a.school_id)
        assert new_default is not None
        assert new_default.id == t2.id

    @pytest.mark.asyncio
    async def test_list_templates(
        self, db_session: AsyncSession, school_a: School, make_report_card_template,
    ) -> None:
        await make_report_card_template(school_id=school_a.school_id, name="RC1")
        await make_report_card_template(school_id=school_a.school_id, name="RC2")
        repo = ReportCardTemplateRepository(db_session)
        results = await repo.list_templates(school_a.school_id)
        assert len(results) >= 2

    @pytest.mark.asyncio
    async def test_delete_template(
        self, db_session: AsyncSession, school_a: School, make_report_card_template,
    ) -> None:
        tpl = await make_report_card_template(school_id=school_a.school_id)
        repo = ReportCardTemplateRepository(db_session)
        assert await repo.delete_template(tpl.id, school_a.school_id) is True

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_report_card_template,
    ) -> None:
        tpl = await make_report_card_template(school_id=school_a.school_id)
        repo = ReportCardTemplateRepository(db_session)
        assert await repo.get_template(tpl.id, school_b.school_id) is None


# ======================================================================
# 27. StudentReportCard Repository
# ======================================================================


class TestStudentReportCardRepository:

    @pytest.mark.asyncio
    async def test_create_report(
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
        repo = StudentReportCardRepository(db_session)
        report = await repo.create_report(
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
        assert report.id is not None

    @pytest.mark.asyncio
    async def test_get_by_student_exam(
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
        repo = StudentReportCardRepository(db_session)
        await repo.create_report(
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
        found = await repo.get_by_student_exam(sid, exam.id, school_a.school_id)
        assert found is not None

    @pytest.mark.asyncio
    async def test_list_by_class_exam(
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
        s1 = await make_student(school_id=school_a.school_id)
        s2 = await make_student(school_id=school_a.school_id)
        repo = StudentReportCardRepository(db_session)
        await repo.create_report(
            school_a.school_id,
            {
                "student_id": s1, "exam_id": exam.id,
                "class_id": cls.class_id,
                "academic_year_id": academic_year_a.id,
                "total_max_marks": 500.0, "total_marks_obtained": 420.0, "percentage": 84.0,
            },
        )
        await repo.create_report(
            school_a.school_id,
            {
                "student_id": s2, "exam_id": exam.id,
                "class_id": cls.class_id,
                "academic_year_id": academic_year_a.id,
                "total_max_marks": 500.0, "total_marks_obtained": 380.0, "percentage": 76.0,
            },
        )
        results = await repo.list_by_class_exam(
            school_a.school_id, cls.class_id, exam.id,
        )
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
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
        repo = StudentReportCardRepository(db_session)
        report = await repo.create_report(
            school_a.school_id,
            {
                "student_id": sid, "exam_id": exam.id,
                "class_id": cls.class_id,
                "academic_year_id": academic_year_a.id,
                "total_max_marks": 500.0, "total_marks_obtained": 420.0, "percentage": 84.0,
            },
        )
        assert await repo.get_report(report.id, school_b.school_id) is None


# ...existing code...


# ======================================================================
# CROSS-CUTTING: Multi-tenant isolation across all repos
# ======================================================================


class TestCrossCuttingTenantIsolation:
    """
    Verify that school_b can NEVER see, update, or delete
    school_a's data across all school-scoped repositories.
    """

    @pytest.mark.asyncio
    async def test_full_isolation_chain(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_stream,
        make_subject,
        make_class,
        make_exam_type,
        make_exam,
        make_grading_scale,
        make_grade_definition,
        make_objective_exam,
        make_curriculum,
        make_template,
        make_baseline_assessment,
        make_co_scholastic_area,
        make_report_card_template,
    ) -> None:
        """One big test that creates school_a data and verifies school_b gets nothing."""
        # --- Phase 1 ---
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        subject = await make_subject(school_id=school_a.school_id, short_code="M1")

        # --- Phase 2 ---
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )

        # --- Phase 3 ---
        curriculum = await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=subject.subject_id,
        )
        template = await make_template(school_id=school_a.school_id)

        # --- Phase 4 ---
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        scale = await make_grading_scale(school_id=school_a.school_id)
        gd = await make_grade_definition(school_id=school_a.school_id)

        # --- Phase 5 ---
        obj_exam = await make_objective_exam(school_id=school_a.school_id)

        # --- Phase 6 ---
        ba = await make_baseline_assessment(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        co_area = await make_co_scholastic_area(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        rc_tpl = await make_report_card_template(school_id=school_a.school_id)

        # ---- School B repos should see NOTHING ----

        # Phase 1
        assert await StreamRepository(db_session).get_stream(
            stream.id, school_b.school_id,
        ) is None
        assert await SubjectRepository(db_session).get_subject(
            subject.subject_id, school_b.school_id,
        ) is None

        # Phase 2
        assert await ClassRepository(db_session).get_class(
            cls.class_id, school_b.school_id,
        ) is None

        # Phase 3
        assert await CurriculumStructureRepository(db_session).get_curriculum(
            curriculum.id, school_b.school_id,
        ) is None
        assert await TeachingPlanTemplateRepository(db_session).get_template(
            template.id, school_b.school_id,
        ) is None

        # Phase 4
        assert await ExamTypeRepository(db_session).get_exam_type(
            et.exam_type_id, school_b.school_id,
        ) is None
        assert await ExamRepository(db_session).get_exam(
            exam.id, school_b.school_id,
        ) is None
        assert await GradingScaleRepository(db_session).get_scale(
            scale.id, school_b.school_id,
        ) is None
        assert await GradeDefinitionRepository(db_session).get_definition(
            gd.id, school_b.school_id,
        ) is None

        # Phase 5
        assert await ObjectiveExamRepository(db_session).get_exam(
            obj_exam.exam_id, school_b.school_id,
        ) is None

        # Phase 6
        assert await BaselineAssessmentRepository(db_session).get_assessment(
            ba.id, school_b.school_id,
        ) is None
        assert await CoScholasticAreaRepository(db_session).get_area(
            co_area.id, school_b.school_id,
        ) is None
        assert await ReportCardTemplateRepository(db_session).get_template(
            rc_tpl.id, school_b.school_id,
        ) is None

    @pytest.mark.asyncio
    async def test_cross_school_update_blocked(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_stream,
        make_subject,
        make_class,
        make_exam_type,
        make_grading_scale,
        make_curriculum,
    ) -> None:
        """School B cannot update any of School A's records."""
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        subject = await make_subject(school_id=school_a.school_id, short_code="M1")
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        scale = await make_grading_scale(school_id=school_a.school_id)
        cur = await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=subject.subject_id,
        )

        assert await StreamRepository(db_session).update_stream(
            stream.id, school_b.school_id, {"name": "Hacked"},
        ) is None
        assert await SubjectRepository(db_session).update_subject(
            subject.subject_id, school_b.school_id, {"name": "Hacked"},
        ) is None
        assert await ClassRepository(db_session).update_class(
            cls.class_id, school_b.school_id, {"max_students": 999},
        ) is None
        assert await ExamTypeRepository(db_session).update_exam_type(
            et.exam_type_id, school_b.school_id, {"type_name": "Hacked"},
        ) is None
        assert await GradingScaleRepository(db_session).update_scale(
            scale.id, school_b.school_id, {"name": "Hacked"},
        ) is None
        assert await CurriculumStructureRepository(db_session).update_curriculum(
            cur.id, school_b.school_id, {"curriculum_name": "Hacked"},
        ) is None

    @pytest.mark.asyncio
    async def test_cross_school_delete_blocked(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_stream,
        make_subject,
        make_class,
        make_exam_type,
        make_grading_scale,
        make_curriculum,
    ) -> None:
        """School B cannot delete any of School A's records."""
        stream = await make_stream(school_id=school_a.school_id, code="SCI")
        subject = await make_subject(school_id=school_a.school_id, short_code="M1")
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        scale = await make_grading_scale(school_id=school_a.school_id)
        cur = await make_curriculum(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            subject_id=subject.subject_id,
        )

        assert await StreamRepository(db_session).delete_stream(
            stream.id, school_b.school_id,
        ) is False
        assert await SubjectRepository(db_session).delete_subject(
            subject.subject_id, school_b.school_id,
        ) is False
        assert await ClassRepository(db_session).delete_class(
            cls.class_id, school_b.school_id,
        ) is False
        assert await ExamTypeRepository(db_session).delete_exam_type(
            et.exam_type_id, school_b.school_id,
        ) is False
        assert await GradingScaleRepository(db_session).delete_scale(
            scale.id, school_b.school_id,
        ) is False
        assert await CurriculumStructureRepository(db_session).delete_curriculum(
            cur.id, school_b.school_id,
        ) is False

        # Confirm everything still exists for School A
        assert await StreamRepository(db_session).get_stream(
            stream.id, school_a.school_id,
        ) is not None
        assert await SubjectRepository(db_session).get_subject(
            subject.subject_id, school_a.school_id,
        ) is not None
        assert await ClassRepository(db_session).get_class(
            cls.class_id, school_a.school_id,
        ) is not None

    @pytest.mark.asyncio
    async def test_cross_school_list_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_stream,
        make_subject,
        make_class,
        make_exam_type,
    ) -> None:
        """School B's list calls never return School A's data."""
        await make_stream(school_id=school_a.school_id, code="SCI")
        await make_subject(school_id=school_a.school_id, short_code="M1")
        await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        await make_exam_type(school_id=school_a.school_id, type_name="UT")

        streams_b = await StreamRepository(db_session).list_streams(school_b.school_id)
        assert all(s.school_id == school_b.school_id for s in streams_b)

        subjects_b = await SubjectRepository(db_session).list_subjects(school_b.school_id)
        assert all(s.school_id == school_b.school_id for s in subjects_b)

        classes_b = await ClassRepository(db_session).list_classes(school_b.school_id)
        assert all(c.school_id == school_b.school_id for c in classes_b)

        ets_b = await ExamTypeRepository(db_session).list_exam_types(school_b.school_id)
        assert all(e.school_id == school_b.school_id for e in ets_b)

    @pytest.mark.asyncio
    async def test_cross_school_same_codes_allowed(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_stream,
        make_subject,
    ) -> None:
        """Same code/short_code in different schools should not conflict."""
        await make_stream(school_id=school_a.school_id, code="SCI")
        await make_subject(school_id=school_a.school_id, short_code="MATH")

        stream_b = await StreamRepository(db_session).create_stream(
            school_b.school_id, {"name": "Science", "code": "SCI"},
        )
        assert stream_b.school_id == school_b.school_id
        assert stream_b.code == "SCI"

        subject_b = await SubjectRepository(db_session).create_subject(
            school_b.school_id,
            {"name": "Mathematics", "short_code": "MATH", "category": "core"},
        )
        assert subject_b.school_id == school_b.school_id
        assert subject_b.short_code == "MATH"

    @pytest.mark.asyncio
    async def test_cross_school_count_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        make_stream,
    ) -> None:
        """Counts must be scoped to the requesting school."""
        await make_stream(school_id=school_a.school_id, code="SCI")
        await make_stream(school_id=school_a.school_id, code="COM")

        count_a = await StreamRepository(db_session).count_streams(school_a.school_id)
        count_b = await StreamRepository(db_session).count_streams(school_b.school_id)

        assert count_a >= 2
        assert count_b == 0


# ======================================================================
# TASK 0-4 — New repository method tests
# ======================================================================


class TestSubjectRepositoryBulkAndCrossEntity:
    """Tests for SubjectRepository.bulk_create_subjects & list_classes_for_subject."""

    @pytest.mark.asyncio
    async def test_list_classes_for_subject_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_class,
        make_class_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="PHY")
        c1 = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            grade_level=10, section="A",
        )
        c2 = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            grade_level=10, section="B",
        )
        await make_class_subject(
            class_id=c1.class_id, subject_id=sub.subject_id,
            school_id=school_a.school_id,
        )
        await make_class_subject(
            class_id=c2.class_id, subject_id=sub.subject_id,
            school_id=school_a.school_id,
        )
        repo = SubjectRepository(db_session)
        rows = await repo.list_classes_for_subject(sub.subject_id, school_a.school_id)
        assert len(rows) == 2
        assert all("class_id" in r for r in rows)
        assert all("class_name" in r for r in rows)

    @pytest.mark.asyncio
    async def test_list_classes_for_subject_no_assignments(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_subject,
    ) -> None:
        sub = await make_subject(school_id=school_a.school_id, short_code="ART")
        repo = SubjectRepository(db_session)
        rows = await repo.list_classes_for_subject(sub.subject_id, school_a.school_id)
        assert rows == []

    @pytest.mark.asyncio
    async def test_list_classes_for_subject_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_class,
        make_class_subject,
    ) -> None:
        sub_a = await make_subject(school_id=school_a.school_id, short_code="MAT")
        c_a = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        await make_class_subject(
            class_id=c_a.class_id, subject_id=sub_a.subject_id,
            school_id=school_a.school_id,
        )
        repo = SubjectRepository(db_session)
        # School B should see nothing for school A's subject
        rows = await repo.list_classes_for_subject(sub_a.subject_id, school_b.school_id)
        assert rows == []


class TestClassRepositoryNewMethods:
    """Tests for ClassRepository.bulk_create_classes, list_students_in_class, get_class_summary."""

    # -- bulk_create_classes --

    @pytest.mark.asyncio
    async def test_bulk_create_classes_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        repo = ClassRepository(db_session)
        classes = await repo.bulk_create_classes(
            school_a.school_id,
            [
                {
                    "academic_year_id": academic_year_a.id,
                    "grade_level": 9, "section": "A", "max_students": 40,
                },
                {
                    "academic_year_id": academic_year_a.id,
                    "grade_level": 9, "section": "B", "max_students": 35,
                },
            ],
        )
        assert len(classes) == 2
        sections = {c.section for c in classes}
        assert sections == {"A", "B"}
        assert all(c.school_id == school_a.school_id for c in classes)

    @pytest.mark.asyncio
    async def test_bulk_create_classes_duplicate_rolls_back(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            grade_level=10, section="A",
        )
        repo = ClassRepository(db_session)
        with pytest.raises(DuplicateResourceError):
            await repo.bulk_create_classes(
                school_a.school_id,
                [
                    {
                        "academic_year_id": academic_year_a.id,
                        "grade_level": 10, "section": "B", "max_students": 40,
                    },
                    {
                        "academic_year_id": academic_year_a.id,
                        "grade_level": 10, "section": "A", "max_students": 40,
                    },
                ],
            )

    # -- list_students_in_class --

    @pytest.mark.asyncio
    async def test_list_students_in_class_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_student,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        s1 = await make_student(school_id=school_a.school_id)
        s2 = await make_student(school_id=school_a.school_id)
        # Assign students to the class
        await db_session.execute(
            text("UPDATE students SET current_class_id = :cid WHERE student_id = :sid"),
            {"cid": cls.class_id, "sid": s1},
        )
        await db_session.execute(
            text("UPDATE students SET current_class_id = :cid WHERE student_id = :sid"),
            {"cid": cls.class_id, "sid": s2},
        )
        await db_session.flush()

        repo = ClassRepository(db_session)
        rows = await repo.list_students_in_class(cls.class_id, school_a.school_id)
        assert len(rows) == 2
        sids = {r["student_id"] for r in rows}
        assert s1 in sids
        assert s2 in sids

    @pytest.mark.asyncio
    async def test_list_students_in_class_empty(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = ClassRepository(db_session)
        rows = await repo.list_students_in_class(cls.class_id, school_a.school_id)
        assert rows == []

    @pytest.mark.asyncio
    async def test_list_students_in_class_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_class,
        make_student,
    ) -> None:
        cls_a = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sid = await make_student(school_id=school_a.school_id)
        await db_session.execute(
            text("UPDATE students SET current_class_id = :cid WHERE student_id = :sid"),
            {"cid": cls_a.class_id, "sid": sid},
        )
        await db_session.flush()

        repo = ClassRepository(db_session)
        rows = await repo.list_students_in_class(cls_a.class_id, school_b.school_id)
        assert rows == []

    # -- get_class_summary --

    @pytest.mark.asyncio
    async def test_get_class_summary_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_subject,
        make_class_subject,
        make_student,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sub = await make_subject(school_id=school_a.school_id, short_code="SCI")
        await make_class_subject(
            class_id=cls.class_id, subject_id=sub.subject_id,
            school_id=school_a.school_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        await db_session.execute(
            text("UPDATE students SET current_class_id = :cid WHERE student_id = :sid"),
            {"cid": cls.class_id, "sid": sid},
        )
        await db_session.flush()

        repo = ClassRepository(db_session)
        summary = await repo.get_class_summary(cls.class_id, school_a.school_id)
        assert summary["student_count"] == 1
        assert summary["subject_count"] == 1
        assert "name" in summary

    @pytest.mark.asyncio
    async def test_get_class_summary_not_found(
        self,
        db_session: AsyncSession,
        school_a: School,
    ) -> None:
        repo = ClassRepository(db_session)
        summary = await repo.get_class_summary(999999, school_a.school_id)
        assert summary == {}

    @pytest.mark.asyncio
    async def test_get_class_summary_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        cls_a = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = ClassRepository(db_session)
        summary = await repo.get_class_summary(cls_a.class_id, school_b.school_id)
        assert summary == {}


class TestExamRepositoryKPI:
    """Tests for ExamRepository.get_exams_kpi."""

    @pytest.mark.asyncio
    async def test_get_exams_kpi_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
            exam_name="E1",
        )
        await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
            exam_name="E2",
        )
        repo = ExamRepository(db_session)
        kpi = await repo.get_exams_kpi(school_a.school_id, academic_year_a.id)
        assert kpi["total_exams"] == 2
        assert "draft_count" in kpi
        assert "published_count" in kpi
        assert "completed_count" in kpi
        assert "avg_pass_rate" in kpi

    @pytest.mark.asyncio
    async def test_get_exams_kpi_no_exams(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        repo = ExamRepository(db_session)
        kpi = await repo.get_exams_kpi(school_a.school_id, academic_year_a.id)
        assert kpi["total_exams"] == 0
        assert kpi["avg_pass_rate"] == 0

    @pytest.mark.asyncio
    async def test_get_exams_kpi_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        repo = ExamRepository(db_session)
        kpi = await repo.get_exams_kpi(school_b.school_id, academic_year_a.id)
        assert kpi["total_exams"] == 0


class TestMarkRepositoryNewMethods:
    """Tests for MarkRepository new analytics/aggregation methods."""

    # -- Helper to set up common exam+class+student+marks scenario --

    async def _setup_marks_scenario(
        self, db_session, school_a, academic_year_a,
        make_subject, make_exam_type, make_exam, make_class,
        make_student, make_mark,
    ):
        """Create a class with 2 students, 1 exam, 2 subjects, and marks."""
        sub1 = await make_subject(school_id=school_a.school_id, short_code="MA")
        sub2 = await make_subject(school_id=school_a.school_id, short_code="SC", name="Science")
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
        s1 = await make_student(school_id=school_a.school_id)
        s2 = await make_student(school_id=school_a.school_id)
        # Assign students to class
        await db_session.execute(
            text("UPDATE students SET current_class_id = :cid WHERE student_id = :sid"),
            {"cid": cls.class_id, "sid": s1},
        )
        await db_session.execute(
            text("UPDATE students SET current_class_id = :cid WHERE student_id = :sid"),
            {"cid": cls.class_id, "sid": s2},
        )
        await db_session.flush()
        # Create marks
        await make_mark(
            school_id=school_a.school_id, student_id=s1,
            exam_id=exam.id, subject_id=sub1.subject_id,
            marks_obtained=90.0, max_marks=100.0,
        )
        await make_mark(
            school_id=school_a.school_id, student_id=s1,
            exam_id=exam.id, subject_id=sub2.subject_id,
            marks_obtained=80.0, max_marks=100.0,
        )
        await make_mark(
            school_id=school_a.school_id, student_id=s2,
            exam_id=exam.id, subject_id=sub1.subject_id,
            marks_obtained=70.0, max_marks=100.0,
        )
        await make_mark(
            school_id=school_a.school_id, student_id=s2,
            exam_id=exam.id, subject_id=sub2.subject_id,
            marks_obtained=60.0, max_marks=100.0,
        )
        return {
            "sub1": sub1, "sub2": sub2, "exam": exam,
            "cls": cls, "s1": s1, "s2": s2, "et": et,
        }

    # -- get_marks_entry_status --

    @pytest.mark.asyncio
    async def test_get_marks_entry_status_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_class,
        make_student,
        make_mark,
    ) -> None:
        data = await self._setup_marks_scenario(
            db_session, school_a, academic_year_a,
            make_subject, make_exam_type, make_exam, make_class,
            make_student, make_mark,
        )
        repo = MarkRepository(db_session)
        status = await repo.get_marks_entry_status(
            data["exam"].id, data["cls"].class_id, school_a.school_id,
        )
        assert status["expected_count"] == 2
        assert status["entered_count"] == 2
        assert status["completion_percentage"] == 100.0

    @pytest.mark.asyncio
    async def test_get_marks_entry_status_no_marks(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
        make_class,
        make_student,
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
        sid = await make_student(school_id=school_a.school_id)
        await db_session.execute(
            text("UPDATE students SET current_class_id = :cid WHERE student_id = :sid"),
            {"cid": cls.class_id, "sid": sid},
        )
        await db_session.flush()

        repo = MarkRepository(db_session)
        status = await repo.get_marks_entry_status(
            exam.id, cls.class_id, school_a.school_id,
        )
        assert status["expected_count"] == 1
        assert status["entered_count"] == 0
        assert status["completion_percentage"] == 0.0

    # -- compute_class_ranklist --

    @pytest.mark.asyncio
    async def test_compute_class_ranklist_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_class,
        make_student,
        make_mark,
    ) -> None:
        data = await self._setup_marks_scenario(
            db_session, school_a, academic_year_a,
            make_subject, make_exam_type, make_exam, make_class,
            make_student, make_mark,
        )
        repo = MarkRepository(db_session)
        ranklist = await repo.compute_class_ranklist(
            data["exam"].id, data["cls"].class_id, school_a.school_id,
        )
        assert len(ranklist) == 2
        # s1 has 170, s2 has 130 → s1 should be rank 1
        assert ranklist[0]["rank"] == 1
        assert ranklist[0]["student_id"] == data["s1"]
        assert ranklist[0]["total_marks_obtained"] == 170.0
        assert ranklist[1]["rank"] == 2
        assert ranklist[1]["student_id"] == data["s2"]

    @pytest.mark.asyncio
    async def test_compute_class_ranklist_empty(
        self,
        db_session: AsyncSession,
        school_a: School,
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
        repo = MarkRepository(db_session)
        ranklist = await repo.compute_class_ranklist(
            exam.id, cls.class_id, school_a.school_id,
        )
        assert ranklist == []

    # -- get_marks_kpi --

    @pytest.mark.asyncio
    async def test_get_marks_kpi_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_class,
        make_student,
        make_mark,
    ) -> None:
        data = await self._setup_marks_scenario(
            db_session, school_a, academic_year_a,
            make_subject, make_exam_type, make_exam, make_class,
            make_student, make_mark,
        )
        repo = MarkRepository(db_session)
        kpi = await repo.get_marks_kpi(school_a.school_id, academic_year_a.id)
        assert kpi["total_entries"] == 4
        assert kpi["school_average"] > 0
        assert "overall_pass_rate" in kpi

    @pytest.mark.asyncio
    async def test_get_marks_kpi_no_marks(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
    ) -> None:
        repo = MarkRepository(db_session)
        kpi = await repo.get_marks_kpi(school_a.school_id, academic_year_a.id)
        assert kpi["total_entries"] == 0
        assert kpi["overall_pass_rate"] == 0.0

    # -- get_class_exam_performance --

    @pytest.mark.asyncio
    async def test_get_class_exam_performance_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_class,
        make_student,
        make_mark,
    ) -> None:
        data = await self._setup_marks_scenario(
            db_session, school_a, academic_year_a,
            make_subject, make_exam_type, make_exam, make_class,
            make_student, make_mark,
        )
        repo = MarkRepository(db_session)
        perf = await repo.get_class_exam_performance(
            school_a.school_id, academic_year_a.id, data["cls"].class_id,
        )
        assert len(perf) >= 1
        assert "exam_id" in perf[0]
        assert "avg_marks" in perf[0]

    @pytest.mark.asyncio
    async def test_get_class_exam_performance_empty(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        repo = MarkRepository(db_session)
        perf = await repo.get_class_exam_performance(
            school_a.school_id, academic_year_a.id, cls.class_id,
        )
        assert perf == []

    # -- get_student_subject_progression --

    @pytest.mark.asyncio
    async def test_get_student_subject_progression_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_class,
        make_student,
        make_mark,
    ) -> None:
        data = await self._setup_marks_scenario(
            db_session, school_a, academic_year_a,
            make_subject, make_exam_type, make_exam, make_class,
            make_student, make_mark,
        )
        repo = MarkRepository(db_session)
        prog = await repo.get_student_subject_progression(
            school_a.school_id, data["s1"], data["sub1"].subject_id,
        )
        assert len(prog) >= 1
        assert prog[0]["marks_obtained"] == 90.0
        assert "percentage" in prog[0]

    @pytest.mark.asyncio
    async def test_get_student_subject_progression_empty(
        self,
        db_session: AsyncSession,
        school_a: School,
        make_student,
        make_subject,
    ) -> None:
        sid = await make_student(school_id=school_a.school_id)
        sub = await make_subject(school_id=school_a.school_id, short_code="HIS")
        repo = MarkRepository(db_session)
        prog = await repo.get_student_subject_progression(
            school_a.school_id, sid, sub.subject_id,
        )
        assert prog == []

    # -- get_class_subject_trend --

    @pytest.mark.asyncio
    async def test_get_class_subject_trend_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_class,
        make_student,
        make_mark,
    ) -> None:
        data = await self._setup_marks_scenario(
            db_session, school_a, academic_year_a,
            make_subject, make_exam_type, make_exam, make_class,
            make_student, make_mark,
        )
        repo = MarkRepository(db_session)
        trend = await repo.get_class_subject_trend(
            school_a.school_id, data["cls"].class_id, data["sub1"].subject_id,
        )
        assert len(trend) >= 1
        # avg of 90 and 70 = 80
        assert trend[0]["class_avg"] == 80.0
        assert trend[0]["highest"] == 90.0
        assert trend[0]["lowest"] == 70.0

    @pytest.mark.asyncio
    async def test_get_class_subject_trend_empty(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_class,
        make_subject,
    ) -> None:
        cls = await make_class(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
        )
        sub = await make_subject(school_id=school_a.school_id, short_code="GEO")
        repo = MarkRepository(db_session)
        trend = await repo.get_class_subject_trend(
            school_a.school_id, cls.class_id, sub.subject_id,
        )
        assert trend == []

    # -- get_student_exam_marks --

    @pytest.mark.asyncio
    async def test_get_student_exam_marks_happy_path(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_class,
        make_student,
        make_mark,
    ) -> None:
        data = await self._setup_marks_scenario(
            db_session, school_a, academic_year_a,
            make_subject, make_exam_type, make_exam, make_class,
            make_student, make_mark,
        )
        repo = MarkRepository(db_session)
        marks = await repo.get_student_exam_marks(
            school_a.school_id, data["s1"], data["exam"].id,
        )
        assert len(marks) == 2
        assert all("subject_name" in m for m in marks)
        assert all("percentage" in m for m in marks)

    @pytest.mark.asyncio
    async def test_get_student_exam_marks_empty(
        self,
        db_session: AsyncSession,
        school_a: School,
        academic_year_a: AcademicYear,
        make_exam_type,
        make_exam,
        make_student,
    ) -> None:
        et = await make_exam_type(school_id=school_a.school_id, type_name="UT")
        exam = await make_exam(
            school_id=school_a.school_id,
            academic_year_id=academic_year_a.id,
            exam_type_id=et.exam_type_id,
        )
        sid = await make_student(school_id=school_a.school_id)
        repo = MarkRepository(db_session)
        marks = await repo.get_student_exam_marks(
            school_a.school_id, sid, exam.id,
        )
        assert marks == []

    @pytest.mark.asyncio
    async def test_get_student_exam_marks_tenant_isolation(
        self,
        db_session: AsyncSession,
        school_a: School,
        school_b: School,
        academic_year_a: AcademicYear,
        make_subject,
        make_exam_type,
        make_exam,
        make_class,
        make_student,
        make_mark,
    ) -> None:
        data = await self._setup_marks_scenario(
            db_session, school_a, academic_year_a,
            make_subject, make_exam_type, make_exam, make_class,
            make_student, make_mark,
        )
        repo = MarkRepository(db_session)
        # School B shouldn't see school A's marks
        marks = await repo.get_student_exam_marks(
            school_b.school_id, data["s1"], data["exam"].id,
        )
        assert marks == []