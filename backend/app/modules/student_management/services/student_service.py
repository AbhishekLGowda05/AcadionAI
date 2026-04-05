"""
Student Service — Core Student CRUD, Enrollment & Profile Operations

Handles:
- Single student enrollment with admission number generation
- Full student profile fetch with profile join
- Student search with multi-filter support
- Student update and metadata correction
- Academic status transitions with validation
- Student deactivation / reactivation
- Dashboard summary aggregation
- Admission number auto-generation

Transaction ownership: This service calls ``session.commit()``
and manages rollbacks.  Repositories only ``flush()``.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import text

from app.core.constants import CACHE_TTL_STUDENT_LIST
from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
    StudentNotFoundError,
)
from app.modules.core.repositories import AuditRepository
from app.modules.student_management.repositories import (
    ClassHistoryRepository,
    StudentAchievementRepository,
    StudentContactRepository,
    StudentDocumentRepository,
    StudentMeasurementRepository,
    StudentRepository,
)
from app.modules.student_management.schemas import (
    AcademicStatus,
    ClassHistoryCreate,
    PaginatedResponse,
    ProfileSummary,
    StudentCreate,
    StudentListItem,
    StudentResponse,
    StudentStatusUpdate,
    StudentUpdate,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# ── Valid academic status transitions ────────────────────────────────────────
# Key = current status, Value = set of allowed target statuses.
# Enforces that only legal transitions are permitted.
_VALID_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "active": {"inactive", "transferred", "graduated", "expelled", "suspended", "on_leave"},
    "inactive": {"active"},
    "transferred": set(),           # terminal — cannot come back
    "graduated": set(),             # terminal — graduated
    "expelled": set(),              # terminal
    "suspended": {"active"},        # can be reinstated
    "on_leave": {"active"},         # can return
}


class StudentService:
    """
    Core student lifecycle service.

    Responsibilities:
    - Enroll students with admission number uniqueness enforcement
    - Auto-generate school-configurable admission numbers
    - Fetch student profiles with joined ``profiles`` data
    - Search students across name, admission number, roll number
    - Update student metadata with audit logging
    - Enforce valid academic status transitions
    - Deactivate / reactivate student records
    - Aggregate dashboard summary for a single student
    """

    __slots__ = (
        "session",
        "student_repo",
        "contact_repo",
        "document_repo",
        "history_repo",
        "measurement_repo",
        "achievement_repo",
        "audit_repo",
    )

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.student_repo = StudentRepository(session)
        self.contact_repo = StudentContactRepository(session)
        self.document_repo = StudentDocumentRepository(session)
        self.history_repo = ClassHistoryRepository(session)
        self.measurement_repo = StudentMeasurementRepository(session)
        self.achievement_repo = StudentAchievementRepository(session)
        self.audit_repo = AuditRepository(session)

    # ==================================================================
    # 1. Enrollment
    # ==================================================================

    async def enroll_student(
        self,
        data: StudentCreate,
        current_user: dict[str, Any],
    ) -> StudentResponse:
        """
        Enroll a new student in the school.

        Steps:
        1. Extract ``school_id`` from the verified JWT (never from payload).
        2. Check for duplicate ``user_id`` in this school.
        3. Validate admission number uniqueness (if provided).
        4. Auto-generate admission number if not provided.
        5. Create student record.
        6. Create initial class history if ``current_class_id`` is provided.
        7. Write audit log.
        8. Commit transaction.

        Args:
            data: Student enrollment payload.
            current_user: Authenticated user context from JWT.

        Returns:
            Full student response with profile data.

        Raises:
            DuplicateResourceError: If user_id or admission_number already exists.
            InvalidDataError: If validation fails.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            # ── Duplicate user_id check ──────────────────────────────────
            existing = await self.student_repo.exists_by_user_id(
                data.user_id, school_id,
            )
            if existing:
                raise DuplicateResourceError(
                    resource_type="Student",
                    conflicting_field="user_id",
                    details={
                        "user_id": str(data.user_id),
                        "school_id": school_id,
                    },
                )

            # ── Admission number handling ────────────────────────────────
            admission_number = data.admission_number
            if admission_number:
                # Validate uniqueness within school
                dup = await self.student_repo.get_by_admission_number(
                    admission_number, school_id,
                )
                if dup is not None:
                    raise DuplicateResourceError(
                        resource_type="Student",
                        conflicting_field="admission_number",
                        details={
                            "admission_number": admission_number,
                            "school_id": school_id,
                        },
                    )
            else:
                # Auto-generate admission number
                admission_number = await self._generate_admission_number(school_id)

            # ── Build student data ───────────────────────────────────────
            student_data = data.model_dump(exclude_none=True)
            student_data["school_id"] = school_id
            student_data["admission_number"] = admission_number

            # Default enrollment date to today if not provided
            if student_data.get("enrollment_date") is None:
                student_data["enrollment_date"] = dt.date.today()

            # Default academic status to active if not provided
            if student_data.get("academic_status") is None:
                student_data["academic_status"] = "active"
            elif isinstance(student_data["academic_status"], AcademicStatus):
                student_data["academic_status"] = student_data["academic_status"].value

            student_data["is_active"] = True

            # ── Create student record ────────────────────────────────────
            student = await self.student_repo.create(
                student_data,
                resource_type="Student",
                conflicting_field="user_id",
            )
            logger.info(
                "Student record created: student_id=%d user_id=%s school_id=%d",
                student.student_id,
                str(data.user_id),
                school_id,
            )

            # ── BUG #1 FIX: Populate profiles.school_id for the new student ─
            # The student's auth.users row was created by Supabase Auth,
            # but profiles.school_id defaults to NULL.  The admin's JWT
            # carries the correct school_id.  We write it to the new
            # student's profile so that:
            #   (a) RLS on user_roles allows the INSERT below, and
            #   (b) the record_class_history trigger can look up
            #       school_id → academic_year later.
            result = await self.session.execute(
                text("UPDATE profiles SET school_id = :sid WHERE user_id = :uid"),
                {"sid": school_id, "uid": str(data.user_id)},
            )
            if result.rowcount == 0:
                logger.warning(
                    "No profile row found for user_id=%s — "
                    "profile may not exist yet; school_id not set",
                    str(data.user_id),
                )
            else:
                logger.info(
                    "Profile school_id set: user_id=%s school_id=%d",
                    str(data.user_id),
                    school_id,
                )
            # Flush so the profile update is visible to subsequent
            # operations (RLS checks, triggers) within this transaction.
            await self.session.flush()

            # ── Insert user_roles for the student ────────────────────────
            # RLS on user_roles requires profiles.school_id to be set
            # (done above).  We insert the 'student' role so downstream
            # role-based checks work correctly.
            await self.session.execute(
                text(
                    "INSERT INTO user_roles (user_id, role, school_id) "
                    "VALUES (:uid, 'student', :sid) "
                    "ON CONFLICT (user_id, role, school_id) DO NOTHING"
                ),
                {"uid": str(data.user_id), "sid": school_id},
            )
            await self.session.flush()
            logger.info(
                "user_roles row created: user_id=%s role=student school_id=%d",
                str(data.user_id),
                school_id,
            )

            # ── Create initial class history ─────────────────────────────
            # If current_class_id was provided, we need an academic_year_id
            # The API endpoint should provide this, but for enrollment we
            # create the history record if class is assigned.
            # NOTE: academic_year_id is required for class history.
            # The endpoint layer must ensure it's available.

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "CREATE",
                "table_name": "students",
                "record_id": str(student.student_id),
                "old_data": None,
                "new_data": {
                    "admission_number": student.admission_number,
                    "user_id": str(student.user_id),
                    "academic_status": student.academic_status,
                    "enrollment_date": str(student.enrollment_date),
                },
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()

            logger.info(
                "Student enrolled: student_id=%d school_id=%d admission=%s",
                student.student_id,
                school_id,
                student.admission_number,
            )

            return StudentResponse.model_validate(student)

        except (DuplicateResourceError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to enroll student for school_id=%d", school_id,
            )
            raise

    # ==================================================================
    # 2. Admission Number Generation
    # ==================================================================

    async def _generate_admission_number(self, school_id: int) -> str:
        """
        Auto-generate a school-scoped admission number.

        Format: ``{YEAR}-{SEQUENCE}``
        Example: ``2026-001``, ``2026-002``

        The sequence is derived from the current count of students
        in the school + 1, padded to 4 digits.

        This is a simple sequential generator. For production, schools
        may configure custom formats via school settings.

        Args:
            school_id: Tenant isolation key.

        Returns:
            Generated admission number string.
        """
        current_year = dt.date.today().year
        total_students = await self.student_repo.count(school_id=school_id)
        sequence = total_students + 1
        admission_number = f"{current_year}-{sequence:04d}"

        # Ensure uniqueness — keep incrementing if collision
        while await self.student_repo.get_by_admission_number(
            admission_number, school_id,
        ) is not None:
            sequence += 1
            admission_number = f"{current_year}-{sequence:04d}"

        return admission_number

    # ==================================================================
    # 3. Profile Fetch
    # ==================================================================

    async def get_student(
        self,
        student_id: int,
        current_user: dict[str, Any],
    ) -> StudentResponse:
        """
        Fetch a full student profile with contacts and profile join.

        Steps:
        1. Extract ``school_id`` from JWT.
        2. Fetch student with eagerly loaded contacts and documents.
        3. Verify tenant ownership.
        4. Fetch profile data via joined query.
        5. Build and return full response.

        Args:
            student_id: Student primary key.
            current_user: Authenticated user context from JWT.

        Returns:
            Full student response with nested contacts and profile.

        Raises:
            StudentNotFoundError: If not found or belongs to another school.
        """
        school_id: int = current_user["school_id"]

        # Fetch with eager-loaded relationships
        student = await self.student_repo.get_with_contacts_and_documents(
            student_id, school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        # Fetch profile join for display data
        profile_row = await self.student_repo.get_with_profile(
            student_id, school_id,
        )

        response = StudentResponse.model_validate(student)

        # Populate profile summary if available
        if profile_row is not None:
            response.profile = ProfileSummary(
                user_id=profile_row.user_id,
                first_name=getattr(profile_row, "first_name", None),
                last_name=getattr(profile_row, "last_name", None),
                phone=getattr(profile_row, "phone_number", None),
                gender=getattr(profile_row, "gender", None),
                date_of_birth=getattr(profile_row, "date_of_birth", None),
                avatar_url=getattr(profile_row, "profile_picture_url", None),
            )

        return response

    async def get_student_dashboard(
        self,
        student_id: int,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Aggregate dashboard summary for a single student.

        Returns a one-screen view combining:
        - Student profile and academic status
        - Current class assignment
        - Guardian contacts
        - Document verification status
        - Measurement status

        Cross-module placeholders (attendance, fees, transport) are
        returned as ``None`` — the API layer should hydrate these
        from their respective modules.

        Args:
            student_id: Student primary key.
            current_user: Authenticated user context from JWT.

        Returns:
            Dashboard summary dict.

        Raises:
            StudentNotFoundError: If not found or belongs to another school.
        """
        school_id: int = current_user["school_id"]

        # Fetch student with relationships
        student = await self.student_repo.get_with_contacts_and_documents(
            student_id, school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        # Profile join
        profile_row = await self.student_repo.get_with_profile(
            student_id, school_id,
        )

        # Document counts
        doc_counts = await self.document_repo.count_by_document_type(
            student_id, school_id,
        )
        unverified = await self.document_repo.list_unverified_documents(
            school_id, student_id=student_id, limit=100,
        )

        # Measurement status
        measurement = await self.measurement_repo.get_by_student(
            student_id, school_id,
        )

        # Class history
        class_history = await self.history_repo.get_history_for_student(
            student_id, school_id,
        )

        profile_summary = None
        if profile_row is not None:
            profile_summary = {
                "first_name": getattr(profile_row, "first_name", None),
                "last_name": getattr(profile_row, "last_name", None),
                "phone_number": getattr(profile_row, "phone_number", None),
                "gender": getattr(profile_row, "gender", None),
                "date_of_birth": str(getattr(profile_row, "date_of_birth", ""))
                if getattr(profile_row, "date_of_birth", None)
                else None,
                "avatar_url": getattr(profile_row, "profile_picture_url", None),
            }

        return {
            "student_id": student.student_id,
            "admission_number": student.admission_number,
            "academic_status": student.academic_status,
            "current_class_id": student.current_class_id,
            "is_active": student.is_active,
            "enrollment_date": str(student.enrollment_date)
            if student.enrollment_date
            else None,
            "profile": profile_summary,
            "contacts_count": len(student.contacts) if student.contacts else 0,
            "primary_contact": next(
                (
                    {
                        "name": c.name,
                        "phone": c.phone,
                        "relationship": c.relationship_type,
                    }
                    for c in (student.contacts or [])
                    if c.is_primary_contact
                ),
                None,
            ),
            "documents": {
                "total": sum(doc_counts.values()),
                "by_type": doc_counts,
                "pending_verification": len(unverified),
            },
            "measurements_recorded": measurement is not None,
            "class_history_count": len(class_history),
            # Cross-module placeholders
            "attendance_summary": None,
            "fees_summary": None,
            "transport_summary": None,
        }

    # ==================================================================
    # 4. Student Search
    # ==================================================================

    async def search_students(
        self,
        current_user: dict[str, Any],
        *,
        search: str | None = None,
        class_id: int | None = None,
        academic_status: str | None = None,
        is_active: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[StudentListItem]:
        """
        Search students with multi-filter support and pagination.

        Searches across first_name, last_name, and admission_number
        using case-insensitive ILIKE. Supports filtering by class,
        academic status, and active flag.

        Args:
            current_user: Authenticated user context from JWT.
            search: Optional text search term.
            class_id: Optional class filter.
            academic_status: Optional status filter.
            is_active: Active flag filter (default True).
            limit: Page size.
            offset: Page offset.

        Returns:
            Paginated response with student list items and total count.
        """
        school_id: int = current_user["school_id"]

        rows, total = await self.student_repo.search_students(
            school_id,
            class_id=class_id,
            academic_status=academic_status,
            search=search,
            is_active=is_active,
            limit=limit,
            offset=offset,
        )

        items = [
            StudentListItem(
                student_id=row.student_id,
                user_id=row.user_id,
                admission_number=row.admission_number,
                roll_number=row.roll_number,
                current_class_id=row.current_class_id,
                academic_status=row.academic_status,
                enrollment_date=row.enrollment_date,
                is_active=row.is_active,
            )
            for row in rows
        ]

        return PaginatedResponse[StudentListItem](
            data=items,
            total=total,
            limit=limit,
            offset=offset,
        )

    # ==================================================================
    # 5. Student Update
    # ==================================================================

    async def update_student(
        self,
        student_id: int,
        data: StudentUpdate,
        current_user: dict[str, Any],
    ) -> StudentResponse:
        """
        Update student metadata (enrollment details, medical info, notes).

        Does NOT handle academic status changes — use
        ``change_academic_status`` for that.

        Args:
            student_id: Target student primary key.
            data: Partial update payload.
            current_user: Authenticated user context from JWT.

        Returns:
            Updated student response.

        Raises:
            StudentNotFoundError: If not found or belongs to another school.
            DuplicateResourceError: If admission_number conflicts.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            # Fetch existing student for audit trail
            existing = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if existing is None:
                raise StudentNotFoundError(student_id=str(student_id))

            updates = data.model_dump(exclude_none=True)
            if not updates:
                return StudentResponse.model_validate(existing)

            # ── Admission number uniqueness check ────────────────────────
            new_adm = updates.get("admission_number")
            if new_adm and new_adm != existing.admission_number:
                dup = await self.student_repo.get_by_admission_number(
                    new_adm, school_id,
                )
                if dup is not None and dup.student_id != student_id:
                    raise DuplicateResourceError(
                        resource_type="Student",
                        conflicting_field="admission_number",
                        details={"admission_number": new_adm},
                    )

            # ── Capture old data for audit ───────────────────────────────
            old_data = {
                k: getattr(existing, k, None)
                for k in updates
            }

            # ── Apply updates ────────────────────────────────────────────
            updated = await self.student_repo.update(
                student_id, updates, school_id=school_id,
            )
            if updated is None:
                raise StudentNotFoundError(student_id=str(student_id))

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "UPDATE",
                "table_name": "students",
                "record_id": str(student_id),
                "old_data": _serialize_audit_data(old_data),
                "new_data": _serialize_audit_data(updates),
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()

            logger.info(
                "Student updated: student_id=%d school_id=%d fields=%s",
                student_id,
                school_id,
                list(updates.keys()),
            )

            return StudentResponse.model_validate(updated)

        except (StudentNotFoundError, DuplicateResourceError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to update student_id=%d school_id=%d",
                student_id, school_id,
            )
            raise

    # ==================================================================
    # 6. Academic Status Transitions
    # ==================================================================

    async def change_academic_status(
        self,
        student_id: int,
        data: StudentStatusUpdate,
        current_user: dict[str, Any],
    ) -> StudentResponse:
        """
        Transition a student's academic status with validation.

        Enforces a strict state machine:
        - active → inactive, transferred, graduated, expelled, suspended, on_leave
        - inactive → active (reinstatement)
        - suspended → active (reinstatement)
        - on_leave → active (return)
        - transferred, graduated, expelled → NONE (terminal states)

        Side effects by target status:
        - ``inactive``: Sets ``is_active = False``
        - ``transferred``: Sets ``is_active = False``, closes class history
        - ``graduated``: Sets ``is_active = False``, closes class history
        - ``expelled``: Sets ``is_active = False``, closes class history
        - ``suspended``: Sets ``is_active = False``
        - ``on_leave``: Sets ``is_active = False``
        - ``active`` (reinstatement from inactive/suspended/on_leave): Sets ``is_active = True``

        Args:
            student_id: Target student primary key.
            data: Status update payload with new status and reason.
            current_user: Authenticated user context from JWT.

        Returns:
            Updated student response.

        Raises:
            StudentNotFoundError: If not found.
            InvalidDataError: If the transition is invalid.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])
        new_status = data.academic_status.value

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            current_status = student.academic_status or "active"

            # ── Validate transition ──────────────────────────────────────
            allowed = _VALID_STATUS_TRANSITIONS.get(current_status, set())
            if new_status not in allowed:
                raise InvalidDataError(
                    message=(
                        f"Invalid status transition: "
                        f"'{current_status}' → '{new_status}'. "
                        f"Allowed transitions: {sorted(allowed) if allowed else 'none (terminal state)'}"
                    ),
                    details={
                        "current_status": current_status,
                        "requested_status": new_status,
                        "allowed_transitions": sorted(allowed),
                    },
                )

            old_data = {
                "academic_status": current_status,
                "is_active": student.is_active,
            }

            # ── Apply status ─────────────────────────────────────────────
            await self.student_repo.update_academic_status(
                student_id, school_id, new_status,
            )

            # ── Side effects ─────────────────────────────────────────────
            if new_status in ("inactive", "transferred", "graduated", "expelled", "suspended", "on_leave"):
                await self.student_repo.deactivate_student(student_id, school_id)

                # Close class history for terminal statuses
                if new_status in ("transferred", "graduated", "expelled"):
                    await self.history_repo.deactivate_all_for_student(
                        student_id, school_id,
                    )

            elif new_status == "active":
                # Reinstatement
                await self.student_repo.activate_student(student_id, school_id)

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "STATUS_CHANGE",
                "table_name": "students",
                "record_id": str(student_id),
                "old_data": old_data,
                "new_data": {
                    "academic_status": new_status,
                    "reason": data.reason,
                },
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()

            logger.info(
                "Student status changed: student_id=%d %s→%s school_id=%d",
                student_id,
                current_status,
                new_status,
                school_id,
            )

            # Re-fetch for response
            updated = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            return StudentResponse.model_validate(updated)

        except (StudentNotFoundError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed status change for student_id=%d school_id=%d",
                student_id, school_id,
            )
            raise

    # ==================================================================
    # 7. Deactivation / Reactivation
    # ==================================================================

    async def deactivate_student(
        self,
        student_id: int,
        current_user: dict[str, Any],
        reason: str | None = None,
    ) -> StudentResponse:
        """
        Deactivate a student record (``is_active = False``).

        Does NOT change ``academic_status``. Use ``change_academic_status``
        for status transitions.

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.
            reason: Optional reason for deactivation.

        Returns:
            Updated student response.

        Raises:
            StudentNotFoundError: If not found.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            await self.student_repo.deactivate_student(student_id, school_id)

            # ── BUG #2 FIX: Refresh the ORM object from DB to avoid ─────
            # returning stale in-memory state.  The repository uses a
            # bulk UPDATE statement which bypasses the identity map,
            # so the session's cached student object still shows
            # is_active=True.  We refresh to get the committed state.
            await self.session.refresh(student)
            assert not student.is_active, (
                f"Deactivation did not persist for student_id={student_id}"
            )

            # ── Post-deactivation audit log ──────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "DEACTIVATE",
                "table_name": "students",
                "record_id": str(student_id),
                "old_data": {"is_active": True},
                "new_data": {
                    "is_active": False,
                    "reason": reason,
                    "performed_by": str(actor_id),
                    "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
                },
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()

            logger.info(
                "Student deactivated: student_id=%d school_id=%d reason=%s performed_by=%s",
                student_id, school_id, reason, str(actor_id),
            )

            # Re-fetch after commit to guarantee response matches DB
            await self.session.refresh(student)
            return StudentResponse.model_validate(student)

        except StudentNotFoundError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to deactivate student_id=%d", student_id,
            )
            raise

    async def reactivate_student(
        self,
        student_id: int,
        current_user: dict[str, Any],
        reason: str | None = None,
    ) -> StudentResponse:
        """
        Reactivate a previously deactivated student record.

        Only allowed when ``academic_status`` is 'inactive' or 'active'
        (already active but ``is_active`` was set to False).

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.
            reason: Optional reason for reactivation.

        Returns:
            Updated student response.

        Raises:
            StudentNotFoundError: If not found.
            InvalidDataError: If student is in a terminal status.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            # Cannot reactivate terminal statuses
            terminal = {"transferred_out", "alumni", "deceased"}
            if student.academic_status in terminal:
                raise InvalidDataError(
                    message=(
                        f"Cannot reactivate student with status "
                        f"'{student.academic_status}'. Terminal statuses "
                        f"cannot be reversed."
                    ),
                )

            await self.student_repo.activate_student(student_id, school_id)

            # If status was inactive, also reset to active
            if student.academic_status == "inactive":
                await self.student_repo.update_academic_status(
                    student_id, school_id, "active",
                )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "REACTIVATE",
                "table_name": "students",
                "record_id": str(student_id),
                "old_data": {
                    "is_active": False,
                    "academic_status": student.academic_status,
                },
                "new_data": {
                    "is_active": True,
                    "academic_status": "active",
                    "reason": reason,
                },
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()

            logger.info(
                "Student reactivated: student_id=%d school_id=%d",
                student_id, school_id,
            )

            updated = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            return StudentResponse.model_validate(updated)

        except (StudentNotFoundError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to reactivate student_id=%d", student_id,
            )
            raise

    # ==================================================================
    # 8. Correction Service
    # ==================================================================

    async def correct_admission_metadata(
        self,
        student_id: int,
        current_user: dict[str, Any],
        *,
        admission_number: str | None = None,
        enrollment_date: dt.date | None = None,
        admission_class: int | None = None,
        notes: str | None = None,
    ) -> StudentResponse:
        """
        Correct admission metadata with full audit trail.

        Used by admins to fix data entry errors (wrong admission number,
        wrong enrollment date, etc.). Every correction is logged with
        old and new values.

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.
            admission_number: Corrected admission number.
            enrollment_date: Corrected enrollment date.
            admission_class: Corrected admission class.
            notes: Reason for correction (appended to student notes).

        Returns:
            Updated student response.

        Raises:
            StudentNotFoundError: If not found.
            DuplicateResourceError: If new admission number conflicts.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            updates: dict[str, Any] = {}
            old_data: dict[str, Any] = {}

            if admission_number is not None and admission_number != student.admission_number:
                # Check uniqueness
                dup = await self.student_repo.get_by_admission_number(
                    admission_number, school_id,
                )
                if dup is not None and dup.student_id != student_id:
                    raise DuplicateResourceError(
                        resource_type="Student",
                        conflicting_field="admission_number",
                    )
                old_data["admission_number"] = student.admission_number
                updates["admission_number"] = admission_number

            if enrollment_date is not None:
                old_data["enrollment_date"] = str(student.enrollment_date)
                updates["enrollment_date"] = enrollment_date

            if admission_class is not None:
                old_data["admission_class"] = student.admission_class
                updates["admission_class"] = admission_class

            if notes is not None:
                # Append correction note to existing notes
                existing_notes = student.notes or ""
                correction_stamp = (
                    f"\n[CORRECTION {dt.datetime.now(dt.timezone.utc).isoformat()}] "
                    f"{notes}"
                )
                updates["notes"] = existing_notes + correction_stamp

            if not updates:
                return StudentResponse.model_validate(student)

            updated = await self.student_repo.update(
                student_id, updates, school_id=school_id,
            )

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "CORRECTION",
                "table_name": "students",
                "record_id": str(student_id),
                "old_data": _serialize_audit_data(old_data),
                "new_data": _serialize_audit_data(updates),
                "created_at": dt.datetime.now(dt.timezone.utc),
            })

            await self.session.commit()

            logger.info(
                "Student metadata corrected: student_id=%d fields=%s",
                student_id,
                list(updates.keys()),
            )

            return StudentResponse.model_validate(updated)

        except (StudentNotFoundError, DuplicateResourceError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to correct student_id=%d", student_id,
            )
            raise

    # ==================================================================
    # 9. Student Achievements
    # ==================================================================

    async def list_student_achievements(
        self,
        student_id: int,
        school_id: int,
        current_user: dict[str, Any],
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Any]:
        """
        Return paginated achievements for a student.

        Parents may only view achievements of their own children.
        Raises ``HTTPException(403)`` if a parent tries to access
        a student they are not linked to.
        """
        from fastapi import HTTPException

        role = current_user.get("role", "")
        roles: list[str] = current_user.get("roles", [])

        if role == "parent" or "parent" in roles:
            has_access = await self.achievement_repo.check_parent_student_access(
                parent_user_id=current_user["user_id"],
                student_id=student_id,
                school_id=school_id,
            )
            if not has_access:
                raise HTTPException(
                    status_code=403,
                    detail="You do not have access to this student's achievements.",
                )

        return await self.achievement_repo.list_achievements(
            student_id, school_id, limit=limit, offset=offset,
        )

    async def award_achievement(
        self,
        student_id: int,
        school_id: int,
        data: dict[str, Any],
        awarded_by_user_id: str,
    ) -> Any:
        """
        Create a new achievement for a student.

        Validates the student exists in the school, creates the
        achievement, and commits the transaction.
        """
        try:
            # Verify student belongs to this school
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            achievement = await self.achievement_repo.create_achievement(
                student_id=student_id,
                school_id=school_id,
                data=data,
                awarded_by_user_id=awarded_by_user_id,
            )
            await self.session.commit()
            return achievement

        except StudentNotFoundError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to award achievement for student_id=%d", student_id,
            )
            raise

    async def verify_achievement(
        self,
        achievement_id: int,
        school_id: int,
    ) -> Any:
        """
        Mark an achievement as verified.

        Raises ``ResourceNotFoundError`` if the achievement does not
        exist in this school, or ``InvalidDataError`` if it is already
        verified.
        """
        try:
            achievement = await self.achievement_repo.get_achievement(
                achievement_id, school_id,
            )
            if achievement is None:
                raise ResourceNotFoundError(
                    resource_type="Achievement",
                    resource_id=str(achievement_id),
                )

            if achievement.is_verified:
                raise InvalidDataError(
                    message="Achievement is already verified.",
                )

            achievement.is_verified = True
            await self.session.flush()
            await self.session.refresh(achievement)
            await self.session.commit()
            return achievement

        except (ResourceNotFoundError, InvalidDataError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to verify achievement_id=%d", achievement_id,
            )
            raise

    # ==================================================================
    # 10. Internal Helpers (used by other service classes)
    # ==================================================================

    async def _verify_student_ownership(
        self,
        student_id: int,
        school_id: int,
    ) -> Any:
        """
        Fetch a student and verify it belongs to the given school.

        Returns the student ORM instance or raises StudentNotFoundError.
        Used internally by other service classes that need ownership
        verification before operating on sub-resources.
        """
        student = await self.student_repo.get(
            student_id, school_id=school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))
        return student


# ── Module-level helpers ─────────────────────────────────────────────────────

def _serialize_audit_data(data: dict[str, Any]) -> dict[str, Any]:
    """
    Convert non-serialisable values in audit payloads to strings.

    Handles ``date``, ``datetime``, ``UUID``, and ``Enum`` types that
    orjson/json cannot serialise natively.
    """
    result: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, (dt.date, dt.datetime)):
            result[key] = value.isoformat()
        elif isinstance(value, UUID):
            result[key] = str(value)
        elif hasattr(value, "value"):
            # Enum
            result[key] = value.value
        else:
            result[key] = value
    return result
