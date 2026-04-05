"""
Finance Module — Fee Structure Router (FIXED)
==============================================
Fixes applied:
  - FeeTemplateWithComponentsResponse → FeeTemplateResponse
    (FeeTemplateResponse already carries components: list[FeeTemplateComponentResponse])
  - TemplateComponentReorderRequest doesn't exist in schemas; replaced with
    an inline Pydantic model defined here (router-local, no schema needed)
  - All imports point to per-file schema paths
"""

from __future__ import annotations

from typing import Annotated, TypeAlias

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError
from app.dependencies.pagination import get_pagination_params
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.modules.finance.exceptions import (
    AnnualComponentMissingTermsError,
    ComponentTypeMismatchError,
    NoPolicyForYearError,
    PolicyLockedError,
    TemplateHasIssuedInvoicesError,
)
from app.modules.finance.schemas.base import PaginatedResponse
from app.modules.finance.schemas.fee_structure import (
    ClassFeeAssignmentCreate,
    ClassFeeAssignmentResponse,
    ClassFeeAssignmentUpdate,
    FeeComponentCreate,
    FeeComponentResponse,
    FeeComponentUpdate,
    FeePaymentPolicyCreate,
    FeePaymentPolicyResponse,
    FeePaymentPolicyUpdate,
    FeeTemplateComponentCreate,
    FeeTemplateComponentResponse,
    FeeTemplateComponentUpdate,
    FeeTemplateCreate,
    FeeTemplateResponse,
    FeeTemplateUpdate,
    FeeTermCreate,
    FeeTermResponse,
    FeeTermUpdate,
)
from app.modules.finance.services.fee_structure_service import FeeStructureService

from app.modules.finance.schemas.fee_clone import FeeCloneRequest, FeeCloneResult
from app.modules.finance.services.fee_clone_service import FeeCloneService

router = APIRouter(prefix="/fee-structure", tags=["Finance — Fee Structure"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("finance"))
_admin_or_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


# Router-local schema (no equivalent in schemas file)
class TemplateComponentReorderRequest(BaseModel):
    """Drag-and-drop reorder body — list of line IDs in desired display order."""
    ordered_line_ids: list[int]


def _svc(db: DB) -> FeeStructureService:
    return FeeStructureService(db)

def _clone_svc(db: DB) -> FeeCloneService:
    return FeeCloneService(db)

def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]

def _school_id(current_user: CurrentUser) -> int:
    return current_user["school_id"]


# ===========================================================================
# FeeComponent
# ===========================================================================

