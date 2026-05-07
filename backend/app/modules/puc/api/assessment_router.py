"""PUC Internal Assessment (IA) Router — Phase 10.

IA config management and IA marks recording/retrieval.
All business logic delegated to PucIaConfigService and PucIaComputationService.
"""

from __future__ import annotations

from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.dependencies import get_current_user, get_db, require_module
from app.modules.puc.schemas.assessment import (
    IaConfigCreate,
    IaConfigResponse,
    InternalAssessmentCreate,
    InternalAssessmentResponse,
)
from app.modules.puc.services.ia_service import (
    PucIaComputationService,
    PucIaConfigService,
)

router = APIRouter(prefix="/ia", tags=["PUC — Internal Assessment"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("puc"))


def _config_svc(db: DB) -> PucIaConfigService:
    return PucIaConfigService(db)


def _computation_svc(db: DB) -> PucIaComputationService:
    return PucIaComputationService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


def _actor(cu: CurrentUser) -> UUID:
    return UUID(str(cu["user_id"]))


# ===========================================================================
# IA Configuration
# ===========================================================================

# ---------------------------------------------------------------------------
# POST /puc/ia/config
# ---------------------------------------------------------------------------

@router.post(
    "/config",
    response_model=IaConfigResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module],
    summary="Create an IA configuration component",
)
async def create_ia_config(
    body: IaConfigCreate,
    current_user: CurrentUser,
    svc: Annotated[PucIaConfigService, Depends(_config_svc)],
) -> IaConfigResponse:
    try:
        return await svc.create_config(
            school_id=_sid(current_user),
            payload=body,
            actor_id=_actor(current_user),
        )
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# GET /puc/ia/config
# ---------------------------------------------------------------------------

@router.get(
    "/config",
    response_model=list[IaConfigResponse],
    dependencies=[_module],
    summary="List IA configurations",
)
async def list_ia_configs(
    current_user: CurrentUser,
    svc: Annotated[PucIaConfigService, Depends(_config_svc)],
    academic_year_id: int = Query(...),
    subject_id: int | None = Query(None),
    include_global: bool = Query(True),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[IaConfigResponse]:
    return await svc.list_configs(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        subject_id=subject_id,
        include_global=include_global,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# DELETE /puc/ia/config/{config_id}
# ---------------------------------------------------------------------------

@router.delete(
    "/config/{config_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[_module],
    summary="Delete an IA configuration component",
)
async def delete_ia_config(
    config_id: int,
    current_user: CurrentUser,
    svc: Annotated[PucIaConfigService, Depends(_config_svc)],
) -> None:
    try:
        await svc.delete_config(
            school_id=_sid(current_user),
            config_id=config_id,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ===========================================================================
# IA Marks
# ===========================================================================

# ---------------------------------------------------------------------------
# POST /puc/ia/marks
# ---------------------------------------------------------------------------

@router.post(
    "/marks",
    response_model=InternalAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module],
    summary="Record or update an IA mark",
)
async def record_ia_marks(
    body: InternalAssessmentCreate,
    current_user: CurrentUser,
    svc: Annotated[PucIaComputationService, Depends(_computation_svc)],
) -> InternalAssessmentResponse:
    try:
        return await svc.record_assessment(
            school_id=_sid(current_user),
            payload=body,
            actor_id=_actor(current_user),
        )
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e


# ---------------------------------------------------------------------------
# GET /puc/ia/student
# ---------------------------------------------------------------------------

@router.get(
    "/student",
    response_model=list[InternalAssessmentResponse],
    dependencies=[_module],
    summary="Get IA summary for a student-subject",
)
async def get_student_ia(
    current_user: CurrentUser,
    svc: Annotated[PucIaComputationService, Depends(_computation_svc)],
    student_id: int = Query(...),
    subject_id: int = Query(...),
    academic_year_id: int = Query(...),
) -> list[InternalAssessmentResponse]:
    return await svc.get_student_ia(
        school_id=_sid(current_user),
        student_id=student_id,
        subject_id=subject_id,
        academic_year_id=academic_year_id,
    )
