"""PUC Eligibility Router — Phase 1.

Endpoints for reading eligibility snapshots and applying admin overrides.

Access rules:
  - GET endpoints: any authenticated PUC user
  - PATCH /{snapshot_id}/override: admin or principal only
"""

from __future__ import annotations

from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.dependencies import get_current_user, get_db, require_module, require_role
from app.modules.puc.schemas.assessment import (
    EligibilityOverrideRequest,
    EligibilitySnapshotResponse,
)
from app.modules.puc.services.eligibility_service import PucEligibilityService

router = APIRouter(prefix="/eligibility", tags=["PUC — Eligibility"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("puc"))
_admin_or_principal = Depends(require_role("admin", "principal"))


def _svc(db: DB) -> PucEligibilityService:
    return PucEligibilityService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


def _actor(cu: CurrentUser) -> UUID:
    return UUID(str(cu["user_id"]))


# ---------------------------------------------------------------------------
# GET /puc/eligibility/student
# ---------------------------------------------------------------------------

@router.get(
    "/student",
    response_model=list[EligibilitySnapshotResponse],
    dependencies=[_module],
    summary="Get eligibility snapshots for a student",
)
async def get_student_eligibility(
    current_user: CurrentUser,
    svc: Annotated[PucEligibilityService, Depends(_svc)],
    student_id: int = Query(...),
    academic_year_id: int = Query(...),
    subject_id: int | None = Query(None),
) -> list[EligibilitySnapshotResponse]:
    return await svc.list_snapshots(
        school_id=_sid(current_user),
        student_id=student_id,
        academic_year_id=academic_year_id,
        subject_id=subject_id,
    )


# ---------------------------------------------------------------------------
# GET /puc/eligibility/defaulters
# ---------------------------------------------------------------------------

@router.get(
    "/defaulters",
    response_model=list[EligibilitySnapshotResponse],
    dependencies=[_module],
    summary="Get defaulters list (ineligible students)",
)
async def get_defaulters(
    current_user: CurrentUser,
    svc: Annotated[PucEligibilityService, Depends(_svc)],
    academic_year_id: int = Query(...),
    subject_id: int | None = Query(None),
) -> list[EligibilitySnapshotResponse]:
    return await svc.get_defaulters(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        subject_id=subject_id,
    )


# ---------------------------------------------------------------------------
# POST /puc/eligibility/compute
# ---------------------------------------------------------------------------

@router.post(
    "/compute",
    response_model=EligibilitySnapshotResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module],
    summary="Compute and snapshot eligibility for a student-subject",
)
async def compute_eligibility(
    current_user: CurrentUser,
    svc: Annotated[PucEligibilityService, Depends(_svc)],
    student_id: int = Query(...),
    subject_id: int = Query(...),
    academic_year_id: int = Query(...),
) -> EligibilitySnapshotResponse:
    try:
        return await svc.compute_eligibility(
            school_id=_sid(current_user),
            student_id=student_id,
            subject_id=subject_id,
            academic_year_id=academic_year_id,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# PATCH /puc/eligibility/{snapshot_id}/override
# ---------------------------------------------------------------------------

@router.patch(
    "/{snapshot_id}/override",
    response_model=EligibilitySnapshotResponse,
    dependencies=[_module, _admin_or_principal],
    summary="Override computed eligibility (admin/principal only)",
    description=(
        "Manually override the computed eligibility for a student-subject snapshot. "
        "The override reason is required. The generated `is_eligible` column "
        "resolves as COALESCE(overridden_eligible, computed_eligible), so the "
        "override takes immediate effect without recomputing attendance. "
        "This does NOT block board exam attempts."
    ),
)
async def override_eligibility(
    snapshot_id: int,
    body: EligibilityOverrideRequest,
    current_user: CurrentUser,
    svc: Annotated[PucEligibilityService, Depends(_svc)],
) -> EligibilitySnapshotResponse:
    try:
        return await svc.override_eligibility(
            school_id=_sid(current_user),
            snapshot_id=snapshot_id,
            overridden_eligible=body.overridden_eligible,
            override_reason=body.override_reason,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e
