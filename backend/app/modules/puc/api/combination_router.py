"""PUC Combination Router — Phase 10.

CRUD endpoints for PUC subject combinations.
All business logic delegated to PucCombinationService.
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
from app.modules.puc.schemas.combination import (
    CombinationCreate,
    CombinationResponse,
    CombinationUpdate,
)
from app.modules.puc.services.combination_service import PucCombinationService

router = APIRouter(prefix="/combinations", tags=["PUC — Combinations"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("puc"))


def _svc(db: DB) -> PucCombinationService:
    return PucCombinationService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


def _actor(cu: CurrentUser) -> UUID:
    return UUID(str(cu["user_id"]))


# ---------------------------------------------------------------------------
# POST /puc/combinations
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=CombinationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module],
    summary="Create a PUC combination",
)
async def create_combination(
    body: CombinationCreate,
    current_user: CurrentUser,
    svc: Annotated[PucCombinationService, Depends(_svc)],
) -> CombinationResponse:
    school_id = _sid(current_user)
    actor_id = _actor(current_user)
    try:
        return await svc.create_combination(
            school_id=school_id,
            payload=body,
            actor_id=actor_id,
        )
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# GET /puc/combinations
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=list[CombinationResponse],
    dependencies=[_module],
    summary="List PUC combinations",
)
async def list_combinations(
    current_user: CurrentUser,
    svc: Annotated[PucCombinationService, Depends(_svc)],
    academic_year_id: int = Query(...),
    stream_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[CombinationResponse]:
    return await svc.list_combinations(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        stream_id=stream_id,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# GET /puc/combinations/{combination_id}
# ---------------------------------------------------------------------------

@router.get(
    "/{combination_id}",
    response_model=CombinationResponse,
    dependencies=[_module],
    summary="Get a PUC combination by ID",
)
async def get_combination(
    combination_id: int,
    current_user: CurrentUser,
    svc: Annotated[PucCombinationService, Depends(_svc)],
) -> CombinationResponse:
    try:
        return await svc.get_combination(
            school_id=_sid(current_user),
            combination_id=combination_id,
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e


# ---------------------------------------------------------------------------
# PATCH /puc/combinations/{combination_id}
# ---------------------------------------------------------------------------

@router.patch(
    "/{combination_id}",
    response_model=CombinationResponse,
    dependencies=[_module],
    summary="Update a PUC combination",
)
async def update_combination(
    combination_id: int,
    body: CombinationUpdate,
    current_user: CurrentUser,
    svc: Annotated[PucCombinationService, Depends(_svc)],
) -> CombinationResponse:
    try:
        return await svc.update_combination(
            school_id=_sid(current_user),
            combination_id=combination_id,
            payload=body,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e


# ---------------------------------------------------------------------------
# DELETE /puc/combinations/{combination_id}
# ---------------------------------------------------------------------------

@router.delete(
    "/{combination_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[_module],
    summary="Soft-delete (deactivate) a PUC combination",
)
async def deactivate_combination(
    combination_id: int,
    current_user: CurrentUser,
    svc: Annotated[PucCombinationService, Depends(_svc)],
) -> None:
    try:
        await svc.deactivate_combination(
            school_id=_sid(current_user),
            combination_id=combination_id,
            actor_id=_actor(current_user),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message) from e
    except InvalidDataError as e:
        raise HTTPException(status_code=422, detail=e.message) from e
