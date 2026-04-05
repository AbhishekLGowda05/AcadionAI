"""
Finance Module — Report Router
==================================
All financial report endpoints.

Response contract:
  - export_format='json'  → PaginatedResponse or dict (normal JSON)
  - export_format='xlsx'  → StreamingResponse with Content-Disposition attachment
  - export_format='csv'   → StreamingResponse with Content-Disposition attachment

All list endpoints accept:
  - Relevant filter query params
  - offset / limit for pagination
  - export_format: 'json' | 'xlsx' | 'csv'

Roles:
  - GET reports: school_admin, accountant (read-only)
  - No write endpoints in this router
"""

from __future__ import annotations

from datetime import date as date_type
from decimal import Decimal
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession


import datetime as dt
from app.dependencies.pagination import get_pagination_params
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.modules.finance.services.report_service import ReportService
from app.modules.finance.services.tally_export_service import TallyExportService
from app.modules.finance.services.tally_sync_service import TallySyncService
from app.modules.finance.schemas.base import BaseSchema

from app.modules.finance.services.tally_sync_service import TallySyncService
from app.modules.finance.services.financial_year_service import FinancialYearService

router = APIRouter(prefix="/reports", tags=["Finance — Reports"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]
_module = Depends(require_module("finance"))
_reader = Depends(require_role(["school_admin", "accountant"]))
_accountant = Depends(require_role("school_admin", "accountant"))


def _rsvc(db: DB) -> ReportService:
    return ReportService(db)


def _tsvc(db: DB) -> TallyExportService:
    return TallyExportService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]

def _svc(db: DB) -> TallySyncService:
    return TallySyncService(db)

