"""
HR Module API — v1 endpoints
Module 9: Human Resources

Covers: Teacher management, employment statuses, shift management,
attendance, leave & PD, feedback cycles, staff wall, tasks, inventory,
and biometric device management.

All endpoints require a valid Supabase JWT and module="hr" subscription.
Role requirements are noted per endpoint.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.db.session import get_db

from app.modules.hr.services import (
    AttendanceService,
    BiometricService,
    CollaborationService,
    LeaveAndDevelopmentService,
    TeacherService,
)
from app.modules.hr.schemas import (
    # Teacher
    TeacherCreate,
    TeacherUpdate,
    TeacherResponse,
    TeacherListResponse,
    TeacherSubjectCreate,
    TeacherSubjectUpdate,
    TeacherSubjectResponse,
    TeacherWithSubjectsResponse,
    TeacherSubjectBriefResponse,
    TeacherTimetableSlot,
    TeacherTimetableResponse,
    TeacherClassResponse,
    EmploymentStatusCreate,
    EmploymentStatusUpdate,
    EmploymentStatusResponse,
    # Attendance
    StaffShiftCreate,
    StaffShiftUpdate,
    StaffShiftResponse,
    ShiftAssignRequest,
    ShiftAssignmentResponse,
    StaffAttendanceResponse,
    CheckInRequest,
    CheckOutRequest,
    ManualAttendanceRequest,
    DailySummaryResponse,
    MonthlyStatsResponse,
    StaffLateArrivalResponse,
    ExcuseLateRequest,
    # Biometric
    BiometricDeviceCreate,
    BiometricDeviceUpdate,
    BiometricDeviceResponse,
    BiometricLogIngestRequest,
    BiometricProcessResult,
    # Leaves & Development
    LeaveApplyRequest,
    LeaveDecisionRequest,
    StaffLeaveResponse,
    LeaveListResponse,
    ProfessionalDevelopmentCreate,
    ProfessionalDevelopmentUpdate,
    ProfessionalDevelopmentResponse,
    FeedbackCycleCreate,
    FeedbackCycleUpdate,
    FeedbackCycleResponse,
    FeedbackSubmitRequest,
    StaffFeedbackResponse,
    # Collaboration
    StaffWallPostCreate,
    StaffWallPostUpdate,
    StaffWallPostResponse,
    StaffWallPostSummary,
    StaffWallCommentCreate,
    StaffWallCommentResponse,
    LikeToggleResponse,
    StaffTaskCreate,
    StaffTaskUpdate,
    StaffTaskResponse,
    TaskListResponse,
    TaskStatusUpdateRequest,
    InventoryAssignRequest,
    InventoryReturnRequest,
    StaffInventoryAssignmentResponse,
)

router = APIRouter(prefix="/hr", tags=["HR"])

# ── Dependency singletons ──────────────────────────────────────────────────
_hr_module = Depends(require_module("hr"))
_any_staff = Depends(get_current_user)
_admin = Depends(require_role(["admin", "super_admin"]))


# ═══════════════════════════════════════════════════════════════════════════
# EMPLOYMENT STATUSES
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/employment-statuses",
    response_model=list[EmploymentStatusResponse],
    summary="List employment statuses",
)
async def list_employment_statuses(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> list[EmploymentStatusResponse]:
    """List all employment statuses for the school. Any authenticated staff."""
    svc = TeacherService(db)
    return await svc.list_employment_statuses(current_user)


@router.post(
    "/employment-statuses",
    response_model=EmploymentStatusResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create employment status",
)
async def create_employment_status(
    data: EmploymentStatusCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> EmploymentStatusResponse:
    """Create a new employment status. Admin only."""
    svc = TeacherService(db)
    return await svc.create_employment_status(data, current_user)


@router.patch(
    "/employment-statuses/{status_id}",
    response_model=EmploymentStatusResponse,
    summary="Update employment status",
)
async def update_employment_status(
    status_id: int,
    data: EmploymentStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> EmploymentStatusResponse:
    """Update an employment status. Admin only."""
    svc = TeacherService(db)
    return await svc.update_employment_status(status_id, data, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# TEACHERS
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/teachers",
    response_model=list[TeacherWithSubjectsResponse],
    summary="List teachers with optional filters",
)
async def list_teachers(
    subject_id: int | None = Query(default=None, description="Filter by subject"),
    is_active: bool | None = Query(default=None, description="Filter by active status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> list[TeacherWithSubjectsResponse]:
    """List teachers for the school with optional subject and active filters.
    Returns nested subject assignments. Any authenticated staff."""
    school_id = current_user["school_id"]
    svc = TeacherService(db)
    results = await svc.list_teachers_filtered(
        school_id=school_id,
        subject_id=subject_id,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    return [TeacherWithSubjectsResponse(**r) for r in results]


@router.post(
    "/teachers",
    response_model=TeacherResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create teacher profile",
)
async def create_teacher(
    data: TeacherCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> TeacherResponse:
    """Create a new teacher profile. Admin only."""
    svc = TeacherService(db)
    return await svc.create_teacher(data, current_user)


# NOTE: Static segment "by-user" registered BEFORE dynamic {teacher_id}
@router.get(
    "/teachers/by-user/{user_id}",
    response_model=TeacherResponse,
    summary="Get teacher by auth user ID",
)
async def get_teacher_by_user_id(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> TeacherResponse:
    """Fetch a teacher profile by their auth user_id. Any authenticated staff."""
    svc = TeacherService(db)
    return await svc.get_teacher_by_user_id(user_id, current_user)


@router.get(
    "/teachers/{teacher_id}",
    response_model=TeacherResponse,
    summary="Get teacher detail with subjects",
)
async def get_teacher(
    teacher_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> TeacherResponse:
    """Get full teacher profile including subject assignments. Any authenticated staff."""
    svc = TeacherService(db)
    return await svc.get_teacher(teacher_id, current_user)


@router.patch(
    "/teachers/{teacher_id}",
    response_model=TeacherResponse,
    summary="Update teacher profile",
)
async def update_teacher(
    teacher_id: int,
    data: TeacherUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> TeacherResponse:
    """Update teacher fields. Admin only."""
    svc = TeacherService(db)
    return await svc.update_teacher(teacher_id, data, current_user)


@router.delete(
    "/teachers/{teacher_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Soft-delete teacher",
)
async def delete_teacher(
    teacher_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> None:
    """Soft-delete a teacher record. Admin only."""
    svc = TeacherService(db)
    await svc.delete_teacher(teacher_id, current_user)


@router.post(
    "/teachers/{teacher_id}/deactivate",
    response_model=TeacherResponse,
    summary="Deactivate teacher (keep record, mark inactive)",
)
async def deactivate_teacher(
    teacher_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> TeacherResponse:
    """Deactivate a teacher without deleting the record. Admin only."""
    svc = TeacherService(db)
    return await svc.deactivate_teacher(teacher_id, current_user)


@router.post(
    "/teachers/{teacher_id}/reactivate",
    response_model=TeacherResponse,
    summary="Reactivate a previously deactivated teacher",
)
async def reactivate_teacher(
    teacher_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> TeacherResponse:
    """Reactivate a teacher that was previously deactivated. Admin only."""
    svc = TeacherService(db)
    return await svc.reactivate_teacher(teacher_id, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# TEACHER TIMETABLE & CLASSES (cross-module — raw SQL)
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/teachers/{teacher_id}/timetable",
    response_model=TeacherTimetableResponse,
    summary="Get teacher weekly timetable schedule",
)
async def get_teacher_timetable(
    teacher_id: int,
    academic_year_id: int = Query(..., description="Required: academic year ID"),
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> TeacherTimetableResponse:
    """Return a teacher's full weekly schedule. Any authenticated staff."""
    svc = TeacherService(db)
    data = await svc.get_teacher_timetable(
        teacher_id=teacher_id,
        current_user=current_user,
        academic_year_id=academic_year_id,
    )
    return TeacherTimetableResponse(
        teacher_id=data["teacher_id"],
        academic_year_id=data["academic_year_id"],
        schedule=[TeacherTimetableSlot(**s) for s in data["schedule"]],
    )


