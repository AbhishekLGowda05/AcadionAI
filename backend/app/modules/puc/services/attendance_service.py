"""PUC Attendance Service (Step 15) and Cascade Attendance Service (Step 16).

Step 15 — PucAttendanceService
    Records per-session subject attendance with full upsert semantics.

    Upsert rules:
    - If no record exists for (student, session) → INSERT.
    - If a cascade record exists (is_cascade=True) → UPGRADE to manual:
      set is_cascade=False, cascade_source=None, update status.
    - If a manual record exists (is_cascade=False) → UPDATE status.

    This ensures manual attendance always takes precedence over cascade-derived
    records, and repeated submissions are safe (idempotent).

Step 16 — PucCascadeAttendanceService
    Derives subject attendance from a daily (class-level) attendance signal.
    Each cascade-derived record is tagged with ``is_cascade=True`` and a
    ``cascade_source`` string so it can be distinguished from manual entries.

    Override semantics:
    - Manual records (is_cascade=False) are NEVER overwritten by cascade.
    - Cascade records ARE overwritten if the daily status changes.
    - When Step 15 manually marks attendance for a session that previously had
      a cascade record, the cascade flag is cleared (manual wins permanently).

    Bulk cascade is optimised with pre-fetch of sessions and existing
    attendance to minimise round-trips to the RANGE-partitioned table.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.puc.repositories.attendance_repository import PucAttendanceRepository
from app.modules.puc.repositories.offering_repository import PucOfferingRepository
from app.modules.puc.repositories.offering_student_repository import (
    PucOfferingStudentRepository,
)
from app.modules.puc.repositories.session_repository import PucSessionRepository
from app.modules.puc.schemas.attendance import (
    AttendanceSummary,
    BulkAttendanceCreate,
    SubjectAttendanceCreate,
    SubjectAttendanceResponse,
    SubjectAttendanceUpdate,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result data classes
# ---------------------------------------------------------------------------

@dataclass
class BulkAttendanceResult:
    created_count: int = 0
    updated_count: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class CascadeResult:
    cascaded_count: int = 0
    skipped_count: int = 0


# ===========================================================================
# PucAttendanceService — Step 15
# ===========================================================================

class PucAttendanceService:
    """Records and queries per-session PUC subject attendance.

    Transaction ownership: this service calls ``session.commit()`` on every
    successful mutation.
    """

    __slots__ = (
        "session",
        "attendance_repo",
        "session_repo",
        "offering_repo",
        "offering_student_repo",
    )

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.attendance_repo = PucAttendanceRepository(session)
        self.session_repo = PucSessionRepository(session)
        self.offering_repo = PucOfferingRepository(session)
        self.offering_student_repo = PucOfferingStudentRepository(session)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def mark_attendance(
        self,
        school_id: int,
        payload: SubjectAttendanceCreate,
        actor_id: UUID,
    ) -> SubjectAttendanceResponse:
        """Mark or update attendance for a single student-session pair.

        Upsert logic:
        - No existing record → INSERT.
        - Existing cascade record → UPGRADE to manual (clear is_cascade flag).
        - Existing manual record → UPDATE status.

        Raises:
            ResourceNotFoundError: Session not found.
            InvalidDataError: Session is cancelled.
            InvalidDataError: Student is not an active member of the offering.
            InvalidDataError: attendance_date does not match session_date.
        """
        logger.info(
            "PUC::AttendanceService::mark_attendance session=%d student=%d "
            "school_id=%d actor=%s",
            payload.session_id,
            payload.student_id,
            school_id,
            actor_id,
        )
        try:
            # Validate session.
            session_obj = await self.session_repo.get_by_id(
                payload.session_id, school_id
            )
            if session_obj is None:
                raise ResourceNotFoundError(resource_type="PucInstructionalSession")
            if session_obj.is_cancelled:
                raise InvalidDataError(
                    message="Cannot mark attendance for a cancelled session.",
                    details={"session_id": payload.session_id},
                )
            if payload.attendance_date != session_obj.session_date:
                raise InvalidDataError(
                    message="attendance_date must match the session's session_date.",
                    details={
                        "provided_date": str(payload.attendance_date),
                        "session_date": str(session_obj.session_date),
                    },
                )

            # Validate student is active in the offering.
            membership = await self.offering_student_repo.get_by_offering_student(
                offering_id=session_obj.offering_id,
                student_id=payload.student_id,
                school_id=school_id,
            )
            if membership is None or not membership.is_active:
                raise InvalidDataError(
                    message="Student is not an active member of this offering.",
                    details={
                        "student_id": payload.student_id,
                        "offering_id": session_obj.offering_id,
                    },
                )

            # Upsert.
            existing = await self.attendance_repo.get_by_student_and_session(
                student_id=payload.student_id,
                session_id=payload.session_id,
                school_id=school_id,
                attendance_date=payload.attendance_date,
            )

            if existing is not None:
                update_data: dict[str, Any] = {"status": payload.status}
                if existing.is_cascade:
                    # Upgrade cascade → manual.
                    update_data["is_cascade"] = False
                    update_data["cascade_source"] = None
                    update_data["recorded_by"] = str(actor_id)
                else:
                    update_data["recorded_by"] = str(actor_id)

                updated = await self.attendance_repo.update(
                    existing.id, school_id, update_data
                )
                await self.session.commit()
                return SubjectAttendanceResponse.model_validate(updated)

            # Insert new record.
            record_data: dict[str, Any] = {
                "school_id": school_id,
                "student_id": payload.student_id,
                "session_id": payload.session_id,
                "subject_id": payload.subject_id,
                "offering_id": payload.offering_id,
                "attendance_date": payload.attendance_date,
                "status": payload.status,
                "session_type": payload.session_type,
                "is_cascade": False,
                "cascade_source": None,
                "recorded_by": str(actor_id) if actor_id else None,
            }
            record = await self.attendance_repo.create(record_data)
            await self.session.commit()
            return SubjectAttendanceResponse.model_validate(record)

        except (InvalidDataError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::AttendanceService::mark_attendance failed session=%d student=%d "
                "school_id=%d",
                payload.session_id,
                payload.student_id,
                school_id,
            )
            raise

    async def bulk_mark_attendance(
        self,
        school_id: int,
        payload: BulkAttendanceCreate,
        actor_id: UUID,
    ) -> BulkAttendanceResult:
        """Mark attendance for all students in a session in one operation.

        Processing is optimised with pre-fetching:
        1. Load active offering roster once.
        2. Load all existing attendance rows for the session once.
        3. Classify each incoming record as insert or update.
        4. Batch insert new records; update existing records individually.

        Students not present in the active offering roster are recorded in
        ``errors`` and skipped — the rest are processed.
        """
        logger.info(
            "PUC::AttendanceService::bulk_mark_attendance session=%d "
            "records=%d school_id=%d actor=%s",
            payload.session_id,
            len(payload.records),
            school_id,
            actor_id,
        )
        try:
            # Validate session.
            session_obj = await self.session_repo.get_by_id(
                payload.session_id, school_id
            )
            if session_obj is None:
                raise ResourceNotFoundError(resource_type="PucInstructionalSession")
            if session_obj.is_cancelled:
                raise InvalidDataError(
                    message="Cannot mark attendance for a cancelled session.",
                    details={"session_id": payload.session_id},
                )

            # Load active roster as a set for O(1) membership check.
            roster = await self.offering_repo.get_students_in_offering(
                offering_id=payload.offering_id,
                school_id=school_id,
            )
            active_student_ids = {s.student_id for s in roster}

            # Pre-fetch existing attendance for this session.
            existing_records = await self.attendance_repo.get_attendance_for_session(
                session_id=payload.session_id,
                school_id=school_id,
                attendance_date=payload.attendance_date,
            )
            existing_map: dict[int, Any] = {
                r.student_id: r for r in existing_records
            }

            result = BulkAttendanceResult()
            to_insert: list[dict[str, Any]] = []

            for rec in payload.records:
                if rec.student_id not in active_student_ids:
                    result.errors.append({
                        "student_id": rec.student_id,
                        "reason": "Student is not an active member of this offering.",
                    })
                    continue

                if rec.student_id in existing_map:
                    # Update existing (honour upsert / cascade-override rules).
                    existing = existing_map[rec.student_id]
                    update_data: dict[str, Any] = {"status": rec.status}
                    if existing.is_cascade:
                        update_data["is_cascade"] = False
                        update_data["cascade_source"] = None
                        update_data["recorded_by"] = str(actor_id)
                    else:
                        update_data["recorded_by"] = str(actor_id)

                    await self.attendance_repo.update(
                        existing.id, school_id, update_data
                    )
                    result.updated_count += 1
                else:
                    # Collect for bulk insert.
                    to_insert.append({
                        "school_id": school_id,
                        "student_id": rec.student_id,
                        "session_id": payload.session_id,
                        "subject_id": payload.subject_id,
                        "offering_id": payload.offering_id,
                        "attendance_date": payload.attendance_date,
                        "status": rec.status,
                        "session_type": rec.session_type,
                        "is_cascade": False,
                        "cascade_source": None,
                        "recorded_by": str(actor_id) if actor_id else None,
                    })

            if to_insert:
                await self.attendance_repo.bulk_insert_attendance(to_insert)
                result.created_count = len(to_insert)

            await self.session.commit()

            logger.info(
                "PUC::AttendanceService::bulk_mark_attendance done session=%d "
                "created=%d updated=%d errors=%d school_id=%d",
                payload.session_id,
                result.created_count,
                result.updated_count,
                len(result.errors),
                school_id,
            )
            return result

        except (InvalidDataError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::AttendanceService::bulk_mark_attendance failed session=%d school_id=%d",
                payload.session_id,
                school_id,
            )
            raise

    async def get_attendance_by_session(
        self,
        school_id: int,
        session_id: int,
    ) -> list[SubjectAttendanceResponse]:
        """Return all attendance records for a session.

        Requires the session_date for partition-pruned query.
        """
        session_obj = await self.session_repo.get_by_id(session_id, school_id)
        if session_obj is None:
            raise ResourceNotFoundError(resource_type="PucInstructionalSession")

        records = await self.attendance_repo.get_attendance_for_session(
            session_id=session_id,
            school_id=school_id,
            attendance_date=session_obj.session_date,
        )
        return [SubjectAttendanceResponse.model_validate(r) for r in records]

    async def get_student_summary(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
    ) -> AttendanceSummary:
        """Return total / attended counts and percentage for a student-subject.

        Fix 1: All aggregation (total, per-status counts, percentage) is
        performed in a single GROUP BY query in the repository.  The previous
        pattern of one aggregate query + a full ``list()`` call has been
        replaced with ``get_full_attendance_summary``.
        """
        summary = await self.attendance_repo.get_full_attendance_summary(
            student_id=student_id,
            subject_id=subject_id,
            academic_year_id=academic_year_id,
            school_id=school_id,
        )
        return AttendanceSummary(
            total_sessions=summary["total_sessions"],
            present_count=summary["present_count"],
            absent_count=summary["absent_count"],
            late_count=summary["late_count"],
            excused_count=summary["excused_count"],
        )

    async def update_attendance(
        self,
        school_id: int,
        attendance_id: int,
        payload: SubjectAttendanceUpdate,
        actor_id: UUID,
    ) -> SubjectAttendanceResponse:
        """Update an existing attendance record directly by ID."""
        logger.info(
            "PUC::AttendanceService::update_attendance id=%d school_id=%d actor=%s",
            attendance_id,
            school_id,
            actor_id,
        )
        existing = await self.attendance_repo.get_by_id(attendance_id, school_id)
        if existing is None:
            raise ResourceNotFoundError(resource_type="PucSubjectAttendance")

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return SubjectAttendanceResponse.model_validate(existing)

        # When manually updating, always clear the cascade flag regardless of
        # what the caller sent — a direct PUT is considered a manual action.
        updates["is_cascade"] = False
        updates["cascade_source"] = None
        updates["recorded_by"] = str(actor_id)

        try:
            updated = await self.attendance_repo.update(
                attendance_id, school_id, updates
            )
            await self.session.commit()
            return SubjectAttendanceResponse.model_validate(updated)
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::AttendanceService::update_attendance failed id=%d school_id=%d",
                attendance_id,
                school_id,
            )
            raise


# ===========================================================================
# PucCascadeAttendanceService — Step 16
# ===========================================================================

class PucCascadeAttendanceService:
    """Derives subject attendance from a daily (class-level) attendance signal.

    Cascade semantics:
    - Only inserts/updates rows tagged ``is_cascade=True``.
    - Manual rows (``is_cascade=False``) are NEVER touched.
    - If daily status changes and the cascade row still exists, the row is
      updated to reflect the new status.
    - When Step 15 manually marks attendance for a previously cascaded session,
      the cascade row is upgraded (is_cascade → False); subsequent cascade runs
      skip that session because no ``is_cascade=True`` row exists for it.

    Bulk cascade is optimised by pre-fetching:
    1. All active offering IDs for each student in the batch.
    2. All sessions on the target date for those offerings.
    3. All existing attendance rows for the date.
    This avoids per-student DB round-trips and is safe for large school cohorts.
    """

    __slots__ = (
        "session",
        "attendance_repo",
        "session_repo",
        "offering_student_repo",
    )

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.attendance_repo = PucAttendanceRepository(session)
        self.session_repo = PucSessionRepository(session)
        self.offering_student_repo = PucOfferingStudentRepository(session)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def cascade_daily_to_subject(
        self,
        school_id: int,
        student_id: int,
        attendance_date: Any,  # dt.date
        daily_status: str,
        cascade_source: str,
        academic_year_id: int,
    ) -> CascadeResult:
        """Derive subject attendance for a single student from daily status.

        For every non-cancelled session the student has on ``attendance_date``:
        - If a manual record already exists → skip (manual wins).
        - If a cascade record exists → update status if it changed.
        - If no record exists → insert as cascade.

        Idempotent: calling this method multiple times with the same inputs
        produces the same final state.
        """
        logger.info(
            "PUC::CascadeService::cascade_daily_to_subject student=%d date=%s "
            "status=%s school_id=%d",
            student_id,
            attendance_date,
            daily_status,
            school_id,
        )
        try:
            # 1. Find all sessions for this student on this date.
            active_memberships = (
                await self.offering_student_repo.get_active_for_student_year(
                    student_id=student_id,
                    academic_year_id=academic_year_id,
                    school_id=school_id,
                )
            )
            if not active_memberships:
                return CascadeResult()

            offering_ids = [m.offering_id for m in active_memberships]
            sessions_on_date = await self.session_repo.get_sessions_for_date(
                school_id=school_id,
                offering_ids=offering_ids,
                session_date=attendance_date,
            )
            if not sessions_on_date:
                return CascadeResult()

            # 2. Load existing attendance for this student+date (partition-pruned).
            existing_cascade = await self.attendance_repo.get_cascade_records_for_student_date(
                student_id=student_id,
                attendance_date=attendance_date,
                school_id=school_id,
            )
            cascade_map: dict[int, Any] = {r.session_id: r for r in existing_cascade}

            manual_session_ids = (
                await self.attendance_repo.get_manual_session_ids_for_student_date(
                    student_id=student_id,
                    attendance_date=attendance_date,
                    school_id=school_id,
                )
            )

            # Build offering_id → subject_id map from memberships.
            offering_subject_map = {m.offering_id: m.subject_id for m in active_memberships}

            result = CascadeResult()

            for sess in sessions_on_date:
                if sess.id in manual_session_ids:
                    # Manual record exists — skip entirely.
                    result.skipped_count += 1
                    continue

                if sess.id in cascade_map:
                    # Cascade record exists — update only if status changed.
                    existing_cascade_rec = cascade_map[sess.id]
                    if existing_cascade_rec.status != daily_status:
                        await self.attendance_repo.update(
                            existing_cascade_rec.id,
                            school_id,
                            {"status": daily_status},
                        )
                    result.cascaded_count += 1
                else:
                    # No record — insert as cascade.
                    subject_id = offering_subject_map.get(sess.offering_id)
                    if subject_id is None:
                        result.skipped_count += 1
                        continue
                    await self.attendance_repo.create({
                        "school_id": school_id,
                        "student_id": student_id,
                        "session_id": sess.id,
                        "subject_id": subject_id,
                        "offering_id": sess.offering_id,
                        "attendance_date": attendance_date,
                        "status": daily_status,
                        "session_type": sess.session_type,
                        "is_cascade": True,
                        "cascade_source": cascade_source,
                        "recorded_by": None,
                    })
                    result.cascaded_count += 1

            await self.session.commit()
            return result

        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::CascadeService::cascade_daily_to_subject failed "
                "student=%d date=%s school_id=%d",
                student_id,
                attendance_date,
                school_id,
            )
            raise

    async def cascade_bulk_daily(
        self,
        school_id: int,
        academic_year_id: int,
        attendance_date: Any,  # dt.date
        daily_records: list[dict[str, str]],  # [{student_id: int, status: str}]
        cascade_source: str,
    ) -> CascadeResult:
        """Derive subject attendance for many students from daily attendance data.

        Optimised for bulk use (e.g., end-of-day batch job, import pipeline):
        1. Collect all offering IDs across all students in one pass.
        2. Pre-fetch all sessions for the date for those offerings in ONE query.
        3. Pre-fetch all existing cascade and manual records for the date in
           TWO queries (one per student — still O(N) but each is partition-pruned).

        All inserts/updates are flushed together and committed once.

        Args:
            school_id: Tenant identifier.
            academic_year_id: Scope to an academic year (for membership lookup).
            attendance_date: The date to cascade.
            daily_records: List of ``{"student_id": int, "status": str}`` dicts.
            cascade_source: Source tag for all cascade records (e.g. 'daily_bulk').
        """
        if not daily_records:
            return CascadeResult()

        logger.info(
            "PUC::CascadeService::cascade_bulk_daily date=%s records=%d "
            "school_id=%d",
            attendance_date,
            len(daily_records),
            school_id,
        )
        try:
            # Step 1: Gather all active offering memberships for all students in ONE query.
            all_student_ids = [int(e["student_id"]) for e in daily_records]
            all_memberships = (
                await self.offering_student_repo.get_active_for_student_ids_year(
                    student_ids=all_student_ids,
                    academic_year_id=academic_year_id,
                    school_id=school_id,
                )
            )

            # Group memberships by student_id in Python.
            student_offering_map: dict[int, list[Any]] = {}
            all_offering_ids: set[int] = set()
            for m in all_memberships:
                student_offering_map.setdefault(m.student_id, []).append(m)
                all_offering_ids.add(m.offering_id)

            if not all_offering_ids:
                return CascadeResult()

            # Step 2: Pre-fetch all sessions on this date for all relevant offerings.
            all_sessions = await self.session_repo.get_sessions_for_date(
                school_id=school_id,
                offering_ids=list(all_offering_ids),
                session_date=attendance_date,
            )
            sessions_by_offering: dict[int, list[Any]] = {}
            for sess in all_sessions:
                sessions_by_offering.setdefault(sess.offering_id, []).append(sess)

            # Fix 2: Pre-fetch ALL attendance for the date in ONE query (was 2×N
            # per-student queries).  Split in-memory into two lookup structures.
            all_attendance = await self.attendance_repo.get_all_attendance_for_date(
                school_id=school_id,
                attendance_date=attendance_date,
            )
            # student_id → {session_id: cascade_record}  (only is_cascade=True rows)
            bulk_cascade_map: dict[int, dict[int, Any]] = {}
            # student_id → set of session_ids with manual (is_cascade=False) records
            bulk_manual_ids: dict[int, set[int]] = {}
            for rec in all_attendance:
                if rec.is_cascade:
                    bulk_cascade_map.setdefault(rec.student_id, {})[rec.session_id] = rec
                else:
                    bulk_manual_ids.setdefault(rec.student_id, set()).add(rec.session_id)

            total_result = CascadeResult()

            # Step 3: Process each student using the pre-fetched in-memory maps.
            for entry in daily_records:
                sid = int(entry["student_id"])
                daily_status = entry["status"]
                memberships = student_offering_map.get(sid, [])
                if not memberships:
                    continue

                offering_subject_map = {m.offering_id: m.subject_id for m in memberships}

                # Use pre-fetched maps — no per-student DB calls.
                cascade_map = bulk_cascade_map.get(sid, {})
                manual_session_ids = bulk_manual_ids.get(sid, set())

                for m in memberships:
                    for sess in sessions_by_offering.get(m.offering_id, []):
                        if sess.id in manual_session_ids:
                            total_result.skipped_count += 1
                            continue

                        if sess.id in cascade_map:
                            existing_rec = cascade_map[sess.id]
                            if existing_rec.status != daily_status:
                                await self.attendance_repo.update(
                                    existing_rec.id,
                                    school_id,
                                    {"status": daily_status},
                                )
                            total_result.cascaded_count += 1
                        else:
                            subject_id = offering_subject_map.get(sess.offering_id)
                            if subject_id is None:
                                total_result.skipped_count += 1
                                continue
                            await self.attendance_repo.create({
                                "school_id": school_id,
                                "student_id": sid,
                                "session_id": sess.id,
                                "subject_id": subject_id,
                                "offering_id": sess.offering_id,
                                "attendance_date": attendance_date,
                                "status": daily_status,
                                "session_type": sess.session_type,
                                "is_cascade": True,
                                "cascade_source": cascade_source,
                                "recorded_by": None,
                            })
                            total_result.cascaded_count += 1

            await self.session.commit()

            logger.info(
                "PUC::CascadeService::cascade_bulk_daily done date=%s "
                "cascaded=%d skipped=%d school_id=%d",
                attendance_date,
                total_result.cascaded_count,
                total_result.skipped_count,
                school_id,
            )
            return total_result

        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::CascadeService::cascade_bulk_daily failed date=%s school_id=%d",
                attendance_date,
                school_id,
            )
            raise


__all__ = [
    "BulkAttendanceResult",
    "CascadeResult",
    "PucAttendanceService",
    "PucCascadeAttendanceService",
]
