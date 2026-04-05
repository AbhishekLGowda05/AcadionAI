"""
Finance Module — Bank Reconciliation Schemas + Router (Gap 17)
==============================================================
Endpoints:
    POST /payments/bulk-reconcile          — Upload bank statement
    GET  /payments/unreconciled            — List pending entries
    POST /payments/reconcile-match         — Confirm a match
    POST /payments/reconcile-ignore        — Ignore an entry
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ResourceNotFoundError
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.dependencies.pagination import get_pagination_params
from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse
from app.modules.finance.services.bank_reconciliation_service import (
    BankReconciliationService,
)


# ── Schemas ───────────────────────────────────────────────────────────────────

class BankCreditEntryInput(BaseSchema):
    """One row from the bank statement CSV/JSON."""
    transaction_date: dt.date
    amount: Decimal = Field(gt=Decimal("0"))
    reference_number: str | None = None
    depositor_name: str | None = None
    narration: str | None = None


class BulkReconcileRequest(BaseSchema):
    """Body for POST /payments/bulk-reconcile"""
    academic_year_id: int
    entries: list[BankCreditEntryInput] = Field(
        ..., min_length=1,
        description="Bank statement entries. Min 1 entry required.",
    )
    filename: str | None = None


class BulkReconcileResponse(BaseSchema):
    upload_id: int
    total_entries: int
    auto_matched: int
    pending_review: int
    ignored: int
    total_amount: Decimal
    status: str


class ReconcileMatchRequest(BaseSchema):
    """Body for POST /payments/reconcile-match"""
    entry_id: int
    student_id: int
    invoice_id: int


class ReconcileMatchResponse(BaseSchema):
    entry_id: int
    payment_id: int
    invoice_id: int
    amount: Decimal


class ReconcileIgnoreRequest(BaseSchema):
    entry_id: int
    reason: str

    @field_validator("reason")
    @classmethod
    def _validate_reason(cls, value: str) -> str:
        if len(value) < 5:
            raise ValueError("min_length")
        if len(value) > 200:
            raise ValueError("max_length")
        return value


class UnreconciledEntryResponse(BaseSchema):
    id: int
    school_id: int
    upload_id: int
    transaction_date: dt.date
    amount: Decimal
    reference_number: str | None = None
    depositor_name: str | None = None
    narration: str | None = None
    match_status: str
    suggest_student_id: int | None = None
    suggest_invoice_id: int | None = None
    match_confidence: int | None = None
    created_at: dt.datetime


# ── Router ────────────────────────────────────────────────────────────────────

router = APIRouter(tags=["Finance — Bank Reconciliation"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]

_module = Depends(require_module("finance"))
_accountant = Depends(require_role(["school_admin", "accountant"]))
_admin = Depends(require_role(["school_admin"]))


def _svc(db: DB) -> BankReconciliationService:
    return BankReconciliationService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


@router.post(
    "/payments/bulk-reconcile",
    response_model=BulkReconcileResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_module, _accountant],
    summary="Upload bank statement entries for auto-matching against outstanding invoices.",
    description=(
        "Accepts a list of bank credit lines (from CSV/JSON). "
        "Auto-matches by UTR number first, then by amount+name similarity. "
        "Returns upload stats. Unmatched entries appear in GET /payments/unreconciled."
    ),
)
async def bulk_reconcile(
    body: BulkReconcileRequest,
    current_user: CurrentUser,
    svc: Annotated[BankReconciliationService, Depends(_svc)],
) -> BulkReconcileResponse:
    try:
        upload = await svc.upload_statement(
            school_id=_sid(current_user),
            academic_year_id=body.academic_year_id,
            entries_data=[e.model_dump() for e in body.entries],
            uploaded_by=str(current_user["user_id"]),
            filename=body.filename,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return BulkReconcileResponse(
        upload_id=upload.id,
        total_entries=upload.total_entries,
        auto_matched=upload.auto_matched,
        pending_review=upload.pending_review,
        ignored=upload.ignored,
        total_amount=upload.total_amount,
        status=upload.status,
    )


@router.get(
    "/payments/unreconciled",
    response_model=PaginatedResponse[UnreconciledEntryResponse],
    dependencies=[_module, _accountant],
    summary="List bank credit entries that have not yet been matched to payments.",
)
async def list_unreconciled(
    current_user: CurrentUser,
    svc: Annotated[BankReconciliationService, Depends(_svc)],
    upload_id: int | None = Query(None),
    pagination: dict = Depends(get_pagination_params),
) -> PaginatedResponse[UnreconciledEntryResponse]:
    entries = await svc.list_unreconciled(
        school_id=_sid(current_user),
        upload_id=upload_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=len(entries),
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[UnreconciledEntryResponse.model_validate(e) for e in entries],
    )


@router.post(
    "/payments/reconcile-match",
    response_model=ReconcileMatchResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _accountant],
    summary="Confirm match: create Payment record and mark entry as reconciled.",
)
async def reconcile_match(
    body: ReconcileMatchRequest,
    current_user: CurrentUser,
    svc: Annotated[BankReconciliationService, Depends(_svc)],
) -> ReconcileMatchResponse:
    try:
        result = await svc.confirm_match(
            entry_id=body.entry_id,
            school_id=_sid(current_user),
            student_id=body.student_id,
            invoice_id=body.invoice_id,
            confirmed_by=str(current_user["user_id"]),
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    return ReconcileMatchResponse(**result)


@router.post(
    "/payments/reconcile-ignore",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[_module, _accountant],
    summary="Mark a bank entry as ignored (duplicate, already recorded, etc.).",
)
async def reconcile_ignore(
    body: ReconcileIgnoreRequest,
    current_user: CurrentUser,
    svc: Annotated[BankReconciliationService, Depends(_svc)],
) -> None:
    try:
        await svc.ignore_entry(
            entry_id=body.entry_id,
            school_id=_sid(current_user),
            reason=body.reason,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
