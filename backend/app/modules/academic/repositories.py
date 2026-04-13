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

from sqlalchemy import func, select, update, and_, exists
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlalchemy.dialects.postgresql import array
from sqlalchemy import case as sa_case

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.db.base_repository import BaseRepository
from app.modules.academic.models import (
    Class,
    ClassAssessmentConfig,
    ClassPeriod,
    ClassSubject,
    Stream,
    StreamSubject,
    Subject,
    SubjectExamComponent,
    ExamSubjectScope,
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
    FoundationalSkillEntry,
    AssessmentPlanAssignment,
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

    async def list_by_ids(
        self,
        school_id: int,
        subject_ids: list[int],
    ) -> list[Subject]:
        """Fetch multiple subjects by id in a single query (tenant-scoped)."""
        if not subject_ids:
            return []
        stmt = (
            select(Subject)
            .where(
                Subject.school_id == school_id,
                Subject.subject_id.in_(subject_ids),
            )
            .order_by(Subject.subject_name.asc(), Subject.subject_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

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

    async def list_class_subjects_for_subject(
        self,
        subject_id: int,
        school_id: int,
    ) -> list[ClassSubject]:
        """
        Return ClassSubject mappings for classes that teach this subject.

        The service layer is responsible for joining with Class/Teacher/Profile
        to build any response shapes.

        Args:
            subject_id: Target subject.
            school_id: Tenant isolation key (verified via Class join).

        Returns:
            List of :class:`ClassSubject` instances.
        """
        stmt = (
            select(ClassSubject)
            .join(Class, ClassSubject.class_id == Class.class_id)
            .where(
                ClassSubject.subject_id == subject_id,
                Class.school_id == school_id,
            )
            .order_by(ClassSubject.class_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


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
    ) -> list[Student]:
        """
        List active students enrolled in a class.

        Returns Student ORM instances.  The service layer is responsible
        for any response shaping (name concatenation, etc.).

        Args:
            class_id: Target class.
            school_id: Tenant isolation key.
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            List of :class:`Student` instances.
        """
        stmt = (
            select(Student)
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
        return list(result.scalars().all())

    async def get_class_with_teacher(
        self, class_id: int, school_id: int,
    ) -> Class | None:
        """
        Get a class by ID with its teacher relationship eager-loaded.

        The service layer is responsible for assembling any summary
        (student counts, subject counts, etc.) from separate queries.

        Args:
            class_id: Class primary key.
            school_id: Tenant isolation key.

        Returns:
            :class:`Class` or ``None``.
        """
        return await self.get(class_id, school_id=school_id)

    async def count_students_in_class(
        self, class_id: int, school_id: int,
    ) -> int:
        """
        Count active students enrolled in a class.

        Args:
            class_id: Target class.
            school_id: Tenant isolation key.

        Returns:
            Number of active students.
        """
        stmt = (
            select(func.count(Student.student_id))
            .where(
                Student.current_class_id == class_id,
                Student.school_id == school_id,
                Student.is_active == True,  # noqa: E712
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()


# ======================================================================
# 5. ClassSubjectRepository
# ======================================================================


class ClassSubjectRepository(BaseRepository[ClassSubject]):
    """
    Data-access layer for :class:`ClassSubject` (class ↔ subject mapping).

    Tenant isolation is inherited through the class FK.
    Pass ``school_id`` on queries for explicit DB-level scoping (join Class / Subject).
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
        self, class_subject_id: int, *, school_id: int | None = None,
    ) -> ClassSubject | None:
        """
        Get a class-subject mapping by ID.

        Args:
            class_subject_id: Primary key.
            school_id: When set, restricts via Class and Subject ``school_id``.

        Returns:
            :class:`ClassSubject` or ``None``.
        """
        if school_id is None:
            return await self.get(class_subject_id)
        stmt = (
            select(ClassSubject)
            .join(Class, ClassSubject.class_id == Class.class_id)
            .join(Subject, ClassSubject.subject_id == Subject.subject_id)
            .where(
                ClassSubject.id == class_subject_id,
                Class.school_id == school_id,
                Subject.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_class(
        self, class_id: int, *, school_id: int | None = None,
    ) -> list[ClassSubject]:
        """
        List all subjects assigned to a class.

        Args:
            class_id: Target class.
            school_id: When set, enforces ``Class.school_id`` at the DB level.

        Returns:
            List of :class:`ClassSubject` instances.
        """
        if school_id is None:
            stmt = (
                select(ClassSubject)
                .where(ClassSubject.class_id == class_id)
                .order_by(ClassSubject.subject_id)
            )
        else:
            stmt = (
                select(ClassSubject)
                .join(Class, ClassSubject.class_id == Class.class_id)
                .where(
                    ClassSubject.class_id == class_id,
                    Class.school_id == school_id,
                )
                .order_by(ClassSubject.subject_id)
            )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_classes(
        self,
        class_ids: list[int],
        *,
        school_id: int | None = None,
    ) -> list[ClassSubject]:
        """
        List subjects assigned to a set of classes.

        Args:
            class_ids: Target classes.
            school_id: When set, enforces ``Class.school_id`` at the DB level.

        Returns:
            List of :class:`ClassSubject` instances.
        """
        if not class_ids:
            return []
        if school_id is None:
            stmt = (
                select(ClassSubject)
                .where(ClassSubject.class_id.in_(class_ids))
                .order_by(ClassSubject.class_id, ClassSubject.subject_id)
            )
        else:
            stmt = (
                select(ClassSubject)
                .join(Class, ClassSubject.class_id == Class.class_id)
                .where(
                    ClassSubject.class_id.in_(class_ids),
                    Class.school_id == school_id,
                )
                .order_by(ClassSubject.class_id, ClassSubject.subject_id)
            )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_subject(
        self, subject_id: int, *, school_id: int | None = None,
    ) -> list[ClassSubject]:
        """
        List all classes that teach a given subject.

        Args:
            subject_id: Target subject.
            school_id: When set, enforces ``Subject.school_id`` at the DB level.

        Returns:
            List of :class:`ClassSubject` instances.
        """
        if school_id is None:
            stmt = (
                select(ClassSubject)
                .where(ClassSubject.subject_id == subject_id)
                .order_by(ClassSubject.class_id)
            )
        else:
            stmt = (
                select(ClassSubject)
                .join(Subject, ClassSubject.subject_id == Subject.subject_id)
                .where(
                    ClassSubject.subject_id == subject_id,
                    Subject.school_id == school_id,
                )
                .order_by(ClassSubject.class_id)
            )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_teacher(
        self, teacher_id: int, *, school_id: int | None = None,
    ) -> list[ClassSubject]:
        """
        List all class-subject assignments for a teacher.

        Args:
            teacher_id: Target teacher.

        Returns:
            List of :class:`ClassSubject` instances.
        """
        if school_id is None:
            stmt = (
                select(ClassSubject)
                .where(ClassSubject.primary_teacher_id == teacher_id)
                .order_by(ClassSubject.class_id)
            )
        else:
            stmt = (
                select(ClassSubject)
                .join(Class, ClassSubject.class_id == Class.class_id)
                .where(
                    ClassSubject.primary_teacher_id == teacher_id,
                    Class.school_id == school_id,
                )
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
        self, class_id: int, subject_id: int, *, school_id: int | None = None,
    ) -> bool:
        """Check whether a class-subject mapping exists."""
        if school_id is None:
            stmt = (
                select(func.count())
                .select_from(ClassSubject)
                .where(
                    ClassSubject.class_id == class_id,
                    ClassSubject.subject_id == subject_id,
                )
            )
        else:
            stmt = (
                select(func.count())
                .select_from(ClassSubject)
                .join(Class, ClassSubject.class_id == Class.class_id)
                .join(Subject, ClassSubject.subject_id == Subject.subject_id)
                .where(
                    ClassSubject.class_id == class_id,
                    ClassSubject.subject_id == subject_id,
                    Class.school_id == school_id,
                    Subject.school_id == school_id,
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

    async def count_by_status(
        self,
        curriculum_id: int,
        school_id: int,
        class_id: int,
        status: str,
    ) -> int:
        """
        Count coverage records for a given status in a class's curriculum.

        The service layer is responsible for aggregating counts across
        multiple statuses to build a summary dict.

        Args:
            curriculum_id: Target curriculum.
            school_id: Tenant isolation key.
            class_id: Target class.
            status: Coverage status to count.

        Returns:
            Number of matching records.
        """
        stmt = (
            select(func.count())
            .select_from(SyllabusCoverage)
            .where(
                SyllabusCoverage.school_id == school_id,
                SyllabusCoverage.curriculum_id == curriculum_id,
                SyllabusCoverage.class_id == class_id,
                SyllabusCoverage.status == status,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()
    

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

    async def get_exam_by_name_and_year(
        self,
        school_id: int,
        academic_year_id: int,
        exam_name: str,
    ) -> Exam | None:
        stmt = (
            select(Exam)
            .where(
                Exam.school_id == school_id,
                Exam.academic_year_id == academic_year_id,
                Exam.exam_name == exam_name,
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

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

    async def count_exams_by_status(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        is_active: bool | None = None,
        is_published: bool | None = None,
    ) -> int:
        """
        Count exams matching the given status filters.

        The service layer combines multiple calls to build KPI data:
        - total: ``count_exams_by_status(...)``
        - draft: ``count_exams_by_status(..., is_active=True, is_published=False)``
        - published: ``count_exams_by_status(..., is_active=True, is_published=True)``
        - completed: ``count_exams_by_status(..., is_active=False)``

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.
            is_active: Optional active status filter.
            is_published: Optional published status filter.

        Returns:
            Number of matching exams.
        """
        filters: dict[str, Any] = {"academic_year_id": academic_year_id}
        if is_active is not None:
            filters["is_active"] = is_active
        if is_published is not None:
            filters["is_published"] = is_published
        return await self.count(school_id=school_id, filters=filters)


# ======================================================================
# 13. ExamClassMappingRepository
# ======================================================================


class ExamClassMappingRepository(BaseRepository[ExamClassMapping]):
    """
    Data-access layer for :class:`ExamClassMapping` (exam ↔ class link).

    Composite unique on ``(exam_id, class_id)``.
    No direct ``school_id`` column; pass ``school_id`` on queries to join
    :class:`Exam` / :class:`Class` and enforce tenant scope at the DB level.
    """

    model = ExamClassMapping
    pk_field = "id"
    school_id_field = None          # No direct school_id column
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_mapping(
        self, mapping_id: int, *, school_id: int | None = None,
    ) -> ExamClassMapping | None:
        if school_id is None:
            return await self.get(mapping_id)
        stmt = (
            select(ExamClassMapping)
            .join(Exam, ExamClassMapping.exam_id == Exam.id)
            .where(
                ExamClassMapping.id == mapping_id,
                Exam.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_exam_class(
        self, exam_id: int, class_id: int, *, school_id: int | None = None,
    ) -> ExamClassMapping | None:
        if school_id is None:
            stmt = select(ExamClassMapping).where(
                ExamClassMapping.exam_id == exam_id,
                ExamClassMapping.class_id == class_id,
            )
        else:
            stmt = (
                select(ExamClassMapping)
                .join(Exam, ExamClassMapping.exam_id == Exam.id)
                .where(
                    ExamClassMapping.exam_id == exam_id,
                    ExamClassMapping.class_id == class_id,
                    Exam.school_id == school_id,
                )
            )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_exam(
        self, exam_id: int, *, school_id: int | None = None,
    ) -> list[ExamClassMapping]:
        stmt = select(ExamClassMapping).where(ExamClassMapping.exam_id == exam_id)
        if school_id is not None:
            stmt = stmt.join(Exam, ExamClassMapping.exam_id == Exam.id).where(
                Exam.school_id == school_id,
            )
        stmt = stmt.order_by(ExamClassMapping.class_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_class(
        self,
        class_id: int,
        *,
        is_active: bool | None = None,
        school_id: int | None = None,
    ) -> list[ExamClassMapping]:
        stmt = select(ExamClassMapping).where(ExamClassMapping.class_id == class_id)
        if school_id is not None:
            stmt = stmt.join(Class, ExamClassMapping.class_id == Class.class_id).where(
                Class.school_id == school_id,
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
        self, exam_id: int, class_id: int, *, school_id: int | None = None,
    ) -> bool:
        from sqlalchemy import delete as sa_delete

        stmt = (
            sa_delete(ExamClassMapping)
            .where(
                ExamClassMapping.exam_id == exam_id,
                ExamClassMapping.class_id == class_id,
            )
        )
        if school_id is not None:
            stmt = stmt.where(
                exists(
                    select(Exam.id).where(
                        Exam.id == exam_id,
                        Exam.school_id == school_id,
                    ),
                ),
            )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    async def exists_mapping(
        self, exam_id: int, class_id: int, *, school_id: int | None = None,
    ) -> bool:
        stmt = (
            select(func.count())
            .select_from(ExamClassMapping)
            .where(
                ExamClassMapping.exam_id == exam_id,
                ExamClassMapping.class_id == class_id,
            )
        )
        if school_id is not None:
            stmt = stmt.join(Exam, ExamClassMapping.exam_id == Exam.id).where(
                Exam.school_id == school_id,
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

    This system supports multiple rows per subject via ``component_id``
    (theory/practical, lab, internals, etc.). Rows with ``component_id``
    NULL may represent configured aggregate/total lines where applicable.

    Returns raw rows only — no aggregation. The service layer must compute
    derived totals, percentages, and grades.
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
        """
        Legacy lookup without ``component_id``.

        If multiple rows exist for the same student/exam/subject (component
        breakdown), this may raise ``MultipleResultsFound``. Prefer
        :meth:`get_by_student_exam_subject_component` or
        :meth:`list_by_student_exam_subject_components`.
        """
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
        """
        All mark rows for a student in a specific exam (report card paths).

        Raw rows only — no aggregation. May include multiple rows per
        subject when ``component_id`` is used. Eager-loads ``exam`` and
        ``component`` for stable list rendering without N+1 access.
        """
        stmt = (
            select(Mark)
            .options(
                selectinload(Mark.exam),
                selectinload(Mark.component),
            )
            .where(
                Mark.school_id == school_id,
                Mark.student_id == student_id,
                Mark.exam_id == exam_id,
            )
            .order_by(Mark.subject_id, Mark.component_id.asc().nulls_last())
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
        """
        All mark rows for a subject in a specific exam (mark entry / sheets).

        Supports multiple component rows per student/subject. Eager-loads
        ``exam`` and ``component`` to avoid N+1 when traversing results.
        """
        stmt = (
            select(Mark)
            .options(
                selectinload(Mark.exam),
                selectinload(Mark.component),
            )
            .where(
                Mark.school_id == school_id,
                Mark.exam_id == exam_id,
                Mark.subject_id == subject_id,
            )
            .order_by(Mark.student_id, Mark.component_id.asc().nulls_last())
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_student_exam_subject_components(
        self,
        student_id: int,
        exam_id: int,
        subject_id: int,
        school_id: int,
    ) -> list[Mark]:
        """
        All mark rows for one student + exam + subject (component breakdown).

        Returns raw rows only — typically one row per ``component_id`` plus
        optional aggregate row(s). Service layer aggregates as needed.
        """
        stmt = (
            select(Mark)
            .options(
                selectinload(Mark.exam),
                selectinload(Mark.component),
            )
            .where(
                Mark.school_id == school_id,
                Mark.student_id == student_id,
                Mark.exam_id == exam_id,
                Mark.subject_id == subject_id,
            )
            .order_by(Mark.component_id.asc().nulls_last())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_exam_subject_components(
        self,
        school_id: int,
        exam_id: int,
        subject_id: int,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Mark]:
        """
        All mark rows for an exam + subject across students (component-aware).

        Same data shape as :meth:`list_by_exam_subject`; named for callers
        that explicitly expect multiple rows per student/subject via components.
        """
        return await self.list_by_exam_subject(
            school_id,
            exam_id,
            subject_id,
            offset=offset,
            limit=limit,
        )

    async def get_by_student_exam_subject_component(
        self,
        student_id: int,
        exam_id: int,
        subject_id: int,
        school_id: int,
        *,
        component_id: int | None = None,
    ) -> Mark | None:
        """
        Single row for student + exam + subject + component (or aggregate row).

        Use ``component_id=None`` to match rows where ``component_id`` IS NULL.
        Returns raw data only — no derived values.
        """
        stmt = (
            select(Mark)
            .options(
                selectinload(Mark.exam),
                selectinload(Mark.component),
            )
            .where(
                Mark.school_id == school_id,
                Mark.student_id == student_id,
                Mark.exam_id == exam_id,
                Mark.subject_id == subject_id,
            )
        )
        if component_id is None:
            stmt = stmt.where(Mark.component_id.is_(None))
        else:
            stmt = stmt.where(Mark.component_id == component_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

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

    # ------------------------------------------------------------------
    # Pure data-access: bulk operations
    # ------------------------------------------------------------------

    async def bulk_create_marks(
        self,
        school_id: int,
        marks_data: list[dict[str, Any]],
    ) -> list[Mark]:
        """
        Create multiple marks in a single flush.

        The service layer is responsible for deciding whether to create
        or update (upsert logic).  This method only handles inserts.

        Args:
            school_id: Owning school.
            marks_data: List of column → value dicts.

        Returns:
            List of newly created :class:`Mark` instances.
        """
        for entry in marks_data:
            entry["school_id"] = school_id
        return await self.bulk_create(marks_data, resource_type="Mark")

    async def bulk_update_marks(
        self,
        school_id: int,
        updates: list[dict[str, Any]],
    ) -> list[Mark]:
        """
        Update multiple marks identified by their primary key.

        Each dict must contain the ``id`` field (primary key).
        All other keys are treated as column updates.

        Args:
            school_id: Tenant isolation key.
            updates: List of ``{id: …, col: new_value, …}`` dicts.

        Returns:
            List of updated :class:`Mark` instances.
        """
        return await self.bulk_update(updates, school_id=school_id)

    async def count_marks(
        self,
        school_id: int,
        *,
        exam_id: int | None = None,
        subject_id: int | None = None,
    ) -> int:
        """
        Count marks matching optional filters.

        Args:
            school_id: Tenant isolation key.
            exam_id: Optional exam filter.
            subject_id: Optional subject filter.

        Returns:
            Number of matching marks.
        """
        filters: dict[str, Any] = {}
        if exam_id is not None:
            filters["exam_id"] = exam_id
        if subject_id is not None:
            filters["subject_id"] = subject_id
        return await self.count(school_id=school_id, filters=filters)

    # ------------------------------------------------------------------
    # Pure data-access: entry status counts
    # ------------------------------------------------------------------

    async def count_entered_students(
        self,
        exam_id: int,
        class_id: int,
        school_id: int,
    ) -> int:
        """
        Count distinct students who have marks entered for an exam + class.

        The service layer is responsible for comparing this with the
        expected count (from ClassRepository) to compute completion %.

        Args:
            exam_id: Target exam.
            class_id: Target class.
            school_id: Tenant isolation key.

        Returns:
            Number of distinct students with marks entered.
        """
        stmt = (
            select(func.count(func.distinct(Mark.student_id)))
            .join(Student, Mark.student_id == Student.student_id)
            .where(
                Mark.exam_id == exam_id,
                Mark.school_id == school_id,
                Student.school_id == school_id,
                Student.current_class_id == class_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def count_marks_by_exam_subject(
        self,
        school_id: int,
        exam_id: int,
        subject_id: int,
        *,
        is_absent: bool | None = None,
    ) -> int:
        """
        Count marks for a given exam + subject with optional absent filter.

        The service layer can combine calls (absent=True, absent=False)
        to build statistics.

        Args:
            school_id: Tenant isolation key.
            exam_id: Target exam.
            subject_id: Target subject.
            is_absent: Optional filter for absent status.

        Returns:
            Number of matching marks.
        """
        stmt = (
            select(func.count())
            .select_from(Mark)
            .where(
                Mark.school_id == school_id,
                Mark.exam_id == exam_id,
                Mark.subject_id == subject_id,
            )
        )
        if is_absent is not None:
            stmt = stmt.where(Mark.is_absent == is_absent)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def list_by_exam_class(
        self,
        school_id: int,
        exam_id: int,
        class_id: int,
        *,
        subject_id: int | None = None,
        offset: int = 0,
        limit: int = 500,
    ) -> list[Mark]:
        """
        List marks for students in a class for a given exam.

        Useful for marks entry views and report card generation.
        The service layer handles any response shaping.

        Args:
            school_id: Tenant isolation key.
            exam_id: Target exam.
            class_id: Target class (via Student.current_class_id join).
            subject_id: Optional subject filter.
            offset: Rows to skip.
            limit: Maximum rows.

        Returns:
            List of :class:`Mark` instances.
        """
        stmt = (
            select(Mark)
            .options(
                selectinload(Mark.exam),
                selectinload(Mark.component),
            )
            .join(Student, Mark.student_id == Student.student_id)
            .where(
                Mark.school_id == school_id,
                Mark.exam_id == exam_id,
                Student.school_id == school_id,
                Student.current_class_id == class_id,
            )
        )
        if subject_id is not None:
            stmt = stmt.where(Mark.subject_id == subject_id)
        stmt = stmt.order_by(Mark.student_id, Mark.subject_id, Mark.component_id.asc().nulls_last())
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_student_across_exams(
        self,
        school_id: int,
        student_id: int,
        *,
        subject_id: int | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> list[Mark]:
        """
        List all marks for a student across exams (progression data).

        Args:
            school_id: Tenant isolation key.
            student_id: Target student.
            subject_id: Optional subject filter.
            offset: Rows to skip.
            limit: Maximum rows.

        Returns:
            List of :class:`Mark` instances ordered by exam_id.
        """
        stmt = (
            select(Mark)
            .options(
                selectinload(Mark.exam),
                selectinload(Mark.component),
            )
            .where(
                Mark.school_id == school_id,
                Mark.student_id == student_id,
            )
        )
        if subject_id is not None:
            stmt = stmt.where(Mark.subject_id == subject_id)
        stmt = stmt.order_by(Mark.exam_id, Mark.subject_id, Mark.component_id.asc().nulls_last())
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def bulk_upsert_marks(
        self,
        school_id: int,
        marks_data: list[dict[str, Any]],
    ) -> list[int]:
        """
        Insert or update marks for (student, exam, subject, component_id).

        Returns primary keys of affected rows in input order.
        """
        if not marks_data:
            return []
        from decimal import Decimal

        exam_ids = {int(e["exam_id"]) for e in marks_data}
        student_ids = {int(e["student_id"]) for e in marks_data}
        stmt = (
            select(Mark)
            .where(
                Mark.school_id == school_id,
                Mark.exam_id.in_(exam_ids),
                Mark.student_id.in_(student_ids),
            )
        )
        result = await self.session.execute(stmt)
        existing = list(result.scalars().all())
        index: dict[tuple[int, int, int, int | None], Mark] = {}
        for m in existing:
            index[(m.student_id, m.exam_id, m.subject_id, m.component_id)] = m

        affected: list[int] = []
        for entry in marks_data:
            sid = int(entry["student_id"])
            eid = int(entry["exam_id"])
            subj = int(entry["subject_id"])
            comp = entry.get("component_id")
            key = (sid, eid, subj, comp)
            em_raw = entry.get("entry_mode", "bulk_upload")
            em_str = str(getattr(em_raw, "value", em_raw))
            payload = {
                "marks_obtained": entry.get("marks_obtained"),
                "max_marks": entry.get("max_marks", Decimal("100")),
                "is_absent": entry.get("is_absent", False),
                "entry_mode": em_str,
            }
            row = index.get(key)
            if row is not None:
                updated = await self.update_mark(
                    row.id,
                    school_id,
                    payload,
                )
                if updated is not None:
                    affected.append(updated.id)
            else:
                created = await self.create_mark(
                    school_id,
                    {
                        "student_id": sid,
                        "exam_id": eid,
                        "subject_id": subj,
                        "component_id": comp,
                        **payload,
                    },
                )
                affected.append(created.id)
                index[key] = created
        await self.session.flush()
        return affected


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
    No direct ``school_id``; pass ``school_id`` to join :class:`ObjectiveExam`
    for explicit tenant scoping.
    """

    model = ObjectiveExamQuestion
    pk_field = "id"
    school_id_field = None
    supports_soft_delete = False
    default_order_field = "question_order"
    default_order_desc = False

    async def get_link(
        self, link_id: int, *, school_id: int | None = None,
    ) -> ObjectiveExamQuestion | None:
        if school_id is None:
            return await self.get(link_id)
        stmt = (
            select(ObjectiveExamQuestion)
            .join(
                ObjectiveExam,
                ObjectiveExamQuestion.exam_id == ObjectiveExam.exam_id,
            )
            .where(
                ObjectiveExamQuestion.id == link_id,
                ObjectiveExam.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_exam_question(
        self, exam_id: int, question_id: int, *, school_id: int | None = None,
    ) -> ObjectiveExamQuestion | None:
        if school_id is None:
            stmt = select(ObjectiveExamQuestion).where(
                ObjectiveExamQuestion.exam_id == exam_id,
                ObjectiveExamQuestion.question_id == question_id,
            )
        else:
            stmt = (
                select(ObjectiveExamQuestion)
                .join(
                    ObjectiveExam,
                    ObjectiveExamQuestion.exam_id == ObjectiveExam.exam_id,
                )
                .where(
                    ObjectiveExamQuestion.exam_id == exam_id,
                    ObjectiveExamQuestion.question_id == question_id,
                    ObjectiveExam.school_id == school_id,
                )
            )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_exam(
        self,
        exam_id: int,
        *,
        school_id: int | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> list[ObjectiveExamQuestion]:
        if school_id is None:
            stmt = select(ObjectiveExamQuestion).where(
                ObjectiveExamQuestion.exam_id == exam_id,
            )
        else:
            stmt = (
                select(ObjectiveExamQuestion)
                .join(
                    ObjectiveExam,
                    ObjectiveExamQuestion.exam_id == ObjectiveExam.exam_id,
                )
                .where(
                    ObjectiveExamQuestion.exam_id == exam_id,
                    ObjectiveExam.school_id == school_id,
                )
            )
        stmt = stmt.order_by(
            ObjectiveExamQuestion.question_order.asc().nulls_last(),
            ObjectiveExamQuestion.id,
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

    async def count_attempted(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> int:
        """
        Count answers where a selection was made (non-null option).

        Args:
            school_id: Tenant isolation key.
            student_id: Target student.
            exam_id: Target exam.

        Returns:
            Number of attempted answers.
        """
        stmt = (
            select(func.count())
            .select_from(StudentObjectiveAnswer)
            .where(
                StudentObjectiveAnswer.school_id == school_id,
                StudentObjectiveAnswer.student_id == student_id,
                StudentObjectiveAnswer.exam_id == exam_id,
                StudentObjectiveAnswer.selected_option_id.isnot(None),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def count_correct(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> int:
        """
        Count correct answers for a student in an exam.

        Args:
            school_id: Tenant isolation key.
            student_id: Target student.
            exam_id: Target exam.

        Returns:
            Number of correct answers.
        """
        stmt = (
            select(func.count())
            .select_from(StudentObjectiveAnswer)
            .where(
                StudentObjectiveAnswer.school_id == school_id,
                StudentObjectiveAnswer.student_id == student_id,
                StudentObjectiveAnswer.exam_id == exam_id,
                StudentObjectiveAnswer.is_correct == True,  # noqa: E712
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()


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

    async def count_by_proficiency_level(
        self,
        school_id: int,
        baseline_id: int,
        proficiency_level: str,
    ) -> int:
        """
        Count scores at a specific proficiency level for a baseline.

        The service layer calls this per-level to build distribution.

        Args:
            school_id: Tenant isolation key.
            baseline_id: Target baseline assessment.
            proficiency_level: e.g. 'below', 'basic', 'proficient', 'advanced'.

        Returns:
            Number of matching scores.
        """
        stmt = (
            select(func.count())
            .select_from(BaselineAssessmentScore)
            .where(
                BaselineAssessmentScore.school_id == school_id,
                BaselineAssessmentScore.baseline_id == baseline_id,
                BaselineAssessmentScore.proficiency_level == proficiency_level,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()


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


# ======================================================================
# 18. ClassAssessmentConfigRepository
# ======================================================================


class ClassAssessmentConfigRepository(BaseRepository[ClassAssessmentConfig]):
    """
    Data-access layer for :class:`ClassAssessmentConfig`.

    Provides clean DB access for assessment configuration resolution.
    Configs exist at multiple specificity levels:

    - **Global** — ``class_id``, ``subject_id``, ``exam_type_id`` are all NULL
    - **Class-level** — ``class_id`` is set
    - **Subject-level** — ``subject_id`` is set
    - **Exam-type-level** — ``exam_type_id`` is set

    The service layer is responsible for deciding which config wins
    (priority-based resolution).  This repository only fetches.
    """

    model = ClassAssessmentConfig
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "priority"
    default_order_desc = True  # Higher priority first

    # ------------------------------------------------------------------
    # Single-record lookups
    # ------------------------------------------------------------------

    async def get_config(
        self, config_id: int, school_id: int,
    ) -> ClassAssessmentConfig | None:
        """
        Get a config by primary key within a school.

        Args:
            config_id: Config primary key.
            school_id: Tenant isolation key.

        Returns:
            :class:`ClassAssessmentConfig` or ``None``.
        """
        return await self.get(config_id, school_id=school_id)

    # ------------------------------------------------------------------
    # Hierarchy-aware queries (service resolves priority)
    # ------------------------------------------------------------------

    async def get_configs_for_grade(
        self,
        school_id: int,
        academic_year_id: int,
        grade_level: int,
    ) -> list[ClassAssessmentConfig]:
        """
        Fetch all configs whose grade range contains the given grade level.

        This returns ALL matching configs (global + class-level + subject-level)
        sorted by priority descending.  The service layer picks the winner.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.
            grade_level: The specific grade level (-2 to 12).

        Returns:
            List of matching configs, highest priority first.
        """
        stmt = (
            self._base_query()
            .where(
                ClassAssessmentConfig.school_id == school_id,
                ClassAssessmentConfig.academic_year_id == academic_year_id,
                ClassAssessmentConfig.grade_level_min <= grade_level,
                ClassAssessmentConfig.grade_level_max >= grade_level,
                ClassAssessmentConfig.is_active.is_(True),
            )
            .order_by(ClassAssessmentConfig.priority.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_global_configs(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> list[ClassAssessmentConfig]:
        """
        Fetch global-scope configs (no class, subject, or exam_type binding).

        These are the broadest configs, typically one per grade-range
        (e.g. "Pre-Primary", "Primary", "Middle School").

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.

        Returns:
            List of global configs, ordered by grade_level_min ascending.
        """
        stmt = (
            self._base_query()
            .where(
                ClassAssessmentConfig.school_id == school_id,
                ClassAssessmentConfig.academic_year_id == academic_year_id,
                ClassAssessmentConfig.class_id.is_(None),
                ClassAssessmentConfig.subject_id.is_(None),
                ClassAssessmentConfig.exam_type_id.is_(None),
                ClassAssessmentConfig.is_active.is_(True),
            )
            .order_by(ClassAssessmentConfig.grade_level_min.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_configs_by_class(
        self,
        school_id: int,
        academic_year_id: int,
        class_id: int,
    ) -> list[ClassAssessmentConfig]:
        """
        Fetch configs scoped to a specific class.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.
            class_id: Target class.

        Returns:
            List of class-level configs, highest priority first.
        """
        stmt = (
            self._base_query()
            .where(
                ClassAssessmentConfig.school_id == school_id,
                ClassAssessmentConfig.academic_year_id == academic_year_id,
                ClassAssessmentConfig.class_id == class_id,
                ClassAssessmentConfig.is_active.is_(True),
            )
            .order_by(ClassAssessmentConfig.priority.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_configs_by_subject(
        self,
        school_id: int,
        academic_year_id: int,
        subject_id: int,
    ) -> list[ClassAssessmentConfig]:
        """
        Fetch configs scoped to a specific subject.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.
            subject_id: Target subject.

        Returns:
            List of subject-level configs, highest priority first.
        """
        stmt = (
            self._base_query()
            .where(
                ClassAssessmentConfig.school_id == school_id,
                ClassAssessmentConfig.academic_year_id == academic_year_id,
                ClassAssessmentConfig.subject_id == subject_id,
                ClassAssessmentConfig.is_active.is_(True),
            )
            .order_by(ClassAssessmentConfig.priority.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_configs_by_exam_type(
        self,
        school_id: int,
        academic_year_id: int,
        exam_type_id: int,
    ) -> list[ClassAssessmentConfig]:
        """
        Fetch configs scoped to a specific exam type.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.
            exam_type_id: Target exam type.

        Returns:
            List of exam-type-level configs, highest priority first.
        """
        stmt = (
            self._base_query()
            .where(
                ClassAssessmentConfig.school_id == school_id,
                ClassAssessmentConfig.academic_year_id == academic_year_id,
                ClassAssessmentConfig.exam_type_id == exam_type_id,
                ClassAssessmentConfig.is_active.is_(True),
            )
            .order_by(ClassAssessmentConfig.priority.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_config_by_full_scope(
        self,
        school_id: int,
        academic_year_id: int,
        grade_level: int,
        *,
        class_id: int | None = None,
        subject_id: int | None = None,
        exam_type_id: int | None = None,
    ) -> list[ClassAssessmentConfig]:
        """
        Fetch all configs matching the given scope dimensions.

        Returns configs at every specificity level that could apply
        to the given combination.  The service layer resolves which
        config actually takes effect (priority-based hierarchy).

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.
            grade_level: Specific grade level (-2 to 12).
            class_id: Optional class filter.
            subject_id: Optional subject filter.
            exam_type_id: Optional exam type filter.

        Returns:
            List of applicable configs, highest priority first.
        """
        # Base: grade range must contain the grade + active + school + year
        conditions = [
            ClassAssessmentConfig.school_id == school_id,
            ClassAssessmentConfig.academic_year_id == academic_year_id,
            ClassAssessmentConfig.grade_level_min <= grade_level,
            ClassAssessmentConfig.grade_level_max >= grade_level,
            ClassAssessmentConfig.is_active.is_(True),
        ]

        # Build OR conditions: global OR matching class/subject/exam_type
        scope_conditions = [
            # Global configs always match
            and_(
                ClassAssessmentConfig.class_id.is_(None),
                ClassAssessmentConfig.subject_id.is_(None),
                ClassAssessmentConfig.exam_type_id.is_(None),
            ),
        ]
        if class_id is not None:
            scope_conditions.append(
                ClassAssessmentConfig.class_id == class_id,
            )
        if subject_id is not None:
            scope_conditions.append(
                ClassAssessmentConfig.subject_id == subject_id,
            )
        if exam_type_id is not None:
            scope_conditions.append(
                ClassAssessmentConfig.exam_type_id == exam_type_id,
            )

        from sqlalchemy import or_
        conditions.append(or_(*scope_conditions))

        stmt = (
            self._base_query()
            .where(*conditions)
            .order_by(ClassAssessmentConfig.priority.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # List / filter queries
    # ------------------------------------------------------------------

    async def list_configs(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        grading_mode: str | None = None,
        aggregation_strategy: str | None = None,
        is_active: bool | None = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ClassAssessmentConfig]:
        """
        List configs for a school + academic year with optional filters.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.
            grading_mode: Filter by grading mode (MARKS, GRADES, etc.).
            aggregation_strategy: Filter by aggregation strategy (SUM, WEIGHTED, etc.).
            is_active: Active status filter (defaults to True).
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            List of :class:`ClassAssessmentConfig` instances.
        """
        stmt = (
            self._base_query()
            .where(
                ClassAssessmentConfig.school_id == school_id,
                ClassAssessmentConfig.academic_year_id == academic_year_id,
            )
        )

        if grading_mode is not None:
            stmt = stmt.where(ClassAssessmentConfig.grading_mode == grading_mode)
        if aggregation_strategy is not None:
            stmt = stmt.where(
                ClassAssessmentConfig.aggregation_strategy == aggregation_strategy,
            )
        if is_active is not None:
            stmt = stmt.where(ClassAssessmentConfig.is_active == is_active)

        stmt = (
            stmt
            .order_by(
                ClassAssessmentConfig.grade_level_min.asc(),
                ClassAssessmentConfig.priority.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_configs_by_grade_range(
        self,
        school_id: int,
        academic_year_id: int,
        grade_level_min: int,
        grade_level_max: int,
    ) -> list[ClassAssessmentConfig]:
        """
        Fetch configs whose grade range overlaps with the given range.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.
            grade_level_min: Minimum grade level to match.
            grade_level_max: Maximum grade level to match.

        Returns:
            Overlapping configs, ordered by grade_level_min ascending.
        """
        stmt = (
            self._base_query()
            .where(
                ClassAssessmentConfig.school_id == school_id,
                ClassAssessmentConfig.academic_year_id == academic_year_id,
                ClassAssessmentConfig.grade_level_min <= grade_level_max,
                ClassAssessmentConfig.grade_level_max >= grade_level_min,
                ClassAssessmentConfig.is_active.is_(True),
            )
            .order_by(
                ClassAssessmentConfig.grade_level_min.asc(),
                ClassAssessmentConfig.priority.desc(),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Mutations
    # ------------------------------------------------------------------

    async def create_config(
        self, school_id: int, config_data: dict[str, Any],
    ) -> ClassAssessmentConfig:
        """
        Create a new assessment config.

        Args:
            school_id: Owning school.
            config_data: Column values.

        Returns:
            Newly created :class:`ClassAssessmentConfig`.

        Raises:
            DuplicateResourceError: On unique-constraint violation.
        """
        return await self.create(
            {**config_data, "school_id": school_id},
            resource_type="ClassAssessmentConfig",
            conflicting_field="scope (school, year, grade, class, exam_type, subject)",
        )

    async def update_config(
        self, config_id: int, school_id: int, updates: dict[str, Any],
    ) -> ClassAssessmentConfig | None:
        """
        Update an existing assessment config.

        Args:
            config_id: Config to update.
            school_id: Tenant isolation key.
            updates: Column → value mapping.

        Returns:
            Updated :class:`ClassAssessmentConfig`, or ``None`` if not found.
        """
        return await self.update(config_id, updates, school_id=school_id)

    async def delete_config(
        self, config_id: int, school_id: int,
    ) -> bool:
        """
        Hard-delete an assessment config.

        Args:
            config_id: Config to delete.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        return await self.delete(config_id, school_id=school_id, hard=True)

    async def count_configs(
        self,
        school_id: int,
        academic_year_id: int,
        is_active: bool | None = True,
    ) -> int:
        """
        Count configs for a school + academic year.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.
            is_active: Optional active-status filter.

        Returns:
            Number of matching configs.
        """
        filters: dict[str, Any] = {"academic_year_id": academic_year_id}
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.count(school_id=school_id, filters=filters)


# ======================================================================
# 19. SubjectExamComponentRepository
# ======================================================================


class SubjectExamComponentRepository(BaseRepository[SubjectExamComponent]):
    """
    Data-access layer for :class:`SubjectExamComponent`.

    Provides clean DB access for the component-based marks system.
    Components define the sub-parts of a subject evaluation
    (e.g. Theory 80 + Practical 20 for Science).

    Components are scoped by subject, exam type (nullable), and grade range.
    When ``exam_type_id`` is NULL the component applies to ALL exam types
    for that subject (fallback behaviour resolved by the service layer).
    """

    model = SubjectExamComponent
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "display_order"
    default_order_desc = False

    # ------------------------------------------------------------------
    # Single-record lookups
    # ------------------------------------------------------------------

    async def get_component(
        self, component_id: int, school_id: int,
    ) -> SubjectExamComponent | None:
        """
        Get a component by primary key within a school.

        Args:
            component_id: Component primary key.
            school_id: Tenant isolation key.

        Returns:
            :class:`SubjectExamComponent` or ``None``.
        """
        return await self.get(component_id, school_id=school_id)

    # ------------------------------------------------------------------
    # Subject + Exam Type queries
    # ------------------------------------------------------------------

    async def get_components_by_subject_and_exam_type(
        self,
        school_id: int,
        subject_id: int,
        exam_type_id: int,
        *,
        grade_level: int | None = None,
    ) -> list[SubjectExamComponent]:
        """
        Fetch components for a specific subject + exam type combination.

        This is the primary query for marks entry: "What columns does the
        teacher see when entering marks for Science in FA1?"

        Args:
            school_id: Tenant isolation key.
            subject_id: Target subject.
            exam_type_id: Target exam type.
            grade_level: Optional grade filter — if provided, only returns
                components whose grade range contains this level.

        Returns:
            List of active components ordered by display_order.
        """
        stmt = (
            self._base_query()
            .where(
                SubjectExamComponent.school_id == school_id,
                SubjectExamComponent.subject_id == subject_id,
                SubjectExamComponent.exam_type_id == exam_type_id,
                SubjectExamComponent.is_active.is_(True),
            )
        )

        if grade_level is not None:
            stmt = stmt.where(
                SubjectExamComponent.grade_level_min <= grade_level,
                SubjectExamComponent.grade_level_max >= grade_level,
            )

        stmt = stmt.order_by(SubjectExamComponent.display_order.asc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_components_for_subjects_exam_type(
        self,
        school_id: int,
        subject_ids: list[int],
        exam_type_id: int,
        *,
        grade_level: int | None = None,
    ) -> list[SubjectExamComponent]:
        """Fetch active components for many subjects for a given exam type."""
        if not subject_ids:
            return []
        stmt = (
            self._base_query()
            .where(
                SubjectExamComponent.school_id == school_id,
                SubjectExamComponent.subject_id.in_(subject_ids),
                SubjectExamComponent.exam_type_id == exam_type_id,
                SubjectExamComponent.is_active.is_(True),
            )
        )
        if grade_level is not None:
            stmt = stmt.where(
                SubjectExamComponent.grade_level_min <= grade_level,
                SubjectExamComponent.grade_level_max >= grade_level,
            )
        stmt = stmt.order_by(
            SubjectExamComponent.subject_id.asc(),
            SubjectExamComponent.display_order.asc(),
            SubjectExamComponent.id,
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_default_components_for_subject(
        self,
        school_id: int,
        subject_id: int,
        *,
        grade_level: int | None = None,
    ) -> list[SubjectExamComponent]:
        """
        Fetch components with ``exam_type_id IS NULL`` (subject-level defaults).

        These are fallback components used when no exam-type-specific
        components are defined.  The service layer resolves:
        "use exam-type-specific if available, otherwise use defaults."

        Args:
            school_id: Tenant isolation key.
            subject_id: Target subject.
            grade_level: Optional grade filter.

        Returns:
            List of default components ordered by display_order.
        """
        stmt = (
            self._base_query()
            .where(
                SubjectExamComponent.school_id == school_id,
                SubjectExamComponent.subject_id == subject_id,
                SubjectExamComponent.exam_type_id.is_(None),
                SubjectExamComponent.is_active.is_(True),
            )
        )

        if grade_level is not None:
            stmt = stmt.where(
                SubjectExamComponent.grade_level_min <= grade_level,
                SubjectExamComponent.grade_level_max >= grade_level,
            )

        stmt = stmt.order_by(SubjectExamComponent.display_order.asc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_default_components_for_subjects(
        self,
        school_id: int,
        subject_ids: list[int],
        *,
        grade_level: int | None = None,
    ) -> list[SubjectExamComponent]:
        """Fetch active default components (exam_type_id IS NULL) for many subjects."""
        if not subject_ids:
            return []
        stmt = (
            self._base_query()
            .where(
                SubjectExamComponent.school_id == school_id,
                SubjectExamComponent.subject_id.in_(subject_ids),
                SubjectExamComponent.exam_type_id.is_(None),
                SubjectExamComponent.is_active.is_(True),
            )
        )
        if grade_level is not None:
            stmt = stmt.where(
                SubjectExamComponent.grade_level_min <= grade_level,
                SubjectExamComponent.grade_level_max >= grade_level,
            )
        stmt = stmt.order_by(
            SubjectExamComponent.subject_id.asc(),
            SubjectExamComponent.display_order.asc(),
            SubjectExamComponent.id,
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_components_with_fallback(
        self,
        school_id: int,
        subject_id: int,
        exam_type_id: int,
        *,
        grade_level: int | None = None,
    ) -> list[SubjectExamComponent]:
        """
        Fetch components for subject + exam type, including defaults as fallback.

        Returns both exam-type-specific AND default (exam_type_id IS NULL)
        components in a single query.  The service layer decides which
        set to use based on whether specific components exist.

        Args:
            school_id: Tenant isolation key.
            subject_id: Target subject.
            exam_type_id: Target exam type.
            grade_level: Optional grade filter.

        Returns:
            All applicable components (specific + default) ordered by
            exam_type_id NULLS LAST, then display_order.
        """
        from sqlalchemy import or_

        stmt = (
            self._base_query()
            .where(
                SubjectExamComponent.school_id == school_id,
                SubjectExamComponent.subject_id == subject_id,
                or_(
                    SubjectExamComponent.exam_type_id == exam_type_id,
                    SubjectExamComponent.exam_type_id.is_(None),
                ),
                SubjectExamComponent.is_active.is_(True),
            )
        )

        if grade_level is not None:
            stmt = stmt.where(
                SubjectExamComponent.grade_level_min <= grade_level,
                SubjectExamComponent.grade_level_max >= grade_level,
            )

        stmt = stmt.order_by(
            SubjectExamComponent.exam_type_id.asc().nulls_last(),
            SubjectExamComponent.display_order.asc(),
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Filtered list queries
    # ------------------------------------------------------------------

    async def list_components_by_subject(
        self,
        school_id: int,
        subject_id: int,
        *,
        is_active: bool | None = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[SubjectExamComponent]:
        """
        List all components for a subject across all exam types.

        Args:
            school_id: Tenant isolation key.
            subject_id: Target subject.
            is_active: Active status filter (defaults to True).
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            List of components ordered by exam_type_id, display_order.
        """
        stmt = (
            self._base_query()
            .where(
                SubjectExamComponent.school_id == school_id,
                SubjectExamComponent.subject_id == subject_id,
            )
        )

        if is_active is not None:
            stmt = stmt.where(SubjectExamComponent.is_active == is_active)

        stmt = (
            stmt
            .order_by(
                SubjectExamComponent.exam_type_id.asc().nulls_last(),
                SubjectExamComponent.display_order.asc(),
            )
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_components_by_type(
        self,
        school_id: int,
        component_type: str,
        *,
        subject_id: int | None = None,
        is_active: bool | None = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[SubjectExamComponent]:
        """
        List components filtered by component_type (theory, practical, etc.).

        Args:
            school_id: Tenant isolation key.
            component_type: Component type enum value.
            subject_id: Optional subject filter.
            is_active: Active status filter.
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            List of matching components.
        """
        stmt = (
            self._base_query()
            .where(
                SubjectExamComponent.school_id == school_id,
                SubjectExamComponent.component_type == component_type,
            )
        )

        if subject_id is not None:
            stmt = stmt.where(SubjectExamComponent.subject_id == subject_id)
        if is_active is not None:
            stmt = stmt.where(SubjectExamComponent.is_active == is_active)

        stmt = (
            stmt
            .order_by(SubjectExamComponent.display_order.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_components_by_calculation_type(
        self,
        school_id: int,
        calculation_type: str,
        *,
        subject_id: int | None = None,
        is_active: bool | None = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[SubjectExamComponent]:
        """
        List components filtered by calculation_type / aggregation strategy.

        Args:
            school_id: Tenant isolation key.
            calculation_type: Aggregation strategy enum value (SUM, WEIGHTED, etc.).
            subject_id: Optional subject filter.
            is_active: Active status filter.
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            List of matching components.
        """
        stmt = (
            self._base_query()
            .where(
                SubjectExamComponent.school_id == school_id,
                SubjectExamComponent.calculation_type == calculation_type,
            )
        )

        if subject_id is not None:
            stmt = stmt.where(SubjectExamComponent.subject_id == subject_id)
        if is_active is not None:
            stmt = stmt.where(SubjectExamComponent.is_active == is_active)

        stmt = (
            stmt
            .order_by(SubjectExamComponent.display_order.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_components_by_grade_range(
        self,
        school_id: int,
        grade_level_min: int,
        grade_level_max: int,
        *,
        subject_id: int | None = None,
        exam_type_id: int | None = None,
    ) -> list[SubjectExamComponent]:
        """
        Fetch components whose grade range overlaps the given range.

        Args:
            school_id: Tenant isolation key.
            grade_level_min: Low bound of grade range to match.
            grade_level_max: High bound of grade range to match.
            subject_id: Optional subject filter.
            exam_type_id: Optional exam type filter.

        Returns:
            Overlapping components ordered by display_order.
        """
        stmt = (
            self._base_query()
            .where(
                SubjectExamComponent.school_id == school_id,
                SubjectExamComponent.grade_level_min <= grade_level_max,
                SubjectExamComponent.grade_level_max >= grade_level_min,
                SubjectExamComponent.is_active.is_(True),
            )
        )

        if subject_id is not None:
            stmt = stmt.where(SubjectExamComponent.subject_id == subject_id)
        if exam_type_id is not None:
            stmt = stmt.where(SubjectExamComponent.exam_type_id == exam_type_id)

        stmt = stmt.order_by(SubjectExamComponent.display_order.asc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Mutations
    # ------------------------------------------------------------------

    async def create_component(
        self, school_id: int, component_data: dict[str, Any],
    ) -> SubjectExamComponent:
        """
        Create a new subject exam component.

        Args:
            school_id: Owning school.
            component_data: Column values.

        Returns:
            Newly created :class:`SubjectExamComponent`.

        Raises:
            DuplicateResourceError: On unique-constraint violation.
        """
        return await self.create(
            {**component_data, "school_id": school_id},
            resource_type="SubjectExamComponent",
            conflicting_field="(subject, exam_type, grade_range, component_name)",
        )

    async def update_component(
        self, component_id: int, school_id: int, updates: dict[str, Any],
    ) -> SubjectExamComponent | None:
        """
        Update an existing component.

        Args:
            component_id: Component to update.
            school_id: Tenant isolation key.
            updates: Column → value mapping.

        Returns:
            Updated :class:`SubjectExamComponent`, or ``None`` if not found.
        """
        return await self.update(component_id, updates, school_id=school_id)

    async def delete_component(
        self, component_id: int, school_id: int,
    ) -> bool:
        """
        Hard-delete a component.

        Args:
            component_id: Component to delete.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        return await self.delete(component_id, school_id=school_id, hard=True)

    async def bulk_create_components(
        self, school_id: int, components_data: list[dict[str, Any]],
    ) -> list[SubjectExamComponent]:
        """
        Create multiple components in a single flush.

        Args:
            school_id: Owning school.
            components_data: List of column → value dicts.

        Returns:
            List of newly created :class:`SubjectExamComponent` instances.
        """
        items = [{**data, "school_id": school_id} for data in components_data]
        return await self.bulk_create(items, resource_type="SubjectExamComponent")

    async def count_components(
        self,
        school_id: int,
        subject_id: int | None = None,
        is_active: bool | None = True,
    ) -> int:
        """
        Count components for a school.

        Args:
            school_id: Tenant isolation key.
            subject_id: Optional subject filter.
            is_active: Optional active-status filter.

        Returns:
            Number of matching components.
        """
        filters: dict[str, Any] = {}
        if subject_id is not None:
            filters["subject_id"] = subject_id
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.count(school_id=school_id, filters=filters)


# ======================================================================
# 20. ExamSubjectScopeRepository
# ======================================================================


class ExamSubjectScopeRepository(BaseRepository[ExamSubjectScope]):
    """
    Data-access layer for :class:`ExamSubjectScope`.

    Defines which subjects are expected for marks entry in a given
    exam for a given class.  Auto-populated when an exam is created.
    Teachers see this as their marks entry checklist.

    This is a high-frequency query target — called on:
    - Every marks entry page load
    - Every report card generation
    - Dashboard views for pending entries
    """

    model = ExamSubjectScope
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = False

    # ------------------------------------------------------------------
    # Single-record lookups
    # ------------------------------------------------------------------

    async def get_scope(
        self, scope_id: int, school_id: int,
    ) -> ExamSubjectScope | None:
        """
        Get a scope entry by primary key within a school.

        Args:
            scope_id: Scope primary key.
            school_id: Tenant isolation key.

        Returns:
            :class:`ExamSubjectScope` or ``None``.
        """
        return await self.get(scope_id, school_id=school_id)

    async def get_specific_scope(
        self,
        school_id: int,
        exam_id: int,
        class_id: int,
        subject_id: int,
    ) -> ExamSubjectScope | None:
        """
        Fetch a specific exam + class + subject scope entry.

        This is the precise lookup used for marks entry validation:
        "Is this subject expected in this exam for this class?"

        Args:
            school_id: Tenant isolation key.
            exam_id: Target exam.
            class_id: Target class.
            subject_id: Target subject.

        Returns:
            :class:`ExamSubjectScope` or ``None``.
        """
        stmt = (
            self._base_query()
            .where(
                ExamSubjectScope.school_id == school_id,
                ExamSubjectScope.exam_id == exam_id,
                ExamSubjectScope.class_id == class_id,
                ExamSubjectScope.subject_id == subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Exam + Class queries (primary use case)
    # ------------------------------------------------------------------

    async def get_subjects_for_exam_class(
        self,
        school_id: int,
        exam_id: int,
        class_id: int,
        *,
        is_active: bool | None = True,
    ) -> list[ExamSubjectScope]:
        """
        Fetch all subject scopes for a given exam + class.

        This is the core query for marks entry: "What subjects does
        the teacher need to enter marks for in this exam for this class?"

        Args:
            school_id: Tenant isolation key.
            exam_id: Target exam.
            class_id: Target class.
            is_active: Filter by active status (defaults to True).

        Returns:
            List of scope entries with subject relationships loaded.
        """
        stmt = (
            self._base_query()
            .where(
                ExamSubjectScope.school_id == school_id,
                ExamSubjectScope.exam_id == exam_id,
                ExamSubjectScope.class_id == class_id,
            )
        )

        if is_active is not None:
            stmt = stmt.where(ExamSubjectScope.is_active == is_active)

        stmt = stmt.order_by(ExamSubjectScope.subject_id.asc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_scopes_for_exam_classes(
        self,
        school_id: int,
        exam_id: int,
        class_ids: list[int],
        *,
        is_active: bool | None = None,
    ) -> list[ExamSubjectScope]:
        """Fetch scope entries for an exam across multiple classes."""
        if not class_ids:
            return []
        stmt = (
            self._base_query()
            .where(
                ExamSubjectScope.school_id == school_id,
                ExamSubjectScope.exam_id == exam_id,
                ExamSubjectScope.class_id.in_(class_ids),
            )
            .order_by(ExamSubjectScope.class_id.asc(), ExamSubjectScope.subject_id.asc())
        )
        if is_active is not None:
            stmt = stmt.where(ExamSubjectScope.is_active == is_active)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_subjects_for_exam(
        self,
        school_id: int,
        exam_id: int,
        *,
        is_active: bool | None = True,
    ) -> list[ExamSubjectScope]:
        """
        Fetch all subject scopes for a given exam (across all classes).

        Used for exam-level dashboards and bulk operations.

        Args:
            school_id: Tenant isolation key.
            exam_id: Target exam.
            is_active: Filter by active status (defaults to True).

        Returns:
            List of scope entries ordered by class_id, subject_id.
        """
        stmt = (
            self._base_query()
            .where(
                ExamSubjectScope.school_id == school_id,
                ExamSubjectScope.exam_id == exam_id,
            )
        )

        if is_active is not None:
            stmt = stmt.where(ExamSubjectScope.is_active == is_active)

        stmt = stmt.order_by(
            ExamSubjectScope.class_id.asc(),
            ExamSubjectScope.subject_id.asc(),
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_active_subjects_for_exam_class(
        self,
        school_id: int,
        exam_id: int,
        class_id: int,
    ) -> list[ExamSubjectScope]:
        """
        Fetch only active subject scopes for a given exam + class.

        Convenience method that always filters ``is_active = True``.

        Args:
            school_id: Tenant isolation key.
            exam_id: Target exam.
            class_id: Target class.

        Returns:
            List of active scope entries.
        """
        return await self.get_subjects_for_exam_class(
            school_id=school_id,
            exam_id=exam_id,
            class_id=class_id,
            is_active=True,
        )

    # ------------------------------------------------------------------
    # Academic year queries
    # ------------------------------------------------------------------

    async def list_scopes_by_academic_year(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        is_active: bool | None = True,
        limit: int = 500,
        offset: int = 0,
    ) -> list[ExamSubjectScope]:
        """
        List all scopes for a school + academic year.

        Args:
            school_id: Tenant isolation key.
            academic_year_id: Academic year scope.
            is_active: Active status filter.
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            List of scope entries.
        """
        stmt = (
            self._base_query()
            .where(
                ExamSubjectScope.school_id == school_id,
                ExamSubjectScope.academic_year_id == academic_year_id,
            )
        )

        if is_active is not None:
            stmt = stmt.where(ExamSubjectScope.is_active == is_active)

        stmt = (
            stmt
            .order_by(
                ExamSubjectScope.exam_id.asc(),
                ExamSubjectScope.class_id.asc(),
                ExamSubjectScope.subject_id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Existence checks
    # ------------------------------------------------------------------

    async def scope_exists(
        self,
        school_id: int,
        exam_id: int,
        class_id: int,
        subject_id: int,
    ) -> bool:
        """
        Check whether a specific scope entry exists.

        Args:
            school_id: Tenant isolation key.
            exam_id: Target exam.
            class_id: Target class.
            subject_id: Target subject.

        Returns:
            ``True`` if the scope exists.
        """
        stmt = (
            select(func.count())
            .select_from(ExamSubjectScope)
            .where(
                ExamSubjectScope.school_id == school_id,
                ExamSubjectScope.exam_id == exam_id,
                ExamSubjectScope.class_id == class_id,
                ExamSubjectScope.subject_id == subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    # ------------------------------------------------------------------
    # Mutations
    # ------------------------------------------------------------------

    async def create_scope(
        self, school_id: int, scope_data: dict[str, Any],
    ) -> ExamSubjectScope:
        """
        Create a new exam subject scope entry.

        Args:
            school_id: Owning school.
            scope_data: Column values (must include exam_id, class_id, subject_id).

        Returns:
            Newly created :class:`ExamSubjectScope`.

        Raises:
            DuplicateResourceError: On unique-constraint violation.
        """
        return await self.create(
            {**scope_data, "school_id": school_id},
            resource_type="ExamSubjectScope",
            conflicting_field="(exam_id, class_id, subject_id)",
        )

    async def update_scope(
        self, scope_id: int, school_id: int, updates: dict[str, Any],
    ) -> ExamSubjectScope | None:
        """
        Update an existing scope entry.

        Common use case: toggling ``is_active`` or setting
        ``max_marks_override``.

        Args:
            scope_id: Scope to update.
            school_id: Tenant isolation key.
            updates: Column → value mapping.

        Returns:
            Updated :class:`ExamSubjectScope`, or ``None`` if not found.
        """
        return await self.update(scope_id, updates, school_id=school_id)

    async def delete_scope(
        self, scope_id: int, school_id: int,
    ) -> bool:
        """
        Hard-delete a scope entry.

        Args:
            scope_id: Scope to delete.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        return await self.delete(scope_id, school_id=school_id, hard=True)

    async def bulk_create_scopes(
        self, school_id: int, scopes_data: list[dict[str, Any]],
    ) -> list[ExamSubjectScope]:
        """
        Create multiple scope entries in a single flush.

        Used during exam creation to auto-populate expected subjects
        from the class_subjects mapping.

        Args:
            school_id: Owning school.
            scopes_data: List of column → value dicts.

        Returns:
            List of newly created :class:`ExamSubjectScope` instances.
        """
        items = [{**data, "school_id": school_id} for data in scopes_data]
        return await self.bulk_create(items, resource_type="ExamSubjectScope")

    async def count_scopes(
        self,
        school_id: int,
        exam_id: int | None = None,
        class_id: int | None = None,
        is_active: bool | None = True,
    ) -> int:
        """
        Count scope entries for a school.

        Args:
            school_id: Tenant isolation key.
            exam_id: Optional exam filter.
            class_id: Optional class filter.
            is_active: Optional active-status filter.

        Returns:
            Number of matching scope entries.
        """
        filters: dict[str, Any] = {}
        if exam_id is not None:
            filters["exam_id"] = exam_id
        if class_id is not None:
            filters["class_id"] = class_id
        if is_active is not None:
            filters["is_active"] = is_active
        return await self.count(school_id=school_id, filters=filters)


# ======================================================================
# 21. FoundationalSkillEntryRepository
# ======================================================================


class FoundationalSkillEntryRepository(BaseRepository[FoundationalSkillEntry]):
    """
    Data-access layer for :class:`FoundationalSkillEntry`.

    Manages pre-primary (Nursery–UKG) skill-based assessments.
    School-scoped.  Unique: (student_id, exam_id, skill_domain, skill_name).
    """

    model = FoundationalSkillEntry
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = False

    # ------------------------------------------------------------------
    # Single-record lookups
    # ------------------------------------------------------------------

    async def get_entry(
        self, entry_id: int, school_id: int,
    ) -> FoundationalSkillEntry | None:
        return await self.get(entry_id, school_id=school_id)

    async def get_specific_entry(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
        skill_domain: str,
        skill_name: str,
    ) -> FoundationalSkillEntry | None:
        """Fetch a specific skill entry for upsert logic."""
        conditions = [
            FoundationalSkillEntry.school_id == school_id,
            FoundationalSkillEntry.student_id == student_id,
            FoundationalSkillEntry.skill_domain == skill_domain,
            FoundationalSkillEntry.skill_name == skill_name,
        ]
        if exam_id is not None:
            conditions.append(FoundationalSkillEntry.exam_id == exam_id)
        else:
            conditions.append(FoundationalSkillEntry.exam_id.is_(None))

        stmt = self._base_query().where(*conditions)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Student + exam queries
    # ------------------------------------------------------------------

    async def list_by_student_exam(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
    ) -> list[FoundationalSkillEntry]:
        """All skill entries for a student in a specific exam."""
        stmt = (
            self._base_query()
            .where(
                FoundationalSkillEntry.school_id == school_id,
                FoundationalSkillEntry.student_id == student_id,
                FoundationalSkillEntry.exam_id == exam_id,
            )
            .order_by(
                FoundationalSkillEntry.skill_domain.asc(),
                FoundationalSkillEntry.skill_name.asc(),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_students_exam(
        self,
        school_id: int,
        student_ids: list[int],
        exam_id: int,
    ) -> list[FoundationalSkillEntry]:
        """All skill entries for a set of students in a specific exam."""
        if not student_ids:
            return []
        stmt = (
            self._base_query()
            .where(
                FoundationalSkillEntry.school_id == school_id,
                FoundationalSkillEntry.student_id.in_(student_ids),
                FoundationalSkillEntry.exam_id == exam_id,
            )
            .order_by(
                FoundationalSkillEntry.student_id.asc(),
                FoundationalSkillEntry.skill_domain.asc(),
                FoundationalSkillEntry.skill_name.asc(),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_student_year(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
    ) -> list[FoundationalSkillEntry]:
        """All skill entries for a student across all exams in an academic year."""
        stmt = (
            self._base_query()
            .where(
                FoundationalSkillEntry.school_id == school_id,
                FoundationalSkillEntry.student_id == student_id,
                FoundationalSkillEntry.academic_year_id == academic_year_id,
            )
            .order_by(
                FoundationalSkillEntry.exam_id.asc().nulls_last(),
                FoundationalSkillEntry.skill_domain.asc(),
                FoundationalSkillEntry.skill_name.asc(),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Mutations
    # ------------------------------------------------------------------

    async def create_entry(
        self, school_id: int, data: dict[str, Any],
    ) -> FoundationalSkillEntry:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="FoundationalSkillEntry",
            conflicting_field="(student_id, exam_id, skill_domain, skill_name)",
        )

    async def update_entry(
        self, entry_id: int, school_id: int, updates: dict[str, Any],
    ) -> FoundationalSkillEntry | None:
        return await self.update(entry_id, updates, school_id=school_id)

    async def delete_entry(
        self, entry_id: int, school_id: int,
    ) -> bool:
        return await self.delete(entry_id, school_id=school_id, hard=True)

    async def bulk_create_entries(
        self, school_id: int, entries_data: list[dict[str, Any]],
    ) -> list[FoundationalSkillEntry]:
        items = [{**data, "school_id": school_id} for data in entries_data]
        return await self.bulk_create(items, resource_type="FoundationalSkillEntry")


# ======================================================================
# 22. AssessmentPlanAssignmentRepository
# ======================================================================


class AssessmentPlanAssignmentRepository(BaseRepository[AssessmentPlanAssignment]):
    """
    Data-access layer for :class:`AssessmentPlanAssignment`.

    Tracks which assessment plan preset was applied for a school+year.
    School-scoped.  Unique: (school_id, academic_year_id).
    """

    model = AssessmentPlanAssignment
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "applied_at"
    default_order_desc = True

    async def get_assignment(
        self, assignment_id: int, school_id: int,
    ) -> AssessmentPlanAssignment | None:
        return await self.get(assignment_id, school_id=school_id)

    async def get_active_plan(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> AssessmentPlanAssignment | None:
        """Fetch the active assessment plan for a school + year."""
        stmt = (
            self._base_query()
            .where(
                AssessmentPlanAssignment.school_id == school_id,
                AssessmentPlanAssignment.academic_year_id == academic_year_id,
                AssessmentPlanAssignment.is_active.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_assignment(
        self, school_id: int, data: dict[str, Any],
    ) -> AssessmentPlanAssignment:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="AssessmentPlanAssignment",
            conflicting_field="(school_id, academic_year_id)",
        )

    async def delete_assignment(
        self, assignment_id: int, school_id: int,
    ) -> bool:
        return await self.delete(assignment_id, school_id=school_id, hard=True)

    async def deactivate_plan(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> bool:
        """Soft-deactivate the current plan (set is_active=False)."""
        stmt = (
            update(AssessmentPlanAssignment)
            .where(
                AssessmentPlanAssignment.school_id == school_id,
                AssessmentPlanAssignment.academic_year_id == academic_year_id,
                AssessmentPlanAssignment.is_active.is_(True),
            )
            .values(is_active=False)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0