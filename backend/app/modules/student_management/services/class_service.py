"""
Student Class Service — Class Assignment, Promotion & Section Transfer

Handles:
- Assign student to class (initial or reassignment)
- Section transfer within same grade
- Class history management
- Alumni graduation
- Promotion preview (used by bulk service)

All class assignment operations are atomic — previous history records
are deactivated before the new one is inserted, within the same
transaction.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import (
    InvalidDataError,
    ResourceNotFoundError,
    StudentNotFoundError,
)
from sqlalchemy import text
from app.modules.core.repositories import AuditRepository
from app.modules.student_management.repositories import (
    ClassHistoryRepository,
    StudentRepository,
)
from app.modules.student_management.schemas import (
    ClassHistoryCreate,
    ClassHistoryResponse,
    StudentResponse,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class StudentClassService:
    """
    Service layer for class assignment and promotion workflows.

    Responsibilities:
    - Assign students to classes with history tracking
    - Transfer students between sections
    - Graduate students to alumni status
    - Provide class history for a student
    - Support bulk promotion via preview and execute steps
    """

    __slots__ = ("session", "student_repo", "history_repo", "audit_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.student_repo = StudentRepository(session)
        self.history_repo = ClassHistoryRepository(session)
        self.audit_repo = AuditRepository(session)

    # ==================================================================
    # 1. Assign Student to Class
    # ==================================================================

    async def assign_to_class(
        self,
        student_id: int,
        data: ClassHistoryCreate,
        current_user: dict[str, Any],
    ) -> ClassHistoryResponse:
        """
        Assign a student to a class with full history tracking.

        Steps:
        1. Verify student belongs to school.
        2. Verify class is not the same as current (no-op guard).
        3. Deactivate all previous class history records.
        4. Create new class history record (is_current=True).
        5. Update student's current_class_id.
        6. Audit log the assignment.
        7. Commit transaction.

        Args:
            student_id: Target student.
            data: Class assignment payload (class_id, academic_year_id, etc.).
            current_user: Authenticated user context from JWT.

        Returns:
            Newly created class history record.

        Raises:
            StudentNotFoundError: If student not found.
            InvalidDataError: If class_id matches current assignment.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            # ── BUG #3 FIX Part C: Defensive profile.school_id check ────
            # The record_class_history trigger looks up school_id from
            # profiles.  If it's NULL the trigger cascades into a NULL
            # academic_year_id → IntegrityError.  Fail fast with a clear
            # 422 so the admin knows to repair the profile first.
            profile_check = await self.session.execute(
                text(
                    "SELECT school_id FROM profiles "
                    "WHERE user_id = :uid"
                ),
                {"uid": str(student.user_id)},
            )
            profile_row = profile_check.mappings().first()
            if profile_row is None or profile_row["school_id"] is None:
                raise InvalidDataError(
                    message=(
                        "Student profile is missing school_id — "
                        "run profile repair first"
                    ),
                    details={
                        "student_id": student_id,
                        "user_id": str(student.user_id),
                    },
                )

            # ── Verify target class exists in this school ────────────────
            class_check = await self.session.execute(
                text(
                    "SELECT class_id FROM classes "
                    "WHERE class_id = :cid AND school_id = :sid"
                ),
                {"cid": data.class_id, "sid": school_id},
            )
            if class_check.first() is None:
                raise ResourceNotFoundError(
                    resource_type="Class",
                    resource_id=str(data.class_id),
                )

            # Guard: no-op if already in this class
            if student.current_class_id == data.class_id:
                existing = await self.history_repo.get_current_assignment(
                    student_id, school_id,
                )
                if existing is not None:
                    return ClassHistoryResponse.model_validate(existing)

            old_class_id = student.current_class_id

            # ── Deactivate previous history ──────────────────────────────
            await self.history_repo.deactivate_all_for_student(
                student_id, school_id,
            )

            # ── Create new history record ────────────────────────────────
            history_data = {
                "student_id": student_id,
                "class_id": data.class_id,
                "academic_year_id": data.academic_year_id,
                "school_id": school_id,
                "moved_from_class_id": data.moved_from_class_id or old_class_id,
                "reason": data.reason,
                "notes": data.notes,
                "is_current": True,
                "created_by": str(actor_id),
                "moved_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            }

            history = await self.history_repo.create(
                history_data, resource_type="ClassHistory",
            )

            # ── Update student's current_class_id ────────────────────────
            # BUG #3 FIX Part B: Set the Postgres session variable before
            # updating current_class_id.  The UPDATE fires the
            # record_class_history trigger, which needs school_id to look
            # up the active academic_year.  If profiles.school_id is
            # temporarily NULL (e.g. race condition), the trigger falls
            # back to current_setting('app.current_school_id').
            await self.session.execute(
                text("SELECT set_config('app.current_school_id', :val, true)"),
                {"val": str(school_id)},
            )
            await self.student_repo.update(
                student_id,
                {"current_class_id": data.class_id},
                school_id=school_id,
            )

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "CLASS_ASSIGN",
                "table_name": "class_history",
                "record_id": str(history.id),
                "old_data": {
                    "current_class_id": old_class_id,
                },
                "new_data": {
                    "class_id": data.class_id,
                    "academic_year_id": data.academic_year_id,
                    "reason": data.reason,
                },
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            logger.info(
                "Student assigned to class: student_id=%d class_id=%d "
                "from_class_id=%s school_id=%d",
                student_id,
                data.class_id,
                old_class_id,
                school_id,
            )

            return ClassHistoryResponse.model_validate(history)

        except (StudentNotFoundError, InvalidDataError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed class assignment: student_id=%d class_id=%d",
                student_id, data.class_id,
            )
            raise

    # ==================================================================
    # 2. Section Transfer
    # ==================================================================

    async def transfer_section(
        self,
        student_id: int,
        new_class_id: int,
        academic_year_id: int,
        current_user: dict[str, Any],
        *,
        reason: str = "section_transfer",
        notes: str | None = None,
    ) -> ClassHistoryResponse:
        """
        Transfer a student to a different section within the same grade.

        This is a convenience wrapper around ``assign_to_class`` with
        a pre-set reason of 'section_transfer'.

        Args:
            student_id: Target student.
            new_class_id: Destination class (different section).
            academic_year_id: Current academic year.
            current_user: Authenticated user context from JWT.
            reason: Reason for transfer (default: 'section_transfer').
            notes: Optional admin notes.

        Returns:
            New class history record.
        """
        data = ClassHistoryCreate(
            class_id=new_class_id,
            academic_year_id=academic_year_id,
            reason=reason,
            notes=notes,
        )
        return await self.assign_to_class(
            student_id, data, current_user,
        )

    # ==================================================================
    # 3. Graduate to Alumni
    # ==================================================================

    async def graduate_student(
        self,
        student_id: int,
        current_user: dict[str, Any],
        *,
        notes: str | None = None,
    ) -> StudentResponse:
        """
        Graduate a student to alumni status.

        Steps:
        1. Verify student is active.
        2. Set academic_status = 'graduated'.
        3. Deactivate is_active.
        4. Close all class history records.
        5. Audit log.

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.
            notes: Optional graduation notes.

        Returns:
            Updated student response.

        Raises:
            StudentNotFoundError: If not found.
            InvalidDataError: If student is not in 'active' status.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            if student.academic_status != "active":
                raise InvalidDataError(
                    message=(
                        f"Cannot graduate student with status "
                        f"'{student.academic_status}'. Only active students "
                        f"can be graduated."
                    ),
                )

            # ── Apply status changes ─────────────────────────────────────
            await self.student_repo.update_academic_status(
                student_id, school_id, "graduated",
            )
            await self.student_repo.deactivate_student(student_id, school_id)

            # ── Close class history ──────────────────────────────────────
            await self.history_repo.deactivate_all_for_student(
                student_id, school_id,
            )

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "GRADUATE",
                "table_name": "students",
                "record_id": str(student_id),
                "old_data": {
                    "academic_status": "active",
                    "is_active": True,
                },
                "new_data": {
                    "academic_status": "graduated",
                    "is_active": False,
                    "notes": notes,
                },
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            logger.info(
                "Student graduated: student_id=%d school_id=%d",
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
                "Failed to graduate student_id=%d", student_id,
            )
            raise

    # ==================================================================
    # 4. Class History Retrieval
    # ==================================================================

    async def get_class_history(
        self,
        student_id: int,
        current_user: dict[str, Any],
    ) -> list[ClassHistoryResponse]:
        """
        Get the full class history for a student.

        Returns all class assignment records in reverse chronological
        order (newest first). No pagination — class history is bounded.

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.

        Returns:
            List of class history responses.

        Raises:
            StudentNotFoundError: If student not found.
        """
        school_id: int = current_user["school_id"]

        # Verify ownership
        student = await self.student_repo.get(
            student_id, school_id=school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        records = await self.history_repo.get_history_for_student(
            student_id, school_id,
        )
        return [ClassHistoryResponse.model_validate(r) for r in records]

    async def get_current_class(
        self,
        student_id: int,
        current_user: dict[str, Any],
    ) -> ClassHistoryResponse | None:
        """
        Get the current class assignment for a student.

        Returns the single history record with ``is_current = True``,
        or ``None`` if no active assignment exists.

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.

        Returns:
            Current class history record or None.

        Raises:
            StudentNotFoundError: If student not found.
        """
        school_id: int = current_user["school_id"]

        student = await self.student_repo.get(
            student_id, school_id=school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        record = await self.history_repo.get_current_assignment(
            student_id, school_id,
        )
        if record is None:
            return None

        return ClassHistoryResponse.model_validate(record)

    # ==================================================================
    # 5. Internal: Promote Single Student (used by BulkService)
    # ==================================================================

    async def _promote_student_internal(
        self,
        student_id: int,
        from_class_id: int,
        to_class_id: int,
        academic_year_id: int,
        school_id: int,
        actor_id: UUID,
        *,
        reason: str = "promoted",
        notes: str | None = None,
    ) -> None:
        """
        Internal promotion for a single student (no commit).

        Used by the bulk promotion workflow. The caller (BulkService)
        owns the transaction boundary.

        This method:
        1. Deactivates previous class history.
        2. Creates new history record.
        3. Updates current_class_id on the student.
        4. Writes audit log.

        Does NOT commit — caller must commit after processing all students.
        """
        # Deactivate previous
        await self.history_repo.deactivate_all_for_student(
            student_id, school_id,
        )

        # New history record
        await self.history_repo.create(
            {
                "student_id": student_id,
                "class_id": to_class_id,
                "academic_year_id": academic_year_id,
                "school_id": school_id,
                "moved_from_class_id": from_class_id,
                "reason": reason,
                "notes": notes,
                "is_current": True,
                "created_by": str(actor_id),
                "moved_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            },
            resource_type="ClassHistory",
        )

        # Update student's current_class_id
        await self.student_repo.update(
            student_id,
            {"current_class_id": to_class_id},
            school_id=school_id,
        )

        # Audit
        await self.audit_repo.log_action({
            "school_id": school_id,
            "user_id": str(actor_id),
            "action": "PROMOTE",
            "table_name": "students",
            "record_id": str(student_id),
            "old_data": {"current_class_id": from_class_id},
            "new_data": {
                "current_class_id": to_class_id,
                "reason": reason,
            },
            "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
        })
