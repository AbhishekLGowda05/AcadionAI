"""
Student Management Module — Repository Layer

Data-access layer for the five tables owned by this module:

- ``students``              → :class:`StudentRepository`
- ``student_contacts``      → :class:`StudentContactRepository`
- ``student_documents``     → :class:`StudentDocumentRepository`
- ``class_history``         → :class:`ClassHistoryRepository`
- ``student_measurements``  → :class:`StudentMeasurementRepository`

All repositories follow the async repository pattern established by
:class:`~app.db.base_repository.BaseRepository`.

Design principles
-----------------
1. **Flush, never commit** — the service layer owns the transaction.
2. **Multi-tenant safety** — every query filters by ``school_id``.
   ``StudentContact`` (no direct ``school_id``) joins through ``students``.
3. **No business logic** — repositories are pure data access.
4. **Return ORM instances** — except cross-model joins which return ``Row``.
5. **``select()`` not ``session.get()``** — always build queries to
   enforce tenant filtering and eager-loading control.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

from sqlalchemy import Row, func, select, update
from sqlalchemy.orm import selectinload

from app.db.base_repository import BaseRepository
from app.modules.core.models.profile import Profile
from app.modules.student_management.models import (
    ClassHistory,
    Student,
    StudentAchievement,
    StudentContact,
    StudentDocument,
    StudentMeasurement,
)

if TYPE_CHECKING:
    from uuid import UUID


# ======================================================================
# 1. StudentRepository
# ======================================================================


class StudentRepository(BaseRepository[Student]):
    """
    Data-access layer for the ``students`` table.

    Direct ``school_id`` column — standard tenant filtering applies.
    PK is ``student_id`` (integer, autoincrement).

    The ``contacts`` relationship is declared ``lazy="selectin"`` on the
    model, so contacts are automatically batch-loaded whenever ``Student``
    instances are returned. No manual ``selectinload()`` hint is needed.
    """

    model = Student
    pk_field = "student_id"
    school_id_field = "school_id"
    supports_soft_delete = False    # uses is_active, not SoftDeleteMixin
    default_order_field = "created_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _school_query(self, school_id: int):
        """Base SELECT with tenant filter applied."""
        stmt = self._base_query()
        return self._apply_school_filter(stmt, school_id)

    # ------------------------------------------------------------------
    # Domain-specific reads
    # ------------------------------------------------------------------

    async def get_by_user_id(
        self, user_id: UUID, school_id: int,
    ) -> Student | None:
        """
        Fetch the student linked to a Supabase auth / profile UUID.

        Used by the enrollment service to check whether a profile is
        already enrolled as a student in this school.

        Args:
            user_id: Supabase auth UUID (``profiles.user_id``).
            school_id: Tenant isolation key.

        Returns:
            :class:`Student` or ``None``.
        """
        stmt = self._school_query(school_id).where(Student.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_admission_number(
        self, admission_number: str, school_id: int,
    ) -> Student | None:
        """
        Fetch a student by admission number within a school.

        Used by the service layer to enforce admission-number uniqueness
        before insertion.

        Args:
            admission_number: School-scoped admission number.
            school_id: Tenant isolation key.

        Returns:
            :class:`Student` or ``None``.
        """
        stmt = self._school_query(school_id).where(
            Student.admission_number == admission_number,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_class(
        self,
        class_id: int,
        school_id: int,
        *,
        is_active: bool = True,
        limit: int,
        offset: int,
    ) -> list[Student]:
        """
        List students assigned to a specific class.

        Ordered by ``roll_number`` ASC (NULLs last) then ``student_id`` ASC
        for deterministic pagination.

        Args:
            class_id: Target class (``current_class_id``).
            school_id: Tenant isolation key.
            is_active: Filter by ``is_active`` flag (default ``True``).
            limit: Maximum rows to return.
            offset: Rows to skip.

        Returns:
            List of :class:`Student` instances.
        """
        stmt = (
            self._school_query(school_id)
            .where(
                Student.current_class_id == class_id,
                Student.is_active.is_(is_active),
            )
            .order_by(
                Student.roll_number.asc().nulls_last(),
                Student.student_id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_active(
        self,
        school_id: int,
        *,
        limit: int,
        offset: int,
    ) -> list[Student]:
        """
        List students with ``academic_status = 'active'`` AND ``is_active = True``.

        Args:
            school_id: Tenant isolation key.
            limit: Maximum rows to return.
            offset: Rows to skip.

        Returns:
            List of :class:`Student` instances.
        """
        stmt = (
            self._school_query(school_id)
            .where(
                Student.academic_status == "active",
                Student.is_active.is_(True),
            )
            .order_by(Student.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def search(
        self,
        school_id: int,
        query: str,
        *,
        limit: int,
        offset: int,
    ) -> list[Row]:
        """
        Full-text search across student + profile data.

        JOINs ``students`` to ``profiles`` and searches against
        ``profiles.first_name``, ``profiles.last_name``, and
        ``students.admission_number`` using case-insensitive ILIKE.

        Args:
            school_id: Tenant isolation key.
            query: Search term.
            limit: Maximum rows.
            offset: Rows to skip.

        Returns:
            List of :class:`Row` objects containing selected columns from
            both ``students`` and ``profiles``.

        Note:
            Effective search requires indexes on ``profiles.first_name``,
            ``profiles.last_name``, and ``students.admission_number``.
            Indexes belong in migrations, not in this file.
        """
        pattern = f"%{query}%"
        stmt = (
            select(
                Student.student_id,
                Student.user_id,
                Student.school_id,
                Student.admission_number,
                Student.roll_number,
                Student.current_class_id,
                Student.academic_status,
                Student.enrollment_date,
                Student.is_active,
                Profile.first_name,
                Profile.last_name,
                Profile.phone_number,
                Profile.date_of_birth,
                Profile.gender,
                Profile.profile_picture_url,
            )
            .join(Profile, Student.user_id == Profile.user_id)
            .where(
                (
                    Profile.first_name.ilike(pattern)
                    | Profile.last_name.ilike(pattern)
                    | Student.admission_number.ilike(pattern)
                ),
            )
            .order_by(Profile.first_name.asc(), Profile.last_name.asc())
            .limit(limit)
            .offset(offset)
        )
        stmt = self._apply_school_filter(stmt, school_id)
        result = await self.session.execute(stmt)
        return list(result.all())

    async def count_by_class(
        self,
        class_id: int,
        school_id: int,
        *,
        is_active: bool = True,
    ) -> int:
        """
        Count students in a class.

        Used to update ``classes.current_strength`` after enrollment changes.

        Args:
            class_id: Target class.
            school_id: Tenant isolation key.
            is_active: Filter by ``is_active`` flag (default ``True``).

        Returns:
            Student count.
        """
        stmt = (
            select(func.count())
            .select_from(Student)
            .where(
                Student.current_class_id == class_id,
                Student.is_active.is_(is_active),
            )
        )
        stmt = self._apply_school_filter(stmt, school_id)
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def count_active(self, school_id: int) -> int:
        """
        Count students with ``academic_status = 'active'`` in a school.

        Used for dashboard KPI.

        Args:
            school_id: Tenant isolation key.

        Returns:
            Active student count.
        """
        stmt = (
            select(func.count())
            .select_from(Student)
            .where(
                Student.academic_status == "active",
                Student.is_active.is_(True),
            )
        )
        stmt = self._apply_school_filter(stmt, school_id)
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def list_with_profile(
        self,
        school_id: int,
        *,
        limit: int,
        offset: int,
        class_id: int | None = None,
        academic_status: str | None = None,
        is_active: bool = True,
    ) -> list[Row]:
        """
        Primary query for the paginated student list endpoint.

        JOINs to ``profiles`` to include name and contact info alongside
        enrollment metadata.  Supports optional filters for class and
        academic status.

        Args:
            school_id: Tenant isolation key.
            limit: Maximum rows.
            offset: Rows to skip.
            class_id: Optional filter on ``current_class_id``.
            academic_status: Optional filter on ``academic_status``.
            is_active: Filter on ``is_active`` (default ``True``).

        Returns:
            List of :class:`Row` objects with explicit column selection.
        """
        stmt = (
            select(
                Student.student_id,
                Student.user_id,
                Student.school_id,
                Student.admission_number,
                Student.roll_number,
                Student.current_class_id,
                Student.academic_status,
                Student.enrollment_date,
                Student.is_active,
                Student.created_at,
                Profile.first_name,
                Profile.last_name,
                Profile.phone_number,
                Profile.date_of_birth,
                Profile.gender,
                Profile.profile_picture_url,
            )
            .join(Profile, Student.user_id == Profile.user_id)
            .where(
                Student.is_active.is_(is_active),
            )
        )
        stmt = self._apply_school_filter(stmt, school_id)

        if class_id is not None:
            stmt = stmt.where(Student.current_class_id == class_id)
        if academic_status is not None:
            stmt = stmt.where(Student.academic_status == academic_status)

        stmt = (
            stmt.order_by(Profile.first_name.asc(), Profile.last_name.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.all())

    async def get_with_profile(
        self, student_id: int, school_id: int,
    ) -> Row | None:
        """
        Fetch a single student with profile data joined.

        Used by the detail endpoint.

        Args:
            student_id: Student primary key.
            school_id: Tenant isolation key.

        Returns:
            :class:`Row` with student + profile columns, or ``None``.
        """
        stmt = (
            select(
                Student.student_id,
                Student.user_id,
                Student.school_id,
                Student.current_class_id,
                Student.proctor_teacher_id,
                Student.admission_number,
                Student.roll_number,
                Student.enrollment_date,
                Student.admission_class,
                Student.previous_school,
                Student.academic_status,
                Student.blood_group,
                Student.allergies,
                Student.medical_conditions,
                Student.special_needs,
                Student.notes,
                Student.is_active,
                Student.created_at,
                Student.updated_at,
                Profile.first_name,
                Profile.last_name,
                Profile.phone_number,
                Profile.date_of_birth,
                Profile.gender,
                Profile.profile_picture_url,
            )
            .join(Profile, Student.user_id == Profile.user_id)
            .where(
                Student.student_id == student_id,
            )
        )
        stmt = self._apply_school_filter(stmt, school_id)
        result = await self.session.execute(stmt)
        return result.one_or_none()

    async def exists_by_user_id(
        self, user_id: UUID, school_id: int,
    ) -> bool:
        """
        Quick existence check — is this profile already enrolled?

        Uses ``SELECT 1 … LIMIT 1`` for minimal overhead.

        Args:
            user_id: Supabase auth UUID.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if the user is already enrolled as a student.
        """
        stmt = (
            select(func.count())
            .select_from(Student)
            .where(
                Student.user_id == user_id,
            )
            .limit(1)
        )
        stmt = self._apply_school_filter(stmt, school_id)
        result = await self.session.execute(stmt)
        return (result.scalar() or 0) > 0

    # ------------------------------------------------------------------
    # Advanced search / filtering
    # ------------------------------------------------------------------

    async def search_students(
        self,
        school_id: int,
        *,
        class_id: int | None = None,
        academic_status: str | None = None,
        search: str | None = None,
        is_active: bool = True,
        limit: int,
        offset: int,
    ) -> tuple[list[Row], int]:
        """
        Advanced multi-filter search with total count for pagination.

        Combines class, status, and text search filters in a single query.
        JOINs to ``profiles`` for name search.  Returns both the result
        page and the total matching count so the frontend can render
        pagination controls.

        Args:
            school_id: Tenant isolation key.
            class_id: Optional filter on ``current_class_id``.
            academic_status: Optional filter on ``academic_status``.
            search: Optional ILIKE search across ``first_name``,
                ``last_name``, and ``admission_number``.
            is_active: Filter on ``is_active`` (default ``True``).
            limit: Maximum rows to return.
            offset: Rows to skip.

        Returns:
            Tuple of ``(rows, total_count)``.

        Example:
            ``search_students(1, class_id=5, search="2025", limit=50, offset=0)``
            → "Show me all Class 9 students with admission numbers starting 2025"
        """
        # Build shared WHERE conditions
        conditions = [
            Student.is_active.is_(is_active),
        ]
        if class_id is not None:
            conditions.append(Student.current_class_id == class_id)
        if academic_status is not None:
            conditions.append(Student.academic_status == academic_status)
        if search:
            pattern = f"%{search}%"
            conditions.append(
                Profile.first_name.ilike(pattern)
                | Profile.last_name.ilike(pattern)
                | Student.admission_number.ilike(pattern),
            )

        # Count query
        count_stmt = (
            select(func.count())
            .select_from(Student)
            .join(Profile, Student.user_id == Profile.user_id)
            .where(*conditions)
        )
        count_stmt = self._apply_school_filter(count_stmt, school_id)
        total = (await self.session.execute(count_stmt)).scalar() or 0

        # Data query with explicit column selection
        data_stmt = (
            select(
                Student.student_id,
                Student.user_id,
                Student.school_id,
                Student.admission_number,
                Student.roll_number,
                Student.current_class_id,
                Student.academic_status,
                Student.enrollment_date,
                Student.is_active,
                Student.created_at,
                Profile.first_name,
                Profile.last_name,
                Profile.phone_number,
                Profile.date_of_birth,
                Profile.gender,
                Profile.profile_picture_url,
            )
            .join(Profile, Student.user_id == Profile.user_id)
            .where(*conditions)
            .order_by(Profile.first_name.asc(), Profile.last_name.asc())
            .limit(limit)
            .offset(offset)
        )
        data_stmt = self._apply_school_filter(data_stmt, school_id)
        rows = list((await self.session.execute(data_stmt)).all())
        return rows, total

    # ------------------------------------------------------------------
    # Bulk operations
    # ------------------------------------------------------------------

    async def bulk_create_students(
        self,
        school_id: int,
        students_data: list[dict[str, Any]],
    ) -> list[Student]:
        """
        Bulk-create multiple student records in a single flush.

        Used during school onboarding / Excel import workflows.  Each dict
        in ``students_data`` should contain column → value mappings
        **without** ``school_id`` — it is injected automatically.

        Args:
            school_id: Tenant isolation key (injected into every row).
            students_data: List of column → value dicts.

        Returns:
            List of newly created :class:`Student` instances.

        Raises:
            DuplicateResourceError: If any row violates a unique constraint
                (e.g. duplicate ``user_id``).
        """
        items = [{**data, "school_id": school_id} for data in students_data]
        return await self.bulk_create(items, resource_type="Student")

    async def bulk_update_class(
        self,
        student_ids: list[int],
        new_class_id: int,
        school_id: int,
    ) -> int:
        """
        Bulk-update ``current_class_id`` for a list of students.

        Used during year-end promotion (e.g. "Promote Class 9-A → 10-A").
        The service layer is responsible for also creating ``ClassHistory``
        records for each student in the same transaction.

        Args:
            student_ids: List of student primary keys to update.
            new_class_id: The new class to assign.
            school_id: Tenant isolation key.

        Returns:
            Number of rows updated.
        """
        if not student_ids:
            return 0

        stmt = (
            update(Student)
            .where(
                Student.student_id.in_(student_ids),
                Student.school_id == school_id,
            )
            .values(current_class_id=new_class_id)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount  # type: ignore[return-value]

    # ------------------------------------------------------------------
    # Status mutations
    # ------------------------------------------------------------------

    async def deactivate_student(
        self, student_id: int, school_id: int,
    ) -> None:
        """
        Deactivate a student record (sets ``is_active = False``).

        Schools rarely delete students — deactivation is the standard
        workflow.  Does not modify ``academic_status``.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.
        """
        stmt = (
            update(Student)
            .where(
                Student.student_id == student_id,
                Student.school_id == school_id,
            )
            .values(is_active=False)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def activate_student(
        self, student_id: int, school_id: int,
    ) -> None:
        """
        Re-activate a previously deactivated student record.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.
        """
        stmt = (
            update(Student)
            .where(
                Student.student_id == student_id,
                Student.school_id == school_id,
            )
            .values(is_active=True)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def update_academic_status(
        self,
        student_id: int,
        school_id: int,
        status: str,
    ) -> None:
        """
        Update a student's ``academic_status``.

        Used for transfer-out, graduation, and status transitions.
        The service layer validates the transition and records audit
        history (e.g. a ``ClassHistory`` entry for transfer-out).

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.
            status: New status value — must be one of ``active``,
                ``inactive``, ``graduated``, ``transferred``, ``expelled``,
                ``suspended``, ``on_leave``.
        """
        stmt = (
            update(Student)
            .where(
                Student.student_id == student_id,
                Student.school_id == school_id,
            )
            .values(academic_status=status)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    # ------------------------------------------------------------------
    # Aggregate / eager-loaded reads
    # ------------------------------------------------------------------

    async def get_with_contacts_and_documents(
        self, student_id: int, school_id: int,
    ) -> Student | None:
        """
        Fetch a student with ``contacts`` and ``documents`` eager-loaded.

        Avoids N+1 queries when the service layer needs the full student
        aggregate (profile detail page, PDF export, etc.).

        ``contacts`` is already ``lazy="selectin"`` on the model, but
        ``documents`` is ``lazy="noload"`` — this method explicitly loads
        both.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.

        Returns:
            :class:`Student` with ``contacts`` and ``documents``
            pre-loaded, or ``None``.
        """
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = (
            stmt.where(Student.student_id == student_id)
            .options(
                selectinload(Student.contacts),
                selectinload(Student.documents),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def count_students_per_class(
        self, school_id: int, *, is_active: bool = True,
    ) -> list[Row]:
        """
        Count students grouped by ``current_class_id`` across the school.

        Used for dashboard tiles and class-strength reports.

        Args:
            school_id: Tenant isolation key.
            is_active: Filter by ``is_active`` (default ``True``).

        Returns:
            List of :class:`Row` with ``(current_class_id, count)``.
        """
        stmt = (
            select(
                Student.current_class_id,
                func.count().label("student_count"),
            )
            .where(
                Student.is_active.is_(is_active),
            )
            .group_by(Student.current_class_id)
            .order_by(Student.current_class_id.asc())
        )
        stmt = self._apply_school_filter(stmt, school_id)
        result = await self.session.execute(stmt)
        return list(result.all())


# ======================================================================
# 1b. StudentAchievementRepository
# ======================================================================


class StudentAchievementRepository(BaseRepository[StudentAchievement]):
    """
    Data-access layer for the ``student_achievements`` table.

    Every query filters by ``school_id`` to enforce tenant isolation.
    """

    model = StudentAchievement
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "date_awarded"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    async def list_achievements(
        self,
        student_id: int,
        school_id: int,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StudentAchievement]:
        """Return paginated achievements for a student, newest first."""
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = (
            stmt.where(StudentAchievement.student_id == student_id)
            .order_by(StudentAchievement.date_awarded.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_achievement(
        self,
        student_id: int,
        school_id: int,
        data: dict,
        awarded_by_user_id: str,
    ) -> StudentAchievement:
        """Insert a new achievement row. Flushes but does NOT commit."""
        achievement = StudentAchievement(
            student_id=student_id,
            school_id=school_id,
            awarded_by_user_id=awarded_by_user_id,
            **data,
        )
        self.session.add(achievement)
        await self.session.flush()
        await self.session.refresh(achievement)
        return achievement

    async def get_achievement(
        self,
        achievement_id: int,
        school_id: int,
    ) -> StudentAchievement | None:
        """Fetch a single achievement scoped to the tenant."""
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)
        stmt = stmt.where(StudentAchievement.id == achievement_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def check_parent_student_access(
        self,
        parent_user_id: str,
        student_id: int,
        school_id: int,
    ) -> bool:
        """
        Return True if *parent_user_id* is listed as a contact for
        *student_id* in ``student_contacts`` within *school_id*.

        Joins ``students`` so ``student_id`` cannot be resolved across tenants.
        """
        stmt = (
            select(StudentContact.id)
            .join(Student, StudentContact.student_id == Student.student_id)
            .where(
                StudentContact.profile_user_id == parent_user_id,
                StudentContact.student_id == student_id,
                Student.school_id == school_id,
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None


# ======================================================================
# 2. StudentContactRepository
# ======================================================================


class StudentContactRepository(BaseRepository[StudentContact]):
    """
    Data-access layer for the ``student_contacts`` table.

    **No direct ``school_id`` column.** Every query must join through
    ``students`` to enforce tenant isolation::

        SELECT student_contacts.*
        FROM student_contacts
        JOIN students ON student_contacts.student_id = students.student_id
        WHERE students.school_id = :school_id
          AND student_contacts.student_id = :student_id

    Failure to include ``Student.school_id`` in the join allows cross-tenant
    data leakage if an attacker knows integer IDs.
    """

    model = StudentContact
    pk_field = "id"
    school_id_field = None          # no direct school_id — manual join required
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _tenant_query(self, student_id: int, school_id: int):
        """
        Base SELECT with tenant isolation via ``students`` join.

        Every public method in this repository must start from this query
        to guarantee that the school boundary is never bypassed.
        """
        return (
            select(StudentContact)
            .join(Student, StudentContact.student_id == Student.student_id)
            .where(
                Student.school_id == school_id,
                StudentContact.student_id == student_id,
            )
        )

    # ------------------------------------------------------------------
    # Domain-specific reads
    # ------------------------------------------------------------------

    async def get_contacts_for_student(
        self,
        student_id: int,
        school_id: int,
        *,
        include_inactive: bool = False,
    ) -> list[StudentContact]:
        """
        List all contacts for a student with school ownership verified.

        Default excludes ``is_active = False`` records. When
        ``include_inactive = True``, returns all records regardless of
        ``is_active``.

        Ordered by ``is_primary_contact DESC`` (primary first) then
        ``id ASC``.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key (verified via join).
            include_inactive: Include deactivated contacts.

        Returns:
            List of :class:`StudentContact` instances.
        """
        stmt = self._tenant_query(student_id, school_id)

        if not include_inactive:
            stmt = stmt.where(StudentContact.is_active.is_(True))

        stmt = stmt.order_by(
            StudentContact.is_primary_contact.desc(),
            StudentContact.id.asc(),
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_active_contacts_for_student(
        self, student_id: int, school_id: int,
    ) -> list[StudentContact]:
        """
        Convenience wrapper — returns only active contacts for a student.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.

        Returns:
            List of active :class:`StudentContact` instances.
        """
        return await self.get_contacts_for_student(
            student_id, school_id, include_inactive=False,
        )

    async def get_primary_contact(
        self, student_id: int, school_id: int,
    ) -> StudentContact | None:
        """
        Return the single contact flagged as ``is_primary_contact = True``.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key (verified via join).

        Returns:
            :class:`StudentContact` or ``None`` if no primary is set.
        """
        stmt = (
            self._tenant_query(student_id, school_id)
            .where(StudentContact.is_primary_contact.is_(True))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id_for_student(
        self,
        contact_id: int,
        student_id: int,
        school_id: int,
    ) -> StudentContact | None:
        """
        Fetch a specific contact with full ownership verification.

        All three filters (``id``, ``student_id``, ``school_id`` via join)
        are applied simultaneously.  This is the security-critical
        single-record fetch.

        Args:
            contact_id: Contact primary key.
            student_id: Owning student.
            school_id: Tenant isolation key (verified via join).

        Returns:
            :class:`StudentContact` or ``None``.
        """
        stmt = (
            self._tenant_query(student_id, school_id)
            .where(StudentContact.id == contact_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Domain-specific mutations
    # ------------------------------------------------------------------

    async def unset_primary_for_student(
        self, student_id: int, school_id: int,
    ) -> None:
        """
        Set ``is_primary_contact = False`` on ALL contacts for a student.

        Must verify school ownership before issuing the UPDATE by using a
        correlated subquery to restrict the UPDATE to contacts belonging
        to a student in the target school.

        Called atomically by the service layer before setting a new primary
        contact.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.
        """
        # Build a subquery that returns contact IDs owned by this
        # student + school combination.
        contact_ids = (
            select(StudentContact.id)
            .join(Student, StudentContact.student_id == Student.student_id)
            .where(
                Student.school_id == school_id,
                StudentContact.student_id == student_id,
            )
            .scalar_subquery()
        )

        stmt = (
            update(StudentContact)
            .where(StudentContact.id.in_(contact_ids))
            .values(is_primary_contact=False)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    # ------------------------------------------------------------------
    # Count
    # ------------------------------------------------------------------

    async def count_active_contacts(
        self, student_id: int, school_id: int,
    ) -> int:
        """
        Count ``is_active = True`` contacts for a student.

        Used by the service to enforce the rule that the last active
        primary contact cannot be deactivated.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.

        Returns:
            Number of active contacts.
        """
        stmt = (
            select(func.count())
            .select_from(StudentContact)
            .join(Student, StudentContact.student_id == Student.student_id)
            .where(
                Student.school_id == school_id,
                StudentContact.student_id == student_id,
                StudentContact.is_active.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    # ------------------------------------------------------------------
    # Parent portal lookup
    # ------------------------------------------------------------------

    async def get_students_for_parent(
        self,
        parent_profile_id: UUID,
        school_id: int,
    ) -> list[Student]:
        """
        Fetch all students linked to a parent's profile UUID.

        Used by the parent portal: when a parent logs in, this method
        returns their children so the portal can render a child selector.

        Filters through the ``profile_user_id`` FK on contacts and
        verifies school ownership via the ``students`` join.  Only
        returns students that are active (``is_active = True``).

        Args:
            parent_profile_id: The parent's ``profiles.user_id``.
            school_id: Tenant isolation key.

        Returns:
            List of :class:`Student` instances linked to this parent.
        """
        stmt = (
            select(Student)
            .join(
                StudentContact,
                StudentContact.student_id == Student.student_id,
            )
            .where(
                StudentContact.profile_user_id == parent_profile_id,
                StudentContact.is_active.is_(True),
                Student.school_id == school_id,
                Student.is_active.is_(True),
            )
            .order_by(Student.student_id.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all())


# ======================================================================
# 3. StudentDocumentRepository
# ======================================================================


class StudentDocumentRepository(BaseRepository[StudentDocument]):
    """
    Data-access layer for the ``student_documents`` table.

    Direct ``school_id`` column — standard tenant filtering applies.
    PK is ``id`` (BIGINT, autoincrement).

    No soft-delete column — documents are never logically deleted in the DB.
    """

    model = StudentDocument
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "uploaded_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _school_query(self, school_id: int):
        """Base SELECT with tenant filter applied."""
        stmt = self._base_query()
        return self._apply_school_filter(stmt, school_id)

    # ------------------------------------------------------------------
    # Domain-specific reads
    # ------------------------------------------------------------------

    async def list_by_student(
        self,
        student_id: int,
        school_id: int,
        *,
        document_type: str | None = None,
    ) -> list[StudentDocument]:
        """
        List all documents for a student.

        No pagination — a student's document count is bounded and always
        small enough to return entirely.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.
            document_type: Optional filter on ``document_type``.

        Returns:
            List of :class:`StudentDocument` instances, newest first.
        """
        stmt = (
            self._school_query(school_id)
            .where(StudentDocument.student_id == student_id)
        )

        if document_type is not None:
            stmt = stmt.where(StudentDocument.document_type == document_type)

        stmt = stmt.order_by(StudentDocument.uploaded_at.desc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id_for_student(
        self,
        document_id: int,
        student_id: int,
        school_id: int,
    ) -> StudentDocument | None:
        """
        Fetch a specific document with full ownership verification.

        All three filters (``id``, ``student_id``, ``school_id``) must be
        in the WHERE clause simultaneously.

        Args:
            document_id: Document primary key.
            student_id: Owning student.
            school_id: Tenant isolation key.

        Returns:
            :class:`StudentDocument` or ``None``.
        """
        stmt = (
            self._school_query(school_id)
            .where(
                StudentDocument.id == document_id,
                StudentDocument.student_id == student_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_storage_path(
        self, storage_path: str, school_id: int,
    ) -> StudentDocument | None:
        """
        Deduplication check before registering a new document.

        Returns the record if this exact R2 storage path has already been
        registered for this school.

        Args:
            storage_path: Object-storage key.
            school_id: Tenant isolation key.

        Returns:
            :class:`StudentDocument` or ``None``.
        """
        stmt = self._school_query(school_id).where(
            StudentDocument.storage_path == storage_path,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Domain-specific mutations
    # ------------------------------------------------------------------

    async def mark_verified(
        self,
        document_id: int,
        student_id: int,
        school_id: int,
        verified_by: UUID,
    ) -> StudentDocument | None:
        """
        Mark a document as verified.

        Sets ``is_verified = True``, ``verified_by``, and
        ``verified_at = now()`` on the target document.

        Args:
            document_id: Document primary key.
            student_id: Owning student.
            school_id: Tenant isolation key.
            verified_by: UUID of the staff member verifying.

        Returns:
            Updated :class:`StudentDocument`, or ``None`` if not found.
        """
        doc = await self.get_by_id_for_student(document_id, student_id, school_id)
        if doc is None:
            return None

        doc.is_verified = True
        doc.verified_by = verified_by
        doc.verified_at = dt.datetime.now(dt.timezone.utc)  # noqa: UP017 — 3.10 compat

        await self.session.flush()
        await self.session.refresh(doc)
        return doc

    # ------------------------------------------------------------------
    # Count / aggregation
    # ------------------------------------------------------------------

    async def count_by_document_type(
        self, student_id: int, school_id: int,
    ) -> dict[str, int]:
        """
        Count documents grouped by ``document_type`` for a student.

        Used for the document completion checklist in the student detail view.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.

        Returns:
            Dict mapping each ``document_type`` to its count.
        """
        stmt = (
            select(
                StudentDocument.document_type,
                func.count().label("cnt"),
            )
            .where(
                StudentDocument.student_id == student_id,
            )
            .group_by(StudentDocument.document_type)
        )
        stmt = self._apply_school_filter(stmt, school_id)
        result = await self.session.execute(stmt)
        return {row.document_type: row.cnt for row in result.all()}

    # ------------------------------------------------------------------
    # Verification dashboard
    # ------------------------------------------------------------------

    async def list_unverified_documents(
        self,
        school_id: int,
        *,
        student_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[StudentDocument]:
        """
        List documents pending verification for the school.

        Powers the admin/principal document-verification dashboard.  Ordered
        by ``uploaded_at DESC`` so the most recent uploads appear first.

        Args:
            school_id: Tenant isolation key.
            student_id: Optional filter to narrow results to one student.
            offset: Pagination offset.
            limit: Maximum rows to return (default 50).

        Returns:
            List of :class:`StudentDocument` where ``is_verified`` is False.
        """
        stmt = (
            self._school_query(school_id)
            .where(StudentDocument.is_verified.is_(False))
            .order_by(StudentDocument.uploaded_at.desc())
            .offset(offset)
            .limit(limit)
        )
        if student_id is not None:
            stmt = stmt.where(StudentDocument.student_id == student_id)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())


# ======================================================================
# 4. ClassHistoryRepository
# ======================================================================


class ClassHistoryRepository(BaseRepository[ClassHistory]):
    """
    Data-access layer for the ``class_history`` table.

    Direct ``school_id`` column — standard tenant filtering applies.
    PK is ``id`` (BIGINT, autoincrement).

    **Append-only audit trail.** There is no ``update()`` method for
    arbitrary fields. The only mutation allowed after insertion is
    setting ``is_current = False`` via :meth:`deactivate_all_for_student`.
    """

    model = ClassHistory
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False    # never soft-delete history
    default_order_field = "moved_at"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _school_query(self, school_id: int):
        """Base SELECT with tenant filter applied."""
        stmt = self._base_query()
        return self._apply_school_filter(stmt, school_id)

    # ------------------------------------------------------------------
    # Domain-specific reads
    # ------------------------------------------------------------------

    async def get_current_assignment(
        self, student_id: int, school_id: int,
    ) -> ClassHistory | None:
        """
        Return the record where ``is_current = True`` for a student.

        This is the student's active class assignment.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.

        Returns:
            :class:`ClassHistory` or ``None`` if no current assignment.
        """
        stmt = (
            self._school_query(school_id)
            .where(
                ClassHistory.student_id == student_id,
                ClassHistory.is_current.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_history_for_student(
        self, student_id: int, school_id: int,
    ) -> list[ClassHistory]:
        """
        Full chronological audit trail for a student.

        No pagination — class history is bounded (~15 years max).

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.

        Returns:
            List of :class:`ClassHistory` ordered by ``moved_at`` DESC.
        """
        stmt = (
            self._school_query(school_id)
            .where(ClassHistory.student_id == student_id)
            .order_by(ClassHistory.moved_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_academic_year(
        self,
        student_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> ClassHistory | None:
        """
        Retrieve the history record for a specific academic year.

        Args:
            student_id: Target student.
            academic_year_id: Academic year FK.
            school_id: Tenant isolation key.

        Returns:
            :class:`ClassHistory` or ``None``.
        """
        stmt = (
            self._school_query(school_id)
            .where(
                ClassHistory.student_id == student_id,
                ClassHistory.academic_year_id == academic_year_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_current_by_class(
        self, class_id: int, school_id: int,
    ) -> list[ClassHistory]:
        """
        All ``is_current = True`` records for a specific class.

        Used to build a class roster from history records.

        Args:
            class_id: Target class.
            school_id: Tenant isolation key.

        Returns:
            List of :class:`ClassHistory` records.
        """
        stmt = (
            self._school_query(school_id)
            .where(
                ClassHistory.class_id == class_id,
                ClassHistory.is_current.is_(True),
            )
            .order_by(ClassHistory.student_id.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Domain-specific mutations
    # ------------------------------------------------------------------

    async def deactivate_all_for_student(
        self, student_id: int, school_id: int,
    ) -> None:
        """
        Set ``is_current = False`` on ALL history records for a student.

        Must be called before inserting a new ``ClassHistory`` record when
        reassigning a student. Uses a single bulk UPDATE statement. The
        subsequent INSERT happens in the service layer within the same
        transaction.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.
        """
        stmt = (
            update(ClassHistory)
            .where(
                ClassHistory.student_id == student_id,
                ClassHistory.school_id == school_id,
            )
            .values(is_current=False)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    # ------------------------------------------------------------------
    # Count
    # ------------------------------------------------------------------

    async def count_history_for_student(
        self, student_id: int, school_id: int,
    ) -> int:
        """
        Count total history records for a student across all academic years.

        Used by the service to determine if this is the student's first
        assignment or a promotion.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.

        Returns:
            Number of history records.
        """
        stmt = (
            select(func.count())
            .select_from(ClassHistory)
            .where(
                ClassHistory.student_id == student_id,
                ClassHistory.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0


# ======================================================================
# 5. StudentMeasurementRepository
# ======================================================================


class StudentMeasurementRepository(BaseRepository[StudentMeasurement]):
    """
    Data-access layer for the ``student_measurements`` table.

    Direct ``school_id`` column — standard tenant filtering applies.
    PK is ``id`` (integer, autoincrement).

    ``student_id`` is UNIQUE — each student has at most one measurement
    record.  The :meth:`upsert` method handles the create-or-update logic.
    """

    model = StudentMeasurement
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "measured_date"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _school_query(self, school_id: int):
        """Base SELECT with tenant filter applied."""
        stmt = self._base_query()
        return self._apply_school_filter(stmt, school_id)

    # ------------------------------------------------------------------
    # Domain-specific reads
    # ------------------------------------------------------------------

    async def get_by_student(
        self, student_id: int, school_id: int,
    ) -> StudentMeasurement | None:
        """
        Return the measurement record for a student.

        Returns ``None`` if no measurements have been recorded yet.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.

        Returns:
            :class:`StudentMeasurement` or ``None``.
        """
        stmt = self._school_query(school_id).where(
            StudentMeasurement.student_id == student_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Domain-specific mutations
    # ------------------------------------------------------------------

    async def upsert(
        self,
        student_id: int,
        school_id: int,
        data: dict[str, Any],
    ) -> StudentMeasurement:
        """
        Create or update the measurement record for a student.

        Implements upsert logic for the UNIQUE ``student_id`` constraint:

        - If no record exists → INSERT with provided fields plus
          ``student_id``, ``school_id``, and ``measured_date``.
        - If a record exists → UPDATE only the fields present in ``data``
          (skip ``None`` values).

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.
            data: Field → value mapping (e.g. ``shirt_size``,
                ``trouser_skirt_size``, ``shoe_size``, ``measured_date``).

        Returns:
            The created or updated :class:`StudentMeasurement`.
        """
        existing = await self.get_by_student(student_id, school_id)

        if existing is None:
            # INSERT path
            record = StudentMeasurement(
                student_id=student_id,
                school_id=school_id,
                **data,
            )
            self.session.add(record)
            await self.session.flush()
            await self.session.refresh(record)
            return record

        # UPDATE path — apply only non-None values
        for key, value in data.items():
            if value is not None:
                setattr(existing, key, value)

        await self.session.flush()
        await self.session.refresh(existing)
        return existing

    # ------------------------------------------------------------------
    # Existence check
    # ------------------------------------------------------------------

    async def exists_for_student(
        self, student_id: int, school_id: int,
    ) -> bool:
        """
        Check whether a measurement record exists for a student.

        Args:
            student_id: Target student.
            school_id: Tenant isolation key.

        Returns:
            ``True`` if a record exists.
        """
        stmt = (
            select(func.count())
            .select_from(StudentMeasurement)
            .where(
                StudentMeasurement.student_id == student_id,
            )
            .limit(1)
        )
        stmt = self._apply_school_filter(stmt, school_id)
        result = await self.session.execute(stmt)
        return (result.scalar() or 0) > 0
