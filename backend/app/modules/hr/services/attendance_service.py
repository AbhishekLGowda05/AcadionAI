"""
Attendance Service — Business Logic for Shifts, Attendance & Late Arrivals

Handles:
- Shift template CRUD (admin-only)
- Shift assignment to staff members
- Self check-in / check-out with lateness computation
- Manual attendance overrides (admin-only)
- Daily and monthly attendance aggregation
- Late-arrival excusal (admin-only)

Transaction ownership: This service calls ``session.commit()``
and manages rollbacks.  Repositories only ``flush()``.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.exceptions import (
    InsufficientPermissionsError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.hr.repositories import AttendanceRepository
from app.modules.hr.schemas import (
    DailySummaryResponse,
    ExcuseLateRequest,
    ManualAttendanceRequest,
    MonthlyStatsResponse,
    ShiftAssignmentResponse,
    ShiftAssignRequest,
    StaffAttendanceResponse,
    StaffLateArrivalResponse,
    StaffShiftCreate,
    StaffShiftResponse,
    StaffShiftUpdate,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class AttendanceService:
    """
    Service layer for StaffShift, StaffShiftAssignment,
    StaffAttendance, and StaffLateArrival entities.
    """

    __slots__ = ("session", "repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AttendanceRepository(session)

    # ==================================================================
    # Shifts
    # ==================================================================

    async def list_shifts(
        self,
        current_user: dict[str, Any],
    ) -> list[StaffShiftResponse]:
        """Return all shifts for the school."""
        school_id: int = current_user["school_id"]
        shifts = await self.repo.list_shifts(school_id)
        return [StaffShiftResponse.model_validate(s) for s in shifts]

    async def create_shift(
        self,
        data: StaffShiftCreate,
        current_user: dict[str, Any],
    ) -> StaffShiftResponse:
        """Create a new shift template. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        shift = await self.repo.create_shift(
            school_id=school_id,
            shift_name=data.shift_name,
            start_time=data.start_time,
            end_time=data.end_time,
            grace_period_minutes=data.grace_period_minutes,
            half_day_late_minutes=data.half_day_late_minutes,
            is_default=data.is_default,
        )
        await self.session.commit()

        logger.info(
            "HR::AttendanceService::create_shift school_id=%d user_id=%s",
            school_id, str(current_user["user_id"]),
        )
        return StaffShiftResponse.model_validate(shift)

    async def update_shift(
        self,
        shift_id: int,
        data: StaffShiftUpdate,
        current_user: dict[str, Any],
    ) -> StaffShiftResponse:
        """Update a shift template. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        updates = data.model_dump(exclude_unset=True)
        shift = await self.repo.update_shift(school_id, shift_id, updates)
        if shift is None:
            raise ResourceNotFoundError(
                resource_type="StaffShift",
                resource_id=str(shift_id),
            )

        await self.session.commit()

        logger.info(
            "HR::AttendanceService::update_shift school_id=%d user_id=%s shift_id=%d",
            school_id, str(current_user["user_id"]), shift_id,
        )
        return StaffShiftResponse.model_validate(shift)

    async def assign_shift(
        self,
        data: ShiftAssignRequest,
        current_user: dict[str, Any],
    ) -> ShiftAssignmentResponse:
        """Assign or update a staff member's shift via UPSERT.

        Verifies the shift_id belongs to this school before assigning.
        """
        school_id: int = current_user["school_id"]

        # Verify shift exists in this school
        shift = await self.repo.get_shift(school_id, data.shift_id)
        if shift is None:
            raise ResourceNotFoundError(
                resource_type="StaffShift",
                resource_id=str(data.shift_id),
            )

        assignment = await self.repo.assign_shift_to_user(
            school_id=school_id,
            user_id=data.user_id,
            shift_id=data.shift_id,
            effective_from=data.effective_from,
        )
        await self.session.commit()

        logger.info(
            "HR::AttendanceService::assign_shift school_id=%d user_id=%s target_user=%s shift_id=%d",
            school_id, str(current_user["user_id"]), str(data.user_id), data.shift_id,
        )
        return ShiftAssignmentResponse.model_validate(assignment)

    async def get_user_shift(
        self,
        user_id: UUID,
        current_user: dict[str, Any],
    ) -> ShiftAssignmentResponse | None:
        """Get a user's current shift assignment. Returns None if not assigned."""
        school_id: int = current_user["school_id"]
        assignment = await self.repo.get_user_shift(school_id, user_id)
        if assignment is None:
            return None
        return ShiftAssignmentResponse.model_validate(assignment)

    # ==================================================================
    # Attendance — Check-in / Check-out
    # ==================================================================

    async def check_in(
        self,
        current_user: dict[str, Any],
        check_in_time: dt.datetime | None = None,
    ) -> StaffAttendanceResponse:
        """Staff member marks their own check-in."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])
        today = dt.datetime.now(tz=dt.timezone.utc).date()
        check_in_time = check_in_time or dt.datetime.now(tz=dt.timezone.utc)

        # Get or create today's attendance record
        record, created = await self.repo.get_or_create_attendance(
            school_id, user_id, today,
        )

        if not created and record.check_in_time is not None:
            raise InvalidDataError(
                message="Already checked in for today",
            )

        # Determine lateness from shift assignment
        is_late = False
        late_minutes = 0
        shift_assignment = await self.repo.get_user_shift(school_id, user_id)
        if shift_assignment is not None and shift_assignment.shift is not None:
            shift = shift_assignment.shift
            shift_start = dt.datetime.combine(today, shift.start_time, tzinfo=dt.timezone.utc)
            grace = shift.grace_period_minutes or 0
            grace_end = shift_start + dt.timedelta(minutes=grace)
            if check_in_time > grace_end:
                is_late = True
                late_minutes = max(
                    0,
                    int((check_in_time - grace_end).total_seconds() / 60),
                )

        # Update attendance record
        updates = {
            "check_in_time": check_in_time,
            "status": "present",
            "is_late": is_late,
            "late_minutes": late_minutes,
            "attendance_mode": "app",
        }
        await self.repo.update_attendance(school_id, record.id, updates)

        # Log late arrival
        if is_late and late_minutes > 0:
            await self.repo.create_late_arrival(
                school_id=school_id,
                user_id=user_id,
                arrival_date=today,
                arrival_time=check_in_time.time(),
                late_duration_minutes=late_minutes,
                reason=None,
            )

        await self.session.commit()

        # Re-fetch for response
        record = await self.repo.get_attendance_by_date(school_id, user_id, today)

        logger.info(
            "HR::AttendanceService::check_in school_id=%d user_id=%s is_late=%s",
            school_id, str(user_id), is_late,
        )
        return StaffAttendanceResponse.model_validate(record)

    async def check_out(
        self,
        current_user: dict[str, Any],
        check_out_time: dt.datetime | None = None,
    ) -> StaffAttendanceResponse:
        """Staff member marks their own check-out."""
        school_id: int = current_user["school_id"]
        user_id = UUID(current_user["user_id"])
        today = dt.datetime.now(tz=dt.timezone.utc).date()
        check_out_time = check_out_time or dt.datetime.now(tz=dt.timezone.utc)

        record = await self.repo.get_attendance_by_date(school_id, user_id, today)

        if record is None or record.check_in_time is None:
            raise InvalidDataError(
                message="No check-in found for today",
            )

        if record.check_out_time is not None:
            raise InvalidDataError(
                message="Already checked out for today",
            )

        if check_out_time <= record.check_in_time:
            raise InvalidDataError(
                message="Check-out time must be after check-in time",
            )

        # Determine status based on work duration
        duration_minutes = int(
            (check_out_time - record.check_in_time).total_seconds() / 60,
        )
        status = "present"
        shift_assignment = await self.repo.get_user_shift(school_id, user_id)
        if shift_assignment is not None and shift_assignment.shift is not None:
            shift = shift_assignment.shift
            if shift.half_day_late_minutes and duration_minutes < shift.half_day_late_minutes:
                status = "half_day"

        updates = {
            "check_out_time": check_out_time,
            "status": status,
        }
        await self.repo.update_attendance(school_id, record.id, updates)
        await self.session.commit()

        record = await self.repo.get_attendance_by_date(school_id, user_id, today)

        logger.info(
            "HR::AttendanceService::check_out school_id=%d user_id=%s duration=%d",
            school_id, str(user_id), duration_minutes,
        )
        return StaffAttendanceResponse.model_validate(record)

    async def mark_attendance_manual(
        self,
        data: ManualAttendanceRequest,
        current_user: dict[str, Any],
    ) -> StaffAttendanceResponse:
        """Admin override — create or update attendance for any user/date."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        record, _created = await self.repo.get_or_create_attendance(
            school_id, data.user_id, data.attendance_date,
        )

        updates: dict[str, Any] = {
            "status": data.status,
            "attendance_mode": "manual",
        }
        if data.remarks is not None:
            updates["remarks"] = data.remarks

        await self.repo.update_attendance(school_id, record.id, updates)
        await self.session.commit()

        record = await self.repo.get_attendance_by_date(
            school_id, data.user_id, data.attendance_date,
        )

        logger.info(
            "HR::AttendanceService::mark_attendance_manual school_id=%d user_id=%s target=%s date=%s",
            school_id, str(current_user["user_id"]), str(data.user_id), data.attendance_date,
        )
        return StaffAttendanceResponse.model_validate(record)

    # ==================================================================
    # Attendance — Read
    # ==================================================================

    async def get_attendance(
        self,
        user_id: UUID,
        date: dt.date,
        current_user: dict[str, Any],
    ) -> StaffAttendanceResponse:
        """Get a specific day's attendance."""
        school_id: int = current_user["school_id"]
        record = await self.repo.get_attendance_by_date(school_id, user_id, date)
        if record is None:
            raise ResourceNotFoundError(
                resource_type="StaffAttendance",
                resource_id=f"{user_id}/{date}",
            )
        return StaffAttendanceResponse.model_validate(record)

    async def list_attendance(
        self,
        user_id: UUID | None,
        start_date: dt.date,
        end_date: dt.date,
        current_user: dict[str, Any],
    ) -> list[StaffAttendanceResponse]:
        """List attendance records. Non-admin users can only see their own."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]
        caller_id = UUID(current_user["user_id"])

        if user_id is not None and user_id != caller_id and role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        target_user = user_id or caller_id
        records = await self.repo.get_attendance_range(
            school_id, target_user, start_date, end_date,
        )
        return [StaffAttendanceResponse.model_validate(r) for r in records]

    async def get_daily_summary(
        self,
        date: dt.date,
        current_user: dict[str, Any],
    ) -> DailySummaryResponse:
        """Compute daily attendance summary for the school."""
        school_id: int = current_user["school_id"]
        records = await self.repo.get_daily_attendance(school_id, date)

        present = absent = half_day = on_leave = holiday = 0
        for r in records:
            if r.status == "present":
                present += 1
            elif r.status == "absent":
                absent += 1
            elif r.status == "half_day":
                half_day += 1
            elif r.status == "on_leave":
                on_leave += 1
            elif r.status == "holiday":
                holiday += 1

        return DailySummaryResponse(
            school_id=school_id,
            attendance_date=date,
            present_count=present,
            absent_count=absent,
            half_day_count=half_day,
            on_leave_count=on_leave,
            holiday_count=holiday,
            total_staff=len(records),
        )

    async def get_monthly_stats(
        self,
        user_id: UUID,
        month: int,
        year: int,
        current_user: dict[str, Any],
    ) -> MonthlyStatsResponse:
        """Compute monthly stats for a user. Non-admin can only view own stats."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]
        caller_id = UUID(current_user["user_id"])

        if user_id != caller_id and role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        records = await self.repo.get_monthly_stats_raw(
            school_id, user_id, month, year,
        )

        present_days = absent_days = half_days = on_leave_days = late_days = 0
        total_work_minutes = 0

        for r in records:
            if r.status == "present":
                present_days += 1
            elif r.status == "absent":
                absent_days += 1
            elif r.status == "half_day":
                half_days += 1
            elif r.status == "on_leave":
                on_leave_days += 1
            if r.is_late:
                late_days += 1
            if r.work_duration_minutes:
                total_work_minutes += r.work_duration_minutes

        return MonthlyStatsResponse(
            user_id=user_id,
            school_id=school_id,
            month=month,
            year=year,
            present_days=present_days,
            absent_days=absent_days,
            half_days=half_days,
            on_leave_days=on_leave_days,
            late_days=late_days,
            total_work_hours=round(total_work_minutes / 60, 2),
        )

    # ==================================================================
    # Late Arrival
    # ==================================================================

    async def list_late_arrivals(
        self,
        current_user: dict[str, Any],
        user_id: UUID | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StaffLateArrivalResponse]:
        """List late arrivals. Non-admin sees only own records."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]
        if role not in ("admin", "super_admin"):
            user_id = UUID(current_user["user_id"])
        records = await self.repo.list_late_arrivals(
            school_id, user_id, limit=limit, offset=offset,
        )
        return [StaffLateArrivalResponse.model_validate(r) for r in records]

    async def excuse_late(
        self,
        late_arrival_id: int,
        data: ExcuseLateRequest,
        current_user: dict[str, Any],
    ) -> StaffLateArrivalResponse:
        """Excuse a late arrival. Admin only."""
        school_id: int = current_user["school_id"]
        role: str = current_user["role"]

        if role not in ("admin", "super_admin"):
            raise InsufficientPermissionsError(
                required_role="admin", user_role=role,
            )

        result = await self.repo.excuse_late_arrival(
            school_id, late_arrival_id, data.reason,
        )
        if result is None:
            raise ResourceNotFoundError(
                resource_type="StaffLateArrival",
                resource_id=str(late_arrival_id),
            )

        await self.session.commit()

        logger.info(
            "HR::AttendanceService::excuse_late school_id=%d user_id=%s late_id=%d",
            school_id, str(current_user["user_id"]), late_arrival_id,
        )
        return StaffLateArrivalResponse.model_validate(result)