@router.get(
    "/teachers/{teacher_id}/classes",
    response_model=list[TeacherClassResponse],
    summary="Get distinct classes a teacher is scheduled to teach",
)
async def get_teacher_classes(
    teacher_id: int,
    academic_year_id: int = Query(..., description="Required: academic year ID"),
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> list[TeacherClassResponse]:
    """Distinct classes for marks-entry UI. Any authenticated staff."""
    svc = TeacherService(db)
    rows = await svc.get_teacher_classes(
        teacher_id=teacher_id,
        current_user=current_user,
        academic_year_id=academic_year_id,
    )
    return [TeacherClassResponse(**r) for r in rows]


# ═══════════════════════════════════════════════════════════════════════════
# TEACHER SUBJECTS
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/teachers/{teacher_id}/subjects",
    response_model=list[TeacherSubjectResponse],
    summary="List subject assignments for a teacher",
)
async def list_teacher_subjects(
    teacher_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> list[TeacherSubjectResponse]:
    """List all subject assignments for a teacher. Any authenticated staff."""
    svc = TeacherService(db)
    return await svc.list_teacher_subjects(teacher_id, current_user)


@router.post(
    "/teachers/{teacher_id}/subjects",
    response_model=TeacherSubjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign a subject to a teacher",
)
async def assign_subject(
    teacher_id: int,
    data: TeacherSubjectCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> TeacherSubjectResponse:
    """Assign a subject to a teacher. Admin only."""
    svc = TeacherService(db)
    return await svc.assign_subject(teacher_id, data, current_user)


@router.patch(
    "/teachers/{teacher_id}/subjects/{assignment_id}",
    response_model=TeacherSubjectResponse,
    summary="Update a teacher subject assignment",
)
async def update_subject_assignment(
    teacher_id: int,
    assignment_id: int,
    data: TeacherSubjectUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> TeacherSubjectResponse:
    """Update a teacher's subject assignment. Admin only."""
    svc = TeacherService(db)
    return await svc.update_subject_assignment(teacher_id, assignment_id, data, current_user)


@router.delete(
    "/teachers/{teacher_id}/subjects/{assignment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Remove a subject assignment from a teacher",
)
async def remove_subject_assignment(
    teacher_id: int,
    assignment_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> None:
    """Remove a subject assignment from a teacher. Admin only."""
    svc = TeacherService(db)
    await svc.remove_subject_assignment(teacher_id, assignment_id, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# SHIFTS
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/shifts",
    response_model=list[StaffShiftResponse],
    summary="List shift templates",
)
async def list_shifts(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> list[StaffShiftResponse]:
    """List all shift templates for the school. Any authenticated staff."""
    svc = AttendanceService(db)
    return await svc.list_shifts(current_user)


@router.post(
    "/shifts",
    response_model=StaffShiftResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a shift template",
)
async def create_shift(
    data: StaffShiftCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> StaffShiftResponse:
    """Create a new shift template. Admin only."""
    svc = AttendanceService(db)
    return await svc.create_shift(data, current_user)


@router.patch(
    "/shifts/{shift_id}",
    response_model=StaffShiftResponse,
    summary="Update a shift template",
)
async def update_shift(
    shift_id: int,
    data: StaffShiftUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> StaffShiftResponse:
    """Update a shift template. Admin only."""
    svc = AttendanceService(db)
    return await svc.update_shift(shift_id, data, current_user)


@router.post(
    "/shifts/assign",
    response_model=ShiftAssignmentResponse,
    summary="Assign or update a user's shift (UPSERT)",
)
async def assign_shift(
    data: ShiftAssignRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> ShiftAssignmentResponse:
    """Assign or update a staff member's shift. Admin only."""
    svc = AttendanceService(db)
    return await svc.assign_shift(data, current_user)


@router.get(
    "/shifts/assignment/{user_id}",
    response_model=ShiftAssignmentResponse | None,
    summary="Get the current shift assignment for a user",
)
async def get_user_shift(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> ShiftAssignmentResponse | None:
    """Get a user's current shift assignment. Any authenticated staff."""
    svc = AttendanceService(db)
    return await svc.get_user_shift(user_id, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# ATTENDANCE
# ═══════════════════════════════════════════════════════════════════════════

# NOTE: Static segments registered before dynamic {user_id}


@router.post(
    "/attendance/check-in",
    response_model=StaffAttendanceResponse,
    summary="Mark check-in for the current authenticated user",
)
async def check_in(
    data: CheckInRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffAttendanceResponse:
    """Staff member marks their own check-in. Any authenticated staff."""
    svc = AttendanceService(db)
    return await svc.check_in(current_user, check_in_time=data.check_in_time)


@router.post(
    "/attendance/check-out",
    response_model=StaffAttendanceResponse,
    summary="Mark check-out for the current authenticated user",
)
async def check_out(
    data: CheckOutRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffAttendanceResponse:
    """Staff member marks their own check-out. Any authenticated staff."""
    svc = AttendanceService(db)
    return await svc.check_out(current_user, check_out_time=data.check_out_time)


@router.post(
    "/attendance/manual",
    response_model=StaffAttendanceResponse,
    summary="Admin manual attendance override for any user/date",
)
async def mark_attendance_manual(
    data: ManualAttendanceRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> StaffAttendanceResponse:
    """Admin manual attendance override for any user/date. Admin only."""
    svc = AttendanceService(db)
    return await svc.mark_attendance_manual(data, current_user)


@router.get(
    "/attendance/summary/daily",
    response_model=DailySummaryResponse,
    summary="Get daily attendance summary for the school",
)
async def get_daily_summary(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
    date: datetime.date | None = Query(default=None),
) -> DailySummaryResponse:
    """Get daily attendance summary for the school. Admin only."""
    svc = AttendanceService(db)
    return await svc.get_daily_summary(
        date or datetime.date.today(), current_user,
    )


@router.get(
    "/attendance/stats/monthly/{user_id}",
    response_model=MonthlyStatsResponse,
    summary="Get monthly attendance statistics for a user",
)
async def get_monthly_stats(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    month: int = Query(..., ge=1, le=12),
    year: int = Query(..., ge=2020),
) -> MonthlyStatsResponse:
    """Get monthly attendance statistics for a user. Any authenticated staff (service enforces own-record-only)."""
    svc = AttendanceService(db)
    return await svc.get_monthly_stats(user_id, month, year, current_user)


@router.get(
    "/attendance/{user_id}/{date}",
    response_model=StaffAttendanceResponse,
    summary="Get attendance record for a user on a specific date",
)
async def get_attendance(
    user_id: uuid.UUID,
    date: datetime.date,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffAttendanceResponse:
    """Get attendance record for a user on a specific date. Any authenticated staff (service enforces own-record-only)."""
    svc = AttendanceService(db)
    return await svc.get_attendance(user_id, date, current_user)


@router.get(
    "/attendance/{user_id}",
    response_model=list[StaffAttendanceResponse],
    summary="List attendance records for a user in a date range",
)
async def list_attendance(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    start_date: datetime.date = Query(...),
    end_date: datetime.date = Query(...),
) -> list[StaffAttendanceResponse]:
    """List attendance records for a user in a date range. Any authenticated staff (service enforces own-record-only)."""
    svc = AttendanceService(db)
    return await svc.list_attendance(user_id, start_date, end_date, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# LATE ARRIVALS
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/late-arrivals",
    response_model=list[StaffLateArrivalResponse],
    summary="List late arrival records",
)
async def list_late_arrivals(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    user_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[StaffLateArrivalResponse]:
    """List late arrival records. Non-admin sees only own. Admin sees all."""
    svc = AttendanceService(db)
    return await svc.list_late_arrivals(
        current_user, user_id, limit=limit, offset=offset,
    )


@router.post(
    "/late-arrivals/{late_arrival_id}/excuse",
    response_model=StaffLateArrivalResponse,
    summary="Excuse a late arrival (admin only)",
)
async def excuse_late(
    late_arrival_id: int,
    data: ExcuseLateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> StaffLateArrivalResponse:
    """Excuse a late arrival record. Admin only."""
    svc = AttendanceService(db)
    return await svc.excuse_late(late_arrival_id, data, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# BIOMETRIC DEVICES & LOGS
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/biometric/devices",
    response_model=list[BiometricDeviceResponse],
    summary="List biometric devices",
)
async def list_biometric_devices(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> list[BiometricDeviceResponse]:
    """List all registered biometric devices. Admin only."""
    svc = BiometricService(db)
    return await svc.list_devices(current_user)


@router.post(
    "/biometric/devices",
    response_model=BiometricDeviceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new biometric device",
)
async def create_biometric_device(
    data: BiometricDeviceCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> BiometricDeviceResponse:
    """Register a new biometric device. Admin only."""
    svc = BiometricService(db)
    return await svc.create_device(data, current_user)


@router.patch(
    "/biometric/devices/{device_id}",
    response_model=BiometricDeviceResponse,
    summary="Update a biometric device",
)
async def update_biometric_device(
    device_id: int,
    data: BiometricDeviceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> BiometricDeviceResponse:
    """Update a biometric device's configuration. Admin only."""
    svc = BiometricService(db)
    return await svc.update_device(device_id, data, current_user)


@router.post(
    "/biometric/ingest",
    response_model=BiometricProcessResult,
    summary="Ingest biometric punch logs from a device",
)
async def ingest_biometric_logs(
    data: BiometricLogIngestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> BiometricProcessResult:
    """Ingest biometric punch logs from a device. Admin only."""
    svc = BiometricService(db)
    return await svc.ingest_logs(data, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# LEAVES
# ═══════════════════════════════════════════════════════════════════════════

# NOTE: /leaves/me and /leaves/pending registered BEFORE /leaves/{leave_id}


@router.post(
    "/leaves",
    response_model=StaffLeaveResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Apply for leave",
)
async def apply_for_leave(
    data: LeaveApplyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffLeaveResponse:
    """Apply for leave. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.apply_for_leave(data, current_user)


@router.get(
    "/leaves/me",
    response_model=LeaveListResponse,
    summary="List the current user's own leaves",
)
async def list_my_leaves(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    leave_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> LeaveListResponse:
    """List the current user's own leaves. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.list_my_leaves(
        current_user, leave_status, limit=limit, offset=offset,
    )


@router.get(
    "/leaves/pending",
    response_model=LeaveListResponse,
    summary="List all pending leave approvals (admin only)",
)
async def list_pending_leaves(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> LeaveListResponse:
    """List all pending leave approvals. Admin only."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.list_all_leaves(
        current_user, user_id=None, status="pending", limit=limit, offset=offset,
    )


@router.get(
    "/leaves",
    response_model=LeaveListResponse,
    summary="List all leaves for the school (admin only)",
)
async def list_all_leaves(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
    user_id: uuid.UUID | None = Query(default=None),
    leave_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> LeaveListResponse:
    """List all leaves for the school with optional filters. Admin only."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.list_all_leaves(
        current_user, user_id, leave_status, limit=limit, offset=offset,
    )


@router.get(
    "/leaves/{leave_id}",
    response_model=StaffLeaveResponse,
    summary="Get a specific leave request",
)
async def get_leave(
    leave_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffLeaveResponse:
    """Get a specific leave request. Any authenticated staff (service enforces ownership for non-admins)."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.get_leave(leave_id, current_user)


@router.post(
    "/leaves/{leave_id}/approve",
    response_model=StaffLeaveResponse,
    summary="Approve a leave request",
)
async def approve_leave(
    leave_id: int,
    data: LeaveDecisionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> StaffLeaveResponse:
    """Approve a pending leave request. Admin only."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.approve_leave(leave_id, data, current_user)


@router.post(
    "/leaves/{leave_id}/reject",
    response_model=StaffLeaveResponse,
    summary="Reject a leave request",
)
async def reject_leave(
    leave_id: int,
    data: LeaveDecisionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> StaffLeaveResponse:
    """Reject a pending leave request. Admin only."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.reject_leave(leave_id, data, current_user)


@router.post(
    "/leaves/{leave_id}/cancel",
    response_model=StaffLeaveResponse,
    summary="Cancel a pending leave request (own leave only)",
)
async def cancel_leave(
    leave_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffLeaveResponse:
    """Cancel a pending leave request. The user can only cancel their own. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.cancel_leave(leave_id, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# PROFESSIONAL DEVELOPMENT
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/development",
    response_model=ProfessionalDevelopmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Log a professional development activity",
)
async def log_development_activity(
    data: ProfessionalDevelopmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> ProfessionalDevelopmentResponse:
    """Log a professional development activity. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.log_development_activity(data, current_user)


@router.get(
    "/development",
    response_model=list[ProfessionalDevelopmentResponse],
    summary="List professional development activities",
)
async def list_development_activities(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    user_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ProfessionalDevelopmentResponse]:
    """List professional development activities. Non-admin sees only own. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.list_development_activities(
        current_user, user_id, limit=limit, offset=offset,
    )


@router.patch(
    "/development/{activity_id}",
    response_model=ProfessionalDevelopmentResponse,
    summary="Update a development activity",
)
async def update_development_activity(
    activity_id: int,
    data: ProfessionalDevelopmentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> ProfessionalDevelopmentResponse:
    """Update a professional development activity. Service enforces ownership. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.update_development_activity(activity_id, data, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# FEEDBACK CYCLES
# ═══════════════════════════════════════════════════════════════════════════

# NOTE: /feedback/cycles/active registered BEFORE /feedback/cycles/{cycle_id}


@router.get(
    "/feedback/cycles",
    response_model=list[FeedbackCycleResponse],
    summary="List feedback cycles",
)
async def list_feedback_cycles(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[FeedbackCycleResponse]:
    """List all feedback cycles for the school. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.list_feedback_cycles(current_user, limit=limit, offset=offset)


@router.post(
    "/feedback/cycles",
    response_model=FeedbackCycleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a feedback cycle (admin only)",
)
async def create_feedback_cycle(
    data: FeedbackCycleCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> FeedbackCycleResponse:
    """Create a new feedback cycle. Admin only."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.create_feedback_cycle(data, current_user)


@router.get(
    "/feedback/cycles/active",
    response_model=FeedbackCycleResponse,
    summary="Get the currently active feedback cycle",
)
async def get_active_feedback_cycle(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> FeedbackCycleResponse:
    """Get the currently active feedback cycle. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.get_active_feedback_cycle(current_user)


@router.patch(
    "/feedback/cycles/{cycle_id}",
    response_model=FeedbackCycleResponse,
    summary="Update a feedback cycle (admin only)",
)
async def update_feedback_cycle(
    cycle_id: int,
    data: FeedbackCycleUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> FeedbackCycleResponse:
    """Update a feedback cycle. Admin only."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.update_feedback_cycle(cycle_id, data, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# FEEDBACK SUBMISSIONS
# ═══════════════════════════════════════════════════════════════════════════


@router.post(
    "/feedback",
    response_model=StaffFeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit 360-degree feedback",
)
async def submit_feedback(
    data: FeedbackSubmitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffFeedbackResponse:
    """Submit 360-degree feedback. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.submit_feedback(data, current_user)


@router.get(
    "/feedback/received",
    response_model=list[StaffFeedbackResponse],
    summary="Get all feedback received by the current user in a cycle",
)
async def get_my_feedback_received(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    cycle_id: int = Query(...),
) -> list[StaffFeedbackResponse]:
    """Get all feedback received by the current user in a cycle. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.get_my_feedback_received(cycle_id, current_user)


@router.get(
    "/feedback/given",
    response_model=list[StaffFeedbackResponse],
    summary="Get all feedback given by the current user in a cycle",
)
async def get_feedback_given(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    cycle_id: int = Query(...),
) -> list[StaffFeedbackResponse]:
    """Get all feedback given by the current user in a cycle. Any authenticated staff."""
    svc = LeaveAndDevelopmentService(db)
    return await svc.get_feedback_given(cycle_id, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# STAFF WALL POSTS
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/wall",
    response_model=list[StaffWallPostSummary],
    summary="List staff wall posts",
)
async def list_wall_posts(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    visibility: str | None = Query(default=None),
    department: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[StaffWallPostSummary]:
    """List staff wall posts with like/comment counts. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.list_posts(
        current_user, visibility, department, limit=limit, offset=offset,
    )


@router.post(
    "/wall",
    response_model=StaffWallPostResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a wall post",
)
async def create_wall_post(
    data: StaffWallPostCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffWallPostResponse:
    """Create a staff wall post. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.create_post(data, current_user)


@router.get(
    "/wall/{post_id}",
    response_model=StaffWallPostResponse,
    summary="Get a wall post with comments",
)
async def get_wall_post(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffWallPostResponse:
    """Get a wall post with its comments. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.get_post(post_id, current_user)


@router.patch(
    "/wall/{post_id}",
    response_model=StaffWallPostResponse,
    summary="Update a wall post (own post or admin)",
)
async def update_wall_post(
    post_id: int,
    data: StaffWallPostUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffWallPostResponse:
    """Update a wall post. Only the author or admin may update. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.update_post(post_id, data, current_user)


@router.delete(
    "/wall/{post_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a wall post (own post or admin)",
)
async def delete_wall_post(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> None:
    """Delete a wall post. Only the author or admin may delete. Any authenticated staff."""
    svc = CollaborationService(db)
    await svc.delete_post(post_id, current_user)


@router.post(
    "/wall/{post_id}/pin",
    response_model=StaffWallPostResponse,
    summary="Pin or unpin a wall post (admin only)",
)
async def pin_wall_post(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
    pin: bool = Query(default=True),
) -> StaffWallPostResponse:
    """Pin or unpin a wall post. Admin only."""
    svc = CollaborationService(db)
    return await svc.pin_post(post_id, pin, current_user)


# ── Comments ──────────────────────────────────────────────────────────────


@router.post(
    "/wall/{post_id}/comments",
    response_model=StaffWallCommentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a comment to a wall post",
)
async def add_wall_comment(
    post_id: int,
    data: StaffWallCommentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffWallCommentResponse:
    """Add a comment to a wall post. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.add_comment(post_id, data, current_user)


@router.delete(
    "/wall/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a comment (own comment or admin)",
)
async def delete_wall_comment(
    comment_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> None:
    """Delete a comment. Only the author or admin may delete. Any authenticated staff."""
    svc = CollaborationService(db)
    await svc.delete_comment(comment_id, current_user)


# ── Likes ─────────────────────────────────────────────────────────────────


@router.post(
    "/wall/{post_id}/like",
    response_model=LikeToggleResponse,
    summary="Toggle like on a wall post",
)
async def toggle_like(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> LikeToggleResponse:
    """Toggle like on a wall post. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.toggle_like(post_id, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# TASKS
# ═══════════════════════════════════════════════════════════════════════════

# NOTE: /tasks/mine and /tasks/assigned-by-me registered BEFORE /tasks/{task_id}


@router.get(
    "/tasks/mine",
    response_model=TaskListResponse,
    summary="List tasks assigned to me",
)
async def list_my_tasks(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    task_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> TaskListResponse:
    """List tasks assigned to the current user. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.list_my_tasks(
        current_user, task_status, limit=limit, offset=offset,
    )


@router.get(
    "/tasks/assigned-by-me",
    response_model=TaskListResponse,
    summary="List tasks I have assigned to others",
)
async def list_assigned_tasks(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    task_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> TaskListResponse:
    """List tasks I have assigned to others. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.list_assigned_tasks(
        current_user, task_status, limit=limit, offset=offset,
    )


@router.get(
    "/tasks",
    response_model=TaskListResponse,
    summary="List all tasks for the school (admin only)",
)
async def list_all_tasks(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
    assigned_to: uuid.UUID | None = Query(default=None),
    task_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> TaskListResponse:
    """List all tasks for the school with optional filters. Admin only."""
    svc = CollaborationService(db)
    return await svc.list_all_tasks(
        current_user, assigned_to, task_status, limit=limit, offset=offset,
    )


@router.post(
    "/tasks",
    response_model=StaffTaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a task and assign it to a staff member",
)
async def create_task(
    data: StaffTaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffTaskResponse:
    """Create a task and assign it to a staff member. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.create_task(data, current_user)


@router.get(
    "/tasks/{task_id}",
    response_model=StaffTaskResponse,
    summary="Get a task detail",
)
async def get_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffTaskResponse:
    """Get task detail. Service enforces visibility. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.get_task(task_id, current_user)


@router.patch(
    "/tasks/{task_id}",
    response_model=StaffTaskResponse,
    summary="Update task metadata (creator or admin only)",
)
async def update_task(
    task_id: int,
    data: StaffTaskUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffTaskResponse:
    """Update task metadata. Only the creator or admin may update. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.update_task(task_id, data, current_user)


@router.post(
    "/tasks/{task_id}/status",
    response_model=StaffTaskResponse,
    summary="Update task status (assignee or admin only)",
)
async def update_task_status(
    task_id: int,
    data: TaskStatusUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
) -> StaffTaskResponse:
    """Update task status with state-machine enforcement. Assignee or admin only. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.update_task_status(task_id, data, current_user)


# ═══════════════════════════════════════════════════════════════════════════
# INVENTORY ASSIGNMENTS
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/inventory",
    response_model=list[StaffInventoryAssignmentResponse],
    summary="List inventory assignments",
)
async def list_inventory_assignments(
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _any_staff,
    _module: dict[str, Any] = _hr_module,
    user_id: uuid.UUID | None = Query(default=None),
    inv_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[StaffInventoryAssignmentResponse]:
    """List inventory assignments. Non-admin sees only own. Any authenticated staff."""
    svc = CollaborationService(db)
    return await svc.list_inventory_assignments(
        current_user, user_id, inv_status, limit=limit, offset=offset,
    )


@router.post(
    "/inventory",
    response_model=StaffInventoryAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign inventory to a staff member (admin only)",
)
async def assign_inventory(
    data: InventoryAssignRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> StaffInventoryAssignmentResponse:
    """Assign an inventory item to a staff member. Admin only."""
    svc = CollaborationService(db)
    return await svc.assign_inventory(data, current_user)


@router.post(
    "/inventory/{assignment_id}/return",
    response_model=StaffInventoryAssignmentResponse,
    summary="Mark inventory as returned (admin only)",
)
async def return_inventory(
    assignment_id: int,
    data: InventoryReturnRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict[str, Any] = _admin,
    _module: dict[str, Any] = _hr_module,
) -> StaffInventoryAssignmentResponse:
    """Mark an inventory assignment as returned. Admin only."""
    svc = CollaborationService(db)
    return await svc.return_inventory(assignment_id, data, current_user)
