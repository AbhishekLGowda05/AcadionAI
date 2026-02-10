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

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.core.exceptions import DuplicateResourceError
from app.db.base_repository import BaseRepository
from app.modules.academic.models import (
    Class,
    ClassPeriod,
    ClassSubject,
    Stream,
    StreamSubject,
    Subject,
)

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
            conflicting_field="code",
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
        self, stream_id: int, subject_id: int,
    ) -> StreamSubject | None:
        """
        Get a specific stream-subject mapping.

        Args:
            stream_id: Stream FK.
            subject_id: Subject FK.

        Returns:
            :class:`StreamSubject` or ``None``.
        """
        stmt = (
            select(StreamSubject)
            .where(
                StreamSubject.stream_id == stream_id,
                StreamSubject.subject_id == subject_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_stream(
        self, stream_id: int,
    ) -> list[StreamSubject]:
        """
        List all subjects linked to a stream.

        Args:
            stream_id: Target stream.

        Returns:
            List of :class:`StreamSubject` instances.
        """
        stmt = (
            select(StreamSubject)
            .where(StreamSubject.stream_id == stream_id)
            .order_by(StreamSubject.subject_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_subject(
        self, subject_id: int,
    ) -> list[StreamSubject]:
        """
        List all streams linked to a subject.

        Args:
            subject_id: Target subject.

        Returns:
            List of :class:`StreamSubject` instances.
        """
        stmt = (
            select(StreamSubject)
            .where(StreamSubject.subject_id == subject_id)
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
        self, stream_id: int, subject_id: int,
    ) -> bool:
        """
        Remove a stream-subject link.

        Args:
            stream_id: Stream FK.
            subject_id: Subject FK.

        Returns:
            ``True`` if deleted, ``False`` if not found.
        """
        from sqlalchemy import delete as sa_delete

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
        self, stream_id: int, subject_id: int,
    ) -> bool:
        """Check whether a stream-subject mapping exists."""
        stmt = (
            select(func.count())
            .select_from(StreamSubject)
            .where(
                StreamSubject.stream_id == stream_id,
                StreamSubject.subject_id == subject_id,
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