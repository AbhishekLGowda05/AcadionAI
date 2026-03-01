"""
Student Measurement Service — Uniform Sizing Management

Handles:
- Upsert uniform measurements (shirt, trouser/skirt, shoe)
- Retrieve measurements for a student
- Uniform size aggregation report for procurement planning

Design: one record per student (UNIQUE on student_id), upsert semantics.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import StudentNotFoundError
from app.modules.core.repositories import AuditRepository
from app.modules.student_management.repositories import (
    StudentMeasurementRepository,
    StudentRepository,
)
from app.modules.student_management.schemas import (
    StudentMeasurementResponse,
    StudentMeasurementUpsert,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class StudentMeasurementService:
    """
    Uniform measurement management.

    Responsibilities:
    - Upsert student measurements (create-or-update atomically)
    - Retrieve measurements
    - Aggregation for uniform procurement reports
    """

    __slots__ = ("session", "student_repo", "measurement_repo", "audit_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.student_repo = StudentRepository(session)
        self.measurement_repo = StudentMeasurementRepository(session)
        self.audit_repo = AuditRepository(session)

    # ==================================================================
    # 1. Upsert Measurements
    # ==================================================================

    async def upsert_measurements(
        self,
        student_id: int,
        data: StudentMeasurementUpsert,
        current_user: dict[str, Any],
    ) -> StudentMeasurementResponse:
        """
        Create or update uniform measurements for a student.

        Upsert semantics:
        - If no record exists → INSERT with provided fields.
        - If record exists → UPDATE only the non-None fields.

        ``measured_date`` defaults to today if not provided on initial create.

        Args:
            student_id: Target student.
            data: Measurement payload (all fields optional).
            current_user: Authenticated user context from JWT.

        Returns:
            Measurement response (created or updated).

        Raises:
            StudentNotFoundError: If student not found in school.
        """
        school_id: int = current_user["school_id"]
        actor_id = UUID(current_user["user_id"])

        try:
            # ── Verify student ownership ─────────────────────────────────
            student = await self.student_repo.get(
                student_id, school_id=school_id,
            )
            if student is None:
                raise StudentNotFoundError(student_id=str(student_id))

            # ── Capture old state for audit ──────────────────────────────
            existing = await self.measurement_repo.get_by_student(
                student_id, school_id,
            )
            is_create = existing is None
            old_data: dict[str, Any] | None = None
            if existing is not None:
                old_data = {
                    "shirt_size": existing.shirt_size,
                    "trouser_skirt_size": existing.trouser_skirt_size,
                    "shoe_size": existing.shoe_size,
                    "measured_date": (
                        existing.measured_date.isoformat()
                        if existing.measured_date else None
                    ),
                }

            # ── Build data for upsert ────────────────────────────────────
            measurement_data = data.model_dump(exclude_none=True)

            # Default measured_date to today on first create
            if is_create and "measured_date" not in measurement_data:
                measurement_data["measured_date"] = dt.date.today()  # noqa: DTZ011

            # ── Upsert ───────────────────────────────────────────────────
            record = await self.measurement_repo.upsert(
                student_id, school_id, measurement_data,
            )

            # ── Audit log ────────────────────────────────────────────────
            new_data = {
                "shirt_size": record.shirt_size,
                "trouser_skirt_size": record.trouser_skirt_size,
                "shoe_size": record.shoe_size,
                "measured_date": (
                    record.measured_date.isoformat()
                    if record.measured_date else None
                ),
            }

            await self.audit_repo.log_action({
                "school_id": school_id,
                "user_id": str(actor_id),
                "action": "CREATE" if is_create else "UPDATE",
                "table_name": "student_measurements",
                "record_id": str(record.id),
                "old_data": old_data,
                "new_data": new_data,
                "created_at": dt.datetime.now(dt.timezone.utc),  # noqa: UP017
            })

            await self.session.commit()

            logger.info(
                "Measurements %s: student_id=%d school_id=%d",
                "created" if is_create else "updated",
                student_id, school_id,
            )

            return StudentMeasurementResponse.model_validate(record)

        except StudentNotFoundError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Failed to upsert measurements for student_id=%d",
                student_id,
            )
            raise

    # ==================================================================
    # 2. Get Measurements
    # ==================================================================

    async def get_measurements(
        self,
        student_id: int,
        current_user: dict[str, Any],
    ) -> StudentMeasurementResponse | None:
        """
        Retrieve current uniform measurements for a student.

        Args:
            student_id: Target student.
            current_user: Authenticated user context from JWT.

        Returns:
            Measurement response or ``None`` if not yet recorded.

        Raises:
            StudentNotFoundError: If student not found in school.
        """
        school_id: int = current_user["school_id"]

        student = await self.student_repo.get(
            student_id, school_id=school_id,
        )
        if student is None:
            raise StudentNotFoundError(student_id=str(student_id))

        record = await self.measurement_repo.get_by_student(
            student_id, school_id,
        )
        if record is None:
            return None

        return StudentMeasurementResponse.model_validate(record)

    # ==================================================================
    # 3. Uniform Size Aggregation Report
    # ==================================================================

    async def get_size_distribution(
        self,
        current_user: dict[str, Any],
        *,
        class_id: int | None = None,
    ) -> dict[str, Any]:
        """
        Aggregate uniform size distribution across students.

        Used by the school for uniform procurement planning. Returns
        counts per size for each measurement type.

        If ``class_id`` is provided, narrows to students in that class.

        Implementation note: This queries students and their measurements
        in-app because there's no dedicated SQL aggregation method in the
        repository. For schools with typical enrollment (< 5000 students),
        this is efficient.

        Args:
            current_user: Authenticated user context from JWT.
            class_id: Optional class filter.

        Returns:
            Aggregation result dict:
            - ``total_students``: total active students matched
            - ``measured_count``: students with measurement records
            - ``unmeasured_count``: students without measurements
            - ``shirt_sizes``: dict[size, count]
            - ``trouser_skirt_sizes``: dict[size, count]
            - ``shoe_sizes``: dict[size, count]
        """
        school_id: int = current_user["school_id"]

        # Fetch students with filters
        students = await self.student_repo.list_with_profile(
            school_id,
            limit=10000,
            offset=0,
            class_id=class_id,
            is_active=True,
        )

        student_ids = [row.student_id for row in students]
        total_students = len(student_ids)

        # Fetch measurements for each student
        shirt_sizes: dict[str, int] = {}
        trouser_sizes: dict[str, int] = {}
        shoe_sizes: dict[str, int] = {}
        measured_count = 0

        for sid in student_ids:
            record = await self.measurement_repo.get_by_student(
                sid, school_id,
            )
            if record is None:
                continue
            measured_count += 1

            if record.shirt_size:
                shirt_sizes[record.shirt_size] = (
                    shirt_sizes.get(record.shirt_size, 0) + 1
                )
            if record.trouser_skirt_size:
                trouser_sizes[record.trouser_skirt_size] = (
                    trouser_sizes.get(record.trouser_skirt_size, 0) + 1
                )
            if record.shoe_size:
                shoe_sizes[record.shoe_size] = (
                    shoe_sizes.get(record.shoe_size, 0) + 1
                )

        return {
            "total_students": total_students,
            "measured_count": measured_count,
            "unmeasured_count": total_students - measured_count,
            "shirt_sizes": dict(sorted(shirt_sizes.items())),
            "trouser_skirt_sizes": dict(sorted(trouser_sizes.items())),
            "shoe_sizes": dict(sorted(shoe_sizes.items())),
        }
