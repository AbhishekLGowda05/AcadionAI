"""
HR Module — Repository Layer

Data-access classes for the Human Resources module (Module 9).
These repositories extend ``BaseRepository`` and provide domain-specific
query methods for teacher management, attendance tracking, leave/development,
and staff collaboration.

Architecture rules enforced:
  • ``session.flush()`` on every mutation — never ``session.commit()``
  • ``school_id`` in every WHERE clause on school-scoped tables
  • ``IntegrityError`` → ``DuplicateResourceError`` translation
  • ORM instances returned — never dicts or Pydantic schemas
  • All methods are ``async def``; all session calls are ``await``ed
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload

from app.core.exceptions import DuplicateResourceError
from app.core.logging import get_logger
from app.db.base_repository import BaseRepository

if TYPE_CHECKING:
    import uuid

from app.modules.hr.models.attendance import (
    StaffAttendance,
    StaffLateArrival,
    StaffShift,
    StaffShiftAssignment,
)
from app.modules.hr.models.biometric import BiometricDevice, BiometricLog
from app.modules.hr.models.collaboration import (
    StaffInventoryAssignment,
    StaffTask,
    StaffWallComment,
    StaffWallLike,
    StaffWallPost,
)
from app.modules.hr.models.development import (
    StaffFeedback,
    StaffFeedbackCycle,
    StaffProfessionalDevelopment,
)
from app.modules.hr.models.leaves import StaffLeave
from app.modules.hr.models.teacher import EmploymentStatus, Teacher, TeacherSubject

logger = get_logger(__name__)


# ======================================================================
# TeacherRepository
# ======================================================================


class TeacherRepository(BaseRepository[Teacher]):
    """
    Data access for Teacher, EmploymentStatus, and TeacherSubject models.

    BaseRepository already provides: get(), list(), create(), update(),
    delete(), exists(), exists_by(), count(), bulk_create(), bulk_update().
    """

    model = Teacher
    pk_field = "teacher_id"
    school_id_field = "school_id"
    supports_soft_delete = True

    # ------------------------------------------------------------------
    # Teacher-specific queries
    # ------------------------------------------------------------------

    async def get_by_user_id(
        self,
        school_id: int,
        user_id: uuid.UUID,
    ) -> Teacher | None:
        """Fetch a teacher by their linked ``user_id``."""
        stmt = (
            self._base_query()
            .where(Teacher.school_id == school_id)
            .where(Teacher.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_active(
        self,
        school_id: int,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Teacher]:
        """Return all non-deleted, active teachers for a school.

        Loads ``employment_status`` via joinedload.
        Uses the ``ix_teachers_school_active`` index.
        """
        stmt = (
            self._base_query()
            .options(joinedload(Teacher.employment_status))
            .where(Teacher.school_id == school_id)
            .where(Teacher.is_active.is_(True))
            .order_by(Teacher.teacher_id.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all())

    async def get_with_subjects(
        self,
        school_id: int,
        teacher_id: int,
    ) -> Teacher | None:
        """Fetch a teacher and eagerly load their subjects list."""
        stmt = (
            self._base_query()
            .options(selectinload(Teacher.subjects))
            .where(Teacher.school_id == school_id)
            .where(Teacher.teacher_id == teacher_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def deactivate(
        self,
        school_id: int,
        teacher_id: int,
    ) -> Teacher | None:
        """Set ``is_active=False`` on a teacher (does NOT soft-delete)."""
        stmt = (
            self._base_query()
            .where(Teacher.school_id == school_id)
            .where(Teacher.teacher_id == teacher_id)
        )
        result = await self.session.execute(stmt)
        teacher = result.scalar_one_or_none()
        if teacher is None:
            return None
        teacher.is_active = False
        await self.session.flush()
        await self.session.refresh(teacher)
        return teacher

    async def reactivate(
        self,
        school_id: int,
        teacher_id: int,
    ) -> Teacher | None:
        """Set ``is_active=True`` on a teacher."""
        stmt = (
            self._base_query()
            .where(Teacher.school_id == school_id)
            .where(Teacher.teacher_id == teacher_id)
        )
        result = await self.session.execute(stmt)
        teacher = result.scalar_one_or_none()
        if teacher is None:
            return None
        teacher.is_active = True
        await self.session.flush()
        await self.session.refresh(teacher)
        return teacher

    # ------------------------------------------------------------------
    # EmploymentStatus methods
    # ------------------------------------------------------------------

    async def list_statuses(
        self,
        school_id: int,
    ) -> list[EmploymentStatus]:
        """Return all employment statuses for a school."""
        stmt = (
            select(EmploymentStatus)
            .where(EmploymentStatus.school_id == school_id)
            .order_by(EmploymentStatus.status_name.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_status(
        self,
        school_id: int,
        status_id: int,
    ) -> EmploymentStatus | None:
        """Fetch a single employment status by PK."""
        stmt = (
            select(EmploymentStatus)
            .where(EmploymentStatus.school_id == school_id)
            .where(EmploymentStatus.status_id == status_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_status(
        self,
        school_id: int,
        status_name: str,
        description: str | None,
        is_active: bool,
    ) -> EmploymentStatus:
        """Create an employment status. IntegrityError → DuplicateResourceError."""
        try:
            instance = EmploymentStatus(
                school_id=school_id,
                status_name=status_name,
                description=description,
                is_active=is_active,
            )
            self.session.add(instance)
            await self.session.flush()
            await self.session.refresh(instance)
            return instance
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._translate_integrity_error(
                exc, resource_type="EmploymentStatus", conflicting_field="status_name",
            ) from exc

    async def update_status(
        self,
        school_id: int,
        status_id: int,
        updates: dict[str, Any],
    ) -> EmploymentStatus | None:
        """Update an employment status. Returns None if not found."""
        status = await self.get_status(school_id, status_id)
        if status is None:
            return None
        for key, value in updates.items():
            setattr(status, key, value)
        await self.session.flush()
        await self.session.refresh(status)
        return status

    # ------------------------------------------------------------------
    # TeacherSubject methods
    # ------------------------------------------------------------------

    async def get_subjects(
        self,
        school_id: int,
        teacher_id: int,
    ) -> list[TeacherSubject]:
        """Return all TeacherSubject records for a teacher, enforcing school isolation."""
        stmt = (
            select(TeacherSubject)
            .join(Teacher, TeacherSubject.teacher_id == Teacher.teacher_id)
            .where(Teacher.school_id == school_id)
            .where(Teacher.is_deleted.is_(False))
            .where(TeacherSubject.teacher_id == teacher_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def assign_subject(
        self,
        school_id: int,
        teacher_id: int,
        subject_id: int,
        is_primary: bool,
        proficiency_level: str,
        years_teaching_subject: int,
        certification_number: str | None,
    ) -> TeacherSubject:
        """Assign a subject to a teacher.

        If ``is_primary=True``, first clear ``is_primary`` on all existing
        TeacherSubject records for this teacher before inserting.
        """
        # Verify teacher belongs to school
        teacher = await self.get(teacher_id, school_id=school_id)
        if teacher is None:
            raise DuplicateResourceError(
                resource_type="Teacher",
                conflicting_field="teacher_id",
                details={"reason": "Teacher not found in this school"},
            )

        # Clear existing primary if setting a new primary (school-scoped via JOIN)
        if is_primary:
            school_scoped_ids = (
                select(TeacherSubject.id)
                .join(Teacher, TeacherSubject.teacher_id == Teacher.teacher_id)
                .where(
                    Teacher.school_id == school_id,
                    TeacherSubject.teacher_id == teacher_id,
                    TeacherSubject.is_primary.is_(True),
                )
                .scalar_subquery()
            )
            clear_stmt = (
                update(TeacherSubject)
                .where(TeacherSubject.id.in_(school_scoped_ids))
                .values(is_primary=False)
            )
            await self.session.execute(clear_stmt)
            await self.session.flush()

        try:
            instance = TeacherSubject(
                teacher_id=teacher_id,
                subject_id=subject_id,
                is_primary=is_primary,
                proficiency_level=proficiency_level,
                years_teaching_subject=years_teaching_subject,
                certification_number=certification_number,
            )
            self.session.add(instance)
            await self.session.flush()
            await self.session.refresh(instance)
            return instance
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._translate_integrity_error(
                exc, resource_type="TeacherSubject", conflicting_field="subject_id",
            ) from exc

    async def remove_subject(
        self,
        school_id: int,
        teacher_id: int,
        subject_assignment_id: int,
    ) -> bool:
        """Remove a teacher-subject assignment. Returns True if deleted."""
        # Verify school isolation via JOIN to teachers
        stmt = (
            select(TeacherSubject)
            .join(Teacher, TeacherSubject.teacher_id == Teacher.teacher_id)
            .where(Teacher.school_id == school_id)
            .where(Teacher.is_deleted.is_(False))
            .where(TeacherSubject.teacher_id == teacher_id)
            .where(TeacherSubject.id == subject_assignment_id)
        )
        result = await self.session.execute(stmt)
        instance = result.scalar_one_or_none()
        if instance is None:
            return False

        await self.session.delete(instance)
        await self.session.flush()
        return True

    async def update_subject(
        self,
        school_id: int,
        teacher_subject_id: int,
        updates: dict[str, Any],
    ) -> TeacherSubject | None:
        """Update a teacher subject record.

        If ``is_primary=True`` in updates, clear existing primary first.
        """
        # Fetch with school isolation via JOIN
        stmt = (
            select(TeacherSubject)
            .join(Teacher, TeacherSubject.teacher_id == Teacher.teacher_id)
            .where(Teacher.school_id == school_id)
            .where(Teacher.is_deleted.is_(False))
            .where(TeacherSubject.id == teacher_subject_id)
        )
        result = await self.session.execute(stmt)
        instance = result.scalar_one_or_none()
        if instance is None:
            return None

        # Clear existing primary if setting this as primary (school-scoped via JOIN)
        if updates.get("is_primary") is True:
            school_scoped_ids = (
                select(TeacherSubject.id)
                .join(Teacher, TeacherSubject.teacher_id == Teacher.teacher_id)
                .where(
                    Teacher.school_id == school_id,
                    TeacherSubject.teacher_id == instance.teacher_id,
                    TeacherSubject.id != teacher_subject_id,
                    TeacherSubject.is_primary.is_(True),
                )
                .scalar_subquery()
            )
            clear_stmt = (
                update(TeacherSubject)
                .where(TeacherSubject.id.in_(school_scoped_ids))
                .values(is_primary=False)
            )
            await self.session.execute(clear_stmt)
            await self.session.flush()

        for key, value in updates.items():
            setattr(instance, key, value)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    # ------------------------------------------------------------------
    # Filtered teacher list with nested subjects
    # ------------------------------------------------------------------

    async def list_teachers_filtered(
        self,
        school_id: int,
        subject_id: int | None = None,
        is_active: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """Return teachers with nested subject assignments.

        Optionally filter by subject_id (only teachers who teach that subject)
        and/or is_active status.  Results include joined profile data and a
        nested ``subjects`` list per teacher.
        """
        # Build dynamic SQL fragments
        params: dict = {"school_id": school_id, "limit": limit, "offset": offset}
        extra_clauses = ""

        if subject_id is not None:
            extra_clauses += (
                " AND EXISTS ("
                "   SELECT 1 FROM teacher_subjects ts"
                "   WHERE ts.teacher_id = t.teacher_id AND ts.subject_id = :subject_id"
                " )"
            )
            params["subject_id"] = subject_id

        if is_active is not None:
            extra_clauses += " AND t.is_active = :is_active"
            params["is_active"] = is_active

        full_sql = text(
            f"""
            SELECT t.teacher_id, t.user_id, t.school_id, t.department,
                   t.subject_specialization, t.hire_date, t.employment_status_id,
                   t.years_of_experience, t.is_certified, t.is_active,
                   t.designation, t.employee_id,
                   p.first_name, p.last_name, p.profile_picture_url
            FROM teachers t
            JOIN profiles p ON t.user_id = p.user_id
            WHERE t.school_id = :school_id
              AND t.is_deleted = false
              {extra_clauses}
            ORDER BY p.last_name, p.first_name
            LIMIT :limit OFFSET :offset
            """
        )
        result = await self.session.execute(full_sql, params)
        teacher_rows = [dict(row._mapping) for row in result]

        if not teacher_rows:
            return []

        # Batch-fetch subject assignments for all teachers
        teacher_ids = [t["teacher_id"] for t in teacher_rows]
        subject_sql = text("""
            SELECT ts.id AS assignment_id, ts.teacher_id, ts.subject_id,
                   ts.is_primary, s.name AS subject_name
            FROM teacher_subjects ts
            LEFT JOIN subjects s ON ts.subject_id = s.subject_id
            WHERE ts.teacher_id = ANY(:teacher_ids)
        """)
        sub_result = await self.session.execute(subject_sql, {"teacher_ids": teacher_ids})
        sub_rows = [dict(row._mapping) for row in sub_result]

        # Group subjects by teacher_id
        subjects_by_teacher: dict[int, list[dict]] = {}
        for sr in sub_rows:
            tid = sr["teacher_id"]
            subjects_by_teacher.setdefault(tid, []).append(sr)

        # Nest subjects into each teacher dict
        for teacher in teacher_rows:
            teacher["subjects"] = subjects_by_teacher.get(teacher["teacher_id"], [])

        return teacher_rows

    # ------------------------------------------------------------------
    # Teacher timetable (cross-module — raw SQL only)
    # ------------------------------------------------------------------

    async def get_teacher_timetable(
        self,
        teacher_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> list[dict]:
        """Return a teacher's weekly timetable schedule.

        NEVER imports Timetable ORM — uses SQLAlchemy text() directly.
        """
        query = text("""
            SELECT
                t.timetable_id,
                t.day_of_week,
                t.period_id,
                t.class_id,
                t.subject_id,
                cp.name        AS period_name,
                cp.start_time,
                cp.end_time,
                cl.grade_level,
                cl.section,
                sub.name       AS subject_name
            FROM timetable t
            LEFT JOIN class_periods cp  ON t.period_id  = cp.period_id
            LEFT JOIN classes cl        ON t.class_id   = cl.class_id
            LEFT JOIN subjects sub      ON t.subject_id = sub.subject_id
            WHERE t.teacher_id       = :teacher_id
              AND t.school_id        = :school_id
              AND t.academic_year_id = :academic_year_id
            ORDER BY
                CASE t.day_of_week
                    WHEN 'Monday'    THEN 1
                    WHEN 'Tuesday'   THEN 2
                    WHEN 'Wednesday' THEN 3
                    WHEN 'Thursday'  THEN 4
                    WHEN 'Friday'    THEN 5
                    WHEN 'Saturday'  THEN 6
                    WHEN 'Sunday'    THEN 7
                END,
                cp.start_time
        """)
        result = await self.session.execute(
            query,
            {
                "teacher_id": teacher_id,
                "school_id": school_id,
                "academic_year_id": academic_year_id,
            },
        )
        rows = result.mappings().all()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Teacher classes (cross-module — raw SQL only)
    # ------------------------------------------------------------------

    async def get_teacher_classes(
        self,
        teacher_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> list[dict]:
        """Return distinct classes a teacher is scheduled to teach.

        NEVER imports Timetable ORM — uses SQLAlchemy text() directly.
        """
        query = text("""
            SELECT DISTINCT
                t.class_id,
                cl.grade_level,
                cl.section,
                t.subject_id,
                sub.name AS subject_name
            FROM timetable t
            JOIN classes cl      ON t.class_id   = cl.class_id
            LEFT JOIN subjects sub ON t.subject_id = sub.subject_id
            WHERE t.teacher_id       = :teacher_id
              AND t.school_id        = :school_id
              AND t.academic_year_id = :academic_year_id
            ORDER BY cl.grade_level, cl.section
        """)
        result = await self.session.execute(
            query,
            {
                "teacher_id": teacher_id,
                "school_id": school_id,
                "academic_year_id": academic_year_id,
            },
        )
        rows = result.mappings().all()
        return [dict(row) for row in rows]


# ======================================================================
# AttendanceRepository
# ======================================================================


class AttendanceRepository(BaseRepository[StaffAttendance]):
    """
    Data access for StaffShift, StaffShiftAssignment, StaffAttendance,
    and StaffLateArrival models.
    """

    model = StaffAttendance
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False

    # ------------------------------------------------------------------
    # Shift methods
    # ------------------------------------------------------------------

    async def list_shifts(
        self,
        school_id: int,
    ) -> list[StaffShift]:
        """Return all shifts for a school, ordered by shift_name."""
        stmt = (
            select(StaffShift)
            .where(StaffShift.school_id == school_id)
            .order_by(StaffShift.shift_name.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_shift(
        self,
        school_id: int,
        shift_id: int,
    ) -> StaffShift | None:
        """Fetch a single shift by PK."""
        stmt = (
            select(StaffShift)
            .where(StaffShift.school_id == school_id)
            .where(StaffShift.id == shift_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_default_shift(
        self,
        school_id: int,
    ) -> StaffShift | None:
        """Return the shift where ``is_default=True`` for this school."""
        stmt = (
            select(StaffShift)
            .where(StaffShift.school_id == school_id)
            .where(StaffShift.is_default.is_(True))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_shift(
        self,
        school_id: int,
        shift_name: str,
        start_time: datetime.time,
        end_time: datetime.time,
        grace_period_minutes: int,
        half_day_late_minutes: int,
        is_default: bool,
    ) -> StaffShift:
        """Create a shift. If ``is_default=True``, clear other defaults first."""
        if is_default:
            clear_stmt = (
                update(StaffShift)
                .where(StaffShift.school_id == school_id)
                .where(StaffShift.is_default.is_(True))
                .values(is_default=False)
            )
            await self.session.execute(clear_stmt)
            await self.session.flush()

        try:
            instance = StaffShift(
                school_id=school_id,
                shift_name=shift_name,
                start_time=start_time,
                end_time=end_time,
                grace_period_minutes=grace_period_minutes,
                half_day_late_minutes=half_day_late_minutes,
                is_default=is_default,
            )
            self.session.add(instance)
            await self.session.flush()
            await self.session.refresh(instance)
            return instance
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._translate_integrity_error(
                exc, resource_type="StaffShift", conflicting_field="shift_name",
            ) from exc

    async def update_shift(
        self,
        school_id: int,
        shift_id: int,
        updates: dict[str, Any],
    ) -> StaffShift | None:
        """Update a shift. If ``is_default=True`` in updates, clear others."""
        shift = await self.get_shift(school_id, shift_id)
        if shift is None:
            return None

        if updates.get("is_default") is True:
            clear_stmt = (
                update(StaffShift)
                .where(StaffShift.school_id == school_id)
                .where(StaffShift.id != shift_id)
                .where(StaffShift.is_default.is_(True))
                .values(is_default=False)
            )
            await self.session.execute(clear_stmt)
            await self.session.flush()

        for key, value in updates.items():
            setattr(shift, key, value)
        await self.session.flush()
        await self.session.refresh(shift)
        return shift

    # ------------------------------------------------------------------
    # Shift assignment methods
    # ------------------------------------------------------------------

    async def get_user_shift(
        self,
        school_id: int,
        user_id: uuid.UUID,
    ) -> StaffShiftAssignment | None:
        """Get current shift assignment for a user. Load shift via joinedload."""
        stmt = (
            select(StaffShiftAssignment)
            .options(joinedload(StaffShiftAssignment.shift))
            .where(StaffShiftAssignment.school_id == school_id)
            .where(StaffShiftAssignment.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def assign_shift_to_user(
        self,
        school_id: int,
        user_id: uuid.UUID,
        shift_id: int,
        effective_from: datetime.date | None = None,
    ) -> StaffShiftAssignment:
        """UPSERT — INSERT or UPDATE using PostgreSQL ON CONFLICT."""
        eff_from = effective_from or datetime.datetime.now(tz=datetime.timezone.utc).date()
        stmt = (
            pg_insert(StaffShiftAssignment)
            .values(
                school_id=school_id,
                user_id=user_id,
                shift_id=shift_id,
                effective_from=eff_from,
            )
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={
                    "shift_id": shift_id,
                    "effective_from": eff_from,
                    "school_id": school_id,
                },
            )
            .returning(StaffShiftAssignment)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        row = result.scalar_one()
        await self.session.refresh(row)
        return row

    # ------------------------------------------------------------------
    # Attendance methods
    # ------------------------------------------------------------------

    async def get_attendance_by_date(
        self,
        school_id: int,
        user_id: uuid.UUID,
        attendance_date: datetime.date,
    ) -> StaffAttendance | None:
        """Get a specific day's attendance for a user."""
        stmt = (
            select(StaffAttendance)
            .where(StaffAttendance.school_id == school_id)
            .where(StaffAttendance.user_id == user_id)
            .where(StaffAttendance.attendance_date == attendance_date)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_or_create_attendance(
        self,
        school_id: int,
        user_id: uuid.UUID,
        attendance_date: datetime.date,
    ) -> tuple[StaffAttendance, bool]:
        """Get existing attendance record or create a new one with status='absent'.

        Returns ``(record, created_bool)``.
        """
        existing = await self.get_attendance_by_date(school_id, user_id, attendance_date)
        if existing is not None:
            return existing, False

        instance = StaffAttendance(
            school_id=school_id,
            user_id=user_id,
            attendance_date=attendance_date,
            status="absent",
        )
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance, True

    async def update_attendance(
        self,
        school_id: int,
        attendance_id: int,
        updates: dict[str, Any],
    ) -> StaffAttendance | None:
        """Update an attendance record. Verifies school_id."""
        stmt = (
            select(StaffAttendance)
            .where(StaffAttendance.school_id == school_id)
            .where(StaffAttendance.id == attendance_id)
        )
        result = await self.session.execute(stmt)
        instance = result.scalar_one_or_none()
        if instance is None:
            return None

        for key, value in updates.items():
            setattr(instance, key, value)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def get_attendance_range(
        self,
        school_id: int,
        user_id: uuid.UUID,
        start_date: datetime.date,
        end_date: datetime.date,
    ) -> list[StaffAttendance]:
        """Return all attendance records for a user in a date range."""
        stmt = (
            select(StaffAttendance)
            .where(StaffAttendance.school_id == school_id)
            .where(StaffAttendance.user_id == user_id)
            .where(StaffAttendance.attendance_date >= start_date)
            .where(StaffAttendance.attendance_date <= end_date)
            .order_by(StaffAttendance.attendance_date.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_daily_attendance(
        self,
        school_id: int,
        attendance_date: datetime.date,
        *,
        limit: int = 200,
        offset: int = 0,
    ) -> list[StaffAttendance]:
        """Return all staff attendance for a school on a specific date."""
        stmt = (
            select(StaffAttendance)
            .where(StaffAttendance.school_id == school_id)
            .where(StaffAttendance.attendance_date == attendance_date)
            .order_by(StaffAttendance.id.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_monthly_stats_raw(
        self,
        school_id: int,
        user_id: uuid.UUID,
        month: int,
        year: int,
    ) -> list[StaffAttendance]:
        """Return all attendance records for a user in a given month/year."""
        start_date = datetime.date(year, month, 1)
        # Compute last day of month
        if month == 12:
            end_date = datetime.date(year + 1, 1, 1) - datetime.timedelta(days=1)
        else:
            end_date = datetime.date(year, month + 1, 1) - datetime.timedelta(days=1)

        return await self.get_attendance_range(school_id, user_id, start_date, end_date)

    # ------------------------------------------------------------------
    # Late arrival methods
    # ------------------------------------------------------------------

    async def create_late_arrival(
        self,
        school_id: int,
        user_id: uuid.UUID,
        arrival_date: datetime.date,
        arrival_time: datetime.time,
        late_duration_minutes: int | None,
        reason: str | None = None,
    ) -> StaffLateArrival:
        """Create a late arrival record."""
        instance = StaffLateArrival(
            school_id=school_id,
            user_id=user_id,
            arrival_date=arrival_date,
            arrival_time=arrival_time,
            late_duration_minutes=late_duration_minutes,
            reason=reason,
        )
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def list_late_arrivals(
        self,
        school_id: int,
        user_id: uuid.UUID | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffLateArrival]:
        """List late arrivals. If ``user_id`` provided, filter to that user."""
        stmt = (
            select(StaffLateArrival)
            .where(StaffLateArrival.school_id == school_id)
        )
        if user_id is not None:
            stmt = stmt.where(StaffLateArrival.user_id == user_id)
        stmt = stmt.order_by(StaffLateArrival.recorded_at.desc()).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def excuse_late_arrival(
        self,
        school_id: int,
        late_arrival_id: int,
        reason: str | None,
    ) -> StaffLateArrival | None:
        """Set ``is_excused=True`` and optionally update reason."""
        stmt = (
            select(StaffLateArrival)
            .where(StaffLateArrival.school_id == school_id)
            .where(StaffLateArrival.id == late_arrival_id)
        )
        result = await self.session.execute(stmt)
        instance = result.scalar_one_or_none()
        if instance is None:
            return None

        instance.is_excused = True
        if reason is not None:
            instance.reason = reason
        await self.session.flush()
        await self.session.refresh(instance)
        return instance


# ======================================================================
# BiometricRepository
# ======================================================================


class BiometricRepository(BaseRepository[BiometricDevice]):
    """Data access for BiometricDevice and BiometricLog models."""

    model = BiometricDevice
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False

    # ------------------------------------------------------------------
    # Device methods
    # ------------------------------------------------------------------

    async def list_devices(
        self,
        school_id: int,
    ) -> list[BiometricDevice]:
        """Return all biometric devices for a school."""
        stmt = (
            select(BiometricDevice)
            .where(BiometricDevice.school_id == school_id)
            .order_by(BiometricDevice.device_name.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_device(
        self,
        school_id: int,
        device_id: int,
    ) -> BiometricDevice | None:
        """Fetch a single device by PK."""
        stmt = (
            select(BiometricDevice)
            .where(BiometricDevice.school_id == school_id)
            .where(BiometricDevice.id == device_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_device(
        self,
        school_id: int,
        **kwargs: Any,
    ) -> BiometricDevice:
        """Create a biometric device."""
        try:
            instance = BiometricDevice(school_id=school_id, **kwargs)
            self.session.add(instance)
            await self.session.flush()
            await self.session.refresh(instance)
            return instance
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._translate_integrity_error(
                exc, resource_type="BiometricDevice", conflicting_field="device_serial",
            ) from exc

    async def update_device(
        self,
        school_id: int,
        device_id: int,
        updates: dict[str, Any],
    ) -> BiometricDevice | None:
        """Update a device. Returns None if not found."""
        device = await self.get_device(school_id, device_id)
        if device is None:
            return None
        for key, value in updates.items():
            setattr(device, key, value)
        await self.session.flush()
        await self.session.refresh(device)
        return device

    async def update_last_sync(
        self,
        school_id: int,
        device_id: int,
    ) -> None:
        """Set ``last_sync_at = now()`` on a device record."""
        stmt = (
            update(BiometricDevice)
            .where(BiometricDevice.school_id == school_id)
            .where(BiometricDevice.id == device_id)
            .values(last_sync_at=func.now())
        )
        await self.session.execute(stmt)
        await self.session.flush()

    # ------------------------------------------------------------------
    # Log methods
    # ------------------------------------------------------------------

    async def bulk_insert_logs(
        self,
        school_id: int,
        device_id: int,
        logs: list[dict[str, Any]],
    ) -> int:
        """Bulk insert biometric log entries using SQLAlchemy Core INSERT.

        Each dict in ``logs`` should contain: ``biometric_user_id``,
        ``log_timestamp``, ``direction``.  ``school_id`` and ``device_id``
        are added automatically.

        Returns count of inserted rows.
        """
        if not logs:
            return 0

        rows = [
            {
                **log_entry,
                "school_id": school_id,
                "device_id": device_id,
            }
            for log_entry in logs
        ]
        stmt = pg_insert(BiometricLog).values(rows)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount  # type: ignore[return-value]

    async def get_unprocessed_logs(
        self,
        school_id: int,
        device_id: int,
        *,
        limit: int = 500,
    ) -> list[BiometricLog]:
        """Return logs where ``processed=False`` for a device.

        Ordered by ``log_timestamp ASC`` (chronological — required for
        correct in/out pairing).
        """
        stmt = (
            select(BiometricLog)
            .where(BiometricLog.school_id == school_id)
            .where(BiometricLog.device_id == device_id)
            .where(BiometricLog.processed.is_(False))
            .order_by(BiometricLog.log_timestamp.asc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def mark_logs_processed(
        self,
        school_id: int,
        log_ids: list[int],
    ) -> int:
        """Bulk-set ``processed=True`` on a list of log IDs.

        Returns count of updated rows.
        """
        if not log_ids:
            return 0

        stmt = (
            update(BiometricLog)
            .where(BiometricLog.school_id == school_id)
            .where(BiometricLog.id.in_(log_ids))
            .values(processed=True)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount  # type: ignore[return-value]


# ======================================================================
# LeaveAndDevelopmentRepository
# ======================================================================


class LeaveAndDevelopmentRepository(BaseRepository[StaffLeave]):
    """
    Data access for StaffLeave, StaffProfessionalDevelopment,
    StaffFeedbackCycle, and StaffFeedback models.
    """

    model = StaffLeave
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False

    # ------------------------------------------------------------------
    # Leave methods
    # ------------------------------------------------------------------

    async def create_leave(
        self,
        school_id: int,
        user_id: uuid.UUID,
        leave_type: str,
        start_date: datetime.date,
        end_date: datetime.date,
        reason: str | None,
    ) -> StaffLeave:
        """Create a leave request with ``status='pending'``."""
        instance = StaffLeave(
            school_id=school_id,
            user_id=user_id,
            leave_type=leave_type,
            start_date=start_date,
            end_date=end_date,
            reason=reason,
            status="pending",
        )
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def get_leave(
        self,
        school_id: int,
        leave_id: int,
    ) -> StaffLeave | None:
        """Fetch a single leave by PK."""
        stmt = (
            select(StaffLeave)
            .where(StaffLeave.school_id == school_id)
            .where(StaffLeave.id == leave_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_leaves(
        self,
        school_id: int,
        user_id: uuid.UUID | None = None,
        status: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffLeave]:
        """List leaves with optional filters for ``user_id`` and ``status``."""
        stmt = (
            select(StaffLeave)
            .where(StaffLeave.school_id == school_id)
        )
        if user_id is not None:
            stmt = stmt.where(StaffLeave.user_id == user_id)
        if status is not None:
            stmt = stmt.where(StaffLeave.status == status)
        stmt = stmt.order_by(StaffLeave.created_at.desc()).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_leaves(
        self,
        school_id: int,
        user_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> int:
        """Count leaves with optional filters."""
        stmt = (
            select(func.count())
            .select_from(StaffLeave)
            .where(StaffLeave.school_id == school_id)
        )
        if user_id is not None:
            stmt = stmt.where(StaffLeave.user_id == user_id)
        if status is not None:
            stmt = stmt.where(StaffLeave.status == status)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def get_pending_approvals(
        self,
        school_id: int,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffLeave]:
        """Return all pending leaves for a school, oldest first."""
        stmt = (
            select(StaffLeave)
            .where(StaffLeave.school_id == school_id)
            .where(StaffLeave.status == "pending")
            .order_by(StaffLeave.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_leave_status(
        self,
        school_id: int,
        leave_id: int,
        status: str,
        approved_by: uuid.UUID,
        approved_at: datetime.datetime,
    ) -> StaffLeave | None:
        """Update ``status``, ``approved_by``, and ``approved_at`` atomically."""
        leave = await self.get_leave(school_id, leave_id)
        if leave is None:
            return None
        leave.status = status
        leave.approved_by = approved_by
        leave.approved_at = approved_at
        await self.session.flush()
        await self.session.refresh(leave)
        return leave

    # ------------------------------------------------------------------
    # Professional development methods
    # ------------------------------------------------------------------

    async def create_development(
        self,
        school_id: int,
        user_id: uuid.UUID,
        **kwargs: Any,
    ) -> StaffProfessionalDevelopment:
        """Create a professional development record."""
        instance = StaffProfessionalDevelopment(
            school_id=school_id,
            user_id=user_id,
            **kwargs,
        )
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def list_development(
        self,
        school_id: int,
        user_id: uuid.UUID | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffProfessionalDevelopment]:
        """List professional development records."""
        stmt = (
            select(StaffProfessionalDevelopment)
            .where(StaffProfessionalDevelopment.school_id == school_id)
        )
        if user_id is not None:
            stmt = stmt.where(StaffProfessionalDevelopment.user_id == user_id)
        stmt = stmt.order_by(StaffProfessionalDevelopment.created_at.desc()).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_development(
        self,
        school_id: int,
        dev_id: int,
        updates: dict[str, Any],
    ) -> StaffProfessionalDevelopment | None:
        """Update a development record. Returns None if not found."""
        stmt = (
            select(StaffProfessionalDevelopment)
            .where(StaffProfessionalDevelopment.school_id == school_id)
            .where(StaffProfessionalDevelopment.id == dev_id)
        )
        result = await self.session.execute(stmt)
        instance = result.scalar_one_or_none()
        if instance is None:
            return None

        for key, value in updates.items():
            setattr(instance, key, value)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    # ------------------------------------------------------------------
    # Feedback cycle methods
    # ------------------------------------------------------------------

    async def create_feedback_cycle(
        self,
        school_id: int,
        cycle_name: str,
        start_date: datetime.date,
        end_date: datetime.date,
        is_active: bool,
    ) -> StaffFeedbackCycle:
        """Create a feedback cycle."""
        instance = StaffFeedbackCycle(
            school_id=school_id,
            cycle_name=cycle_name,
            start_date=start_date,
            end_date=end_date,
            is_active=is_active,
        )
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def get_feedback_cycle(
        self,
        school_id: int,
        cycle_id: int,
    ) -> StaffFeedbackCycle | None:
        """Fetch a single feedback cycle by PK."""
        stmt = (
            select(StaffFeedbackCycle)
            .where(StaffFeedbackCycle.school_id == school_id)
            .where(StaffFeedbackCycle.id == cycle_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_feedback_cycles(
        self,
        school_id: int,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffFeedbackCycle]:
        """List feedback cycles."""
        stmt = (
            select(StaffFeedbackCycle)
            .where(StaffFeedbackCycle.school_id == school_id)
            .order_by(StaffFeedbackCycle.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_active_cycle(
        self,
        school_id: int,
    ) -> StaffFeedbackCycle | None:
        """Return the first cycle where ``is_active=True``."""
        stmt = (
            select(StaffFeedbackCycle)
            .where(StaffFeedbackCycle.school_id == school_id)
            .where(StaffFeedbackCycle.is_active.is_(True))
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def update_feedback_cycle(
        self,
        school_id: int,
        cycle_id: int,
        updates: dict[str, Any],
    ) -> StaffFeedbackCycle | None:
        """Update a feedback cycle. Returns None if not found."""
        cycle = await self.get_feedback_cycle(school_id, cycle_id)
        if cycle is None:
            return None
        for key, value in updates.items():
            setattr(cycle, key, value)
        await self.session.flush()
        await self.session.refresh(cycle)
        return cycle

    # ------------------------------------------------------------------
    # Feedback methods
    # ------------------------------------------------------------------

    async def submit_feedback(
        self,
        school_id: int,
        cycle_id: int,
        reviewee_id: uuid.UUID,
        reviewer_id: uuid.UUID,
        feedback_type: str,
        ratings: dict | None,
        qualitative_feedback: str | None,
    ) -> StaffFeedback:
        """Insert feedback. Catches IntegrityError on the unique constraint
        ``(cycle_id, reviewee_id, reviewer_id)`` → DuplicateResourceError.
        Sets ``is_submitted=True`` and ``submitted_at=now()`` on creation.
        """
        try:
            instance = StaffFeedback(
                school_id=school_id,
                cycle_id=cycle_id,
                reviewee_id=reviewee_id,
                reviewer_id=reviewer_id,
                feedback_type=feedback_type,
                ratings=ratings,
                qualitative_feedback=qualitative_feedback,
                is_submitted=True,
                submitted_at=datetime.datetime.now(datetime.timezone.utc),
            )
            self.session.add(instance)
            await self.session.flush()
            await self.session.refresh(instance)
            return instance
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._translate_integrity_error(
                exc,
                resource_type="StaffFeedback",
                conflicting_field="cycle_id, reviewee_id, reviewer_id",
            ) from exc

    async def get_feedback_for_reviewee(
        self,
        school_id: int,
        cycle_id: int,
        reviewee_id: uuid.UUID,
    ) -> list[StaffFeedback]:
        """Return all feedback received by a user in a cycle."""
        stmt = (
            select(StaffFeedback)
            .where(StaffFeedback.school_id == school_id)
            .where(StaffFeedback.cycle_id == cycle_id)
            .where(StaffFeedback.reviewee_id == reviewee_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_feedback_by_reviewer(
        self,
        school_id: int,
        cycle_id: int,
        reviewer_id: uuid.UUID,
    ) -> list[StaffFeedback]:
        """Return all feedback given by a user in a cycle."""
        stmt = (
            select(StaffFeedback)
            .where(StaffFeedback.school_id == school_id)
            .where(StaffFeedback.cycle_id == cycle_id)
            .where(StaffFeedback.reviewer_id == reviewer_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


# ======================================================================
# CollaborationRepository
# ======================================================================


class CollaborationRepository(BaseRepository[StaffWallPost]):
    """
    Data access for StaffWallPost, StaffWallComment, StaffWallLike,
    StaffTask, and StaffInventoryAssignment models.
    """

    model = StaffWallPost
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False

    # ------------------------------------------------------------------
    # Wall post methods
    # ------------------------------------------------------------------

    async def create_post(
        self,
        school_id: int,
        posted_by: uuid.UUID,
        post_type: str | None,
        content: str,
        image_urls: list[str] | None,
        document_urls: list[str] | None,
        visibility: str,
        target_department: str | None,
        is_pinned: bool,
    ) -> StaffWallPost:
        """Create a wall post."""
        instance = StaffWallPost(
            school_id=school_id,
            posted_by=posted_by,
            post_type=post_type,
            content=content,
            image_urls=image_urls,
            document_urls=document_urls,
            visibility=visibility,
            target_department=target_department,
            is_pinned=is_pinned,
        )
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def get_post(
        self,
        school_id: int,
        post_id: int,
    ) -> StaffWallPost | None:
        """Fetch post and eagerly load comments via selectinload."""
        stmt = (
            select(StaffWallPost)
            .options(selectinload(StaffWallPost.comments))
            .where(StaffWallPost.school_id == school_id)
            .where(StaffWallPost.id == post_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_posts(
        self,
        school_id: int,
        visibility_filter: str | None = None,
        department_filter: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffWallPost]:
        """Return posts for a school. Pinned first, then by ``posted_at`` DESC."""
        stmt = (
            select(StaffWallPost)
            .where(StaffWallPost.school_id == school_id)
        )
        if visibility_filter is not None:
            stmt = stmt.where(StaffWallPost.visibility == visibility_filter)
        if department_filter is not None:
            stmt = stmt.where(StaffWallPost.target_department == department_filter)
        stmt = (
            stmt
            .order_by(StaffWallPost.is_pinned.desc(), StaffWallPost.posted_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_post(
        self,
        school_id: int,
        post_id: int,
        updates: dict[str, Any],
    ) -> StaffWallPost | None:
        """Update a post. Returns None if not found."""
        stmt = (
            select(StaffWallPost)
            .where(StaffWallPost.school_id == school_id)
            .where(StaffWallPost.id == post_id)
        )
        result = await self.session.execute(stmt)
        instance = result.scalar_one_or_none()
        if instance is None:
            return None

        for key, value in updates.items():
            setattr(instance, key, value)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def delete_post(
        self,
        school_id: int,
        post_id: int,
    ) -> bool:
        """Hard delete a post. Returns True if deleted."""
        stmt = (
            delete(StaffWallPost)
            .where(StaffWallPost.school_id == school_id)
            .where(StaffWallPost.id == post_id)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    async def pin_post(
        self,
        school_id: int,
        post_id: int,
        pin: bool,
    ) -> StaffWallPost | None:
        """Set ``is_pinned`` to ``True`` or ``False``."""
        stmt = (
            select(StaffWallPost)
            .where(StaffWallPost.school_id == school_id)
            .where(StaffWallPost.id == post_id)
        )
        result = await self.session.execute(stmt)
        instance = result.scalar_one_or_none()
        if instance is None:
            return None

        instance.is_pinned = pin
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    # ------------------------------------------------------------------
    # Comment methods
    # ------------------------------------------------------------------

    async def add_comment(
        self,
        school_id: int,
        post_id: int,
        commented_by: uuid.UUID,
        comment_text: str,
    ) -> StaffWallComment:
        """Add a comment to a post. Verifies post belongs to school first."""
        # Verify post exists and belongs to school
        post_stmt = (
            select(StaffWallPost.id)
            .where(StaffWallPost.school_id == school_id)
            .where(StaffWallPost.id == post_id)
        )
        post_result = await self.session.execute(post_stmt)
        if post_result.scalar_one_or_none() is None:
            from app.core.exceptions import ResourceNotFoundError
            raise ResourceNotFoundError(
                resource_type="StaffWallPost",
                resource_id=str(post_id),
            )

        instance = StaffWallComment(
            school_id=school_id,
            post_id=post_id,
            commented_by=commented_by,
            comment_text=comment_text,
        )
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def list_comments(
        self,
        school_id: int,
        post_id: int,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[StaffWallComment]:
        """Return comments for a post, ordered by ``commented_at`` ASC."""
        stmt = (
            select(StaffWallComment)
            .where(StaffWallComment.school_id == school_id)
            .where(StaffWallComment.post_id == post_id)
            .order_by(StaffWallComment.commented_at.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def delete_comment(
        self,
        school_id: int,
        comment_id: int,
    ) -> bool:
        """Hard delete a comment. Returns True if deleted."""
        stmt = (
            delete(StaffWallComment)
            .where(StaffWallComment.school_id == school_id)
            .where(StaffWallComment.id == comment_id)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    # ------------------------------------------------------------------
    # Like methods — composite PK (post_id, user_id)
    # ------------------------------------------------------------------

    async def toggle_like(
        self,
        school_id: int,
        post_id: int,
        user_id: uuid.UUID,
    ) -> bool:
        """Toggle like state. Returns True if ADDED, False if REMOVED.

        StaffWallLike has composite PK ``(post_id, user_id)`` — no surrogate id.
        Uses explicit ``select()`` and ``delete()``, NOT BaseRepository methods.
        """
        # Check if like exists
        stmt = (
            select(StaffWallLike)
            .where(StaffWallLike.school_id == school_id)
            .where(StaffWallLike.post_id == post_id)
            .where(StaffWallLike.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing is not None:
            # Remove like
            del_stmt = (
                delete(StaffWallLike)
                .where(StaffWallLike.school_id == school_id)
                .where(StaffWallLike.post_id == post_id)
                .where(StaffWallLike.user_id == user_id)
            )
            await self.session.execute(del_stmt)
            await self.session.flush()
            return False

        # Add like
        instance = StaffWallLike(
            school_id=school_id,
            post_id=post_id,
            user_id=user_id,
        )
        self.session.add(instance)
        await self.session.flush()
        return True

    async def get_like_count(
        self,
        school_id: int,
        post_id: int,
    ) -> int:
        """COUNT(*) on staff_wall_likes for a post."""
        stmt = (
            select(func.count())
            .select_from(StaffWallLike)
            .where(StaffWallLike.school_id == school_id)
            .where(StaffWallLike.post_id == post_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def get_user_like_status(
        self,
        school_id: int,
        post_id: int,
        user_id: uuid.UUID,
    ) -> bool:
        """Returns True if the user has liked this post."""
        stmt = (
            select(func.count())
            .select_from(StaffWallLike)
            .where(StaffWallLike.school_id == school_id)
            .where(StaffWallLike.post_id == post_id)
            .where(StaffWallLike.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    # ------------------------------------------------------------------
    # Task methods
    # ------------------------------------------------------------------

    async def create_task(
        self,
        school_id: int,
        title: str,
        description: str | None,
        assigned_to: uuid.UUID,
        assigned_by: uuid.UUID | None,
        priority: str,
        due_date: datetime.date | None,
        attachment_urls: list[str] | None,
    ) -> StaffTask:
        """Create a task."""
        instance = StaffTask(
            school_id=school_id,
            title=title,
            description=description,
            assigned_to=assigned_to,
            assigned_by=assigned_by,
            priority=priority,
            due_date=due_date,
            attachment_urls=attachment_urls,
        )
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def get_task(
        self,
        school_id: int,
        task_id: int,
    ) -> StaffTask | None:
        """Fetch a single task by PK."""
        stmt = (
            select(StaffTask)
            .where(StaffTask.school_id == school_id)
            .where(StaffTask.id == task_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_tasks(
        self,
        school_id: int,
        assigned_to: uuid.UUID | None = None,
        assigned_by: uuid.UUID | None = None,
        status: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffTask]:
        """Flexible filter method. Apply filters only if argument is not None."""
        stmt = (
            select(StaffTask)
            .where(StaffTask.school_id == school_id)
        )
        if assigned_to is not None:
            stmt = stmt.where(StaffTask.assigned_to == assigned_to)
        if assigned_by is not None:
            stmt = stmt.where(StaffTask.assigned_by == assigned_by)
        if status is not None:
            stmt = stmt.where(StaffTask.status == status)
        stmt = stmt.order_by(StaffTask.created_at.desc()).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_tasks(
        self,
        school_id: int,
        assigned_to: uuid.UUID | None = None,
        status: str | None = None,
    ) -> int:
        """Count tasks with optional filters."""
        stmt = (
            select(func.count())
            .select_from(StaffTask)
            .where(StaffTask.school_id == school_id)
        )
        if assigned_to is not None:
            stmt = stmt.where(StaffTask.assigned_to == assigned_to)
        if status is not None:
            stmt = stmt.where(StaffTask.status == status)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def update_task_status(
        self,
        school_id: int,
        task_id: int,
        status: str,
        completed_at: datetime.datetime | None = None,
    ) -> StaffTask | None:
        """Update status field. If ``completed_at`` is provided, also set it."""
        task = await self.get_task(school_id, task_id)
        if task is None:
            return None
        task.status = status
        if completed_at is not None:
            task.completed_at = completed_at
        await self.session.flush()
        await self.session.refresh(task)
        return task

    async def update_task(
        self,
        school_id: int,
        task_id: int,
        updates: dict[str, Any],
    ) -> StaffTask | None:
        """Update a task. Returns None if not found."""
        task = await self.get_task(school_id, task_id)
        if task is None:
            return None
        for key, value in updates.items():
            setattr(task, key, value)
        await self.session.flush()
        await self.session.refresh(task)
        return task

    # ------------------------------------------------------------------
    # Inventory assignment methods
    # ------------------------------------------------------------------

    async def create_inventory_assignment(
        self,
        school_id: int,
        user_id: uuid.UUID,
        inventory_item_id: int | None,
        inventory_serial_number: str | None,
        assigned_date: datetime.date | None,
    ) -> StaffInventoryAssignment:
        """Create an inventory assignment."""
        instance = StaffInventoryAssignment(
            school_id=school_id,
            user_id=user_id,
            inventory_item_id=inventory_item_id,
            inventory_serial_number=inventory_serial_number,
            assigned_date=assigned_date or datetime.datetime.now(tz=datetime.timezone.utc).date(),
        )
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def list_inventory_assignments(
        self,
        school_id: int,
        user_id: uuid.UUID | None = None,
        status: str | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffInventoryAssignment]:
        """List inventory assignments with optional filters."""
        stmt = (
            select(StaffInventoryAssignment)
            .where(StaffInventoryAssignment.school_id == school_id)
        )
        if user_id is not None:
            stmt = stmt.where(StaffInventoryAssignment.user_id == user_id)
        if status is not None:
            stmt = stmt.where(StaffInventoryAssignment.status == status)
        stmt = stmt.order_by(StaffInventoryAssignment.assigned_date.desc()).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_inventory_assignment(
        self,
        school_id: int,
        assignment_id: int,
        updates: dict[str, Any],
    ) -> StaffInventoryAssignment | None:
        """Update an inventory assignment. Returns None if not found."""
        stmt = (
            select(StaffInventoryAssignment)
            .where(StaffInventoryAssignment.school_id == school_id)
            .where(StaffInventoryAssignment.id == assignment_id)
        )
        result = await self.session.execute(stmt)
        instance = result.scalar_one_or_none()
        if instance is None:
            return None

        for key, value in updates.items():
            setattr(instance, key, value)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance
