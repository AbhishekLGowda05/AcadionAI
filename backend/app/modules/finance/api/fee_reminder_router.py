"""
Finance Module — Fee Reminder Router (Gap 12)
=============================================
Endpoints:
    POST   /fee-reminders/settings             — Create/update school reminder config
    GET    /fee-reminders/settings             — Get current config
    POST   /fee-reminders/run                  — Manual trigger (admin/testing)
    GET    /reports/reminder-log               — Reminder communication log report
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_role
from app.dependencies.module_guard import require_module
from app.dependencies.pagination import get_pagination_params
from app.modules.finance.schemas.base import PaginatedResponse
from app.modules.finance.schemas.fee_reminder import (
    FeeReminderLogResponse,
    FeeReminderRunResponse,
    FeeReminderSettingsCreate,
    FeeReminderSettingsResponse,
)
from app.modules.finance.services.fee_reminder_cron_service import (
    FeeReminderCronService,
)

router = APIRouter(tags=["Finance — Fee Reminders"])

DB: TypeAlias = Annotated[AsyncSession, Depends(get_db)]
CurrentUser: TypeAlias = Annotated[dict, Depends(get_current_user)]

_module = Depends(require_module("finance"))
_admin = Depends(require_role(["school_admin"]))
_accountant = Depends(require_role(["school_admin", "accountant"]))


def _svc(db: DB) -> FeeReminderCronService:
    return FeeReminderCronService(db)


def _sid(cu: CurrentUser) -> int:
    return cu["school_id"]


# ════════════════════════════════════════════════════════════════════════════
# POST /fee-reminders/settings — Upsert reminder config
# ════════════════════════════════════════════════════════════════════════════

@router.post(
    "/fee-reminders/settings",
    response_model=FeeReminderSettingsResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _admin],
    summary="Create or update fee reminder schedule for this school.",
    description=(
        "Admin-only. One config per school — calling this again updates existing config. "
        "Set is_active=False to pause all reminders without deleting the schedule."
    ),
)
async def upsert_reminder_settings(
    body: FeeReminderSettingsCreate,
    current_user: CurrentUser,
    svc: Annotated[FeeReminderCronService, Depends(_svc)],
) -> FeeReminderSettingsResponse:
    try:
        settings = await svc.upsert_settings(
            school_id=_sid(current_user),
            days_schedule=body.days_schedule,
            channel=body.channel,
            min_balance_threshold=body.min_balance_threshold,
            is_active=body.is_active,
            academic_year_id=body.academic_year_id,
            updated_by=str(current_user["user_id"]),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
    return FeeReminderSettingsResponse.model_validate(settings)


# ════════════════════════════════════════════════════════════════════════════
# GET /fee-reminders/settings — Get current config
# ════════════════════════════════════════════════════════════════════════════

@router.get(
    "/fee-reminders/settings",
    response_model=FeeReminderSettingsResponse | None,
    dependencies=[_module, _accountant],
    summary="Get current fee reminder schedule for this school.",
)
async def get_reminder_settings(
    current_user: CurrentUser,
    svc: Annotated[FeeReminderCronService, Depends(_svc)],
) -> FeeReminderSettingsResponse | None:
    settings = await svc.get_settings(_sid(current_user))
    if settings is None:
        return None
    return FeeReminderSettingsResponse.model_validate(settings)


# ════════════════════════════════════════════════════════════════════════════
# POST /fee-reminders/run — Manual trigger
# ════════════════════════════════════════════════════════════════════════════

@router.post(
    "/fee-reminders/run",
    response_model=FeeReminderRunResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[_module, _admin],
    summary=(
        "Manually trigger the fee reminder job for today. "
        "Idempotent — re-running does not send duplicates."
    ),
)
async def run_fee_reminders(
    current_user: CurrentUser,
    svc: Annotated[FeeReminderCronService, Depends(_svc)],
    academic_year_id: int = Query(..., description="Academic year to process."),
    as_of_date: dt.date | None = Query(
        None,
        description=(
            "Override 'today' for backdated test runs. "
            "Defaults to today if not provided."
        ),
    ),
) -> FeeReminderRunResponse:
    school_id = _sid(current_user)
    as_of = as_of_date or dt.date.today()

    summary = await svc.run_for_school(
        school_id=school_id,
        academic_year_id=academic_year_id,
        as_of_date=as_of,
    )
    return FeeReminderRunResponse(
        school_id=school_id,
        as_of_date=as_of,
        academic_year_id=academic_year_id,
        **summary,
    )


# ════════════════════════════════════════════════════════════════════════════
# GET /reports/reminder-log — Reminder communication log report
# ════════════════════════════════════════════════════════════════════════════

@router.get(
    "/reports/reminder-log",
    response_model=PaginatedResponse[FeeReminderLogResponse],
    dependencies=[_module, _accountant],
    summary=(
        "Report: all fee reminder communications sent. "
        "Filter by date range, status, or student."
    ),
)
async def reminder_log_report(
    current_user: CurrentUser,
    svc: Annotated[FeeReminderCronService, Depends(_svc)],
    date_from: dt.date | None = Query(None),
    date_to: dt.date | None = Query(None),
    status: str | None = Query(
        None,
        description="Filter by status: pending | sent | failed | skipped",
    ),
    student_id: int | None = Query(None),
    pagination: dict = Depends(get_pagination_params),
) -> PaginatedResponse[FeeReminderLogResponse]:
    logs = await svc.list_logs(
        school_id=_sid(current_user),
        date_from=date_from,
        date_to=date_to,
        status=status,
        student_id=student_id,
        offset=pagination["offset"],
        limit=pagination["limit"],
    )
    return PaginatedResponse(
        total=len(logs),
        limit=pagination["limit"],
        offset=pagination["offset"],
        items=[
            FeeReminderLogResponse(
                **{
                    k: v
                    for k, v in log.__dict__.items()
                    if not k.startswith("_")
                },
                trigger_label=log.trigger_label,
            )
            for log in logs
        ],
    )
