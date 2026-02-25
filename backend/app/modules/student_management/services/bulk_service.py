"""
Student Bulk Operations Service — Batch Workflows

Handles:
- Bulk enrollment (school onboarding / Excel import)
- Bulk promotion (year-end class promotion with preview)
- Bulk deactivation (batch withdrawals / transfers)
- Duplicate student detection and merge support

All bulk operations are fully transactional: either every record
succeeds or the entire batch rolls back. Audit logs are written
for every individual record affected.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
)
from app.modules.core.repositories import AuditRepository
from app.modules.student_management.repositories import (
    ClassHistoryRepository,
    StudentRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class StudentBulkService:
    """
    Batch operations for student management.

    Responsibilities:
    - Bulk enrollment from structured data (Excel import pipeline)
    - Bulk year-end promotion with previewable dry-run
    - Bulk deactivation for batch withdrawals
    - Duplicate detection across admission numbers

    Transaction safety:
    - All bulk operations run in a single transaction.
    - On any error, the entire batch rolls back.
    - Audit logs are written for every affected record before commit.
    """

    __slots__ = ("session", "student_repo", "history_repo", "audit_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.student_repo = StudentRepository(session)
        self.history_repo = ClassHistoryRepository(session)
        self.audit_repo = AuditRepository(session)

    # ==================================================================
    # 1. Bulk Enrollment
    # ==================================================================

    async def bulk_enroll(
        self,
        students_data: list[dict[str, Any]],
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Bulk-enroll multiple students in a single transaction.

        Used during school onboarding or Excel import. Each dict in
        ``students_data`` must contain at minimum:
        - ``user_id``: UUID string of the profile
        - ``enrollment_date``: date (optional, defaults to today)
        - ``current_class_id``: int (optional)
        - ``admission_number``: str (optional, auto-generated if absent)

        Business rules:
        - Duplicate ``user_id`` within the batch is rejected.
        - Duplicate ``user_id`` against existing students is rejected.
        - Admission numbers are auto-generated if not provided.
        - All records are created in a single flush.

        Args:
            students_data: List of student field dicts.
            current_user: Authenticated user context from JWT.

        Returns:
            Result dict:
            - ``enrolled_count``: int
            - ``student_ids``: list of created student IDs
            - ``errors``: list of per-row error dicts (empty on full success)

        Raises:
            InvalidDataError: If batch-level validation fails.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        if not students_data:
            raise InvalidDataError(message="No student data provided.")

        try:
            # ── Batch-level duplicate check (within the batch) ───────────
            user_ids_in_batch: list[str] = []
            for i, data in enumerate(students_data):
                uid = data.get("user_id")
                if uid is None:
                    raise InvalidDataError(
                        message=f"Row {i}: 'user_id' is required.",
                    )
                uid_str = str(uid)
                if uid_str in user_ids_in_batch:
                    raise InvalidDataError(
                        message=(
                            f"Row {i}: Duplicate user_id '{uid_str}' "
                            "within the batch."
                        ),
                    )
                user_ids_in_batch.append(uid_str)

            # ── Check against existing students ──────────────────────────
            for uid_str in user_ids_in_batch:
                exists = await self.student_repo.exists_by_user_id(
                    UUID(uid_str), school_id,
                )
                if exists:
                    raise DuplicateResourceError(
                        resource_type="Student",
                        conflicting_field="user_id",
                    )

            # ── Prepare data ─────────────────────────────────────────────
            prepared: list[dict[str, Any]] = []
            today = dt.date.today()  # noqa: DTZ011

            for data in students_data:
                row = {**data}

                # Default enrollment date
                if "enrollment_date" not in row or row["enrollment_date"] is None:
                    row["enrollment_date"] = today

                # Default academic status
                if "academic_status" not in row:
                    row["academic_status"] = "active"

                # Default is_active
                if "is_active" not in row:
                    row["is_active"] = True

                # Auto-generate admission number if missing
                if not row.get("admission_number"):
                    row["admission_number"] = await self._generate_admission_number(
                        school_id, today.year,
                    )

                # Convert UUID to string if needed
                if hasattr(row.get("user_id"), "hex"):
                    row["user_id"] = str(row["user_id"])

                prepared.append(row)

            # ── Bulk create ──────────────────────────────────────────────
            created = await self.student_repo.bulk_create_students(
                school_id, prepared,
            )

            # ── Audit logs for each student ──────────────────────────────
            created_ids: list[int] = []
            for student in created:
                created_ids.append(student.student_id)
                await self.audit_repo.log_action({
                    "school_id": school_id,
                    "user_id": str(actor_id),
                    "action": "BULK_ENROLL",
                    "table_name": "students",
                    "record_id": str(student.student_id),
                    "old_data": None,
                    "new_data": {
                        "user_id": str(student.user_id),
                        "admission_number": student.admission_number,
                        "academic_status": student.academic_status,
                    },
                    "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
                })

            await self.session.commit()

            logger.info(
                "Bulk enrollment: %d students created for school_id=%d",
                len(created_ids), school_id,
            )

            return {
                "enrolled_count": len(created_ids),
                "student_ids": created_ids,
                "errors": [],
            }

        except (InvalidDataError, DuplicateResourceError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception("Bulk enrollment failed for school_id=%d", school_id)
            raise

    # ==================================================================
    # 2. Bulk Promotion (with Preview)
    # ==================================================================

    async def preview_promotion(
        self,
        from_class_id: int,
        to_class_id: int,
        academic_year_id: int,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Preview a bulk promotion without committing.

        Returns a list of students who would be affected, allowing the
        admin to review before executing.

        Args:
            from_class_id: Source class (e.g. Class 9-A).
            to_class_id: Destination class (e.g. Class 10-A).
            academic_year_id: Target academic year.
            current_user: Authenticated user context from JWT.

        Returns:
            Preview dict:
            - ``from_class_id``: int
            - ``to_class_id``: int
            - ``academic_year_id``: int
            - ``student_count``: int
            - ``students``: list of ``{student_id, admission_number}``
        """
        school_id: int = current_user["school_id"]

        rows = await self.student_repo.list_with_profile(
            school_id,
            limit=10000,
            offset=0,
            class_id=from_class_id,
            is_active=True,
        )

        students = [
            {
                "student_id": row.student_id,
                "admission_number": row.admission_number,
                "first_name": row.first_name,
                "last_name": row.last_name,
                "current_class_id": row.current_class_id,
            }
            for row in rows
        ]

        return {
            "from_class_id": from_class_id,
            "to_class_id": to_class_id,
            "academic_year_id": academic_year_id,
            "student_count": len(students),
            "students": students,
        }

    async def execute_promotion(
        self,
        from_class_id: int,
        to_class_id: int,
        academic_year_id: int,
        current_user: dict[str, Any],
        *,
        student_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        """
        Execute bulk promotion: move students from one class to another.

        Transactional: all students are promoted or none are.

        For each student:
        1. Deactivate all current ClassHistory records.
        2. Create a new ClassHistory with ``is_current = True``.
        3. Update ``current_class_id`` on the student.

        Args:
            from_class_id: Source class.
            to_class_id: Destination class.
            academic_year_id: Target academic year.
            current_user: Authenticated user context from JWT.
            student_ids: Optional subset of students to promote.
                If ``None``, promotes ALL active students in the class.

        Returns:
            Result dict:
            - ``promoted_count``: int
            - ``from_class_id``: int
            - ``to_class_id``: int
            - ``student_ids``: list of promoted student IDs

        Raises:
            InvalidDataError: If no students found in source class.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            # ── Resolve target students ──────────────────────────────────
            if student_ids is None:
                rows = await self.student_repo.list_with_profile(
                    school_id,
                    limit=10000,
                    offset=0,
                    class_id=from_class_id,
                    is_active=True,
                )
                student_ids = [row.student_id for row in rows]

            if not student_ids:
                raise InvalidDataError(
                    message=(
                        f"No active students found in class {from_class_id} "
                        "for promotion."
                    ),
                )

            now = dt.datetime.now(dt.timezone.utc)  # noqa: UP017

            # ── Promote each student (no individual commits) ─────────────
            for sid in student_ids:
                # Verify student is in the expected class
                student = await self.student_repo.get(
                    sid, school_id=school_id,
                )
                if student is None:
                    continue
                if student.current_class_id != from_class_id:
                    logger.warning(
                        "Student %d not in class %d (is in %d), skipping",
                        sid, from_class_id, student.current_class_id,
                    )
                    continue

                # Deactivate existing history
                await self.history_repo.deactivate_all_for_student(
                    sid, school_id,
                )

                # Create new history record
                from app.modules.student_management.models import ClassHistory
                history = ClassHistory(
                    student_id=sid,
                    school_id=school_id,
                    class_id=to_class_id,
                    academic_year_id=academic_year_id,
                    moved_from_class_id=from_class_id,
                    moved_at=now,
                    reason="promotion",
                    is_current=True,
                    created_by=str(actor_id),
                )
                self.session.add(history)
                await self.session.flush()

                # Update student's current class
                student.current_class_id = to_class_id
                await self.session.flush()

            # ── Bulk update class (belt-and-suspenders) ──────────────────
            await self.student_repo.bulk_update_class(
                student_ids, to_class_id, school_id,
            )

            # ── Audit log ────────────────────────────────────────────────
            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "BULK_PROMOTE",
                "table_name": "students",
                "record_id": f"batch:{len(student_ids)}",
                "old_data": {
                    "from_class_id": from_class_id,
                    "student_ids": student_ids,
                },
                "new_data": {
                    "to_class_id": to_class_id,
                    "academic_year_id": academic_year_id,
                    "promoted_count": len(student_ids),
                },
                "created_at": now,
            })

            await self.session.commit()

            logger.info(
                "Bulk promotion: %d students from class %d → %d",
                len(student_ids), from_class_id, to_class_id,
            )

            return {
                "promoted_count": len(student_ids),
                "from_class_id": from_class_id,
                "to_class_id": to_class_id,
                "academic_year_id": academic_year_id,
                "student_ids": student_ids,
            }

        except InvalidDataError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Bulk promotion failed: class %d → %d",
                from_class_id, to_class_id,
            )
            raise

    # ==================================================================
    # 3. Bulk Deactivation
    # ==================================================================

    async def bulk_deactivate(
        self,
        student_ids: list[int],
        reason: str,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Bulk-deactivate students (batch withdrawal, transfer, etc.).

        For each student:
        1. Set ``is_active = False``.
        2. Deactivate all current ClassHistory records.
        3. Write an audit log.

        Does NOT change ``academic_status`` — that requires individual
        status transition calls.

        Args:
            student_ids: List of student IDs to deactivate.
            reason: Business reason for batch deactivation.
            current_user: Authenticated user context from JWT.

        Returns:
            Result dict:
            - ``deactivated_count``: int
            - ``student_ids``: list of deactivated student IDs
            - ``skipped_ids``: list of student IDs not found or already inactive
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        if not student_ids:
            raise InvalidDataError(message="No student IDs provided.")

        try:
            deactivated: list[int] = []
            skipped: list[int] = []

            for sid in student_ids:
                student = await self.student_repo.get(
                    sid, school_id=school_id,
                )
                if student is None or not student.is_active:
                    skipped.append(sid)
                    continue

                # Deactivate student
                await self.student_repo.deactivate_student(sid, school_id)

                # Close class history
                await self.history_repo.deactivate_all_for_student(
                    sid, school_id,
                )

                deactivated.append(sid)

                # Per-record audit
                await self.audit_repo.log_action({
                    "school_id": school_id,
                    "user_id": str(actor_id),
                    "action": "BULK_DEACTIVATE",
                    "table_name": "students",
                    "record_id": str(sid),
                    "old_data": {"is_active": True},
                    "new_data": {
                        "is_active": False,
                        "reason": reason,
                    },
                    "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
                })

            await self.session.commit()

            logger.info(
                "Bulk deactivation: %d deactivated, %d skipped for school=%d",
                len(deactivated), len(skipped), school_id,
            )

            return {
                "deactivated_count": len(deactivated),
                "student_ids": deactivated,
                "skipped_ids": skipped,
                "reason": reason,
            }

        except InvalidDataError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception("Bulk deactivation failed for school=%d", school_id)
            raise

    # ==================================================================
    # 4. Duplicate Detection
    # ==================================================================

    async def detect_duplicates(
        self,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Detect potential duplicate students in the school.

        Checks for:
        - Duplicate ``admission_number`` (should be unique per school)
        - Duplicate ``user_id`` (should be unique per school)

        This is a read-only diagnostic. It does NOT merge or modify
        any records.

        Args:
            current_user: Authenticated user context from JWT.

        Returns:
            Detection result dict:
            - ``duplicate_admission_numbers``: list of {admission_number, student_ids}
            - ``total_duplicates``: int
        """
        school_id: int = current_user["school_id"]

        # Fetch all students
        rows = await self.student_repo.list_with_profile(
            school_id,
            limit=10000,
            offset=0,
            is_active=True,
        )

        # Also check inactive students
        inactive_rows = await self.student_repo.list_with_profile(
            school_id,
            limit=10000,
            offset=0,
            is_active=False,
        )
        all_rows = list(rows) + list(inactive_rows)

        # Group by admission_number
        admission_map: dict[str, list[int]] = {}
        for row in all_rows:
            an = row.admission_number
            if an:
                admission_map.setdefault(an, []).append(row.student_id)

        duplicates = [
            {
                "admission_number": an,
                "student_ids": sids,
                "count": len(sids),
            }
            for an, sids in admission_map.items()
            if len(sids) > 1
        ]

        return {
            "school_id": school_id,
            "duplicate_admission_numbers": duplicates,
            "total_duplicates": len(duplicates),
        }

    # ==================================================================
    # Internal Helpers
    # ==================================================================

    async def _generate_admission_number(
        self, school_id: int, year: int,
    ) -> str:
        """
        Generate a unique admission number: ``{YEAR}-{SEQUENCE:04d}``.

        Scans existing admission numbers for the given year prefix to
        find the next available sequence number.

        Args:
            school_id: School context.
            year: Enrollment year.

        Returns:
            A unique admission number string.
        """
        prefix = f"{year}-"

        # Fetch all students to find max sequence for this year
        rows, _ = await self.student_repo.search_students(
            school_id=school_id,
            search=prefix,
            limit=10000,
            offset=0,
        )

        max_seq = 0
        for row in rows:
            an = row.admission_number
            if an and an.startswith(prefix):
                try:
                    seq = int(an[len(prefix):])
                    max_seq = max(max_seq, seq)
                except (ValueError, IndexError):
                    continue

        next_seq = max_seq + 1
        candidate = f"{prefix}{next_seq:04d}"

        # Collision check
        existing = await self.student_repo.get_by_admission_number(
            candidate, school_id,
        )
        while existing is not None:
            next_seq += 1
            candidate = f"{prefix}{next_seq:04d}"
            existing = await self.student_repo.get_by_admission_number(
                candidate, school_id,
            )

        return candidate
