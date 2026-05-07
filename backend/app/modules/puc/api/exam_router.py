"""PUC Board Exam Router — Phase 10.

CRUD for board exam attempts and best-attempt computation.
All business logic delegated to PucBoardExamService.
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
from app.modules.puc.schemas.exam import (
    BoardExamAttemptCreate,
    BoardExamAttemptResponse,
    BoardExamAttemptUpdate,
)
from app.modules.puc.services.exam_service import PucBoardExamService

router = APIRouter(prefix="/exams", tags=["PUC — Board Exams"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("puc"))


def _svc(db: DB) -> PucBoardExamService:
    return PucBoardExamService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


def _actor(cu: CurrentUser) -> UUID:
    return UUID(str(cu["user_id"]))


# ---------------------------------------------------------------------------
# Request schema for recompute
# ---------------------------------------------------------------------------

class RecomputeBestRequest(BaseModel):
    student_id: int
    subject_id: int
    academic_year_id: int


# ---------------------------------------------------------------------------
# POST /puc/exams/attempt
# ---------------------------------------------------------------------------

@router.post(
    "/attempt",
    response_model=BoardExamAttemptResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module],
    summary="Create a board exam attempt",
)
async def create_attempt(
    body: BoardExamAttemptCreate,
    current_user: CurrentUser,
    svc: Annotated[PucBoardExamService, Depends(_svc)],
) -> BoardExamAttemptResponse:
    try:
        return await svc.create_attempt(
            school_id=_sid(current_user),
            payload=body,
            actor_id=_actor(current_user),
        )
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=e.message) from e
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# PATCH /puc/exams/attempt/{attempt_id}
# ---------------------------------------------------------------------------

@router.patch(
    "/attempt/{attempt_id}",
    response_model=BoardExamAttemptResponse,
    dependencies=[_module],
    summary="Update a board exam attempt",
)
async def update_attempt(
    attempt_id: int,
    body: BoardExamAttemptUpdate,
    current_user: CurrentUser,
    svc: Annotated[PucBoardExamService, Depends(_svc)],
) -> BoardExamAttemptResponse:
    try:
        return await svc.update_attempt(
            school_id=_sid(current_user),
            attempt_id=attempt_id,
            payload=body,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# GET /puc/exams/attempts
# ---------------------------------------------------------------------------

@router.get(
    "/attempts",
    response_model=list[BoardExamAttemptResponse],
    dependencies=[_module],
    summary="List board exam attempts for a student-subject",
)
async def list_attempts(
    current_user: CurrentUser,
    svc: Annotated[PucBoardExamService, Depends(_svc)],
    student_id: int = Query(...),
    subject_id: int = Query(...),
    academic_year_id: int = Query(...),
) -> list[BoardExamAttemptResponse]:
    return await svc.list_attempts(
        school_id=_sid(current_user),
        student_id=student_id,
        subject_id=subject_id,
        academic_year_id=academic_year_id,
    )


# ---------------------------------------------------------------------------
# GET /puc/exams/best
# ---------------------------------------------------------------------------

@router.get(
    "/best",
    response_model=BoardExamAttemptResponse,
    dependencies=[_module],
    summary="Get best board exam attempt for a student-subject",
)
async def get_best_attempt(
    current_user: CurrentUser,
    svc: Annotated[PucBoardExamService, Depends(_svc)],
    student_id: int = Query(...),
    subject_id: int = Query(...),
    academic_year_id: int = Query(...),
) -> BoardExamAttemptResponse:
    try:
        return await svc.get_best_attempt(
            school_id=_sid(current_user),
            student_id=student_id,
            subject_id=subject_id,
            academic_year_id=academic_year_id,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e


# ---------------------------------------------------------------------------
# POST /puc/exams/recompute-best
# ---------------------------------------------------------------------------

@router.post(
    "/recompute-best",
    response_model=BoardExamAttemptResponse,
    dependencies=[_module],
    summary="Recompute best attempt for a student-subject",
)
async def recompute_best_attempt(
    body: RecomputeBestRequest,
    current_user: CurrentUser,
    svc: Annotated[PucBoardExamService, Depends(_svc)],
) -> BoardExamAttemptResponse:
    try:
        return await svc.compute_best_attempt(
            school_id=_sid(current_user),
            student_id=body.student_id,
            subject_id=body.subject_id,
            academic_year_id=body.academic_year_id,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e
