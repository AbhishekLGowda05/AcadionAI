"""PUC Report Router — Phase 10.

Read-only endpoints for academic result generation.
All business logic delegated to PucReportCardService.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.dependencies import get_current_user, get_db, require_module
from app.modules.puc.schemas.report import (
    AggregateStats,
    StudentReportCard,
    SubjectResult,
)
from app.modules.puc.services.report_service import PucReportCardService

router = APIRouter(prefix="/report", tags=["PUC — Reports"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("puc"))


def _svc(db: DB) -> PucReportCardService:
    return PucReportCardService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ---------------------------------------------------------------------------
# GET /puc/report/subject
# ---------------------------------------------------------------------------

@router.get(
    "/subject",
    response_model=SubjectResult,
    dependencies=[_module],
    summary="Generate subject-level result report",
)
async def generate_subject_report(
    current_user: CurrentUser,
    svc: Annotated[PucReportCardService, Depends(_svc)],
    student_id: int = Query(...),
    subject_id: int = Query(...),
    academic_year_id: int = Query(...),
    pass_threshold: Decimal = Query(Decimal("35")),
) -> SubjectResult:
    try:
        return await svc.generate_subject_report(
            school_id=_sid(current_user),
            student_id=student_id,
            subject_id=subject_id,
            academic_year_id=academic_year_id,
            pass_threshold=pass_threshold,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# GET /puc/report/student
# ---------------------------------------------------------------------------

@router.get(
    "/student",
    response_model=StudentReportCard,
    dependencies=[_module],
    summary="Generate full student report card",
)
async def generate_student_report(
    current_user: CurrentUser,
    svc: Annotated[PucReportCardService, Depends(_svc)],
    student_id: int = Query(...),
    academic_year_id: int = Query(...),
    puc_year: int = Query(..., ge=1, le=2),
    pass_threshold: Decimal = Query(Decimal("35")),
) -> StudentReportCard:
    try:
        return await svc.generate_student_report(
            school_id=_sid(current_user),
            student_id=student_id,
            academic_year_id=academic_year_id,
            puc_year=puc_year,
            pass_threshold=pass_threshold,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# GET /puc/report/aggregate
# ---------------------------------------------------------------------------

@router.get(
    "/aggregate",
    response_model=AggregateStats,
    dependencies=[_module],
    summary="Generate aggregate pass/fail statistics",
)
async def generate_aggregate(
    current_user: CurrentUser,
    svc: Annotated[PucReportCardService, Depends(_svc)],
    academic_year_id: int = Query(...),
    puc_year: int = Query(..., ge=1, le=2),
    subject_id: int | None = Query(None),
    pass_threshold: Decimal = Query(Decimal("35")),
) -> AggregateStats:
    try:
        return await svc.generate_aggregate(
            school_id=_sid(current_user),
            academic_year_id=academic_year_id,
            puc_year=puc_year,
            subject_id=subject_id,
            pass_threshold=pass_threshold,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e
