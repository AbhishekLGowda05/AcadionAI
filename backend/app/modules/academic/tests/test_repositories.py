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

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateResourceError
from app.modules.academic.repositories import (
    ClassPeriodRepository,
    ClassRepository,
    ClassSubjectRepository,
    StreamRepository,
    StreamSubjectRepository,
    SubjectRepository,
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
        fetched = await repo.get_mapping(stream.id, subject.subject_id)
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
        mappings = await repo.list_by_stream(stream.id)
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
        deleted = await repo.delete_mapping(stream.id, subject.subject_id)
        assert deleted is True
        assert await repo.get_mapping(stream.id, subject.subject_id) is None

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
        assert await repo.exists_mapping(stream.id, subject.subject_id) is False
        await repo.create_mapping(
            {"stream_id": stream.id, "subject_id": subject.subject_id},
        )
        assert await repo.exists_mapping(stream.id, subject.subject_id) is True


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
                "max_strength": 40,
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
            cls.class_id, school_a.school_id, {"max_strength": 50},
        )
        assert updated is not None
        assert updated.max_strength == 50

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
            cls_a.class_id, school_b.school_id, {"max_strength": 99},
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
        repo = ClassRepository(db_session)
        await repo.increment_strength(cls.class_id, school_a.school_id, delta=5)
        updated = await repo.get_class(cls.class_id, school_a.school_id)
        assert updated is not None
        assert updated.current_strength == (cls.current_strength or 0) + 5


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
        mappings = await repo.list_by_class(cls.class_id)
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
        assert await repo.get_class_subject(mapping.id) is None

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
        assert await repo.count_by_class(cls.class_id) == 2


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