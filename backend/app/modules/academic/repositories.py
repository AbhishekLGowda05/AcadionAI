"""
Academic module repositories.

Provides the data-access layer for academic structure entities:

- Streams (academic tracks like Science, Commerce, Arts)
- Subjects (school-wide subject definitions)
- Stream-Subject mappings (which subjects belong to which streams)
- Classes (grade + section within an academic year)
- Class-Subject mappings (which subjects are taught in which classes)
- Class Periods (timetable slot definitions)

All repositories follow the async repository pattern with
constructor-injected ``AsyncSession`` for testability and
transaction control at the service layer.

Design principles:

1. **Flush, never commit** — the service layer owns the transaction.
2. **Multi-tenant safety** — every school-scoped query filters by
   ``school_id`` extracted from the JWT.
3. **Type-safe** — full ``Mapped[T]`` / return-type annotations.
4. **No business logic** — repositories are pure data access.
5. **BaseRepository** — common CRUD inherited; domain-specific methods added.
6. **Standardised errors** — ``IntegrityError`` is translated to
   ``DuplicateResourceError`` domain exceptions.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from datetime import datetime
import uuid as UUID

from sqlalchemy import func, select, update, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlalchemy.dialects.postgresql import array
from sqlalchemy import case as sa_case

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.db.base_repository import BaseRepository
from app.modules.academic.models import (
    Class,
    ClassPeriod,
    ClassSubject,
    Stream,
    StreamSubject,
    Subject,
    CurriculumStructure,
    TeachingPlanTemplate,
    TeachingPlan,
    SyllabusCoverage,
    ExamType,
    Exam,
    ExamClassMapping,
    Mark,
    GradingScale,
    GradeDefinition,
    ObjectiveExam,
    ObjectiveExamQuestion,
    QuestionBank,
    StudentObjectiveAnswer,
    ObjectiveExamResult,
    BaselineAssessment,
    BaselineAssessmentScore,
    CoScholasticArea,
    CoScholasticGrade,
    ReportCardTemplate,
    StudentReportCard,
    
)
from app.modules.student_management.models.student import Student
from app.modules.core.models.profile import Profile
from app.modules.hr.models.teacher import Teacher

if TYPE_CHECKING:
    pass

# ======================================================================
# 1. StreamRepository
# ======================================================================


class StreamRepository(BaseRepository[Stream]):
    """
    Data-access layer for :class:`Stream` (academic tracks).

    Streams are school-scoped master data — not year-scoped.
    """

    model = Stream
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "name"
    default_order_desc = False

    # ------------------------------------------------------------------
    # Domain-specific queries
    # ------------------------------------------------------------------

    async def get_stream(
        self, stream_id: int, school_id: int,
    ) -> Stream | None:
        """
        Get a stream by ID within a school.

        Args:
            stream_id: Stream primary key.
            school_id: Tenant isolation key.

        Returns:
            :class:`Stream` or ``None``.
        """
        return await self.get(stream_id, school_id=school_id)

    async def get_by_code(
        self, school_id: int, code: str,
    ) -> Stream | None:
        """
        Look up a stream by its unique code within a school.

        Args:
            school_id: Tenant isolation key.
            code: Short code, e.g. "SCI".

        Returns:
            :class:`Stream` or ``None``.
        """
        stmt = (
            select(Stream)
            .where(Stream.school_id == school_id, Stream.code == code)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_streams(
        self,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
        is_active: bool | None = None,
    ) -> list[Stream]:
        """
        List streams for a school with optional active filter.

        Args:
            school_id: Tenant isolation key.
            limit: Maximum rows.
            offset: Rows to skip.
            is_active: Filter on ``is_active`` flag.

        Returns:
            List of :class:`Stream` instances.
        """
        filters: dict[str, Any] = {}
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.list(
            school_id=school_id, limit=limit, offset=offset, filters=filters,
        )

    async def create_stream(
        self, school_id: int, stream_data: dict[str, Any],
    ) -> Stream:
        """
        Create a new stream for a school.

        Args:
            school_id: Owning school.
            stream_data: Column values (``name``, ``code``, etc.).

        Returns:
            The newly created :class:`Stream`.

        Raises:
            DuplicateResourceError: If the stream code already exists.
        """
        return await self.create(
            {**stream_data, "school_id": school_id},
            resource_type="Stream",
            conflicting_field="code"
        )

    async def update_stream(
        self, stream_id: int, school_id: int, updates: dict[str, Any],
    ) -> Stream | None:
        """
        Update an existing stream.

        Args:
            stream_id: Stream to update.
            school_id: Tenant isolation key.
            updates: Column → value mapping.

        Returns:
            Updated :class:`Stream`, or ``None`` if not found.
        """
        return await self.update(stream_id, updates, school_id=school_id)

    async def delete_stream(
        self, stream_id: int, school_id: int,
    ) -> bool:
        """
        Hard-delete a stream.

        Args:
            stream_id: Stream to delete.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        return await self.delete(stream_id, school_id=school_id, hard=True)

    async def count_streams(
        self, school_id: int, is_active: bool | None = None,
    ) -> int:
        """
        Count streams matching the given filters.

        Args:
            school_id: Tenant isolation key.
            is_active: Optional active filter.

        Returns:
            Number of matching streams.
        """
        filters: dict[str, Any] = {}
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.count(school_id=school_id, filters=filters)

    async def exists_stream(
        self, stream_id: int, school_id: int,
    ) -> bool:
        """Check whether a stream exists within a school."""
        return await self.exists(stream_id, school_id=school_id)


# ======================================================================
# 2. SubjectRepository
# ======================================================================