def _export_response(
    data: bytes, filename: str, media_type: str
) -> StreamingResponse:
    """Wrap bytes in a StreamingResponse with Content-Disposition."""
    return StreamingResponse(
        content=iter([data]),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ===========================================================================
# Fee Collection Report
# ===========================================================================

@router.get(
    "/fee-collection",
    dependencies=[_module, _reader],
    summary="Fee Collection Report — payments collected in a period",
)
async def fee_collection_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
    payment_method: str | None = Query(None),
    component_id: int | None = Query(None),
    class_id: int | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    school_id = _sid(current_user)
    result = await svc.fee_collection_report(
        school_id, academic_year_id,
        date_from=date_from, date_to=date_to,
        payment_method=payment_method,
        component_id=component_id, class_id=class_id,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    if export_format == "xlsx":
        from app.modules.finance.services.tally_export_service import TallyExportService as _TS
        # reuse xlsx builder pattern inline — use openpyxl directly
        xlsx = _rows_to_xlsx(result["rows"])
        return _export_response(xlsx, "fee_collection.xlsx",
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if export_format == "csv":
        csv_bytes = _rows_to_csv(result["rows"])
        return _export_response(csv_bytes, "fee_collection.csv", "text/csv")
    return result


# ===========================================================================
# Outstanding Fees Report
# ===========================================================================

@router.get(
    "/outstanding",
    dependencies=[_module, _reader],
    summary="Outstanding Fees — invoices with balance_due > 0",
)
async def outstanding_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    fee_term_id: int | None = Query(None),
    class_id: int | None = Query(None),
    min_balance: Decimal | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    school_id = _sid(current_user)
    result = await svc.outstanding_report(
        school_id, academic_year_id,
        fee_term_id=fee_term_id, class_id=class_id,
        min_balance=min_balance,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "outstanding_fees")


# ===========================================================================
# Student Fee Summary
# ===========================================================================

@router.get(
    "/student-fee-summary/{student_id}",
    dependencies=[_module, _reader],
    summary="Full-year fee summary for one student",
)
async def student_fee_summary(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    academic_year_id: int = Query(...),
) -> dict:
    return await svc.student_fee_summary(
        _sid(current_user), academic_year_id, student_id
    )


# ===========================================================================
# Fee Receipt Book
# ===========================================================================

@router.get(
    "/receipt-book",
    dependencies=[_module, _reader],
    summary="Fee Receipt Book — sequential cash receipt log",
)
async def fee_receipt_book(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
    receipt_from: str | None = Query(None),
    receipt_to: str | None = Query(None),
    payment_method: str | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.fee_receipt_book(
        _sid(current_user), academic_year_id,
        date_from=date_from, date_to=date_to,
        receipt_from=receipt_from, receipt_to=receipt_to,
        payment_method=payment_method,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "receipt_book")


# ===========================================================================
# Demand Report
# ===========================================================================

@router.get(
    "/demand",
    dependencies=[_module, _reader],
    summary="Demand Report — expected vs received for a fee term",
)
async def demand_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    fee_term_id: int = Query(...),
    class_id: int | None = Query(None),
    component_id: int | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.demand_report(
        _sid(current_user), academic_year_id, fee_term_id,
        class_id=class_id, component_id=component_id,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "demand_report")


# ===========================================================================
# Demand Summary
# ===========================================================================

@router.get(
    "/demand-summary",
    dependencies=[_module, _reader],
    summary="Demand Summary — grade-level rollup",
)
async def demand_summary(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    fee_term_id: int | None = Query(None),
) -> dict:
    return await svc.demand_summary(
        _sid(current_user), academic_year_id,
        fee_term_id=fee_term_id,
        offset=pagination["offset"], limit=pagination["limit"],
    )


# ===========================================================================
# Concession / Discount Report
# ===========================================================================

@router.get(
    "/concessions",
    dependencies=[_module, _reader],
    summary="Concession Report — all discounts given in a year",
)
async def concession_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    student_id: int | None = Query(None),
    component_id: int | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.concession_report(
        _sid(current_user), academic_year_id,
        student_id=student_id, component_id=component_id,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "concessions")


# ===========================================================================
# Refund Report
# ===========================================================================

@router.get(
    "/refunds",
    dependencies=[_module, _reader],
    summary="Refund Report",
)
async def refund_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.refund_report(
        _sid(current_user), academic_year_id,
        date_from=date_from, date_to=date_to,
        status=status_filter,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "refunds")


# ===========================================================================
# Ledger Reports
# ===========================================================================

@router.get(
    "/ledger/student",
    dependencies=[_module, _reader],
    summary="Ledger-wise Student Report — one component, all students",
)
async def ledger_student_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    component_id: int = Query(...),
    student_id: int | None = Query(None),
    fee_term_id: int | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.ledger_student_report(
        _sid(current_user), academic_year_id, component_id,
        student_id=student_id, fee_term_id=fee_term_id,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "ledger_student")


@router.get(
    "/ledger/balance",
    dependencies=[_module, _reader],
    summary="Ledger-wise Balance — students with outstanding for a component",
)
async def ledger_balance_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    component_id: int = Query(...),
    class_id: int | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.ledger_balance_report(
        _sid(current_user), academic_year_id, component_id,
        class_id=class_id,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "ledger_balance")


# ===========================================================================
# Books Reports
# ===========================================================================

@router.get(
    "/cash-book",
    dependencies=[_module, _reader],
    summary="Cash Book — all cash receipts and payments",
)
async def cash_book_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.cash_book_report(
        _sid(current_user), academic_year_id,
        date_from=date_from, date_to=date_to,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "cash_book")


@router.get(
    "/bank",
    dependencies=[_module, _reader],
    summary="Bank Report — NEFT/RTGS/cheque/DD transactions",
)
async def bank_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.bank_report(
        _sid(current_user), academic_year_id,
        date_from=date_from, date_to=date_to,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "bank_report")


@router.get(
    "/upi",
    dependencies=[_module, _reader],
    summary="UPI Transactions Report",
)
async def upi_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.upi_report(
        _sid(current_user), academic_year_id,
        date_from=date_from, date_to=date_to,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "upi_transactions")


@router.get(
    "/day-book",
    dependencies=[_module, _reader],
    summary="Account Day Book — all transactions in date order",
)
async def day_book_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
    voucher_type: str | None = Query(None),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.day_book_report(
        _sid(current_user), academic_year_id,
        date_from=date_from, date_to=date_to,
        voucher_type=voucher_type,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "day_book")


# ===========================================================================
# Financial Statements
# ===========================================================================

@router.get(
    "/income-expenditure",
    dependencies=[_module, _reader],
    summary="Income & Expenditure Statement",
)
async def income_expenditure_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
) -> dict:
    return await svc.income_expenditure_report(
        _sid(current_user), academic_year_id,
        date_from=date_from, date_to=date_to,
    )


# ===========================================================================
# Other Reports
# ===========================================================================

@router.get(
    "/expense-vouchers",
    dependencies=[_module, _reader],
    summary="Expense Voucher Report",
)
async def expense_voucher_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
    category_id: int | None = Query(None),
    payment_method: str | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.expense_voucher_report(
        _sid(current_user), academic_year_id,
        date_from=date_from, date_to=date_to,
        category_id=category_id, payment_method=payment_method,
        status=status_filter,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "expense_vouchers")


@router.get(
    "/late-fees",
    dependencies=[_module, _reader],
    summary="Fine / Late Fee Report",
)
async def late_fee_report(
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    pagination: Annotated[dict, Depends(get_pagination_params)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
    class_id: int | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    export_format: str = Query("json", regex="^(json|xlsx|csv)$"),
) -> dict:
    result = await svc.late_fee_report(
        _sid(current_user), academic_year_id,
        date_from=date_from, date_to=date_to,
        class_id=class_id, status=status_filter,
        offset=pagination["offset"], limit=pagination["limit"],
    )
    return _maybe_export(result, export_format, "late_fees")


@router.get(
    "/fee-details/{student_id}",
    dependencies=[_module, _reader],
    summary="Fee Details — all terms × all components for one student",
)
async def fee_details_report(
    student_id: int,
    current_user: CurrentUser,
    svc: Annotated[ReportService, Depends(_rsvc)],
    academic_year_id: int = Query(...),
) -> dict:
    return await svc.fee_details_report(
        _sid(current_user), academic_year_id, student_id
    )


# ===========================================================================
# Tally Export
# ===========================================================================

@router.get(
    "/tally-export",
    response_model=None,
    dependencies=[_module, _reader],
    summary="Tally Export — xlsx/csv for manual Tally import",
)
async def tally_export(
    current_user: CurrentUser,
    svc: Annotated[TallyExportService, Depends(_tsvc)],
    academic_year_id: int = Query(...),
    date_from: date_type | None = Query(None),
    date_to: date_type | None = Query(None),
    voucher_type: str | None = Query(None, description="receipt | payment | contra | journal"),
    export_format: str = Query("xlsx", regex="^(json|xlsx|csv)$"),
    tally_only_new: bool = Query(
            False,
            description=(
                "If True, only export rows not yet synced to Tally "
                "(tally_sync_batch_id IS NULL). "
                "After export, marks included rows as synced."
            ),
        ),
    track_sync: bool = Query(
            True,
            description=(
                "If True (default), create a TallySyncBatch record and "
                "mark included payments/vouchers as synced after export. "
                "Set False to re-download a previous export without marking."
            ),
        ),
    financial_year: int | None = Query(
        None,
        description=(
            "If provided, filter transactions to only include those in "
            "this financial year (e.g. 2025 = April 2025 to March 2026). "
            "Uses school.financial_year_start_month (default April). "
            "Overrides date_from/date_to if set."
        ),
    ),
    db: DB = Depends(get_db),
) -> dict | StreamingResponse:
    """
    Generates Tally-compatible export.

    - export_format='json'  → JSON rows (preview mode)
    - export_format='xlsx'  → Excel file download
    - export_format='csv'   → CSV file download (UTF-8 with BOM)
    """
    school_id = _sid(current_user)
    today = dt.date.today()

    if financial_year is not None:
        fy_svc = FinancialYearService(db)
        fy_start_month = await fy_svc.get_financial_year_start_month(school_id)
        date_from, date_to = fy_svc.get_financial_year_date_range(
            fy_start_year=financial_year,
            fy_start_month=fy_start_month,
        )
    
    # Resolve fallback date range for sync tracking
    # (TallySyncService needs explicit dates — no open-ended exports)
    effective_date_from = date_from or dt.date(today.year, 4, 1)  # April 1 of current year
    effective_date_to = date_to or today

    result = await svc.generate_tally_export(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
        date_from=date_from,
        date_to=date_to,
        voucher_type=voucher_type,
        export_format=export_format,
    )

    # ── Gap 18: track sync batch ──────────────────────────────────────────
    extra_headers: dict[str, str] = {}
    if track_sync and export_format in ("xlsx", "csv"):
        sync_svc = TallySyncService(db)
        sync_result = await sync_svc.run_export_and_track(
            school_id=school_id,
            academic_year_id=academic_year_id,
            export_from=effective_date_from,
            export_to=effective_date_to,
            export_format=export_format,
            exported_by=str(current_user["user_id"]),
            only_new=tally_only_new,
        )
        extra_headers["X-Tally-Batch-Id"] = str(sync_result["batch_id"])
        extra_headers["X-Tally-Rows-Synced"] = str(sync_result["total_rows"])


    if export_format == "xlsx" and result.get("xlsx_bytes"):
        return _export_response(
            result["xlsx_bytes"],
            result["filename"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    if export_format == "csv" and result.get("csv_bytes"):
        return _export_response(
            result["csv_bytes"],
            result["filename"],
            "text/csv; charset=utf-8",
        )
    
    # ── Build StreamingResponse (existing pattern) ────────────────────────
    if export_format == "json":
        return result  # existing JSON response

    filename = f"tally_export_{today.isoformat()}.{export_format}"
    return StreamingResponse(
        result,
        media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if export_format == "xlsx"
            else "text/csv; charset=utf-8-sig"
        ),
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            **extra_headers,
        },
    )


# ===========================================================================
# Private helpers
# ===========================================================================

def _maybe_export(
    result: dict,
    export_format: str,
    base_filename: str,
) -> dict | StreamingResponse:
    """Route to xlsx/csv export or return dict for JSON."""
    if export_format == "xlsx":
        return _export_response(
            _rows_to_xlsx(result.get("rows", [])),
            f"{base_filename}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    if export_format == "csv":
        return _export_response(
            _rows_to_csv(result.get("rows", [])),
            f"{base_filename}.csv",
            "text/csv; charset=utf-8",
        )
    return result


def _rows_to_xlsx(rows: list[dict]) -> bytes:
    """Generic xlsx builder for any flat list of dicts."""
    try:
        import openpyxl
    except ImportError as e:
        raise RuntimeError("openpyxl not installed") from e

    if not rows:
        wb = openpyxl.Workbook()
        buf = __import__("io").BytesIO()
        wb.save(buf)
        return buf.getvalue()

    import io as _io
    wb = openpyxl.Workbook()
    ws = wb.active
    headers = list(rows[0].keys())
    ws.append(headers)
    for row in rows:
        ws.append([row.get(h, "") for h in headers])
    buf = _io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _rows_to_csv(rows: list[dict]) -> bytes:
    """Generic CSV builder."""
    import csv as _csv
    import io as _io

    if not rows:
        return b"\ufeff"

    buf = _io.StringIO()
    writer = _csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(rows)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


class TallySyncBatchResponse(BaseSchema):
    id: int
    school_id: int
    academic_year_id: int
    export_from: dt.date
    export_to: dt.date
    payment_count: int
    voucher_count: int
    total_rows: int
    export_format: str
    exported_at: dt.datetime
    r2_file_key: str | None = None
 
 
@router.get(
    "/reports/tally-export/batches",
    response_model=list[TallySyncBatchResponse],
    dependencies=[_module, _accountant],
    summary="List previous Tally export batches for this school.",
)
async def list_tally_batches(
    academic_year_id: int | None = Query(None),
    current_user: CurrentUser = Depends(get_current_user),
    svc: Annotated[TallySyncService, Depends(_svc)] = Depends(_svc),
) -> list[TallySyncBatchResponse]:
    batches = await svc.list_batches(
        school_id=_sid(current_user),
        academic_year_id=academic_year_id,
    )
    return [TallySyncBatchResponse.model_validate(b) for b in batches]