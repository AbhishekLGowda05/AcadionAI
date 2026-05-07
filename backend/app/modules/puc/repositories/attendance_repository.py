"""Repository for PUC per-session subject attendance.

The underlying table ``puc_subject_attendance`` is RANGE-partitioned by
``attendance_date``.  All targeted queries include ``attendance_date`` in the
WHERE clause so the query planner can prune partitions.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import case, func, select

from app.db.base_repository import BaseRepository
from app.modules.puc.models.subject_attendance import PucSubjectAttendance
from app.modules.puc.models.subject_offering import PucSubjectOffering


class PucAttendanceRepository(BaseRepository[PucSubjectAttendance]):
    model = PucSubjectAttendance
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "attendance_date"
    default_order_desc = True

    # ------------------------------------------------------------------
    # Base-method overrides (typed wrappers)
    # ------------------------------------------------------------------

    async def create(self, data: dict[str, Any]) -> PucSubjectAttendance:
        return await super().create(data)

    async def get_by_id(self, id: int, school_id: int) -> PucSubjectAttendance | None:
        stmt = (
            select(PucSubjectAttendance)
            .where(
                PucSubjectAttendance.id == id,
                PucSubjectAttendance.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list(
        self,
        school_id: int,
        filters: dict[str, Any] | None = None,
        limit: int | None = 50,
        offset: int | None = 0,
        *,
        order_field: str | None = None,
        order_desc: bool | None = None,
    ) -> list[PucSubjectAttendance]:
        lim = 10_000 if limit is None else limit
        off = 0 if offset is None else offset
        return await super().list(
            school_id=school_id,
            filters=filters,
            limit=lim,
            offset=off,
            order_field=order_field,
            order_desc=order_desc,
        )

    async def update(
        self,
        id: int,
        school_id: int,
        data: dict[str, Any],
    ) -> PucSubjectAttendance | None:
        return await super().update(id, data, school_id=school_id)

    async def delete(self, id: int, school_id: int) -> bool:
        return await super().delete(id, school_id=school_id)

    # ------------------------------------------------------------------
    # Upsert / lookup helpers
    # ------------------------------------------------------------------

    async def get_by_student_and_session(
        self,
        student_id: int,
        session_id: int,
        school_id: int,
        attendance_date: dt.date,
    ) -> PucSubjectAttendance | None:
        """Return an existing attendance record for (student, session).

        ``attendance_date`` is required for partition pruning on the
        RANGE-partitioned table — always pass the session's date.
        """
        stmt = (
            select(PucSubjectAttendance)
            .where(
                PucSubjectAttendance.student_id == student_id,
                PucSubjectAttendance.session_id == session_id,
                PucSubjectAttendance.school_id == school_id,
                PucSubjectAttendance.attendance_date == attendance_date,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_attendance_for_session(
        self,
        session_id: int,
        school_id: int,
        attendance_date: dt.date,
    ) -> list[PucSubjectAttendance]:
        """Return all attendance rows for a session (used for bulk upsert).

        ``attendance_date`` enables partition pruning.
        """
        stmt = (
            select(PucSubjectAttendance)
            .where(
                PucSubjectAttendance.session_id == session_id,
                PucSubjectAttendance.school_id == school_id,
                PucSubjectAttendance.attendance_date == attendance_date,
            )
            .order_by(PucSubjectAttendance.student_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_cascade_records_for_student_date(
        self,
        student_id: int,
        attendance_date: dt.date,
        school_id: int,
    ) -> list[PucSubjectAttendance]:
        """Return all cascade-derived attendance rows for a student on a date.

        Only returns records with ``is_cascade = true`` so manual records are
        never accidentally modified by the cascade service.
        Partition pruning applied via ``attendance_date``.
        """
        stmt = (
            select(PucSubjectAttendance)
            .where(
                PucSubjectAttendance.student_id == student_id,
                PucSubjectAttendance.attendance_date == attendance_date,
                PucSubjectAttendance.school_id == school_id,
                PucSubjectAttendance.is_cascade.is_(True),
            )
            .order_by(PucSubjectAttendance.session_id)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_manual_session_ids_for_student_date(
        self,
        student_id: int,
        attendance_date: dt.date,
        school_id: int,
    ) -> set[int]:
        """Return session_ids that already have manual (non-cascade) attendance
        for a student on a given date.

        The cascade service uses this to skip sessions that have been manually
        attended — manual attendance always wins.
        """
        stmt = (
            select(PucSubjectAttendance.session_id)
            .where(
                PucSubjectAttendance.student_id == student_id,
                PucSubjectAttendance.attendance_date == attendance_date,
                PucSubjectAttendance.school_id == school_id,
                PucSubjectAttendance.is_cascade.is_(False),
            )
        )
        result = await self.session.execute(stmt)
        return {row[0] for row in result}

    # ------------------------------------------------------------------
    # Aggregation
    # ------------------------------------------------------------------

    async def get_attendance_summary(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> dict[str, Any]:
        """Return total / attended session counts and attendance percentage.

        present + late + excused counts as attended (75-% rule).
        """
        offering = PucSubjectOffering
        attended_expr = case(
            (
                PucSubjectAttendance.status.in_(("present", "late", "excused")),
                1,
            ),
            else_=0,
        )
        stmt = (
            select(
                func.count(PucSubjectAttendance.id),
                func.coalesce(func.sum(attended_expr), 0),
            )
            .join(offering, PucSubjectAttendance.offering_id == offering.id)
            .where(
                PucSubjectAttendance.school_id == school_id,
                PucSubjectAttendance.student_id == student_id,
                PucSubjectAttendance.subject_id == subject_id,
                offering.school_id == school_id,
                offering.academic_year_id == academic_year_id,
            )
        )
        result = await self.session.execute(stmt)
        row = result.one()
        total_sessions = int(row[0] or 0)
        attended_sessions = int(row[1] or 0)
        attendance_percentage = (
            float(Decimal(attended_sessions) / Decimal(total_sessions) * 100)
            if total_sessions
            else 0.0
        )
        return {
            "total_sessions": total_sessions,
            "attended_sessions": attended_sessions,
            "attendance_percentage": attendance_percentage,
        }

    async def get_full_attendance_summary(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
    ) -> dict[str, Any]:
        """Return per-status counts, total, and attendance percentage in ONE query.

        Replaces the two-query pattern (aggregate + full list) previously used
        in the service layer.  A single GROUP BY on status produces all needed
        counts without loading every row into Python.

        Returns a dict with keys:
            total_sessions, attended_sessions, attendance_percentage,
            present_count, absent_count, late_count, excused_count
        """
        offering = PucSubjectOffering
        stmt = (
            select(
                PucSubjectAttendance.status,
                func.count(PucSubjectAttendance.id).label("cnt"),
            )
            .join(offering, PucSubjectAttendance.offering_id == offering.id)
            .where(
                PucSubjectAttendance.school_id == school_id,
                PucSubjectAttendance.student_id == student_id,
                PucSubjectAttendance.subject_id == subject_id,
                offering.school_id == school_id,
                offering.academic_year_id == academic_year_id,
            )
            .group_by(PucSubjectAttendance.status)
        )
        result = await self.session.execute(stmt)
        rows = result.all()

        counts: dict[str, int] = {
            "present": 0,
            "absent": 0,
            "late": 0,
            "excused": 0,
        }
        for status, cnt in rows:
            if status in counts:
                counts[status] = int(cnt)

        total_sessions = sum(counts.values())
        attended_sessions = counts["present"] + counts["late"] + counts["excused"]
        attendance_percentage = (
            float(Decimal(attended_sessions) / Decimal(total_sessions) * 100)
            if total_sessions
            else 0.0
        )
        return {
            "total_sessions": total_sessions,
            "attended_sessions": attended_sessions,
            "attendance_percentage": attendance_percentage,
            "present_count": counts["present"],
            "absent_count": counts["absent"],
            "late_count": counts["late"],
            "excused_count": counts["excused"],
        }

    async def get_all_attendance_for_date(
        self,
        school_id: int,
        attendance_date: dt.date,
    ) -> list[PucSubjectAttendance]:
        """Return ALL attendance records for a school on a given date.

        This is the bulk-cascade optimisation query — one round-trip replaces
        two per-student queries (cascade + manual) inside ``cascade_bulk_daily``.
        Partition pruning is applied via ``attendance_date``.
        """
        stmt = (
            select(PucSubjectAttendance)
            .where(
                PucSubjectAttendance.school_id == school_id,
                PucSubjectAttendance.attendance_date == attendance_date,
            )
            .order_by(
                PucSubjectAttendance.student_id,
                PucSubjectAttendance.session_id,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Session-type split (for eligibility computation)
    # ------------------------------------------------------------------

    async def get_attendance_summaries_batch(
        self,
        student_id: int,
        subject_ids: list[int],
        academic_year_id: int,
        school_id: int,
    ) -> dict[tuple[int, str], dict[str, Any]]:
        """Return attendance summaries for multiple subjects grouped by (subject_id, session_type).

        Single query replaces 2×N separate calls in compute_all_for_student (theory + practical
        per subject). Returns a dict keyed by (subject_id, session_type).
        """
        if not subject_ids:
            return {}

        offering = PucSubjectOffering
        attended_expr = case(
            (
                PucSubjectAttendance.status.in_(("present", "late", "excused")),
                1,
            ),
            else_=0,
        )
        stmt = (
            select(
                PucSubjectAttendance.subject_id,
                PucSubjectAttendance.session_type,
                func.count(PucSubjectAttendance.id).label("total"),
                func.coalesce(func.sum(attended_expr), 0).label("attended"),
            )
            .join(offering, PucSubjectAttendance.offering_id == offering.id)
            .where(
                PucSubjectAttendance.school_id == school_id,
                PucSubjectAttendance.student_id == student_id,
                PucSubjectAttendance.subject_id.in_(subject_ids),
                offering.school_id == school_id,
                offering.academic_year_id == academic_year_id,
            )
            .group_by(PucSubjectAttendance.subject_id, PucSubjectAttendance.session_type)
        )
        result = await self.session.execute(stmt)
        rows = result.all()

        summaries: dict[tuple[int, str], dict[str, Any]] = {}
        for subject_id, session_type, total, attended in rows:
            total = int(total or 0)
            attended = int(attended or 0)
            pct = float(Decimal(attended) / Decimal(total) * 100) if total else 0.0
            summaries[(subject_id, session_type)] = {
                "total_sessions": total,
                "attended_sessions": attended,
                "attendance_percentage": pct,
            }
        return summaries

    async def get_attendance_summary_by_session_type(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        school_id: int,
        session_type: str,
    ) -> dict[str, Any]:
        """Return total / attended counts filtered by session_type.

        Same semantics as get_attendance_summary but scoped to a specific
        session_type ("theory" or "practical"). Used for eligibility
        computation which requires separate theory/practical percentages.
        """
        offering = PucSubjectOffering
        attended_expr = case(
            (
                PucSubjectAttendance.status.in_(("present", "late", "excused")),
                1,
            ),
            else_=0,
        )
        stmt = (
            select(
                func.count(PucSubjectAttendance.id),
                func.coalesce(func.sum(attended_expr), 0),
            )
            .join(offering, PucSubjectAttendance.offering_id == offering.id)
            .where(
                PucSubjectAttendance.school_id == school_id,
                PucSubjectAttendance.student_id == student_id,
                PucSubjectAttendance.subject_id == subject_id,
                PucSubjectAttendance.session_type == session_type,
                offering.school_id == school_id,
                offering.academic_year_id == academic_year_id,
            )
        )
        result = await self.session.execute(stmt)
        row = result.one()
        total_sessions = int(row[0] or 0)
        attended_sessions = int(row[1] or 0)
        attendance_percentage = (
            float(Decimal(attended_sessions) / Decimal(total_sessions) * 100)
            if total_sessions
            else 0.0
        )
        return {
            "total_sessions": total_sessions,
            "attended_sessions": attended_sessions,
            "attendance_percentage": attendance_percentage,
        }

    # ------------------------------------------------------------------
    # Bulk operations
    # ------------------------------------------------------------------

    async def bulk_insert_attendance(
        self,
        records: list[dict[str, Any]],
    ) -> list[PucSubjectAttendance]:
        """Batch-insert attendance records. All records in a single flush."""
        return await self.bulk_create(records)


__all__ = ["PucAttendanceRepository"]
