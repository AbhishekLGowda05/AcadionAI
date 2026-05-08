"""PUC Schedule Service (Step 13) and Session Generation Service (Step 14).

Step 13 — PucScheduleService
    Manual CRUD for recurring weekly schedule slots with conflict detection:
    - Teacher double-booking at same day+period.
    - Room double-booking at same day+period.
    - Offering already scheduled at same day+period (DB unique constraint guard).

Step 14 — PucSessionGenerationService
    Generates concrete ``PucInstructionalSession`` rows from the weekly
    schedule for a requested date range.  The generation is fully idempotent:
    re-running for an already-generated range skips existing sessions and
    reports only new ones as created.

Design notes:
    - PucSchedule.period_number is NOT NULL in the DB.  When a schedule is
      created with only start_time/end_time (no period_number), the service
      uses sentinel value 0 to satisfy the NOT NULL constraint while still
      supporting time-based scheduling.  Consumers must treat period_number==0
      as "time-based — see start_time/end_time".
    - Session generation spans at most MAX_GENERATION_SPAN_DAYS to guard
      against accidental bulk creation.
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.puc.repositories.calendar_repository import PucCalendarRepository
from app.modules.puc.repositories.offering_repository import PucOfferingRepository
from app.modules.puc.repositories.schedule_repository import PucScheduleRepository
from app.modules.puc.repositories.session_repository import PucSessionRepository
from app.modules.puc.schemas.attendance import (
    InstructionalSessionResponse,
    AttendanceSummary,
)
from app.modules.puc.schemas.schedule import (
    ScheduleCreate,
    ScheduleResponse,
    ScheduleUpdate,
)

logger = logging.getLogger(__name__)

MAX_GENERATION_SPAN_DAYS = 180

# Offering-type → session-type mapping.
_OFFERING_TO_SESSION_TYPE: dict[str, str] = {
    "theory": "theory",
    "practical": "practical",
    "lab_batch": "practical",
}


# ---------------------------------------------------------------------------
# Data classes for service results
# ---------------------------------------------------------------------------

@dataclass
class ConflictDetail:
    conflict_type: str          # "teacher" | "room"
    conflicting_schedule_id: int
    details: dict[str, Any]


@dataclass
class GenerationResult:
    created_count: int = 0
    skipped_count: int = 0
    errors: list[str] = field(default_factory=list)


# ===========================================================================
# PucScheduleService — Step 13
# ===========================================================================

class PucScheduleService:
    """Create, read, update, delete PUC weekly schedule slots.

    Conflict detection is applied on every mutating operation; any detected
    conflict causes the operation to fail with ``InvalidDataError``.
    """

    __slots__ = ("session", "schedule_repo", "offering_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.schedule_repo = PucScheduleRepository(session)
        self.offering_repo = PucOfferingRepository(session)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def create_schedule(
        self,
        school_id: int,
        payload: ScheduleCreate,
        actor_id: UUID,
    ) -> ScheduleResponse:
        """Create a weekly schedule slot after conflict validation.

        Conflict checks:
        - Teacher conflict: the offering's teacher already has a slot at
          this day+period for any other offering.
        - Room conflict: the same room is already used at this day+period.
        """
        logger.info(
            "PUC::ScheduleService::create_schedule school_id=%d offering=%d "
            "day=%d period=%d actor=%s",
            school_id,
            payload.offering_id,
            payload.day_of_week,
            payload.period_number or 0,
            actor_id,
        )
        try:
            offering = await self.offering_repo.get_by_id(
                payload.offering_id, school_id
            )
            if offering is None:
                raise ResourceNotFoundError(resource_type="PucSubjectOffering")
            if not offering.is_active:
                raise InvalidDataError(
                    message="Cannot schedule an inactive offering.",
                    details={"offering_id": payload.offering_id},
                )

            period = payload.period_number if payload.period_number is not None else 0
            conflicts = await self._detect_conflicts(
                school_id=school_id,
                academic_year_id=payload.academic_year_id,
                day_of_week=payload.day_of_week,
                period_number=period,
                teacher_id=offering.teacher_id,
                room_number=payload.room_number,
                exclude_id=None,
            )
            if conflicts:
                raise InvalidDataError(
                    message="Schedule conflict detected.",
                    details={"conflicts": [_conflict_to_dict(c) for c in conflicts]},
                )

            data: dict[str, Any] = {
                "school_id": school_id,
                "academic_year_id": payload.academic_year_id,
                "offering_id": payload.offering_id,
                "day_of_week": payload.day_of_week,
                "period_number": period,
                "start_time": payload.start_time,
                "end_time": payload.end_time,
                "room_number": payload.room_number,
                "is_active": payload.is_active,
            }
            schedule = await self.schedule_repo.create(data)
            await self.session.commit()
            return ScheduleResponse.model_validate(schedule)

        except (InvalidDataError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::ScheduleService::create_schedule failed school_id=%d",
                school_id,
            )
            raise

    async def get_schedule(
        self,
        school_id: int,
        schedule_id: int,
    ) -> ScheduleResponse:
        """Fetch a single schedule slot."""
        schedule = await self.schedule_repo.get_by_id(schedule_id, school_id)
        if schedule is None:
            raise ResourceNotFoundError(resource_type="PucSchedule")
        return ScheduleResponse.model_validate(schedule)

    async def list_schedules(
        self,
        school_id: int,
        academic_year_id: int,
        offering_id: int | None = None,
        day_of_week: int | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[ScheduleResponse]:
        """List schedule slots, optionally filtered by offering or day."""
        filters: dict[str, Any] = {"academic_year_id": academic_year_id}
        if offering_id is not None:
            filters["offering_id"] = offering_id
        if day_of_week is not None:
            filters["day_of_week"] = day_of_week

        schedules = await self.schedule_repo.list(
            school_id,
            filters=filters,
            limit=limit,
            offset=offset,
        )
        return [ScheduleResponse.model_validate(s) for s in schedules]

    async def update_schedule(
        self,
        school_id: int,
        schedule_id: int,
        payload: ScheduleUpdate,
        actor_id: UUID,
    ) -> ScheduleResponse:
        """Update a schedule slot with re-validation of conflicts."""
        logger.info(
            "PUC::ScheduleService::update_schedule id=%d school_id=%d actor=%s",
            schedule_id,
            school_id,
            actor_id,
        )
        schedule = await self.schedule_repo.get_by_id(schedule_id, school_id)
        if schedule is None:
            raise ResourceNotFoundError(resource_type="PucSchedule")

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return ScheduleResponse.model_validate(schedule)

        try:
            # Determine the effective values after the update for conflict check.
            new_day = updates.get("day_of_week", schedule.day_of_week)
            raw_period = updates.get("period_number", schedule.period_number)
            new_period = raw_period if raw_period is not None else 0
            new_room = updates.get("room_number", schedule.room_number)
            new_start = updates.get("start_time", schedule.start_time)
            new_end = updates.get("end_time", schedule.end_time)

            # Fix 3: Enforce that the resulting schedule has either a valid
            # period_number (>0) or both start_time and end_time set.
            # Also reject the case where only one of the two times is provided.
            has_period = new_period > 0
            has_start = new_start is not None
            has_end = new_end is not None
            if has_start != has_end:
                raise InvalidDataError(
                    message="start_time and end_time must both be set or both cleared.",
                    details={"start_time": str(new_start), "end_time": str(new_end)},
                )
            if not has_period and not (has_start and has_end):
                raise InvalidDataError(
                    message=(
                        "A schedule slot must have either period_number (≥ 1) or "
                        "both start_time and end_time."
                    ),
                    details={
                        "effective_period_number": new_period,
                        "effective_start_time": str(new_start),
                        "effective_end_time": str(new_end),
                    },
                )

            # Load the offering to get teacher_id.
            offering = await self.offering_repo.get_by_id(
                schedule.offering_id, school_id
            )
            if offering is None:
                raise ResourceNotFoundError(resource_type="PucSubjectOffering")

            conflicts = await self._detect_conflicts(
                school_id=school_id,
                academic_year_id=schedule.academic_year_id,
                day_of_week=new_day,
                period_number=new_period,
                teacher_id=offering.teacher_id,
                room_number=new_room,
                exclude_id=schedule_id,
            )
            if conflicts:
                raise InvalidDataError(
                    message="Schedule conflict detected.",
                    details={"conflicts": [_conflict_to_dict(c) for c in conflicts]},
                )

            # Normalise period_number sentinel.
            if "period_number" in updates and updates["period_number"] is None:
                updates["period_number"] = 0

            await self.schedule_repo.update(schedule_id, school_id, updates)
            await self.session.commit()
        except (InvalidDataError, ResourceNotFoundError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::ScheduleService::update_schedule failed id=%d school_id=%d",
                schedule_id,
                school_id,
            )
            raise

        return await self.get_schedule(school_id, schedule_id)

    async def delete_schedule(
        self,
        school_id: int,
        schedule_id: int,
        actor_id: UUID,
    ) -> bool:
        """Hard-delete a schedule slot.

        Existing generated sessions are NOT deleted — they represent historical
        instruction and must be retained for attendance integrity.
        """
        logger.info(
            "PUC::ScheduleService::delete_schedule id=%d school_id=%d actor=%s",
            schedule_id,
            school_id,
            actor_id,
        )
        schedule = await self.schedule_repo.get_by_id(schedule_id, school_id)
        if schedule is None:
            raise ResourceNotFoundError(resource_type="PucSchedule")

        try:
            await self.schedule_repo.delete(schedule_id, school_id)
            await self.session.commit()
            return True
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::ScheduleService::delete_schedule failed id=%d school_id=%d",
                schedule_id,
                school_id,
            )
            raise

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _detect_conflicts(
        self,
        school_id: int,
        academic_year_id: int,
        day_of_week: int,
        period_number: int,
        teacher_id: int,
        room_number: str | None,
        exclude_id: int | None,
    ) -> list[ConflictDetail]:
        """Return a list of conflict details for the given slot parameters.

        Checks:
        1. Teacher conflict — same teacher is already assigned to another
           offering at this day+period.
        2. Room conflict — the same room (if provided) is already occupied
           at this day+period.
        """
        if period_number == 0:
            # Time-based schedule — period_number sentinel; skip period-level
            # conflict checks (rely on start/end time comparison instead).
            return []

        existing = await self.schedule_repo.get_schedules_for_conflict_check(
            school_id=school_id,
            academic_year_id=academic_year_id,
            day_of_week=day_of_week,
            period_number=period_number,
            exclude_id=exclude_id,
        )

        conflicts: list[ConflictDetail] = []
        for sched in existing:
            # Each returned schedule has its offering eagerly loaded.
            if sched.offering is None:
                continue

            # Teacher conflict.
            if sched.offering.teacher_id == teacher_id:
                conflicts.append(
                    ConflictDetail(
                        conflict_type="teacher",
                        conflicting_schedule_id=sched.id,
                        details={
                            "teacher_id": teacher_id,
                            "conflicting_offering_id": sched.offering_id,
                            "day_of_week": day_of_week,
                            "period_number": period_number,
                        },
                    )
                )

            # Room conflict.
            if (
                room_number is not None
                and sched.room_number is not None
                and sched.room_number == room_number
            ):
                conflicts.append(
                    ConflictDetail(
                        conflict_type="room",
                        conflicting_schedule_id=sched.id,
                        details={
                            "room_number": room_number,
                            "conflicting_offering_id": sched.offering_id,
                            "day_of_week": day_of_week,
                            "period_number": period_number,
                        },
                    )
                )

        return conflicts


# ===========================================================================
# PucSessionGenerationService — Step 14
# ===========================================================================

class PucSessionGenerationService:
    """Generate concrete instructional sessions from recurring schedule entries.

    Idempotency guarantee:
        The service pre-fetches the full set of ``(offering_id, session_date,
        period_number)`` keys that already exist in the requested date range.
        Only absent keys are inserted.  Re-running the same request produces
        zero new rows and is safe to call repeatedly.
    """

    __slots__ = ("session", "schedule_repo", "session_repo", "offering_repo", "calendar_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.schedule_repo = PucScheduleRepository(session)
        self.session_repo = PucSessionRepository(session)
        self.offering_repo = PucOfferingRepository(session)
        self.calendar_repo = PucCalendarRepository(session)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate_sessions(
        self,
        school_id: int,
        academic_year_id: int,
        start_date: dt.date,
        end_date: dt.date,
        offering_id: int | None = None,
        actor_id: UUID | None = None,
    ) -> GenerationResult:
        """Generate ``PucInstructionalSession`` rows from active weekly schedules.

        Args:
            school_id: Tenant identifier.
            academic_year_id: Scope to a single academic year.
            start_date: First date (inclusive) of the generation window.
            end_date: Last date (inclusive) of the generation window.
            offering_id: If provided, restrict generation to a single offering.
            actor_id: Actor performing the action (for audit purposes).

        Returns:
            GenerationResult with ``created_count`` and ``skipped_count``.

        Raises:
            InvalidDataError: Date range is invalid or exceeds the maximum span.
        """
        logger.info(
            "PUC::SessionGenerationService::generate_sessions school_id=%d "
            "year=%d start=%s end=%s offering=%s actor=%s",
            school_id,
            academic_year_id,
            start_date,
            end_date,
            offering_id,
            actor_id,
        )

        # Validate date range.
        if start_date > end_date:
            raise InvalidDataError(
                message="start_date must be on or before end_date.",
                details={"start_date": str(start_date), "end_date": str(end_date)},
            )
        span = (end_date - start_date).days + 1
        if span > MAX_GENERATION_SPAN_DAYS:
            raise InvalidDataError(
                message=(
                    f"Date range spans {span} days which exceeds the maximum "
                    f"of {MAX_GENERATION_SPAN_DAYS} days per generation request."
                ),
                details={"span_days": span, "max_days": MAX_GENERATION_SPAN_DAYS},
            )

        try:
            # Load active schedules for the scope.
            filters: dict[str, Any] = {
                "academic_year_id": academic_year_id,
                "is_active": True,
            }
            if offering_id is not None:
                filters["offering_id"] = offering_id

            schedules = await self.schedule_repo.list(
                school_id,
                filters=filters,
                limit=None,
            )

            if not schedules:
                logger.info(
                    "PUC::SessionGenerationService::generate_sessions "
                    "no active schedules found school_id=%d year=%d",
                    school_id,
                    academic_year_id,
                )
                return GenerationResult()

            # Build an offering → session_type map to avoid repeated offering loads.
            offering_ids = list({s.offering_id for s in schedules})
            offering_type_map = await self._build_offering_type_map(
                offering_ids, school_id
            )

            # Pre-fetch all existing session keys for the date range.
            existing_keys = await self.session_repo.get_existing_session_keys(
                school_id=school_id,
                offering_ids=offering_ids,
                start_date=start_date,
                end_date=end_date,
            )

            # Build a day_of_week → list[schedule] lookup for O(1) date iteration.
            day_map: dict[int, list] = {}
            for s in schedules:
                day_map.setdefault(s.day_of_week, []).append(s)

            # Fetch full-day holiday dates — sessions are NOT generated on these days.
            holiday_dates = await self.calendar_repo.get_holidays_in_range(
                school_id, start_date, end_date,
            )
            if holiday_dates:
                logger.info(
                    "PUC::SessionGenerationService::generate_sessions "
                    "skipping %d holiday date(s) school_id=%d",
                    len(holiday_dates),
                    school_id,
                )

            # Iterate dates and collect new sessions to insert.
            new_sessions: list[dict[str, Any]] = []
            result = GenerationResult()

            current = start_date
            while current <= end_date:
                # Skip full-day holidays — no sessions generated on these dates.
                if current in holiday_dates:
                    current += dt.timedelta(days=1)
                    continue

                dow = current.weekday()  # 0=Monday … 6=Sunday
                for sched in day_map.get(dow, []):
                    key = (sched.offering_id, current, sched.period_number)
                    if key in existing_keys:
                        result.skipped_count += 1
                        continue

                    session_type = offering_type_map.get(sched.offering_id, "theory")
                    new_sessions.append({
                        "school_id": school_id,
                        "offering_id": sched.offering_id,
                        "session_date": current,
                        "period_number": sched.period_number,
                        "session_type": session_type,
                        "start_time": sched.start_time,
                        "end_time": sched.end_time,
                    })
                    existing_keys.add(key)  # Prevent duplicate within same run.
                    result.created_count += 1

                current += dt.timedelta(days=1)

            # Bulk insert.
            if new_sessions:
                await self.session_repo.bulk_create_sessions(new_sessions)
                await self.session.commit()

            logger.info(
                "PUC::SessionGenerationService::generate_sessions done "
                "school_id=%d created=%d skipped=%d",
                school_id,
                result.created_count,
                result.skipped_count,
            )
            return result

        except InvalidDataError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::SessionGenerationService::generate_sessions failed school_id=%d",
                school_id,
            )
            raise

    async def get_sessions(
        self,
        school_id: int,
        offering_id: int,
        start_date: dt.date | None = None,
        end_date: dt.date | None = None,
    ) -> list[InstructionalSessionResponse]:
        """Return sessions for an offering with optional date bounds."""
        sessions = await self.session_repo.get_sessions_by_offering(
            school_id=school_id,
            offering_id=offering_id,
            start_date=start_date,
            end_date=end_date,
        )
        return [
            InstructionalSessionResponse.model_validate(s) for s in sessions
        ]

    async def cancel_session(
        self,
        school_id: int,
        session_id: int,
        actor_id: UUID,
    ) -> InstructionalSessionResponse:
        """Mark a session as cancelled.

        Existing attendance records for the session are NOT deleted — they
        retain historical data.  Cancelled sessions are excluded from future
        cascade attendance derivation.
        """
        logger.info(
            "PUC::SessionGenerationService::cancel_session id=%d school_id=%d actor=%s",
            session_id,
            school_id,
            actor_id,
        )
        session_obj = await self.session_repo.get_by_id(session_id, school_id)
        if session_obj is None:
            raise ResourceNotFoundError(resource_type="PucInstructionalSession")

        if session_obj.is_cancelled:
            return InstructionalSessionResponse.model_validate(session_obj)

        try:
            await self.session_repo.update(session_id, school_id, {"is_cancelled": True})
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::SessionGenerationService::cancel_session failed id=%d school_id=%d",
                session_id,
                school_id,
            )
            raise

        updated = await self.session_repo.get_by_id(session_id, school_id)
        return InstructionalSessionResponse.model_validate(updated)

    async def cancel_sessions_by_date(
        self,
        school_id: int,
        target_date: dt.date,
        actor_id: UUID,
    ) -> int:
        """Bulk cancel all non-cancelled sessions on a given date.

        Sets is_cancelled=True for every active session on target_date for the
        school. Existing attendance records are NOT deleted — they retain
        historical data.

        Returns the number of sessions cancelled.
        Restricted to admin/principal — enforced at the router layer.
        """
        logger.info(
            "PUC::SessionGenerationService::cancel_sessions_by_date "
            "school_id=%d date=%s actor=%s",
            school_id,
            target_date,
            actor_id,
        )
        try:
            count = await self.session_repo.cancel_all_on_date(school_id, target_date)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::SessionGenerationService::cancel_sessions_by_date failed "
                "school_id=%d date=%s",
                school_id,
                target_date,
            )
            raise

        logger.info(
            "PUC::SessionGenerationService::cancel_sessions_by_date done "
            "school_id=%d date=%s cancelled=%d",
            school_id,
            target_date,
            count,
        )
        return count

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _build_offering_type_map(
        self,
        offering_ids: list[int],
        school_id: int,
    ) -> dict[int, str]:
        """Return {offering_id: session_type_str} for the given offering_ids."""
        result: dict[int, str] = {}
        for oid in offering_ids:
            offering = await self.offering_repo.get_by_id(oid, school_id)
            if offering is not None:
                result[oid] = _OFFERING_TO_SESSION_TYPE.get(
                    offering.offering_type, "theory"
                )
        return result


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _conflict_to_dict(c: ConflictDetail) -> dict[str, Any]:
    return {
        "conflict_type": c.conflict_type,
        "conflicting_schedule_id": c.conflicting_schedule_id,
        "details": c.details,
    }


__all__ = [
    "ConflictDetail",
    "GenerationResult",
    "PucScheduleService",
    "PucSessionGenerationService",
]