class SubjectRepository(BaseRepository[Subject]):
    """
    Data-access layer for :class:`Subject` (school-wide subject definitions).

    Subjects are school-scoped master data — not year-scoped.
    """

    model = Subject
    pk_field = "subject_id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "name"
    default_order_desc = False

    # ------------------------------------------------------------------
    # Domain-specific queries
    # ------------------------------------------------------------------

    async def get_subject(
        self, subject_id: int, school_id: int,
    ) -> Subject | None:
        """
        Get a subject by ID within a school.

        Args:
            subject_id: Subject primary key.
            school_id: Tenant isolation key.

        Returns:
            :class:`Subject` or ``None``.
        """
        return await self.get(subject_id, school_id=school_id)

    async def get_by_short_code(
        self, school_id: int, short_code: str,
    ) -> Subject | None:
        """
        Look up a subject by its unique short code within a school.

        Args:
            school_id: Tenant isolation key.
            short_code: Short code, e.g. "MATH".

        Returns:
            :class:`Subject` or ``None``.
        """
        stmt = (
            select(Subject)
            .where(
                Subject.school_id == school_id,
                Subject.short_code == short_code,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_subjects(
        self,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
        is_active: bool | None = None,
        is_compulsory: bool | None = None,
        category: str | None = None,
    ) -> list[Subject]:
        """
        List subjects for a school with optional filters.

        Args:
            school_id: Tenant isolation key.
            limit: Maximum rows.
            offset: Rows to skip.
            is_active: Filter on ``is_active`` flag.
            is_compulsory: Filter on ``is_compulsory`` flag.
            category: Filter on subject category.

        Returns:
            List of :class:`Subject` instances.
        """
        filters: dict[str, Any] = {}
        if is_active is not None:
            filters["is_active"] = is_active
        if is_compulsory is not None:
            filters["is_compulsory"] = is_compulsory
        if category is not None:
            filters["category"] = category
        return await self.list(
            school_id=school_id, limit=limit, offset=offset, filters=filters,
        )

    async def create_subject(
        self, school_id: int, subject_data: dict[str, Any],
    ) -> Subject:
        """
        Create a new subject for a school.

        Args:
            school_id: Owning school.
            subject_data: Column values (``name``, ``short_code``, etc.).

        Returns:
            The newly created :class:`Subject`.

        Raises:
            DuplicateResourceError: If the short code already exists.
        """
        return await self.create(
            {**subject_data, "school_id": school_id},
            resource_type="Subject",
            conflicting_field="short_code",
        )

    async def update_subject(
        self, subject_id: int, school_id: int, updates: dict[str, Any],
    ) -> Subject | None:
        """
        Update an existing subject.

        Args:
            subject_id: Subject to update.
            school_id: Tenant isolation key.
            updates: Column → value mapping.

        Returns:
            Updated :class:`Subject`, or ``None`` if not found.
        """
        return await self.update(subject_id, updates, school_id=school_id)

    async def delete_subject(
        self, subject_id: int, school_id: int,
    ) -> bool:
        """
        Hard-delete a subject.

        Args:
            subject_id: Subject to delete.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        return await self.delete(subject_id, school_id=school_id, hard=True)

    async def count_subjects(
        self,
        school_id: int,
        is_active: bool | None = None,
        category: str | None = None,
    ) -> int:
        """
        Count subjects matching the given filters.

        Args:
            school_id: Tenant isolation key.
            is_active: Optional active filter.
            category: Optional category filter.

        Returns:
            Number of matching subjects.
        """
        filters: dict[str, Any] = {}
        if is_active is not None:
            filters["is_active"] = is_active
        if category is not None:
            filters["category"] = category
        return await self.count(school_id=school_id, filters=filters)

    async def exists_subject(
        self, subject_id: int, school_id: int,
    ) -> bool:
        """Check whether a subject exists within a school."""
        return await self.exists(subject_id, school_id=school_id)

    async def bulk_create_subjects(
        self, school_id: int, subjects_data: list[dict[str, Any]],
    ) -> list[Subject]:
        """
        Create multiple subjects in a single flush.

        Args:
            school_id: Owning school.
            subjects_data: List of column → value dicts.

        Returns:
            List of newly created :class:`Subject` instances.
        """
        items = [{**data, "school_id": school_id} for data in subjects_data]
        return await self.bulk_create(items, resource_type="Subject")

    async def list_classes_for_subject(
        self,
        subject_id: int,
        school_id: int,
    ) -> list[dict[str, Any]]:
        """Return classes that have this subject assigned."""
        stmt = (
            select(
                Class.class_id,
                (
                    func.concat("Grade ", Class.grade_level, " - ", Class.section)
                ).label("class_name"),
                Class.section,
                Class.grade_level,
                Teacher.teacher_id,
                (Profile.first_name + " " + Profile.last_name).label("teacher_name"),
            )
            .select_from(ClassSubject)
            .join(Class, ClassSubject.class_id == Class.class_id)
            .outerjoin(Teacher, ClassSubject.primary_teacher_id == Teacher.teacher_id)
            .outerjoin(Profile, Teacher.user_id == Profile.user_id)
            .where(
                ClassSubject.subject_id == subject_id,
                Class.school_id == school_id,
            )
            .order_by(Class.grade_level, Class.section)
        )
        result = await self.session.execute(stmt)
        rows = result.all()
        return [
            {
                "class_id": r.class_id,
                "class_name": r.class_name,
                "section": r.section,
                "grade_level": r.grade_level,
                "teacher_id": r.teacher_id,
                "teacher_name": r.teacher_name,
            }
            for r in rows
        ]


# ======================================================================
# 3. StreamSubjectRepository
# ======================================================================


class StreamSubjectRepository(BaseRepository[StreamSubject]):
    """
    Data-access layer for :class:`StreamSubject` (stream ↔ subject mapping).

    Composite PK ``(stream_id, subject_id)`` — no surrogate key.
    Tenant isolation is inherited through the stream/subject FKs.
    """

    model = StreamSubject
    pk_field = "stream_id"          # Not used for single-pk lookups
    school_id_field = None          # No direct school_id column
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Domain-specific queries
    # ------------------------------------------------------------------

    async def get_mapping(
        self, stream_id: int, subject_id: int, school_id: int,
    ) -> StreamSubject | None:
        """
        Get a specific stream-subject mapping.

        Args:
            stream_id: Stream FK.
            subject_id: Subject FK.
            school_id: Tenant isolation key (verified via Stream join).

        Returns:
            :class:`StreamSubject` or ``None``.
        """
        stmt = (
            select(StreamSubject)
            .join(Stream, StreamSubject.stream_id == Stream.id)
            .where(
                StreamSubject.stream_id == stream_id,
                StreamSubject.subject_id == subject_id,
                Stream.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_stream(
        self, stream_id: int, school_id: int,
    ) -> list[StreamSubject]:
        """
        List all subjects linked to a stream.

        Args:
            stream_id: Target stream.
            school_id: Tenant isolation key (verified via Stream join).

        Returns:
            List of :class:`StreamSubject` instances.
        """
        stmt = (
            select(StreamSubject)
            .join(Stream, StreamSubject.stream_id == Stream.id)
            .where(
                StreamSubject.stream_id == stream_id,
                Stream.school_id == school_id,
            )
            .order_by(StreamSubject.subject_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_subject(
        self, subject_id: int, school_id: int,
    ) -> list[StreamSubject]:
        """
        List all streams linked to a subject.

        Args:
            subject_id: Target subject.
            school_id: Tenant isolation key (verified via Subject join).

        Returns:
            List of :class:`StreamSubject` instances.
        """
        stmt = (
            select(StreamSubject)
            .join(Subject, StreamSubject.subject_id == Subject.subject_id)
            .where(
                StreamSubject.subject_id == subject_id,
                Subject.school_id == school_id,
            )
            .order_by(StreamSubject.stream_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_mapping(
        self, mapping_data: dict[str, Any],
    ) -> StreamSubject:
        """
        Link a subject to a stream.

        Args:
            mapping_data: Must include ``stream_id``, ``subject_id``,
                and optionally ``is_compulsory``.

        Returns:
            The newly created :class:`StreamSubject`.

        Raises:
            DuplicateResourceError: If the mapping already exists.
        """
        return await self.create(
            mapping_data,
            resource_type="StreamSubject",
            conflicting_field="stream_id, subject_id",
        )

    async def delete_mapping(
        self, stream_id: int, subject_id: int, school_id: int,
    ) -> bool:
        """
        Remove a stream-subject link.

        Args:
            stream_id: Stream FK.
            subject_id: Subject FK.
            school_id: Tenant isolation key (verified via Stream join before delete).

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        from sqlalchemy import delete as sa_delete

        # Verify ownership before deleting
        owned = await self.get_mapping(stream_id, subject_id, school_id)
        if owned is None:
            return False

        stmt = (
            sa_delete(StreamSubject)
            .where(
                StreamSubject.stream_id == stream_id,
                StreamSubject.subject_id == subject_id,
            )
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    async def exists_mapping(
        self, stream_id: int, subject_id: int, school_id: int,
    ) -> bool:
        """Check whether a stream-subject mapping exists within a school."""
        stmt = (
            select(func.count())
            .select_from(StreamSubject)
            .join(Stream, StreamSubject.stream_id == Stream.id)
            .where(
                StreamSubject.stream_id == stream_id,
                StreamSubject.subject_id == subject_id,
                Stream.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    async def bulk_create_mappings(
        self, mappings: list[dict[str, Any]],
    ) -> list[StreamSubject]:
        """
        Create multiple stream-subject mappings in a single flush.

        Args:
            mappings: List of mapping dicts.

        Returns:
            List of newly created :class:`StreamSubject` instances.
        """
        return await self.bulk_create(mappings, resource_type="StreamSubject")


# ======================================================================
# 4. ClassRepository
# ======================================================================


class ClassRepository(BaseRepository[Class]):
    """
    Data-access layer for :class:`Class` (grade + section per academic year).

    Classes are school-scoped and year-scoped.
    """

    model = Class
    pk_field = "class_id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "grade_level"
    default_order_desc = False

    # ------------------------------------------------------------------
    # Domain-specific queries
    # ------------------------------------------------------------------

    async def get_class(
        self, class_id: int, school_id: int,
    ) -> Class | None:
        """
        Get a class by ID within a school.

        Args:
            class_id: Class primary key.
            school_id: Tenant isolation key.

        Returns:
            :class:`Class` or ``None``.
        """
        return await self.get(class_id, school_id=school_id)

    async def get_class_with_subjects(
        self, class_id: int, school_id: int,
    ) -> Class | None:
        """
        Get a class with its subject mappings eager-loaded.

        Args:
            class_id: Class primary key.
            school_id: Tenant isolation key.

        Returns:
            :class:`Class` with ``class_subjects`` pre-loaded, or ``None``.
        """
        stmt = (
            select(Class)
            .where(Class.class_id == class_id, Class.school_id == school_id)
            .options(selectinload(Class.class_subjects))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_classes(
        self,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
        academic_year_id: int | None = None,
        grade_level: int | None = None,
        stream_id: int | None = None,
        is_active: bool | None = None,
    ) -> list[Class]:
        """
        List classes for a school with optional filters.

        Args:
            school_id: Tenant isolation key.
            limit: Maximum rows.
            offset: Rows to skip.
            academic_year_id: Filter by academic year.
            grade_level: Filter by grade level.
            stream_id: Filter by stream.
            is_active: Filter on ``is_active`` flag.

        Returns:
            List of :class:`Class` instances ordered by grade_level, section.
        """
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)

        if academic_year_id is not None:
            stmt = stmt.where(Class.academic_year_id == academic_year_id)
        if grade_level is not None:
            stmt = stmt.where(Class.grade_level == grade_level)
        if stream_id is not None:
            stmt = stmt.where(Class.stream_id == stream_id)
        if is_active is not None:
            stmt = stmt.where(Class.is_active == is_active)

        stmt = stmt.order_by(Class.grade_level.asc(), Class.section.asc())
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_class(
        self, school_id: int, class_data: dict[str, Any],
    ) -> Class:
        """
        Create a new class for a school.

        Args:
            school_id: Owning school.
            class_data: Column values.

        Returns:
            The newly created :class:`Class`.

        Raises:
            DuplicateResourceError: If the (school, year, grade, section)
                combination already exists.
        """
        return await self.create(
            {**class_data, "school_id": school_id},
            resource_type="Class",
            conflicting_field="grade_level, section",
        )

    async def update_class(
        self, class_id: int, school_id: int, updates: dict[str, Any],
    ) -> Class | None:
        """
        Update an existing class.

        Args:
            class_id: Class to update.
            school_id: Tenant isolation key.
            updates: Column → value mapping.

        Returns:
            Updated :class:`Class`, or ``None`` if not found.
        """
        return await self.update(class_id, updates, school_id=school_id)

    async def delete_class(
        self, class_id: int, school_id: int,
    ) -> bool:
        """
        Hard-delete a class.

        Args:
            class_id: Class to delete.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        return await self.delete(class_id, school_id=school_id, hard=True)

    async def count_classes(
        self,
        school_id: int,
        academic_year_id: int | None = None,
        is_active: bool | None = None,
    ) -> int:
        """
        Count classes matching the given filters.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Optional year filter.
            is_active: Optional active filter.

        Returns:
            Number of matching classes.
        """
        filters: dict[str, Any] = {}
        if academic_year_id is not None:
            filters["academic_year_id"] = academic_year_id
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.count(school_id=school_id, filters=filters)

    async def exists_class(
        self, class_id: int, school_id: int,
    ) -> bool:
        """Check whether a class exists within a school."""
        return await self.exists(class_id, school_id=school_id)

    async def increment_strength(
        self, class_id: int, school_id: int, delta: int = 1,
    ) -> None:
        """
        Increment or decrement ``current_strength`` by a delta.

        Args:
            class_id: Target class.
            school_id: Tenant isolation key.
            delta: Amount to add (negative to subtract).
        """
        stmt = (
            update(Class)
            .where(Class.class_id == class_id, Class.school_id == school_id)
            .values(current_strength=Class.current_strength + delta)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def bulk_create_classes(
        self, school_id: int, classes_data: list[dict[str, Any]],
    ) -> list[Class]:
        """
        Create multiple classes in a single flush.

        Args:
            school_id: Owning school.
            classes_data: List of column → value dicts.

        Returns:
            List of newly created :class:`Class` instances.
        """
        items = [{**data, "school_id": school_id} for data in classes_data]
        return await self.bulk_create(items, resource_type="Class")

    async def list_students_in_class(
        self,
        class_id: int,
        school_id: int,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """List active students enrolled in a class."""
        stmt = (
            select(
                Student.student_id,
                (Profile.first_name + " " + Profile.last_name).label("full_name"),
                Student.roll_number,
                Student.is_active,
            )
            .join(Profile, Student.user_id == Profile.user_id)
            .where(
                Student.current_class_id == class_id,
                Student.school_id == school_id,
                Student.is_active == True,  # noqa: E712
            )
            .order_by(Student.roll_number, Student.student_id)
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        rows = result.all()
        return [
            {
                "student_id": r.student_id,
                "full_name": r.full_name or "",
                "roll_number": r.roll_number,
                "is_active": r.is_active,
            }
            for r in rows
        ]

    async def get_class_summary(
        self, class_id: int, school_id: int,
    ) -> dict[str, Any]:
        """Aggregated summary for a single class."""
        # Count students
        student_count_sq = (
            select(func.count(Student.student_id))
            .where(
                Student.current_class_id == class_id,
                Student.school_id == school_id,
                Student.is_active == True,  # noqa: E712
            )
            .correlate()
            .scalar_subquery()
        )
        # Count subjects
        subject_count_sq = (
            select(func.count(ClassSubject.id))
            .where(ClassSubject.class_id == class_id)
            .correlate()
            .scalar_subquery()
        )
        # Count periods
        period_count_sq = (
            select(func.count(ClassPeriod.id))
            .where(
                ClassPeriod.class_id == class_id,
                ClassPeriod.school_id == school_id,
            )
            .correlate()
            .scalar_subquery()
        )

        stmt = (
            select(
                Class.class_id,
                (
                    func.concat("Grade ", Class.grade_level, " - ", Class.section)
                ).label("name"),
                Class.section,
                Class.grade_level,
                student_count_sq.label("student_count"),
                subject_count_sq.label("subject_count"),
                period_count_sq.label("period_count"),
                (Profile.first_name + " " + Profile.last_name).label("class_teacher_name"),
            )
            .outerjoin(Teacher, Class.class_teacher_id == Teacher.teacher_id)
            .outerjoin(Profile, Teacher.user_id == Profile.user_id)
            .where(
                Class.class_id == class_id,
                Class.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        row = result.one_or_none()
        if row is None:
            return {}
        return {
            "class_id": row.class_id,
            "name": row.name,
            "section": row.section,
            "grade_level": row.grade_level,
            "student_count": row.student_count or 0,
            "subject_count": row.subject_count or 0,
            "period_count": row.period_count or 0,
            "class_teacher_name": row.class_teacher_name,
        }


# ======================================================================
# 5. ClassSubjectRepository
# ======================================================================


class ClassSubjectRepository(BaseRepository[ClassSubject]):
    """
    Data-access layer for :class:`ClassSubject` (class ↔ subject mapping).

    Tenant isolation is inherited through the class FK.
    """

    model = ClassSubject
    pk_field = "id"
    school_id_field = None          # No direct school_id column
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Domain-specific queries
    # ------------------------------------------------------------------

    async def get_class_subject(
        self, class_subject_id: int,
    ) -> ClassSubject | None:
        """
        Get a class-subject mapping by ID.

        Args:
            class_subject_id: Primary key.

        Returns:
            :class:`ClassSubject` or ``None``.
        """
        return await self.get(class_subject_id)

    async def list_by_class(
        self, class_id: int,
    ) -> list[ClassSubject]:
        """
        List all subjects assigned to a class.

        Args:
            class_id: Target class.

        Returns:
            List of :class:`ClassSubject` instances.
        """
        stmt = (
            select(ClassSubject)
            .where(ClassSubject.class_id == class_id)
            .order_by(ClassSubject.subject_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_subject(
        self, subject_id: int,
    ) -> list[ClassSubject]:
        """
        List all classes that teach a given subject.

        Args:
            subject_id: Target subject.

        Returns:
            List of :class:`ClassSubject` instances.
        """
        stmt = (
            select(ClassSubject)
            .where(ClassSubject.subject_id == subject_id)
            .order_by(ClassSubject.class_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_teacher(
        self, teacher_id: int,
    ) -> list[ClassSubject]:
        """
        List all class-subject assignments for a teacher.

        Args:
            teacher_id: Target teacher.

        Returns:
            List of :class:`ClassSubject` instances.
        """
        stmt = (
            select(ClassSubject)
            .where(ClassSubject.primary_teacher_id == teacher_id)
            .order_by(ClassSubject.class_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_class_subject(
        self, mapping_data: dict[str, Any],
    ) -> ClassSubject:
        """
        Assign a subject to a class.

        Args:
            mapping_data: Must include ``class_id``, ``subject_id``,
                and optionally ``stream_id``, ``primary_teacher_id``,
                ``is_elective``.

        Returns:
            The newly created :class:`ClassSubject`.

        Raises:
            DuplicateResourceError: If the class-subject pair already exists.
        """
        return await self.create(
            mapping_data,
            resource_type="ClassSubject",
            conflicting_field="class_id, subject_id",
        )

    async def update_class_subject(
        self, class_subject_id: int, updates: dict[str, Any],
    ) -> ClassSubject | None:
        """
        Update a class-subject mapping (e.g. change teacher).

        Args:
            class_subject_id: Record to update.
            updates: Column → value mapping.

        Returns:
            Updated :class:`ClassSubject`, or ``None`` if not found.
        """
        return await self.update(class_subject_id, updates)

    async def delete_class_subject(
        self, class_subject_id: int,
    ) -> bool:
        """
        Remove a class-subject link.

        Args:
            class_subject_id: Record to delete.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        return await self.delete(class_subject_id, hard=True)

    async def exists_class_subject(
        self, class_id: int, subject_id: int,
    ) -> bool:
        """Check whether a class-subject mapping exists."""
        stmt = (
            select(func.count())
            .select_from(ClassSubject)
            .where(
                ClassSubject.class_id == class_id,
                ClassSubject.subject_id == subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    async def count_by_class(self, class_id: int) -> int:
        """Count subjects assigned to a class."""
        stmt = (
            select(func.count())
            .select_from(ClassSubject)
            .where(ClassSubject.class_id == class_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def bulk_create_class_subjects(
        self, mappings: list[dict[str, Any]],
    ) -> list[ClassSubject]:
        """
        Create multiple class-subject mappings in a single flush.

        Args:
            mappings: List of mapping dicts.

        Returns:
            List of newly created :class:`ClassSubject` instances.
        """
        return await self.bulk_create(mappings, resource_type="ClassSubject")


# ======================================================================
# 6. ClassPeriodRepository
# ======================================================================


class ClassPeriodRepository(BaseRepository[ClassPeriod]):
    """
    Data-access layer for :class:`ClassPeriod` (timetable slot definitions).

    Periods are school-scoped and year-scoped.
    """

    model = ClassPeriod
    pk_field = "period_id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "ordering"
    default_order_desc = False

    # ------------------------------------------------------------------
    # Domain-specific queries
    # ------------------------------------------------------------------

    async def get_period(
        self, period_id: int, school_id: int,
    ) -> ClassPeriod | None:
        """
        Get a period by ID within a school.

        Args:
            period_id: Period primary key.
            school_id: Tenant isolation key.

        Returns:
            :class:`ClassPeriod` or ``None``.
        """
        return await self.get(period_id, school_id=school_id)

    async def list_periods(
        self,
        school_id: int,
        academic_year_id: int | None = None,
        period_type: str | None = None,
        is_active: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ClassPeriod]:
        """
        List periods for a school, ordered by ``ordering``.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Filter by academic year.
            period_type: Filter by type (academic, break, lunch, etc.).
            is_active: Filter on ``is_active`` flag.
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            Ordered list of :class:`ClassPeriod` instances.
        """
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)

        if academic_year_id is not None:
            stmt = stmt.where(ClassPeriod.academic_year_id == academic_year_id)
        if period_type is not None:
            stmt = stmt.where(ClassPeriod.type == period_type)
        if is_active is not None:
            stmt = stmt.where(ClassPeriod.is_active == is_active)

        stmt = stmt.order_by(ClassPeriod.ordering.asc())
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_period(
        self, school_id: int, period_data: dict[str, Any],
    ) -> ClassPeriod:
        """
        Create a new period slot for a school.

        Args:
            school_id: Owning school.
            period_data: Column values.

        Returns:
            The newly created :class:`ClassPeriod`.

        Raises:
            DuplicateResourceError: If the (school, year, ordering)
                combination already exists.
        """
        return await self.create(
            {**period_data, "school_id": school_id},
            resource_type="ClassPeriod",
            conflicting_field="ordering",
        )

    async def update_period(
        self, period_id: int, school_id: int, updates: dict[str, Any],
    ) -> ClassPeriod | None:
        """
        Update an existing period slot.

        Args:
            period_id: Period to update.
            school_id: Tenant isolation key.
            updates: Column → value mapping.

        Returns:
            Updated :class:`ClassPeriod`, or ``None`` if not found.
        """
        return await self.update(period_id, updates, school_id=school_id)

    async def delete_period(
        self, period_id: int, school_id: int,
    ) -> bool:
        """
        Hard-delete a period slot.

        Args:
            period_id: Period to delete.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        return await self.delete(period_id, school_id=school_id, hard=True)

    async def count_periods(
        self,
        school_id: int,
        academic_year_id: int | None = None,
        is_active: bool | None = None,
    ) -> int:
        """
        Count periods matching the given filters.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Optional year filter.
            is_active: Optional active filter.

        Returns:
            Number of matching periods.
        """
        filters: dict[str, Any] = {}
        if academic_year_id is not None:
            filters["academic_year_id"] = academic_year_id
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.count(school_id=school_id, filters=filters)

    async def exists_period(
        self, period_id: int, school_id: int,
    ) -> bool:
        """Check whether a period exists within a school."""
        return await self.exists(period_id, school_id=school_id)

    async def get_max_ordering(
        self, school_id: int, academic_year_id: int,
    ) -> int:
        """
        Get the highest ordering value for a school's academic year.

        Useful when auto-assigning the next ordering value.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Target academic year.

        Returns:
            Maximum ordering value, or 0 if no periods exist.
        """
        stmt = (
            select(func.coalesce(func.max(ClassPeriod.ordering), 0))
            .where(
                ClassPeriod.school_id == school_id,
                ClassPeriod.academic_year_id == academic_year_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def bulk_create_periods(
        self, school_id: int, periods_data: list[dict[str, Any]],
    ) -> list[ClassPeriod]:
        """
        Create multiple period slots in a single flush.

        Args:
            school_id: Owning school.
            periods_data: List of column → value dicts.

        Returns:
            List of newly created :class:`ClassPeriod` instances.
        """
        items = [{**data, "school_id": school_id} for data in periods_data]
        return await self.bulk_create(items, resource_type="ClassPeriod")


# ======================================================================
# 7. CurriculumStructureRepository
# ======================================================================


class CurriculumStructureRepository(BaseRepository[CurriculumStructure]):
    """Data-access layer for :class:`CurriculumStructure`."""

    model = CurriculumStructure
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "grade_level"
    default_order_desc = False

    async def get_curriculum(
        self, curriculum_id: int, school_id: int,
    ) -> CurriculumStructure | None:
        return await self.get(curriculum_id, school_id=school_id)

    async def list_curricula(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        grade_level: int | None = None,
        subject_id: int | None = None,
        is_active: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[CurriculumStructure]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if academic_year_id is not None:
            stmt = stmt.where(CurriculumStructure.academic_year_id == academic_year_id)
        if grade_level is not None:
            stmt = stmt.where(CurriculumStructure.grade_level == grade_level)
        if subject_id is not None:
            stmt = stmt.where(CurriculumStructure.subject_id == subject_id)
        if is_active is not None:
            stmt = stmt.where(CurriculumStructure.is_active == is_active)
        stmt = stmt.order_by(CurriculumStructure.grade_level, CurriculumStructure.id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_curriculum(
        self, school_id: int, data: dict[str, Any],
    ) -> CurriculumStructure:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="CurriculumStructure",
            conflicting_field="id",
        )

    async def update_curriculum(
        self, curriculum_id: int, school_id: int, updates: dict[str, Any],
    ) -> CurriculumStructure | None:
        return await self.update(curriculum_id, updates, school_id=school_id)

    async def delete_curriculum(
        self, curriculum_id: int, school_id: int,
    ) -> bool:
        return await self.delete(curriculum_id, school_id=school_id, hard=True)

    async def count_curricula(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        grade_level: int | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if academic_year_id is not None:
            filters["academic_year_id"] = academic_year_id
        if grade_level is not None:
            filters["grade_level"] = grade_level
        return await self.count(school_id=school_id, filters=filters)

    async def exists_curriculum(
        self, curriculum_id: int, school_id: int,
    ) -> bool:
        return await self.exists(curriculum_id, school_id=school_id)


# ======================================================================
# 8. TeachingPlanTemplateRepository
# ======================================================================


class TeachingPlanTemplateRepository(BaseRepository[TeachingPlanTemplate]):
    """Data-access layer for :class:`TeachingPlanTemplate`."""

    model = TeachingPlanTemplate
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def get_template(
        self, template_id: int, school_id: int,
    ) -> TeachingPlanTemplate | None:
        return await self.get(template_id, school_id=school_id)

    async def list_templates(
        self,
        school_id: int,
        *,
        subject_id: int | None = None,
        is_active: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[TeachingPlanTemplate]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if subject_id is not None:
            stmt = stmt.where(TeachingPlanTemplate.subject_id == subject_id)
        if is_active is not None:
            stmt = stmt.where(TeachingPlanTemplate.is_active == is_active)
        stmt = stmt.order_by(TeachingPlanTemplate.id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_template(
        self, school_id: int, data: dict[str, Any],
    ) -> TeachingPlanTemplate:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="TeachingPlanTemplate",
            conflicting_field="template_name",
        )

    async def update_template(
        self, template_id: int, school_id: int, updates: dict[str, Any],
    ) -> TeachingPlanTemplate | None:
        return await self.update(template_id, updates, school_id=school_id)

    async def delete_template(
        self, template_id: int, school_id: int,
    ) -> bool:
        return await self.delete(template_id, school_id=school_id, hard=True)

    async def exists_template(
        self, template_id: int, school_id: int,
    ) -> bool:
        return await self.exists(template_id, school_id=school_id)


# ======================================================================
# 9. TeachingPlanRepository
# ======================================================================


class TeachingPlanRepository(BaseRepository[TeachingPlan]):
    """Data-access layer for :class:`TeachingPlan`."""

    model = TeachingPlan
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def get_plan(
        self, plan_id: int, school_id: int,
    ) -> TeachingPlan | None:
        return await self.get(plan_id, school_id=school_id)

    async def list_plans(
        self,
        school_id: int,
        *,
        teacher_id: int | None = None,
        academic_year_id: int | None = None,
        subject_id: int | None = None,
        class_id: int | None = None,
        status: str | None = None,
        supervisor_review_status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[TeachingPlan]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if teacher_id is not None:
            stmt = stmt.where(TeachingPlan.teacher_id == teacher_id)
        if academic_year_id is not None:
            stmt = stmt.where(TeachingPlan.academic_year_id == academic_year_id)
        if subject_id is not None:
            stmt = stmt.where(TeachingPlan.subject_id == subject_id)
        if class_id is not None:
            stmt = stmt.where(TeachingPlan.class_id == class_id)
        if status is not None:
            stmt = stmt.where(TeachingPlan.status == status)
        if supervisor_review_status is not None:
            stmt = stmt.where(
                TeachingPlan.supervisor_review_status == supervisor_review_status,
            )
        stmt = stmt.order_by(
            TeachingPlan.planned_date.asc().nulls_last(), TeachingPlan.id,
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_plan(
        self, school_id: int, data: dict[str, Any],
    ) -> TeachingPlan:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="TeachingPlan",
            conflicting_field="plan_title",
        )

    async def update_plan(
        self, plan_id: int, school_id: int, updates: dict[str, Any],
    ) -> TeachingPlan | None:
        return await self.update(plan_id, updates, school_id=school_id)

    async def delete_plan(
        self, plan_id: int, school_id: int,
    ) -> bool:
        return await self.delete(plan_id, school_id=school_id, hard=True)

    async def count_plans(
        self,
        school_id: int,
        *,
        teacher_id: int | None = None,
        status: str | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if teacher_id is not None:
            filters["teacher_id"] = teacher_id
        if status is not None:
            filters["status"] = status
        return await self.count(school_id=school_id, filters=filters)

    async def exists_plan(
        self, plan_id: int, school_id: int,
    ) -> bool:
        return await self.exists(plan_id, school_id=school_id)


# ======================================================================
# 10. SyllabusCoverageRepository
# ======================================================================


class SyllabusCoverageRepository(BaseRepository[SyllabusCoverage]):
    """Data-access layer for :class:`SyllabusCoverage`."""

    model = SyllabusCoverage
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def get_coverage(
        self, coverage_id: int, school_id: int,
    ) -> SyllabusCoverage | None:
        return await self.get(coverage_id, school_id=school_id)

    async def list_by_curriculum(
        self,
        curriculum_id: int,
        school_id: int,
        *,
        class_id: int | None = None,
        teacher_id: int | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[SyllabusCoverage]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = stmt.where(SyllabusCoverage.curriculum_id == curriculum_id)
        if class_id is not None:
            stmt = stmt.where(SyllabusCoverage.class_id == class_id)
        if teacher_id is not None:
            stmt = stmt.where(SyllabusCoverage.teacher_id == teacher_id)
        if status is not None:
            stmt = stmt.where(SyllabusCoverage.status == status)
        stmt = stmt.order_by(
            SyllabusCoverage.unit_number.asc().nulls_last(),
            SyllabusCoverage.chapter_number.asc().nulls_last(),
            SyllabusCoverage.id,
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_class(
        self,
        class_id: int,
        school_id: int,
        *,
        status: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[SyllabusCoverage]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = stmt.where(SyllabusCoverage.class_id == class_id)
        if status is not None:
            stmt = stmt.where(SyllabusCoverage.status == status)
        stmt = stmt.order_by(SyllabusCoverage.id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_coverage(
        self, school_id: int, data: dict[str, Any],
    ) -> SyllabusCoverage:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="SyllabusCoverage",
            conflicting_field="id",
        )

    async def update_coverage(
        self, coverage_id: int, school_id: int, updates: dict[str, Any],
    ) -> SyllabusCoverage | None:
        return await self.update(coverage_id, updates, school_id=school_id)

    async def delete_coverage(
        self, coverage_id: int, school_id: int,
    ) -> bool:
        return await self.delete(coverage_id, school_id=school_id, hard=True)

    async def count_by_curriculum(
        self,
        curriculum_id: int,
        school_id: int,
        *,
        status: str | None = None,
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(SyllabusCoverage)
            .where(
                SyllabusCoverage.school_id == school_id,
                SyllabusCoverage.curriculum_id == curriculum_id,
            )
        )
        if status is not None:
            stmt = stmt.where(SyllabusCoverage.status == status)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def get_coverage_summary(
        self,
        curriculum_id: int,
        school_id: int,
        class_id: int,
    ) -> dict[str, int]:
        """Return {status: count} breakdown for a class's curriculum coverage."""
        stmt = (
            select(SyllabusCoverage.status, func.count())
            .where(
                SyllabusCoverage.school_id == school_id,
                SyllabusCoverage.curriculum_id == curriculum_id,
                SyllabusCoverage.class_id == class_id,
            )
            .group_by(SyllabusCoverage.status)
        )
        result = await self.session.execute(stmt)
        return dict(result.all())
    

# ======================================================================
# 11. ExamTypeRepository
# ======================================================================


class ExamTypeRepository(BaseRepository[ExamType]):
    """
    Data-access layer for :class:`ExamType` (exam type definitions per school).

    Exam types are school-scoped master data — not year-scoped.
    """

    model = ExamType
    pk_field = "exam_type_id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "type_name"
    default_order_desc = False

    async def get_exam_type(
        self, exam_type_id: int, school_id: int,
    ) -> ExamType | None:
        return await self.get(exam_type_id, school_id=school_id)

    async def get_by_code(
        self,
        school_id: int,
        code: str,
    ) -> ExamType | None:

        stmt = (
            select(ExamType)
            .where(
                ExamType.school_id == school_id,
                ExamType.code == code,
            )
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_name(
        self, school_id: int, type_name: str,
    ) -> ExamType | None:
        stmt = (
            select(ExamType)
            .where(
                ExamType.school_id == school_id,
                ExamType.type_name == type_name,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_exam_types(
        self,
        school_id: int,
        *,
        is_active: bool | None = True,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ExamType]:

        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if is_active is not None:
            stmt = stmt.where(ExamType.is_active == is_active)

        stmt = stmt.order_by(ExamType.type_name)
        stmt = self._apply_pagination(stmt, limit, offset)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_exam_type(
        self, school_id: int, data: dict[str, Any],
    ) -> ExamType:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="ExamType",
            conflicting_field="code",
        )

    async def update_exam_type(
        self, exam_type_id: int, school_id: int, updates: dict[str, Any],
    ) -> ExamType | None:
        return await self.update(exam_type_id, updates, school_id=school_id)

    async def delete_exam_type(
        self, exam_type_id: int, school_id: int,
    ) -> bool:
        return await self.delete(exam_type_id, school_id=school_id, hard=True)

    async def exists_exam_type(
        self, exam_type_id: int, school_id: int,
    ) -> bool:
        return await self.exists(exam_type_id, school_id=school_id)

    async def count_exam_types(self, school_id: int) -> int:
        return await self.count(school_id=school_id)


# ======================================================================
# 12. ExamRepository
# ======================================================================


class ExamRepository(BaseRepository[Exam]):
    """
    Data-access layer for :class:`Exam` (scheduled examination events).

    Exams are school-scoped and year-scoped.
    """

    model = Exam
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "start_date"
    default_order_desc = True

    async def get_exam(
        self, exam_id: int, school_id: int,
    ) -> Exam | None:
        return await self.get(exam_id, school_id=school_id)

    async def list_exams(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        exam_type_id: int | None = None,
        is_active: bool | None = None,
        is_published: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Exam]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if academic_year_id is not None:
            stmt = stmt.where(Exam.academic_year_id == academic_year_id)
        if exam_type_id is not None:
            stmt = stmt.where(Exam.exam_type_id == exam_type_id)
        if is_active is not None:
            stmt = stmt.where(Exam.is_active == is_active)
        if is_published is not None:
            stmt = stmt.where(Exam.is_published == is_published)
        stmt = stmt.order_by(Exam.start_date.desc(), Exam.id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_exams_by_class(
        self,
        school_id: int,
        class_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Exam]:
        """Return exams mapped to a specific class via exam_class_mapping."""
        stmt = (
            self._base_query()
            .join(ExamClassMapping, Exam.id == ExamClassMapping.exam_id)
            .where(
                Exam.school_id == school_id,
                ExamClassMapping.class_id == class_id,
                ExamClassMapping.is_active == True,  # noqa: E712
            )
        )
        if academic_year_id is not None:
            stmt = stmt.where(Exam.academic_year_id == academic_year_id)
        stmt = stmt.order_by(Exam.start_date.desc(), Exam.id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_exam(
        self, school_id: int, data: dict[str, Any],
    ) -> Exam:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="Exam",
            conflicting_field="exam_name",
        )

    async def update_exam(
        self, exam_id: int, school_id: int, updates: dict[str, Any],
    ) -> Exam | None:
        return await self.update(exam_id, updates, school_id=school_id)

    async def delete_exam(
        self, exam_id: int, school_id: int,
    ) -> bool:
        return await self.delete(exam_id, school_id=school_id, hard=True)

    async def exists_exam(
        self, exam_id: int, school_id: int,
    ) -> bool:
        return await self.exists(exam_id, school_id=school_id)

    async def count_exams(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        is_active: bool | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if academic_year_id is not None:
            filters["academic_year_id"] = academic_year_id
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.count(school_id=school_id, filters=filters)

    async def get_exams_kpi(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> dict[str, Any]:
        """Aggregate exam KPI for a school + academic year."""
        stmt = (
            select(
                func.count(Exam.id).label("total_exams"),
                func.sum(
                    sa_case(
                        (
                            and_(
                                Exam.is_active == True,  # noqa: E712
                                Exam.is_published == False,  # noqa: E712
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ).label("draft_count"),
                func.sum(
                    sa_case(
                        (
                            and_(
                                Exam.is_active == True,  # noqa: E712
                                Exam.is_published == True,  # noqa: E712
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ).label("published_count"),
                func.sum(
                    sa_case(
                        (
                            Exam.is_active == False,  # noqa: E712
                            1,
                        ),
                        else_=0,
                    )
                ).label("completed_count"),
            )
            .where(
                Exam.school_id == school_id,
                Exam.academic_year_id == academic_year_id,
            )
        )
        result = await self.session.execute(stmt)
        row = result.one()
        total = row.total_exams or 0

        # avg_pass_rate: percentage of non-absent marks >= passing_marks
        pass_rate_stmt = (
            select(
                func.avg(
                    sa_case(
                        (
                            and_(
                                Mark.marks_obtained >= Exam.passing_marks,
                                Mark.is_absent == False,  # noqa: E712
                            ),
                            100.0,
                        ),
                        else_=0.0,
                    )
                ).label("avg_pass_rate"),
            )
            .join(Exam, Mark.exam_id == Exam.id)
            .where(
                Mark.school_id == school_id,
                Exam.academic_year_id == academic_year_id,
            )
        )
        pr_result = await self.session.execute(pass_rate_stmt)
        pr_row = pr_result.one()

        return {
            "total_exams": total,
            "draft_count": row.draft_count or 0,
            "published_count": row.published_count or 0,
            "completed_count": row.completed_count or 0,
            "avg_pass_rate": round(float(pr_row.avg_pass_rate or 0), 2),
        }


# ======================================================================
# 13. ExamClassMappingRepository
# ======================================================================


class ExamClassMappingRepository(BaseRepository[ExamClassMapping]):
    """
    Data-access layer for :class:`ExamClassMapping` (exam ↔ class link).

    Composite unique on ``(exam_id, class_id)``.
    Tenant isolation is inherited through the exam FK.
    """

    model = ExamClassMapping
    pk_field = "id"
    school_id_field = None          # No direct school_id column
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_mapping(
        self, mapping_id: int,
    ) -> ExamClassMapping | None:
        return await self.get(mapping_id)

    async def get_by_exam_class(
        self, exam_id: int, class_id: int,
    ) -> ExamClassMapping | None:
        stmt = (
            select(ExamClassMapping)
            .where(
                ExamClassMapping.exam_id == exam_id,
                ExamClassMapping.class_id == class_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_exam(
        self, exam_id: int,
    ) -> list[ExamClassMapping]:
        stmt = (
            select(ExamClassMapping)
            .where(ExamClassMapping.exam_id == exam_id)
            .order_by(ExamClassMapping.class_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_class(
        self,
        class_id: int,
        *,
        is_active: bool | None = None,
    ) -> list[ExamClassMapping]:
        stmt = (
            select(ExamClassMapping)
            .where(ExamClassMapping.class_id == class_id)
        )
        if is_active is not None:
            stmt = stmt.where(ExamClassMapping.is_active == is_active)
        stmt = stmt.order_by(ExamClassMapping.exam_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_mapping(
        self, data: dict[str, Any],
    ) -> ExamClassMapping:
        return await self.create(
            data,
            resource_type="ExamClassMapping",
            conflicting_field="exam_id, class_id",
        )

    async def delete_mapping(
        self, exam_id: int, class_id: int,
    ) -> bool:
        from sqlalchemy import delete as sa_delete

        stmt = (
            sa_delete(ExamClassMapping)
            .where(
                ExamClassMapping.exam_id == exam_id,
                ExamClassMapping.class_id == class_id,
            )
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    async def exists_mapping(
        self, exam_id: int, class_id: int,
    ) -> bool:
        stmt = (
            select(func.count())
            .select_from(ExamClassMapping)
            .where(
                ExamClassMapping.exam_id == exam_id,
                ExamClassMapping.class_id == class_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    async def bulk_create_mappings(
        self, mappings: list[dict[str, Any]],
    ) -> list[ExamClassMapping]:
        return await self.bulk_create(mappings, resource_type="ExamClassMapping")


# ======================================================================
# 14. MarkRepository
# ======================================================================


class MarkRepository(BaseRepository[Mark]):
    """
    Data-access layer for :class:`Mark` (student scores per exam + subject).

    Composite unique on ``(student_id, exam_id, subject_id)``.
    """

    model = Mark
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "student_id"
    default_order_desc = False

    async def get_mark(
        self, mark_id: int, school_id: int,
    ) -> Mark | None:
        return await self.get(mark_id, school_id=school_id)

    async def get_by_student_exam_subject(
        self, student_id: int, exam_id: int, subject_id: int, school_id: int,
    ) -> Mark | None:
        stmt = (
            select(Mark)
            .where(
                Mark.school_id == school_id,
                Mark.student_id == student_id,
                Mark.exam_id == exam_id,
                Mark.subject_id == subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_student_exam(
        self,
        student_id: int,
        exam_id: int,
        school_id: int,
    ) -> list[Mark]:
        """All marks for a student in a specific exam (report card)."""
        stmt = (
            select(Mark)
            .where(
                Mark.school_id == school_id,
                Mark.student_id == student_id,
                Mark.exam_id == exam_id,
            )
            .order_by(Mark.subject_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_exam_subject(
        self,
        school_id: int,
        exam_id: int,
        subject_id: int,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Mark]:
        """All marks for a subject in a specific exam (mark entry sheet)."""
        stmt = (
            select(Mark)
            .where(
                Mark.school_id == school_id,
                Mark.exam_id == exam_id,
                Mark.subject_id == subject_id,
            )
            .order_by(Mark.student_id)
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_mark(
        self, school_id: int, data: dict[str, Any],
    ) -> Mark:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="Mark",
            conflicting_field="student_id, exam_id, subject_id",
        )

    async def update_mark(
        self, mark_id: int, school_id: int, updates: dict[str, Any],
    ) -> Mark | None:
        return await self.update(mark_id, updates, school_id=school_id)

    async def delete_mark(
        self, mark_id: int, school_id: int,
    ) -> bool:
        return await self.delete(mark_id, school_id=school_id, hard=True)

    async def get_subject_statistics(
        self,
        school_id: int,
        exam_id: int,
        subject_id: int,
    ) -> dict[str, Any]:
        """Aggregate stats: avg, min, max, absent count."""

        stmt = select(
            Mark.exam_id.label("exam_id"),
            Mark.subject_id.label("subject_id"),
            func.count(Mark.id).label("total_students"),
            func.avg(Mark.marks_obtained).label("average"),
            func.min(Mark.marks_obtained).label("min_marks"),
            func.max(Mark.marks_obtained).label("max_marks"),
            func.sum(
                sa_case((Mark.is_absent == True, 1), else_=0),  # noqa: E712
            ).label("absent_count"),
            func.sum(
                sa_case(
                    (Mark.is_absent == False, 1),else_=0,),
            ).label("present_count"),
            func.sum(
                sa_case(
                    (
                        and_(
                            Mark.is_absent == False,
                            Mark.marks_obtained >= Exam.passing_marks,
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label("pass_count"),
            func.sum(
                sa_case(
                    (
                        and_(
                            Mark.is_absent == False,
                            Mark.marks_obtained < Exam.passing_marks,
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label("fail_count"),
        ).join(
            Exam,
            Exam.id == Mark.exam_id,
        ).where(
            Mark.school_id == school_id,
            Mark.exam_id == exam_id,
            Mark.subject_id == subject_id,
        ).group_by(
            Mark.exam_id,
            Mark.subject_id,
        )
        result = await self.session.execute(stmt)
        row = result.one()
        pass_percentage = (
            (row.pass_count / row.present_count) * 100
            if row.present_count
            else 0
        )
        
        return {
            "exam_id": row.exam_id,
            "subject_id": row.subject_id,
            "total_students": row.total_students or 0,
            "average": float(row.average) if row.average else 0.0,
            "min_marks": float(row.min_marks) if row.min_marks else 0.0,
            "max_marks": float(row.max_marks) if row.max_marks else 0.0,
            "absent_count": row.absent_count or 0,
            "present_count": row.present_count or 0,
            "pass_count": row.pass_count or 0,
            "fail_count": row.fail_count or 0,
            "pass_percentage": round(pass_percentage, 2),
        }

    async def bulk_upsert_marks(
        self,
        school_id: int,
        marks_data: list[dict[str, Any]],
    ) -> int:
        """Insert or update marks in bulk. Returns count of rows affected."""
        count = 0
        for entry in marks_data:
            existing = await self.get_by_student_exam_subject(
                entry["student_id"], entry["exam_id"], entry["subject_id"], school_id,
            )
            if existing:
                update_fields = {
                    k: v
                    for k, v in entry.items()
                    if k not in ("student_id", "exam_id", "subject_id", "school_id")
                }
                await self.update(existing.id, update_fields, school_id=school_id)
            else:
                entry["school_id"] = school_id
                obj = self.model(**entry)
                self.session.add(obj)
            count += 1
        await self.session.flush()
        return count

    async def count_marks(
        self,
        school_id: int,
        *,
        exam_id: int | None = None,
        subject_id: int | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if exam_id is not None:
            filters["exam_id"] = exam_id
        if subject_id is not None:
            filters["subject_id"] = subject_id
        return await self.count(school_id=school_id, filters=filters)

    # ------------------------------------------------------------------
    # New aggregation / analytics helpers
    # ------------------------------------------------------------------

    async def get_marks_entry_status(
        self,
        exam_id: int,
        class_id: int,
        school_id: int,
    ) -> dict[str, Any]:
        """Return expected vs entered mark counts for an exam + class."""
        expected_sq = (
            select(func.count(Student.student_id))
            .where(
                Student.current_class_id == class_id,
                Student.school_id == school_id,
                Student.is_active == True,  # noqa: E712
            )
            .correlate()
            .scalar_subquery()
        )
        entered_sq = (
            select(func.count(func.distinct(Mark.student_id)))
            .where(
                Mark.exam_id == exam_id,
                Mark.school_id == school_id,
            )
            .join(Student, Mark.student_id == Student.student_id)
            .where(Student.current_class_id == class_id)
            .correlate()
            .scalar_subquery()
        )
        stmt = select(
            expected_sq.label("expected_count"),
            entered_sq.label("entered_count"),
        )
        result = await self.session.execute(stmt)
        row = result.one()
        expected = row.expected_count or 0
        entered = row.entered_count or 0
        return {
            "exam_id": exam_id,
            "class_id": class_id,
            "expected_count": expected,
            "entered_count": entered,
            "completion_percentage": round(
                (entered / expected * 100) if expected else 0.0, 2,
            ),
        }

    async def compute_class_ranklist(
        self,
        exam_id: int,
        class_id: int,
        school_id: int,
    ) -> list[dict[str, Any]]:
        """Rank students in a class for a given exam by total marks."""
        stmt = (
            select(
                Mark.student_id,
                (Profile.first_name + " " + Profile.last_name).label("full_name"),
                func.sum(Mark.marks_obtained).label("total_marks_obtained"),
                func.sum(Mark.max_marks).label("total_max_marks"),
            )
            .join(Student, Mark.student_id == Student.student_id)
            .join(Profile, Student.user_id == Profile.user_id)
            .where(
                Mark.exam_id == exam_id,
                Mark.school_id == school_id,
                Student.current_class_id == class_id,
                Mark.is_absent == False,  # noqa: E712
            )
            .group_by(Mark.student_id, Profile.first_name, Profile.last_name)
            .order_by(func.sum(Mark.marks_obtained).desc())
        )
        result = await self.session.execute(stmt)
        rows = result.all()
        ranklist: list[dict[str, Any]] = []
        for rank, r in enumerate(rows, start=1):
            total_obtained = float(r.total_marks_obtained or 0)
            total_max = float(r.total_max_marks or 0)
            ranklist.append({
                "rank": rank,
                "student_id": r.student_id,
                "full_name": r.full_name or "",
                "total_marks_obtained": total_obtained,
                "total_max_marks": total_max,
                "percentage": round(
                    (total_obtained / total_max * 100) if total_max else 0.0, 2,
                ),
            })
        return ranklist

    async def get_marks_kpi(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> dict[str, Any]:
        """Aggregated KPIs across all marks for an academic year."""
        stmt = (
            select(
                func.count(Mark.id).label("total_entries"),
                func.avg(Mark.marks_obtained).label("school_avg"),
                func.sum(
                    sa_case(
                        (
                            and_(
                                Mark.marks_obtained >= Exam.passing_marks,
                                Mark.is_absent == False,  # noqa: E712
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ).label("pass_count"),
                func.sum(
                    sa_case(
                        (Mark.is_absent == False, 1),  # noqa: E712
                        else_=0,
                    )
                ).label("appeared_count"),
            )
            .join(Exam, Mark.exam_id == Exam.id)
            .where(
                Mark.school_id == school_id,
                Exam.academic_year_id == academic_year_id,
            )
        )
        result = await self.session.execute(stmt)
        row = result.one()
        appeared = row.appeared_count or 0
        passed = row.pass_count or 0
        return {
            "total_entries": row.total_entries or 0,
            "school_average": round(float(row.school_avg or 0), 2),
            "overall_pass_rate": round(
                (passed / appeared * 100) if appeared else 0.0, 2,
            ),
            "subjects_below_threshold": 0,  # placeholder for future logic
        }

    async def get_class_exam_performance(
        self,
        school_id: int,
        academic_year_id: int,
        class_id: int,
    ) -> list[dict[str, Any]]:
        """Bar-chart data: avg marks per exam for a class."""
        stmt = (
            select(
                Exam.id.label("exam_id"),
                Exam.exam_name.label("exam_name"),
                func.round(func.avg(Mark.marks_obtained), 2).label("avg_marks"),
                func.count(Mark.id).label("student_count"),
            )
            .join(Exam, Mark.exam_id == Exam.id)
            .join(Student, Mark.student_id == Student.student_id)
            .where(
                Mark.school_id == school_id,
                Exam.academic_year_id == academic_year_id,
                Student.current_class_id == class_id,
            )
            .group_by(Exam.id, Exam.exam_name)
            .order_by(Exam.start_date)
        )
        result = await self.session.execute(stmt)
        rows = result.all()
        return [
            {
                "exam_id": r.exam_id,
                "exam_name": r.exam_name,
                "avg_marks": float(r.avg_marks or 0),
                "student_count": r.student_count or 0,
            }
            for r in rows
        ]

    async def get_student_subject_progression(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
    ) -> list[dict[str, Any]]:
        """Line-chart: student marks per exam for a subject."""
        stmt = (
            select(
                Exam.id.label("exam_id"),
                Exam.exam_name.label("exam_name"),
                Mark.marks_obtained,
                Mark.max_marks,
            )
            .join(Exam, Mark.exam_id == Exam.id)
            .where(
                Mark.school_id == school_id,
                Mark.student_id == student_id,
                Mark.subject_id == subject_id,
                Mark.is_absent == False,  # noqa: E712
            )
            .order_by(Exam.start_date)
        )
        result = await self.session.execute(stmt)
        rows = result.all()
        return [
            {
                "exam_id": r.exam_id,
                "exam_name": r.exam_name,
                "marks_obtained": float(r.marks_obtained or 0),
                "max_marks": float(r.max_marks or 0),
                "percentage": round(
                    (float(r.marks_obtained or 0) / float(r.max_marks or 1) * 100),
                    2,
                ),
            }
            for r in rows
        ]

    async def get_class_subject_trend(
        self,
        school_id: int,
        class_id: int,
        subject_id: int,
    ) -> list[dict[str, Any]]:
        """Trend: class avg for a subject across exams."""
        stmt = (
            select(
                Exam.id.label("exam_id"),
                Exam.exam_name.label("exam_name"),
                func.round(func.avg(Mark.marks_obtained), 2).label("class_avg"),
                func.max(Mark.marks_obtained).label("highest"),
                func.min(Mark.marks_obtained).label("lowest"),
            )
            .join(Exam, Mark.exam_id == Exam.id)
            .join(Student, Mark.student_id == Student.student_id)
            .where(
                Mark.school_id == school_id,
                Mark.subject_id == subject_id,
                Student.current_class_id == class_id,
                Mark.is_absent == False,  # noqa: E712
            )
            .group_by(Exam.id, Exam.exam_name)
            .order_by(Exam.start_date)
        )
        result = await self.session.execute(stmt)
        rows = result.all()
        return [
            {
                "exam_id": r.exam_id,
                "exam_name": r.exam_name,
                "class_avg": float(r.class_avg or 0),
                "highest": float(r.highest or 0),
                "lowest": float(r.lowest or 0),
            }
            for r in rows
        ]

    async def get_student_exam_marks(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> list[dict[str, Any]]:
        """All subject marks for a student in a given exam."""
        stmt = (
            select(
                Mark.subject_id,
                Subject.name.label("subject_name"),
                Mark.marks_obtained,
                Mark.max_marks,
                Mark.is_absent,
            )
            .join(Subject, Mark.subject_id == Subject.subject_id)
            .where(
                Mark.school_id == school_id,
                Mark.student_id == student_id,
                Mark.exam_id == exam_id,
            )
            .order_by(Subject.name)
        )
        result = await self.session.execute(stmt)
        rows = result.all()
        return [
            {
                "subject_id": r.subject_id,
                "subject_name": r.subject_name,
                "marks_obtained": float(r.marks_obtained or 0),
                "max_marks": float(r.max_marks or 0),
                "is_absent": r.is_absent or False,
                "percentage": round(
                    (float(r.marks_obtained or 0) / float(r.max_marks or 1) * 100),
                    2,
                ) if not r.is_absent else 0.0,
            }
            for r in rows
        ]


# ======================================================================
# 15. GradingScaleRepository
# ======================================================================


class GradingScaleRepository(BaseRepository[GradingScale]):
    """
    Data-access layer for :class:`GradingScale`.

    Grading scales are school-scoped, optionally year-scoped.
    """

    model = GradingScale
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "name"
    default_order_desc = False

    async def get_scale(
        self, scale_id: int, school_id: int,
    ) -> GradingScale | None:
        return await self.get(scale_id, school_id=school_id)

    async def list_scales(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        is_active: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[GradingScale]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if academic_year_id is not None:
            stmt = stmt.where(GradingScale.academic_year_id == academic_year_id)
        if is_active is not None:
            stmt = stmt.where(GradingScale.is_active == is_active)
        stmt = stmt.order_by(GradingScale.name)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_scale(
        self, school_id: int, data: dict[str, Any],
    ) -> GradingScale:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="GradingScale",
            conflicting_field="name",
        )

    async def update_scale(
        self, scale_id: int, school_id: int, updates: dict[str, Any],
    ) -> GradingScale | None:
        return await self.update(scale_id, updates, school_id=school_id)

    async def delete_scale(
        self, scale_id: int, school_id: int,
    ) -> bool:
        return await self.delete(scale_id, school_id=school_id, hard=True)

    async def exists_scale(
        self, scale_id: int, school_id: int,
    ) -> bool:
        return await self.exists(scale_id, school_id=school_id)

    async def count_scales(
        self,
        school_id: int,
        *,
        is_active: bool | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.count(school_id=school_id, filters=filters)

    async def get_default_scale(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
    ) -> GradingScale | None:
        """
        Returns the default grading scale for a school.

        Priority:
        1. academic_year specific scale
        2. fallback to any active scale
        """
        stmt = select(GradingScale).where(
            GradingScale.school_id == school_id,
            GradingScale.is_active == True,  # noqa: E712
        )

        if academic_year_id is not None:
            stmt = stmt.where(
                GradingScale.academic_year_id == academic_year_id
            )

        stmt = stmt.order_by(GradingScale.id).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

# ======================================================================
# 16. GradeDefinitionRepository
# ======================================================================


class GradeDefinitionRepository(BaseRepository[GradeDefinition]):
    """
    Data-access layer for :class:`GradeDefinition` (grade letter/point definitions).

    Grade definitions are school-scoped, optionally year-scoped.
    """

    model = GradeDefinition
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "min_percentage"
    default_order_desc = True

    async def get_definition(
        self, definition_id: int, school_id: int,
    ) -> GradeDefinition | None:
        return await self.get(definition_id, school_id=school_id)

    async def list_definitions(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[GradeDefinition]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if academic_year_id is not None:
            stmt = stmt.where(
                GradeDefinition.academic_year_id == academic_year_id,
            )
        stmt = stmt.order_by(
            GradeDefinition.min_percentage.desc(), GradeDefinition.id,
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_definition(
        self, school_id: int, data: dict[str, Any],
    ) -> GradeDefinition:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="GradeDefinition",
        )

    async def update_definition(
        self, definition_id: int, school_id: int, updates: dict[str, Any],
    ) -> GradeDefinition | None:
        return await self.update(definition_id, updates, school_id=school_id)

    async def delete_definition(
        self, definition_id: int, school_id: int,
    ) -> bool:
        return await self.delete(definition_id, school_id=school_id, hard=True)

    async def resolve_grade(
        self,
        school_id: int,
        percentage: float,
        scale_id: int ,
        *,
        academic_year_id: int | None = None,
    ) -> GradeDefinition | None:
        """Return the grade definition matching a given percentage."""
        stmt = (
            select(GradeDefinition)
            .where(
                GradeDefinition.school_id == school_id,
                GradeDefinition.scale_id == scale_id,
                GradeDefinition.min_percentage <= percentage,
                GradeDefinition.max_percentage >= percentage,
            )
        )
        if academic_year_id is not None:
            stmt = stmt.where(
                GradeDefinition.academic_year_id == academic_year_id,
            )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def exists_definition(
        self, definition_id: int, school_id: int,
    ) -> bool:
        return await self.exists(definition_id, school_id=school_id)

    async def count_definitions(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if academic_year_id is not None:
            filters["academic_year_id"] = academic_year_id
        return await self.count(school_id=school_id, filters=filters)
    
    async def check_overlap(
        self,
        *,
        school_id: int,
        scale_id: int,
        min_percentage: float,
        max_percentage: float,
    ) -> bool:
        """
        Returns True if percentage range overlaps with existing grade definition.
        """
        stmt = select(GradeDefinition.id).where(
            and_(
                GradeDefinition.school_id == school_id,
                GradeDefinition.scale_id == scale_id,
                # overlap condition
                GradeDefinition.min_percentage <= max_percentage,
                GradeDefinition.max_percentage >= min_percentage,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None


# ======================================================================
# 17. QuestionBankRepository
# ======================================================================


class QuestionBankRepository(BaseRepository[QuestionBank]):
    """
    Data-access layer for :class:`QuestionBank`.

    School-scoped question store; optionally filtered by subject,
    complexity, topic.
    """

    model = QuestionBank
    pk_field = "question_id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    VALID_COMPLEXITY = {"easy", "medium", "hard"}

    async def get_question(
        self, question_id: int, school_id: int,
    ) -> QuestionBank | None:
        return await self.get(question_id, school_id=school_id)

    async def list_questions(
        self,
        school_id: int,
        *,
        subject_id: int | None = None,
        complexity_level: str | None = None,
        question_type: str | None = None,
        topic_tag: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[QuestionBank]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if subject_id is not None:
            stmt = stmt.where(QuestionBank.subject_id == subject_id)
        if complexity_level is not None:
            stmt = stmt.where(QuestionBank.complexity_level == complexity_level)
        if question_type is not None:
            stmt = stmt.where(QuestionBank.question_type == question_type)
        if topic_tag is not None:
            stmt = stmt.where(QuestionBank.topic_tags.any(topic_tag)
        )
        stmt = stmt.order_by(QuestionBank.created_at.desc(), QuestionBank.question_id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_question(
        self, school_id: int, data: dict[str, Any],
    ) -> QuestionBank:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="QuestionBank",
            conflicting_field="question_text",
        )

    async def update_question(
        self, question_id: int, school_id: int, updates: dict[str, Any],
    ) -> QuestionBank | None:
        return await self.update(question_id, updates, school_id=school_id)

    async def delete_question(
        self, question_id: int, school_id: int,
    ) -> bool:
        return await self.delete(question_id, school_id=school_id, hard=True)

    async def exists_question(
        self, question_id: int, school_id: int,
    ) -> bool:
        return await self.exists(question_id, school_id=school_id)

    async def count_questions(
        self,
        school_id: int,
        *,
        subject_id: int | None = None,
        complexity_level: str | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if subject_id is not None:
            filters["subject_id"] = subject_id
        if complexity_level is not None:
            filters["complexity_level"] = complexity_level
        return await self.count(school_id=school_id, filters=filters)

    async def bulk_create_questions(
        self,
        school_id: int,
        questions: list[dict[str, Any]],
    ) -> list[QuestionBank]:
        for q in questions:
            q["school_id"] = school_id
            q.setdefault("topic_tags", None)
            q.setdefault("correct_answer", None)

        return await self.bulk_create(questions, resource_type="QuestionBank")


# ======================================================================
# 18. ObjectiveExamRepository
# ======================================================================


class ObjectiveExamRepository(BaseRepository[ObjectiveExam]):
    """
    Data-access layer for :class:`ObjectiveExam`.

    School-scoped, optionally year-scoped. Has unique ``exam_key``.
    """

    model = ObjectiveExam
    pk_field = "exam_id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_exam(
        self, exam_id: int, school_id: int,
    ) -> ObjectiveExam | None:
        return await self.get(exam_id, school_id=school_id)

    async def get_by_exam_key(
        self, exam_key: str,
    ) -> ObjectiveExam | None:
        stmt = select(ObjectiveExam).where(ObjectiveExam.exam_key == exam_key)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_exams(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        is_published: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ObjectiveExam]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if academic_year_id is not None:
            stmt = stmt.where(ObjectiveExam.academic_year_id == academic_year_id)
        if is_published is not None:
            stmt = stmt.where(ObjectiveExam.is_published == is_published)
        stmt = stmt.order_by(ObjectiveExam.created_at.desc(), ObjectiveExam.exam_id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_exam(
        self, school_id: int, data: dict[str, Any],
    ) -> ObjectiveExam:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="ObjectiveExam",
            conflicting_field=None,
        )

    async def update_exam(
        self, exam_id: int, school_id: int, updates: dict[str, Any],
    ) -> ObjectiveExam | None:
        return await self.update(exam_id, updates, school_id=school_id)

    async def delete_exam(
        self, exam_id: int, school_id: int,
    ) -> bool:
        return await self.delete(exam_id, school_id=school_id, hard=True)

    async def exists_exam(
        self, exam_id: int, school_id: int,
    ) -> bool:
        return await self.exists(exam_id, school_id=school_id)

    async def count_exams(
        self,
        school_id: int,
        *,
        is_published: bool | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if is_published is not None:
            filters["is_published"] = is_published
        return await self.count(school_id=school_id, filters=filters)


# ======================================================================
# 19. ObjectiveExamQuestionRepository
# ======================================================================


class ObjectiveExamQuestionRepository(BaseRepository[ObjectiveExamQuestion]):
    """
    Data-access layer for :class:`ObjectiveExamQuestion` (exam ↔ question link).

    Composite unique on ``(exam_id, question_id)``.
    No direct school_id — tenant isolation through exam FK.
    """

    model = ObjectiveExamQuestion
    pk_field = "id"
    school_id_field = None
    supports_soft_delete = False
    default_order_field = "question_order"
    default_order_desc = False

    async def get_link(
        self, link_id: int,
    ) -> ObjectiveExamQuestion | None:
        return await self.get(link_id)

    async def get_by_exam_question(
        self, exam_id: int, question_id: int,
    ) -> ObjectiveExamQuestion | None:
        stmt = (
            select(ObjectiveExamQuestion)
            .where(
                ObjectiveExamQuestion.exam_id == exam_id,
                ObjectiveExamQuestion.question_id == question_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_exam(
        self,
        exam_id: int,
        *,
        offset: int = 0,
        limit: int = 200,
    ) -> list[ObjectiveExamQuestion]:
        stmt = (
            select(ObjectiveExamQuestion)
            .where(ObjectiveExamQuestion.exam_id == exam_id)
            .order_by(
                ObjectiveExamQuestion.question_order.asc().nulls_last(),
                ObjectiveExamQuestion.id,
            )
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_link(
        self, data: dict[str, Any],
    ) -> ObjectiveExamQuestion:
        return await self.create(
            data,
            resource_type="ObjectiveExamQuestion",
            conflicting_field="exam_id, question_id",
        )

    async def delete_link(
        self, exam_id: int, question_id: int,
    ) -> bool:
        from sqlalchemy import delete as sa_delete

        stmt = (
            sa_delete(ObjectiveExamQuestion)
            .where(
                ObjectiveExamQuestion.exam_id == exam_id,
                ObjectiveExamQuestion.question_id == question_id,
            )
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    async def bulk_create_links(
        self, links: list[dict[str, Any]],
    ) -> list[ObjectiveExamQuestion]:
        return await self.bulk_create(links, resource_type="ObjectiveExamQuestion")

    async def count_by_exam(self, exam_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(ObjectiveExamQuestion)
            .where(ObjectiveExamQuestion.exam_id == exam_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def delete_all_by_exam(self, exam_id: int) -> int:
        """Remove all question links for an exam. Returns count deleted."""
        from sqlalchemy import delete as sa_delete

        stmt = (
            sa_delete(ObjectiveExamQuestion)
            .where(ObjectiveExamQuestion.exam_id == exam_id)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount


# ======================================================================
# StudentObjectiveAnswerRepository - FIXED
# ======================================================================

class StudentObjectiveAnswerRepository(BaseRepository[StudentObjectiveAnswer]):
    """
    Data-access layer for :class:`StudentObjectiveAnswer`.

    Partitioned table (RANGE on answered_at).
    Foreign keys enforced at database level.
    PK: (id, answered_at)
    """

    model = StudentObjectiveAnswer
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "answered_at"
    default_order_desc = True

    async def get_answer(
        self, answer_id: int, answered_at: datetime, school_id: int,
    ) -> StudentObjectiveAnswer | None:
        """Lookup requires both PK parts due to partitioning."""
        stmt = (
            select(StudentObjectiveAnswer)
            .where(
                StudentObjectiveAnswer.id == answer_id,
                StudentObjectiveAnswer.answered_at == answered_at,
                StudentObjectiveAnswer.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_student_exam(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> list[StudentObjectiveAnswer]:
        """All answers a student gave for an exam."""
        stmt = (
            select(StudentObjectiveAnswer)
            .where(
                StudentObjectiveAnswer.school_id == school_id,
                StudentObjectiveAnswer.student_id == student_id,
                StudentObjectiveAnswer.exam_id == exam_id,
            )
            .order_by(StudentObjectiveAnswer.question_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_exam(
        self,
        school_id: int,
        exam_id: int,
        *,
        offset: int = 0,
        limit: int = 500,
    ) -> list[StudentObjectiveAnswer]:
        stmt = (
            select(StudentObjectiveAnswer)
            .where(
                StudentObjectiveAnswer.school_id == school_id,
                StudentObjectiveAnswer.exam_id == exam_id,
            )
            .order_by(
                StudentObjectiveAnswer.student_id,
                StudentObjectiveAnswer.question_id,
            )
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_answer(
        self, school_id: int, data: dict[str, Any],
    ) -> StudentObjectiveAnswer:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="StudentObjectiveAnswer",
            conflicting_field="student_id, exam_id, question_id",
        )

    async def bulk_create_answers(
        self,
        school_id: int,
        answers: list[dict[str, Any]],
    ) -> list[StudentObjectiveAnswer]:
        for a in answers:
            a["school_id"] = school_id
        return await self.bulk_create(
            answers, resource_type="StudentObjectiveAnswer",
        )

    async def count_by_student_exam(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(StudentObjectiveAnswer)
            .where(
                StudentObjectiveAnswer.school_id == school_id,
                StudentObjectiveAnswer.student_id == student_id,
                StudentObjectiveAnswer.exam_id == exam_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def get_correctness_summary(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> dict[str, int]:
        """Quick stats: total, attempted (non-null option), correct, wrong."""

        stmt = select(
            func.count(StudentObjectiveAnswer.id).label("total"),
            func.sum(
                sa_case(
                    (StudentObjectiveAnswer.selected_option_id.isnot(None), 1),
                    else_=0,
                ),
            ).label("attempted"),
            func.sum(
                sa_case(
                    (StudentObjectiveAnswer.is_correct == True, 1),  # noqa: E712
                    else_=0,
                ),
            ).label("correct"),
            func.sum(
                sa_case(
                    (
                        and_(
                            StudentObjectiveAnswer.is_correct == False,  # noqa: E712
                            StudentObjectiveAnswer.selected_option_id.isnot(None),
                        ),
                        1,
                    ),
                    else_=0,
                ),
            ).label("wrong"),
        ).where(
            StudentObjectiveAnswer.school_id == school_id,
            StudentObjectiveAnswer.student_id == student_id,
            StudentObjectiveAnswer.exam_id == exam_id,
        )
        result = await self.session.execute(stmt)
        row = result.one()
        return {
            "total": row.total or 0,
            "attempted": row.attempted or 0,
            "correct": row.correct or 0,
            "wrong": row.wrong or 0,
        }


# ======================================================================
# ObjectiveExamResultRepository - FIXED
# ======================================================================

class ObjectiveExamResultRepository(BaseRepository[ObjectiveExamResult]):
    """
    Data-access layer for :class:`ObjectiveExamResult`.

    Unique: (exam_id, student_id)
    School-scoped.
    """

    model = ObjectiveExamResult
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "evaluated_at"
    default_order_desc = True

    async def get_result(
        self, result_id: int, school_id: int,
    ) -> ObjectiveExamResult | None:
        return await self.get(result_id, school_id=school_id)

    async def get_by_student_exam(
        self, exam_id: int, student_id: int, school_id: int,
    ) -> ObjectiveExamResult | None:
        stmt = (
            select(ObjectiveExamResult)
            .where(
                ObjectiveExamResult.school_id == school_id,
                ObjectiveExamResult.exam_id == exam_id,
                ObjectiveExamResult.student_id == student_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_exam(
        self,
        school_id: int,
        exam_id: int,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[ObjectiveExamResult]:
        stmt = (
            select(ObjectiveExamResult)
            .where(
                ObjectiveExamResult.school_id == school_id,
                ObjectiveExamResult.exam_id == exam_id,
            )
            .order_by(
                ObjectiveExamResult.marks_obtained.desc().nulls_last(),
                ObjectiveExamResult.student_id,
            )
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_student(
        self,
        school_id: int,
        student_id: int,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ObjectiveExamResult]:
        stmt = (
            select(ObjectiveExamResult)
            .where(
                ObjectiveExamResult.school_id == school_id,
                ObjectiveExamResult.student_id == student_id,
            )
            .order_by(ObjectiveExamResult.evaluated_at.desc())
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_result(
        self, school_id: int, data: dict[str, Any],
    ) -> ObjectiveExamResult:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="ObjectiveExamResult",
            conflicting_field="exam_id, student_id",
        )

    async def update_result(
        self, result_id: int, school_id: int, updates: dict[str, Any],
    ) -> ObjectiveExamResult | None:
        return await self.update(result_id, updates, school_id=school_id)

    async def delete_result(
        self, result_id: int, school_id: int,
    ) -> bool:
        return await self.delete(result_id, school_id=school_id, hard=True)

    async def exists_result(
        self, result_id: int, school_id: int,
    ) -> bool:
        return await self.exists(result_id, school_id=school_id)

    async def count_results(
        self,
        school_id: int,
        *,
        exam_id: int | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if exam_id is not None:
            filters["exam_id"] = exam_id
        return await self.count(school_id=school_id, filters=filters)

    async def compute_ranks(
        self, school_id: int, exam_id: int,
    ) -> int:
        """
        Assign rank_in_class based on marks_obtained DESC.
        Returns number of rows updated.
        """
        from sqlalchemy import text

        sql = text("""
            UPDATE objective_exam_results r
            SET rank_in_class = sub.rnk
            FROM (
                SELECT id,
                       RANK() OVER (
                           PARTITION BY exam_id
                           ORDER BY marks_obtained DESC NULLS LAST
                       ) AS rnk
                FROM objective_exam_results
                WHERE school_id = :school_id
                  AND exam_id = :exam_id
            ) sub
            WHERE r.id = sub.id
              AND r.school_id = :school_id
              AND r.exam_id = :exam_id
        """)
        result = await self.session.execute(
            sql, {"school_id": school_id, "exam_id": exam_id},
        )
        await self.session.flush()
        return result.rowcount

# ======================================================================
# 22. BaselineAssessmentRepository
# ======================================================================


class BaselineAssessmentRepository(BaseRepository[BaselineAssessment]):
    """
    Data-access layer for :class:`BaselineAssessment`.

    School-scoped, optionally year-scoped.
    """

    model = BaselineAssessment
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_assessment(
        self, assessment_id: int, school_id: int,
    ) -> BaselineAssessment | None:
        return await self.get(assessment_id, school_id=school_id)

    async def list_assessments(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        grade_level: int | None = None,
        subject_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[BaselineAssessment]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if academic_year_id is not None:
            stmt = stmt.where(BaselineAssessment.academic_year_id == academic_year_id)
        if grade_level is not None:
            stmt = stmt.where(BaselineAssessment.grade_level == grade_level)
        if subject_id is not None:
            stmt = stmt.where(BaselineAssessment.subject_id == subject_id)
        stmt = stmt.order_by(BaselineAssessment.created_at.desc(), BaselineAssessment.id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_assessment(
        self, school_id: int, data: dict[str, Any],
    ) -> BaselineAssessment:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="BaselineAssessment",
            conflicting_field="name",
        )

    async def update_assessment(
        self, assessment_id: int, school_id: int, updates: dict[str, Any],
    ) -> BaselineAssessment | None:
        return await self.update(assessment_id, updates, school_id=school_id)

    async def delete_assessment(
        self, assessment_id: int, school_id: int,
    ) -> bool:
        return await self.delete(assessment_id, school_id=school_id, hard=True)

    async def exists_assessment(
        self, assessment_id: int, school_id: int,
    ) -> bool:
        return await self.exists(assessment_id, school_id=school_id)

    async def count_assessments(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if academic_year_id is not None:
            filters["academic_year_id"] = academic_year_id
        return await self.count(school_id=school_id, filters=filters)


# ======================================================================
# 23. BaselineAssessmentScoreRepository
# ======================================================================


class BaselineAssessmentScoreRepository(BaseRepository[BaselineAssessmentScore]):
    """
    Data-access layer for :class:`BaselineAssessmentScore`.

    School-scoped, linked to baseline assessments.
    """

    model = BaselineAssessmentScore
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    VALID_PROFICIENCY = {"below", "basic", "proficient", "advanced"}

    async def get_score(
        self, score_id: int, school_id: int,
    ) -> BaselineAssessmentScore | None:
        return await self.get(score_id, school_id=school_id)

    async def list_by_baseline(
        self,
        school_id: int,
        baseline_id: int,
        *,
        student_id: int | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> list[BaselineAssessmentScore]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = stmt.where(BaselineAssessmentScore.baseline_id == baseline_id)
        if student_id is not None:
            stmt = stmt.where(BaselineAssessmentScore.student_id == student_id)
        stmt = stmt.order_by(
            BaselineAssessmentScore.student_id,
            BaselineAssessmentScore.skill_area,
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_student(
        self,
        school_id: int,
        student_id: int,
        *,
        baseline_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[BaselineAssessmentScore]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = stmt.where(BaselineAssessmentScore.student_id == student_id)
        if baseline_id is not None:
            stmt = stmt.where(BaselineAssessmentScore.baseline_id == baseline_id)
        stmt = stmt.order_by(BaselineAssessmentScore.created_at.desc())
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_score(
        self, school_id: int, data: dict[str, Any],
    ) -> BaselineAssessmentScore:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="BaselineAssessmentScore",
            conflicting_field="baseline_id, student_id, skill_area",
        )

    async def update_score(
        self, score_id: int, school_id: int, updates: dict[str, Any],
    ) -> BaselineAssessmentScore | None:
        return await self.update(score_id, updates, school_id=school_id)

    async def delete_score(
        self, score_id: int, school_id: int,
    ) -> bool:
        return await self.delete(score_id, school_id=school_id, hard=True)

    async def bulk_create_scores(
        self,
        school_id: int,
        scores: list[dict[str, Any]],
    ) -> list[BaselineAssessmentScore]:
        for s in scores:
            s["school_id"] = school_id
        return await self.bulk_create(scores, resource_type="BaselineAssessmentScore")

    async def get_proficiency_distribution(
        self,
        school_id: int,
        baseline_id: int,
    ) -> dict[str, int]:
        """Count students at each proficiency level for a baseline."""

        stmt = select(
            func.sum(
                sa_case(
                    (BaselineAssessmentScore.proficiency_level == "below", 1),
                    else_=0,
                ),
            ).label("below"),
            func.sum(
                sa_case(
                    (BaselineAssessmentScore.proficiency_level == "basic", 1),
                    else_=0,
                ),
            ).label("basic"),
            func.sum(
                sa_case(
                    (BaselineAssessmentScore.proficiency_level == "proficient", 1),
                    else_=0,
                ),
            ).label("proficient"),
            func.sum(
                sa_case(
                    (BaselineAssessmentScore.proficiency_level == "advanced", 1),
                    else_=0,
                ),
            ).label("advanced"),
        ).where(
            BaselineAssessmentScore.school_id == school_id,
            BaselineAssessmentScore.baseline_id == baseline_id,
        )
        result = await self.session.execute(stmt)
        row = result.one()
        return {
            "below": row.below or 0,
            "basic": row.basic or 0,
            "proficient": row.proficient or 0,
            "advanced": row.advanced or 0,
        }


# ======================================================================
# 24. CoScholasticAreaRepository
# ======================================================================


class CoScholasticAreaRepository(BaseRepository[CoScholasticArea]):
    """
    Data-access layer for :class:`CoScholasticArea`.

    School-scoped, optionally year-scoped.
    Unique: (school_id, academic_year_id, area_name)
    """

    model = CoScholasticArea
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "display_order"
    default_order_desc = False

    VALID_AREA_TYPES = {"activity", "skill", "behavior"}

    async def get_area(
        self, area_id: int, school_id: int,
    ) -> CoScholasticArea | None:
        return await self.get(area_id, school_id=school_id)

    async def list_areas(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        area_type: str | None = None,
        is_active: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[CoScholasticArea]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if academic_year_id is not None:
            stmt = stmt.where(CoScholasticArea.academic_year_id == academic_year_id)
        if area_type is not None:
            stmt = stmt.where(CoScholasticArea.area_type == area_type)
        if is_active is not None:
            stmt = stmt.where(CoScholasticArea.is_active == is_active)
        stmt = stmt.order_by(
            CoScholasticArea.display_order.asc().nulls_last(),
            CoScholasticArea.id,
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_area(
        self, school_id: int, data: dict[str, Any],
    ) -> CoScholasticArea:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="CoScholasticArea",
            conflicting_field="area_name",
        )

    async def update_area(
        self, area_id: int, school_id: int, updates: dict[str, Any],
    ) -> CoScholasticArea | None:
        return await self.update(area_id, updates, school_id=school_id)

    async def delete_area(
        self, area_id: int, school_id: int,
    ) -> bool:
        return await self.delete(area_id, school_id=school_id, hard=True)

    async def exists_area(
        self, area_id: int, school_id: int,
    ) -> bool:
        return await self.exists(area_id, school_id=school_id)

    async def count_areas(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if academic_year_id is not None:
            filters["academic_year_id"] = academic_year_id
        return await self.count(school_id=school_id, filters=filters)


# ======================================================================
# 25. CoScholasticGradeRepository
# ======================================================================


class CoScholasticGradeRepository(BaseRepository[CoScholasticGrade]):
    """
    Data-access layer for :class:`CoScholasticGrade`.

    School-scoped. Unique: (student_id, exam_id, co_scholastic_area_id).
    """

    model = CoScholasticGrade
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "assessed_at"
    default_order_desc = True

    async def get_grade(
        self, grade_id: int, school_id: int,
    ) -> CoScholasticGrade | None:
        return await self.get(grade_id, school_id=school_id)

    async def get_by_student_area_exam(
        self,
        student_id: int,
        exam_id: int,
        area_id: int,
        school_id: int,
    ) -> CoScholasticGrade | None:
        stmt = (
            select(CoScholasticGrade)
            .where(
                CoScholasticGrade.school_id == school_id,
                CoScholasticGrade.student_id == student_id,
                CoScholasticGrade.exam_id == exam_id,
                CoScholasticGrade.co_scholastic_area_id == area_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_student(
        self,
        school_id: int,
        student_id: int,
        *,
        academic_year_id: int | None = None,
        exam_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[CoScholasticGrade]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = stmt.where(CoScholasticGrade.student_id == student_id)
        if academic_year_id is not None:
            stmt = stmt.where(CoScholasticGrade.academic_year_id == academic_year_id)
        if exam_id is not None:
            stmt = stmt.where(CoScholasticGrade.exam_id == exam_id)
        stmt = stmt.order_by(CoScholasticGrade.co_scholastic_area_id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_exam(
        self,
        school_id: int,
        exam_id: int,
        *,
        area_id: int | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> list[CoScholasticGrade]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = stmt.where(CoScholasticGrade.exam_id == exam_id)
        if area_id is not None:
            stmt = stmt.where(CoScholasticGrade.co_scholastic_area_id == area_id)
        stmt = stmt.order_by(
            CoScholasticGrade.student_id,
            CoScholasticGrade.co_scholastic_area_id,
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_grade(
        self, school_id: int, data: dict[str, Any],
    ) -> CoScholasticGrade:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="CoScholasticGrade",
            conflicting_field="student_id, exam_id, co_scholastic_area_id",
        )

    async def update_grade(
        self, grade_id: int, school_id: int, updates: dict[str, Any],
    ) -> CoScholasticGrade | None:
        return await self.update(grade_id, updates, school_id=school_id)

    async def delete_grade(
        self, grade_id: int, school_id: int,
    ) -> bool:
        return await self.delete(grade_id, school_id=school_id, hard=True)

    async def bulk_create_grades(
        self,
        school_id: int,
        grades: list[dict[str, Any]],
    ) -> list[CoScholasticGrade]:
        for g in grades:
            g["school_id"] = school_id
        return await self.bulk_create(grades, resource_type="CoScholasticGrade")


# ======================================================================
# 26. ReportCardTemplateRepository
# ======================================================================


class ReportCardTemplateRepository(BaseRepository[ReportCardTemplate]):
    """
    Data-access layer for :class:`ReportCardTemplate`.

    School-scoped. Unique: (school_id, name).
    """

    model = ReportCardTemplate
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_template(
        self, template_id: int, school_id: int,
    ) -> ReportCardTemplate | None:
        return await self.get(template_id, school_id=school_id)

    async def get_default_template(
        self, school_id: int, academic_year_id: int | None = None,
    ) -> ReportCardTemplate | None:
        stmt = (
            select(ReportCardTemplate)
            .where(
                ReportCardTemplate.school_id == school_id,
                ReportCardTemplate.is_default == True,  # noqa: E712
                ReportCardTemplate.is_active == True,  # noqa: E712
            )
        )
        if academic_year_id is not None:
            stmt = stmt.where(
                ReportCardTemplate.academic_year_id == academic_year_id
            )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_templates(
        self,
        school_id: int,
        *,
        is_active: bool | None = None,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ReportCardTemplate]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        if academic_year_id is not None:
            stmt = stmt.where(
                ReportCardTemplate.academic_year_id == academic_year_id
            )
        if is_active is not None:
            stmt = stmt.where(ReportCardTemplate.is_active == is_active)
        stmt = stmt.order_by(
            ReportCardTemplate.is_default.desc(),
            ReportCardTemplate.created_at.desc(),
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_template(
        self, school_id: int, data: dict[str, Any],
    ) -> ReportCardTemplate:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="ReportCardTemplate",
            conflicting_field="name",
        )

    async def update_template(
        self, template_id: int, school_id: int, updates: dict[str, Any],
    ) -> ReportCardTemplate | None:
        return await self.update(template_id, updates, school_id=school_id)

    async def delete_template(
        self, template_id: int, school_id: int,
    ) -> bool:
        return await self.delete(template_id, school_id=school_id, hard=True)

    async def exists_template(
        self, template_id: int, school_id: int,
    ) -> bool:
        return await self.exists(template_id, school_id=school_id)

    async def set_default(
        self, template_id: int, school_id: int, academic_year_id: int | None = None,
    ) -> ReportCardTemplate | None:
        """Unset any existing default, then set this one."""
        # Unset all
        stmt = (
            update(ReportCardTemplate)
            .where(
                ReportCardTemplate.school_id == school_id,
                ReportCardTemplate.is_default == True,  # noqa: E712
            )
            .values(is_default=False)
        )
        if academic_year_id is not None:
            stmt = stmt.where(
                ReportCardTemplate.academic_year_id == academic_year_id
            )
        stmt = stmt.values(is_default=False)
        
        await self.session.execute(stmt)
        # Set new default
        return await self.update(
            template_id, {"is_default": True}, school_id=school_id,
        )


# ======================================================================
# 27. StudentReportCardRepository
# ======================================================================


class StudentReportCardRepository(BaseRepository[StudentReportCard]):
    """
    Data-access layer for :class:`StudentReportCard`.

    School-scoped. Unique: (student_id, exam_id).
    """

    model = StudentReportCard
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "generated_at"
    default_order_desc = True

    async def get_report(
        self, report_id: int, school_id: int,
    ) -> StudentReportCard | None:
        return await self.get(report_id, school_id=school_id)

    async def get_by_student_exam(
        self,
        student_id: int,
        exam_id: int,
        school_id: int,
    ) -> StudentReportCard | None:
        stmt = (
            select(StudentReportCard)
            .where(
                StudentReportCard.school_id == school_id,
                StudentReportCard.student_id == student_id,
                StudentReportCard.exam_id == exam_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_student(
        self,
        school_id: int,
        student_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[StudentReportCard]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = stmt.where(StudentReportCard.student_id == student_id)
        if academic_year_id is not None:
            stmt = stmt.where(StudentReportCard.academic_year_id == academic_year_id)
        stmt = stmt.order_by(StudentReportCard.generated_at.desc())
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_class_exam(
        self,
        school_id: int,
        class_id: int,
        exam_id: int,
        *,
        is_published: bool | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[StudentReportCard]:
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = stmt.where(
            StudentReportCard.class_id == class_id,
            StudentReportCard.exam_id == exam_id,
        )
        if is_published is not None:
            stmt = stmt.where(StudentReportCard.is_published == is_published)
        stmt = stmt.order_by(
            StudentReportCard.rank_in_class.asc().nulls_last(),
            StudentReportCard.student_id,
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_report(
        self, school_id: int, data: dict[str, Any],
    ) -> StudentReportCard:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="StudentReportCard",
            conflicting_field="student_id, exam_id",
        )

    async def update_report(
        self, report_id: int, school_id: int, updates: dict[str, Any],
    ) -> StudentReportCard | None:
        return await self.update(report_id, updates, school_id=school_id)

    async def delete_report(
        self, report_id: int, school_id: int,
    ) -> bool:
        return await self.delete(report_id, school_id=school_id, hard=True)

    async def exists_report(
        self, report_id: int, school_id: int,
    ) -> bool:
        return await self.exists(report_id, school_id=school_id)

    async def count_reports(
        self,
        school_id: int,
        *,
        class_id: int | None = None,
        exam_id: int | None = None,
    ) -> int:
        filters: dict[str, Any] = {}
        if class_id is not None:
            filters["class_id"] = class_id
        if exam_id is not None:
            filters["exam_id"] = exam_id
        return await self.count(school_id=school_id, filters=filters)

    async def publish_batch(
        self,
        school_id: int,
        class_id: int,
        exam_id: int,
        published_by: UUID,
    ) -> int:
        """Publish all unpublished reports for a class + exam."""
        stmt = (
            update(StudentReportCard)
            .where(
                StudentReportCard.school_id == school_id,
                StudentReportCard.class_id == class_id,
                StudentReportCard.exam_id == exam_id,
                StudentReportCard.is_published == False,  # noqa: E712
            )
            .values(
                is_published=True,
                published_at=func.now(),
                published_by=published_by,
            )
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount

    async def compute_class_ranks(
        self, school_id: int, class_id: int, exam_id: int,
    ) -> int:
        """Assign rank_in_class based on percentage DESC."""
        from sqlalchemy import text

        sql = text("""
            UPDATE student_report_cards r
            SET rank_in_class = sub.rnk
            FROM (
                SELECT id,
                       RANK() OVER (
                           ORDER BY percentage DESC NULLS LAST
                       ) AS rnk
                FROM student_report_cards
                WHERE school_id = :school_id
                  AND class_id = :class_id
                  AND exam_id = :exam_id
            ) sub
            WHERE r.id = sub.id
              AND r.school_id = :school_id
              AND r.class_id = :class_id
              AND r.exam_id = :exam_id
        """)
        result = await self.session.execute(
            sql,
            {"school_id": school_id, "class_id": class_id, "exam_id": exam_id},
        )
        await self.session.flush()
        return result.rowcount