@router.get(
    "/fee-components",
    response_model=PaginatedResponse[FeeComponentResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List fee components",
)
async def list_fee_components(
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    is_active: bool | None = Query(None),
    component_type: str | None = Query(None),
    frequency: str | None = Query(None),
) -> PaginatedResponse[FeeComponentResponse]:
    school_id = _school_id(current_user)
    items, total = await svc.list_components(
        school_id,
        is_active=is_active,
        component_type=component_type,
        frequency=frequency,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total, limit=pagination["limit"], offset=pagination["offset"],
        items=[FeeComponentResponse.model_validate(i) for i in items],
    )


@router.post(
    "/fee-components",
    response_model=FeeComponentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Create a fee component",
)
async def create_fee_component(
    body: FeeComponentCreate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeComponentResponse:
    try:
        component = await svc.create_component(_school_id(current_user), body.model_dump())
    except ComponentTypeMismatchError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except AnnualComponentMissingTermsError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return FeeComponentResponse.model_validate(component)


@router.get(
    "/fee-components/{component_id}",
    response_model=FeeComponentResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Get a fee component",
)
async def get_fee_component(
    component_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeComponentResponse:
    try:
        component = await svc.get_component(component_id, _school_id(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return FeeComponentResponse.model_validate(component)


@router.patch(
    "/fee-components/{component_id}",
    response_model=FeeComponentResponse,
    dependencies=[_module, _admin],
    summary="Update a fee component",
)
async def update_fee_component(
    component_id: int,
    body: FeeComponentUpdate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeComponentResponse:
    try:
        component = await svc.update_component(
            component_id, _school_id(current_user), body.model_dump(exclude_unset=True)
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ComponentTypeMismatchError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return FeeComponentResponse.model_validate(component)


@router.delete(
    "/fee-components/{component_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Deactivate a fee component",
)
async def deactivate_fee_component(
    component_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> None:
    try:
        await svc.deactivate_component(component_id, _school_id(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ===========================================================================
# FeeTerm
# ===========================================================================

@router.get(
    "/fee-terms",
    response_model=list[FeeTermResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List fee terms for an academic year",
)
async def list_fee_terms(
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
    academic_year_id: int = Query(...),
    is_active: bool | None = Query(None),
) -> list[FeeTermResponse]:
    terms = await svc.list_terms(
        _school_id(current_user), academic_year_id, is_active=is_active
    )
    return [FeeTermResponse.model_validate(t) for t in terms]


@router.post(
    "/fee-terms",
    response_model=FeeTermResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Create a fee term",
)
async def create_fee_term(
    body: FeeTermCreate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeTermResponse:
    try:
        term = await svc.create_term(_school_id(current_user), body.model_dump())
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return FeeTermResponse.model_validate(term)


@router.get(
    "/fee-terms/{term_id}",
    response_model=FeeTermResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Get a fee term",
)
async def get_fee_term(
    term_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeTermResponse:
    try:
        term = await svc.get_term(term_id, _school_id(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return FeeTermResponse.model_validate(term)


@router.patch(
    "/fee-terms/{term_id}",
    response_model=FeeTermResponse,
    dependencies=[_module, _admin],
    summary="Update a fee term",
)
async def update_fee_term(
    term_id: int,
    body: FeeTermUpdate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeTermResponse:
    try:
        term = await svc.update_term(
            term_id, _school_id(current_user), body.model_dump(exclude_unset=True)
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return FeeTermResponse.model_validate(term)


# ===========================================================================
# FeeTemplate
# ===========================================================================

@router.get(
    "/fee-templates",
    response_model=PaginatedResponse[FeeTemplateResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List fee templates for an academic year",
)
async def list_fee_templates(
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    is_active: bool | None = Query(None),
) -> PaginatedResponse[FeeTemplateResponse]:
    items, total = await svc.list_templates(
        _school_id(current_user), academic_year_id,
        is_active=is_active,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total, limit=pagination["limit"], offset=pagination["offset"],
        items=[FeeTemplateResponse.model_validate(i) for i in items],
    )


@router.post(
    "/fee-templates",
    response_model=FeeTemplateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Create a fee template",
)
async def create_fee_template(
    body: FeeTemplateCreate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeTemplateResponse:
    try:
        template = await svc.create_template(_school_id(current_user), body.model_dump())
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return FeeTemplateResponse.model_validate(template)


@router.get(
    "/fee-templates/{template_id}",
    response_model=FeeTemplateResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Get a fee template with all component lines (components are nested in FeeTemplateResponse)",
)
async def get_fee_template(
    template_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeTemplateResponse:
    # FeeTemplateResponse already has components: list[FeeTemplateComponentResponse]
    # so we just use get_template_with_components and return FeeTemplateResponse
    try:
        template = await svc.get_template_with_components(template_id, _school_id(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return FeeTemplateResponse.model_validate(template)


@router.patch(
    "/fee-templates/{template_id}",
    response_model=FeeTemplateResponse,
    dependencies=[_module, _admin],
    summary="Update a fee template",
)
async def update_fee_template(
    template_id: int,
    body: FeeTemplateUpdate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeTemplateResponse:
    try:
        template = await svc.update_template(
            template_id, _school_id(current_user), body.model_dump(exclude_unset=True)
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return FeeTemplateResponse.model_validate(template)


@router.delete(
    "/fee-templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Deactivate a fee template",
)
async def deactivate_fee_template(
    template_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> None:
    try:
        await svc.soft_delete_template(template_id, _school_id(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ===========================================================================
# FeeTemplateComponent (line items)
# ===========================================================================

@router.post(
    "/fee-templates/{template_id}/components",
    response_model=FeeTemplateComponentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Add a component line to a template",
)
async def add_template_component(
    template_id: int,
    body: FeeTemplateComponentCreate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeTemplateComponentResponse:
    try:
        line = await svc.add_component_to_template(
            template_id, _school_id(current_user), body.model_dump()
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except AnnualComponentMissingTermsError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return FeeTemplateComponentResponse.model_validate(line)


@router.patch(
    "/fee-templates/{template_id}/components/{line_id}",
    response_model=FeeTemplateComponentResponse,
    dependencies=[_module, _admin],
    summary="Update a component line (Rule 1: flags draft invoices if amount changed)",
)
async def update_template_component(
    template_id: int,
    line_id: int,
    body: FeeTemplateComponentUpdate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeeTemplateComponentResponse:
    try:
        line = await svc.update_template_component(
            line_id, template_id, _school_id(current_user),
            body.model_dump(exclude_unset=True),
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return FeeTemplateComponentResponse.model_validate(line)


@router.delete(
    "/fee-templates/{template_id}/components/{line_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Remove a component line from a template",
)
async def remove_template_component(
    template_id: int,
    line_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> None:
    try:
        await svc.remove_component_from_template(line_id, template_id, _school_id(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post(
    "/fee-templates/{template_id}/components/reorder",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Reorder component lines in a template",
)
async def reorder_template_components(
    template_id: int,
    body: TemplateComponentReorderRequest,   # router-local Pydantic model
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> None:
    try:
        await svc.reorder_template_components(
            template_id, _school_id(current_user), body.ordered_line_ids
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ===========================================================================
# ClassFeeAssignment
# ===========================================================================

@router.get(
    "/class-fee-assignments",
    response_model=PaginatedResponse[ClassFeeAssignmentResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List class fee assignments for a school year",
)
async def list_class_fee_assignments(
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
) -> PaginatedResponse[ClassFeeAssignmentResponse]:
    items, total = await svc.list_assignments_for_year(
        _school_id(current_user), academic_year_id,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=total, limit=pagination["limit"], offset=pagination["offset"],
        items=[ClassFeeAssignmentResponse.model_validate(i) for i in items],
    )


@router.post(
    "/class-fee-assignments",
    response_model=ClassFeeAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Assign a fee template to a class+segment (Rule 2: checks issued invoices)",
)
async def create_class_fee_assignment(
    body: ClassFeeAssignmentCreate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> ClassFeeAssignmentResponse:
    try:
        assignment = await svc.create_assignment(_school_id(current_user), body.model_dump())
    except TemplateHasIssuedInvoicesError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return ClassFeeAssignmentResponse.model_validate(assignment)


@router.get(
    "/class-fee-assignments/{assignment_id}",
    response_model=ClassFeeAssignmentResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Get a class fee assignment",
)
async def get_class_fee_assignment(
    assignment_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> ClassFeeAssignmentResponse:
    try:
        assignment = await svc.get_assignment(assignment_id, _school_id(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return ClassFeeAssignmentResponse.model_validate(assignment)


@router.patch(
    "/class-fee-assignments/{assignment_id}",
    response_model=ClassFeeAssignmentResponse,
    dependencies=[_module, _admin],
    summary="Update a class fee assignment",
)
async def update_class_fee_assignment(
    assignment_id: int,
    body: ClassFeeAssignmentUpdate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> ClassFeeAssignmentResponse:
    try:
        assignment = await svc.update_assignment(
            assignment_id, _school_id(current_user), body.model_dump(exclude_unset=True)
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return ClassFeeAssignmentResponse.model_validate(assignment)


@router.delete(
    "/class-fee-assignments/{assignment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _admin],
    summary="Deactivate a class fee assignment",
)
async def deactivate_class_fee_assignment(
    assignment_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> None:
    try:
        await svc.deactivate_assignment(assignment_id, _school_id(current_user))
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ===========================================================================
# FeePaymentPolicy
# ===========================================================================

@router.get(
    "/fee-payment-policies",
    response_model=list[FeePaymentPolicyResponse],
    dependencies=[_module, _admin_or_accountant],
    summary="List payment policies for a school",
)
async def list_fee_payment_policies(
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> list[FeePaymentPolicyResponse]:
    items = await svc.policy_repo.list_policies(_school_id(current_user))
    return [FeePaymentPolicyResponse.model_validate(p) for p in items]


@router.post(
    "/fee-payment-policies",
    response_model=FeePaymentPolicyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _admin],
    summary="Create a fee payment policy for a school+year",
)
async def create_fee_payment_policy(
    body: FeePaymentPolicyCreate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeePaymentPolicyResponse:
    try:
        policy = await svc.create_policy(_school_id(current_user), body.model_dump())
    except DuplicateResourceError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return FeePaymentPolicyResponse.model_validate(policy)


@router.get(
    "/fee-payment-policies/year/{academic_year_id}",
    response_model=FeePaymentPolicyResponse,
    dependencies=[_module, _admin_or_accountant],
    summary="Get the payment policy for a specific academic year",
)
async def get_fee_payment_policy_for_year(
    academic_year_id: int,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeePaymentPolicyResponse:
    try:
        policy = await svc.get_policy_for_year(_school_id(current_user), academic_year_id)
    except NoPolicyForYearError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return FeePaymentPolicyResponse.model_validate(policy)


@router.patch(
    "/fee-payment-policies/{policy_id}",
    response_model=FeePaymentPolicyResponse,
    dependencies=[_module, _admin],
    summary="Update a payment policy (Rule 4: locked once invoices are issued)",
)
async def update_fee_payment_policy(
    policy_id: int,
    body: FeePaymentPolicyUpdate,
    current_user: CurrentUser,
    svc: Annotated[FeeStructureService, Depends(_svc)],
) -> FeePaymentPolicyResponse:
    try:
        policy = await svc.update_policy(
            policy_id, _school_id(current_user), body.model_dump(exclude_unset=True)
        )
    except ResourceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PolicyLockedError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return FeePaymentPolicyResponse.model_validate(policy)

 
@router.post(
    "/clone-year",
    response_model=FeeCloneResult,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _admin],
    summary=(
        "Clone the entire fee structure (templates, components, terms, class assignments) "
        "from one academic year to another with an optional price increase."
    ),
    description=(
        "Admin-only. Copies all active fee templates, their component amounts "
        "(multiplied by price_increase_pct), fee terms (with dates offset to the "
        "new year), and class-to-template assignments. "
        "Fee components are shared across years and are NOT cloned. "
        "FeePaymentPolicy is NOT cloned — create it fresh for the new year. "
        "Existing templates/terms in the target year are skipped (idempotent)."
    ),
)
async def clone_fee_year(
    body: FeeCloneRequest,
    current_user: CurrentUser,
    svc: Annotated[FeeCloneService, Depends(_clone_svc)],
) -> FeeCloneResult:
    try:
        result = await svc.clone_year(
            school_id=_sid(current_user),
            source_year_id=body.source_academic_year_id,
            target_year_id=body.target_academic_year_id,
            price_increase_pct=body.price_increase_pct,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
 
    return result