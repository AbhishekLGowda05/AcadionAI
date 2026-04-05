"""
Finance Module — Sibling Discount Schemas + Router (Gap 13)
===========================================================
Endpoints:
    POST /students/{id}/family-link           — link student to family
    DELETE /students/{id}/family-link         — unlink student from family
    GET  /students/{id}/family-link           — get student's family link
    GET  /family/{family_id}/members          — list all siblings
    POST /sibling-discount-config             — set rank→discount mapping
    GET  /sibling-discount-config             — list all configs for school
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, TypeAlias

from pydantic import Field, field_validator

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceNotFoundError
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.modules.finance.models.sibling_discount import (
    SiblingDiscountConfig,
    StudentFamilyLink,
)
from app.modules.finance.schemas.base import BaseSchema
from app.modules.finance.services.sibling_discount_service import (
    SiblingDiscountService,
)


# ── Schemas ───────────────────────────────────────────────────────────────────

class FamilyLinkRequest(BaseSchema):
    """Body for POST /students/{id}/family-link"""
    family_id: str | None = Field(
        None,
        description=(
            "UUID of an existing family group. "
            "If None, a new family is created for this student."
        ),
    )
    academic_year_id: int = Field(
        ...,
        description="Academic year for sibling discount assignment.",
    )
    family_name: str | None = Field(
        None,
        max_length=100,
        description="Optional label (e.g. 'Sharma Family').",
    )
    auto_assign_discount: bool = Field(
        default=True,
        description=(
            "If True, automatically assign the configured sibling discount "
            "for this student's rank. Requires school_sibling_discount_config."
        ),
    )


class FamilyLinkResponse(BaseSchema):
    """Single family link record."""
    id: int
    school_id: int
    student_id: int
    family_id: str
    sibling_rank: int
    family_name: str | None = None
    is_active: bool
    gets_sibling_discount: bool
    created_at: dt.datetime
    updated_at: dt.datetime


class SiblingDiscountConfigRequest(BaseSchema):
    """Body for POST /sibling-discount-config"""
    sibling_rank: int = Field(
        ...,
        ge=2,
        description="Sibling rank to configure (minimum 2). Rank 1 never gets a discount.",
    )
    discount_id: int = Field(
        ...,
        description="ID of the Discount to auto-assign to students at this rank.",
    )


class SiblingDiscountConfigResponse(BaseSchema):
    """Single sibling discount config record."""
    id: int
    school_id: int
    sibling_rank: int
    discount_id: int
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime


# ── Router ────────────────────────────────────────────────────────────────────

router = APIRouter(tags=["Finance — Sibling Discounts"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]

_module = Depends(require_module("finance"))
_admin = Depends(require_role(["school_admin"]))
_accountant = Depends(require_role(["school_admin", "accountant"]))


def _svc(db: DB) -> SiblingDiscountService:
    return SiblingDiscountService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


@router.post(
    "/students/{student_id}/family-link",
    response_model=FamilyLinkResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary=(
        "Link a student to a family group. "
        "Automatically recomputes sibling ranks and assigns discount."
    ),
)
async def link_student_to_family(
    student_id: int,
    body: FamilyLinkRequest,
    current_user: CurrentUser,
    svc: Annotated[SiblingDiscountService, Depends(_svc)],
) -> FamilyLinkResponse:
    try:
        link = await svc.link_student_to_family(
            school_id=_sid(current_user),
            student_id=student_id,
            family_id=body.family_id,
            academic_year_id=body.academic_year_id,
            family_name=body.family_name,
            created_by=str(current_user["user_id"]),
            auto_assign_discount=body.auto_assign_discount,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    return FamilyLinkResponse(
        id=link.id,
        school_id=link.school_id,
        student_id=link.student_id,
        family_id=str(link.family_id),
        sibling_rank=link.sibling_rank,
        family_name=link.family_name,
        is_active=link.is_active,
        gets_sibling_discount=link.gets_sibling_discount,
        created_at=link.created_at,
        updated_at=link.updated_at,
    )


@router.delete(
    "/students/{student_id}/family-link",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Remove a student from their family group. Recomputes sibling ranks.",
)
async def unlink_student(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[SiblingDiscountService, Depends(_svc)],
) -> None:
    try:
        await svc.unlink_student(
            school_id=_sid(current_user),
            student_id=student_id,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get(
    "/students/{student_id}/family-link",
    response_model=FamilyLinkResponse | None,
    dependencies=[_module, _accountant],
    summary="Get the family link for a student. Returns null if not linked.",
)
async def get_family_link(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[SiblingDiscountService, Depends(_svc)],
) -> FamilyLinkResponse | None:
    link = await svc.get_family_link(student_id, _sid(current_user))
    if link is None:
        return None
    return FamilyLinkResponse(
        id=link.id,
        school_id=link.school_id,
        student_id=link.student_id,
        family_id=str(link.family_id),
        sibling_rank=link.sibling_rank,
        family_name=link.family_name,
        is_active=link.is_active,
        gets_sibling_discount=link.gets_sibling_discount,
        created_at=link.created_at,
        updated_at=link.updated_at,
    )


@router.get(
    "/family/{family_id}/members",
    response_model=list[FamilyLinkResponse],
    dependencies=[_module, _accountant],
    summary="List all active siblings in a family group, ordered by rank.",
)
async def list_family_members(
    family_id: str,
    current_user: CurrentUser,
    svc: Annotated[SiblingDiscountService, Depends(_svc)],
) -> list[FamilyLinkResponse]:
    members = await svc.get_family_members(family_id, _sid(current_user))
    return [
        FamilyLinkResponse(
            id=m.id,
            school_id=m.school_id,
            student_id=m.student_id,
            family_id=str(m.family_id),
            sibling_rank=m.sibling_rank,
            family_name=m.family_name,
            is_active=m.is_active,
            gets_sibling_discount=m.gets_sibling_discount,
            created_at=m.created_at,
            updated_at=m.updated_at,
        )
        for m in members
    ]


@router.post(
    "/sibling-discount-config",
    response_model=SiblingDiscountConfigResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _admin],
    summary=(
        "Set which discount applies to students at a given sibling rank. "
        "Upserts — calling again updates the existing config."
    ),
)
async def upsert_sibling_config(
    body: SiblingDiscountConfigRequest,
    current_user: CurrentUser,
    svc: Annotated[SiblingDiscountService, Depends(_svc)],
) -> SiblingDiscountConfigResponse:
    try:
        config = await svc.upsert_config(
            school_id=_sid(current_user),
            sibling_rank=body.sibling_rank,
            discount_id=body.discount_id,
            created_by=str(current_user["user_id"]),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return SiblingDiscountConfigResponse(
        id=config.id,
        school_id=config.school_id,
        sibling_rank=config.sibling_rank,
        discount_id=config.discount_id,
        is_active=config.is_active,
        created_at=config.created_at,
        updated_at=config.updated_at,
    )


@router.get(
    "/sibling-discount-config",
    response_model=list[SiblingDiscountConfigResponse],
    dependencies=[_module, _accountant],
    summary="List all sibling discount configs for this school.",
)
async def list_sibling_configs(
    current_user: CurrentUser,
    svc: Annotated[SiblingDiscountService, Depends(_svc)],
) -> list[SiblingDiscountConfigResponse]:
    configs = await svc.get_config(_sid(current_user))
    return [
        SiblingDiscountConfigResponse(
            id=c.id,
            school_id=c.school_id,
            sibling_rank=c.sibling_rank,
            discount_id=c.discount_id,
            is_active=c.is_active,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in configs
    ]