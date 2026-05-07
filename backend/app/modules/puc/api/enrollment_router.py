"""PUC Enrollment Router — Phase 10.

Student enrollment, withdrawal, and combination change endpoints.
All business logic delegated to PucEnrollmentService.
"""

from __future__ import annotations

from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.dependencies import get_current_user, get_db, require_module
from app.modules.puc.schemas.enrollment import StudentSubjectResponse
from app.modules.puc.services.enrollment_service import PucEnrollmentService

router = APIRouter(prefix="/enrollments", tags=["PUC — Enrollment"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("puc"))


def _svc(db: DB) -> PucEnrollmentService:
    return PucEnrollmentService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


def _actor(cu: CurrentUser) -> UUID:
    return UUID(str(cu["user_id"]))


# ---------------------------------------------------------------------------
# Request schemas (thin wrappers — no business logic)
# ---------------------------------------------------------------------------

class EnrollStudentRequest(BaseModel):
    student_id: int
    academic_year_id: int
    combination_id: int


class ChangeCombinationRequest(BaseModel):
    student_id: int
    academic_year_id: int
    new_combination_id: int


# ---------------------------------------------------------------------------
# POST /puc/enrollments
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=list[StudentSubjectResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module],
    summary="Enroll a student into a PUC combination",
)
async def enroll_student(
    body: EnrollStudentRequest,
    current_user: CurrentUser,
    svc: Annotated[PucEnrollmentService, Depends(_svc)],
) -> list[StudentSubjectResponse]:
    try:
        return await svc.enroll_student(
            school_id=_sid(current_user),
            student_id=body.student_id,
            academic_year_id=body.academic_year_id,
            combination_id=body.combination_id,
            actor_id=_actor(current_user),
        )
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=e.message) from e
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# DELETE /puc/enrollments
# ---------------------------------------------------------------------------

@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[_module],
    summary="Withdraw a student from their current PUC enrollment",
)
async def withdraw_student(
    current_user: CurrentUser,
    svc: Annotated[PucEnrollmentService, Depends(_svc)],
    student_id: int = Query(...),
    academic_year_id: int = Query(...),
) -> None:
    try:
        await svc.withdraw_student(
            school_id=_sid(current_user),
            student_id=student_id,
            academic_year_id=academic_year_id,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# GET /puc/enrollments/{student_id}
# ---------------------------------------------------------------------------

@router.get(
    "/{student_id}",
    response_model=list[StudentSubjectResponse],
    dependencies=[_module],
    summary="Get a student's PUC enrollment",
)
async def get_student_enrollment(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[PucEnrollmentService, Depends(_svc)],
    academic_year_id: int = Query(...),
) -> list[StudentSubjectResponse]:
    return await svc.get_student_enrollment(
        school_id=_sid(current_user),
        student_id=student_id,
        academic_year_id=academic_year_id,
    )


# ---------------------------------------------------------------------------
# PUT /puc/enrollments/change
# ---------------------------------------------------------------------------

@router.put(
    "/change",
    response_model=list[StudentSubjectResponse],
    dependencies=[_module],
    summary="Change a student's PUC combination",
)
async def change_combination(
    body: ChangeCombinationRequest,
    current_user: CurrentUser,
    svc: Annotated[PucEnrollmentService, Depends(_svc)],
) -> list[StudentSubjectResponse]:
    try:
        return await svc.change_combination(
            school_id=_sid(current_user),
            student_id=body.student_id,
            academic_year_id=body.academic_year_id,
            new_combination_id=body.new_combination_id,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e
