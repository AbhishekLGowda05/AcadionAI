"""PUC Attendance Router — Phase 10.

Manual subject-level attendance endpoints.
All business logic delegated to PucAttendanceService.
"""

from __future__ import annotations

from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from pydantic import BaseModel

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.dependencies import get_current_user, get_db, require_module
from app.modules.puc.schemas.attendance import (
    AttendanceSummary,
    BulkAttendanceCreate,
    SubjectAttendanceCreate,
    SubjectAttendanceResponse,
)
from app.modules.puc.services.attendance_service import (
    BulkAttendanceResult,
    PucAttendanceService,
)


# ---------------------------------------------------------------------------
# Response schema for bulk attendance
# ---------------------------------------------------------------------------

class BulkAttendanceResponse(BaseModel):
    created_count: int
    updated_count: int
    errors: list[dict]

router = APIRouter(prefix="/attendance", tags=["PUC — Attendance"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("puc"))


def _svc(db: DB) -> PucAttendanceService:
    return PucAttendanceService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


def _actor(cu: CurrentUser) -> UUID:
    return UUID(str(cu["user_id"]))


# ---------------------------------------------------------------------------
# POST /puc/attendance/mark
# ---------------------------------------------------------------------------

@router.post(
    "/mark",
    response_model=SubjectAttendanceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module],
    summary="Mark attendance for a single student-session",
)
async def mark_attendance(
    body: SubjectAttendanceCreate,
    current_user: CurrentUser,
    svc: Annotated[PucAttendanceService, Depends(_svc)],
) -> SubjectAttendanceResponse:
    try:
        return await svc.mark_attendance(
            school_id=_sid(current_user),
            payload=body,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# POST /puc/attendance/bulk
# ---------------------------------------------------------------------------

@router.post(
    "/bulk",
    response_model=BulkAttendanceResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module],
    summary="Bulk mark attendance for a session",
)
async def bulk_mark_attendance(
    body: BulkAttendanceCreate,
    current_user: CurrentUser,
    svc: Annotated[PucAttendanceService, Depends(_svc)],
) -> BulkAttendanceResponse:
    try:
        result: BulkAttendanceResult = await svc.bulk_mark_attendance(
            school_id=_sid(current_user),
            payload=body,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e

    return BulkAttendanceResponse(
        created_count=result.created_count,
        updated_count=result.updated_count,
        errors=result.errors,
    )


# ---------------------------------------------------------------------------
# GET /puc/attendance/session/{session_id}
# ---------------------------------------------------------------------------

@router.get(
    "/session/{session_id}",
    response_model=list[SubjectAttendanceResponse],
    dependencies=[_module],
    summary="Get all attendance records for a session",
)
async def get_attendance_by_session(
    session_id: int,
    current_user: CurrentUser,
    svc: Annotated[PucAttendanceService, Depends(_svc)],
) -> list[SubjectAttendanceResponse]:
    return await svc.get_attendance_by_session(
        school_id=_sid(current_user),
        session_id=session_id,
    )


# ---------------------------------------------------------------------------
# GET /puc/attendance/student-summary
# ---------------------------------------------------------------------------

@router.get(
    "/student-summary",
    response_model=AttendanceSummary,
    dependencies=[_module],
    summary="Get attendance summary for a student-subject",
)
async def get_student_summary(
    current_user: CurrentUser,
    svc: Annotated[PucAttendanceService, Depends(_svc)],
    student_id: int = Query(...),
    subject_id: int = Query(...),
    academic_year_id: int = Query(...),
) -> AttendanceSummary:
    return await svc.get_student_summary(
        school_id=_sid(current_user),
        student_id=student_id,
        subject_id=subject_id,
        academic_year_id=academic_year_id,
    )
