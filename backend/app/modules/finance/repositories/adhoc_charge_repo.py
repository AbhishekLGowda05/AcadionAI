"""
Finance Module — Ad-Hoc Charge Repository (Gap 7)
===================================================
Data-access for StudentAdhocCharge.

Critical design rule:
    mark_charges_as_billed() MUST be called within the same transaction
    as the invoice INSERT. If the INSERT rolls back (e.g. idempotency
    IntegrityError), the billing marks also roll back — charges are not lost.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import select, update

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models.adhoc_charge import StudentAdhocCharge

logger = get_logger(__name__)


class StudentAdhocChargeRepository(BaseRepository[StudentAdhocCharge]):

    model = StudentAdhocCharge
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def get_unbilled_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        fee_term_id: int,
    ) -> list[StudentAdhocCharge]:
        """
        Return active, unbilled charges for a student to include in invoice.

        Includes charges where:
            fee_term_id = :fee_term_id  (term-specific charge)
            OR fee_term_id IS NULL      (any-term charge)

        Called by InvoiceGenerationService Step 3.5 BEFORE invoice INSERT.
        """
        stmt = (
            select(StudentAdhocCharge)
            .where(
                StudentAdhocCharge.student_id == student_id,
                StudentAdhocCharge.school_id == school_id,
                StudentAdhocCharge.academic_year_id == academic_year_id,
                StudentAdhocCharge.is_active.is_(True),
                StudentAdhocCharge.is_billed.is_(False),
                (
                    (StudentAdhocCharge.fee_term_id == fee_term_id)
                    | (StudentAdhocCharge.fee_term_id.is_(None))
                ),
            )
            .order_by(StudentAdhocCharge.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def mark_charges_as_billed(
        self,
        charge_ids: list[int],
        invoice_id: int,
        school_id: int,
    ) -> None:
        """
        Atomically mark charges as billed in a single UPDATE.
        MUST be called inside the invoice INSERT transaction (before commit).
        Safety WHERE clause: is_billed=FALSE prevents double-marking.
        """
        if not charge_ids:
            return
        stmt = (
            update(StudentAdhocCharge)
            .where(
                StudentAdhocCharge.id.in_(charge_ids),
                StudentAdhocCharge.school_id == school_id,
                StudentAdhocCharge.is_billed.is_(False),
            )
            .values(
                is_billed=True,
                invoice_id=invoice_id,
                billed_at=dt.datetime.now(dt.timezone.utc),
            )
            .execution_options(synchronize_session="fetch")
        )
        await self.session.execute(stmt)
        logger.debug(
            "Marked %d adhoc charges billed for invoice_id=%s",
            len(charge_ids),
            invoice_id,
        )

    async def create_charge(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> StudentAdhocCharge:
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="StudentAdhocCharge",
        )

    async def list_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
        *,
        include_billed: bool = True,
        include_inactive: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> list[StudentAdhocCharge]:
        stmt = (
            select(StudentAdhocCharge)
            .where(
                StudentAdhocCharge.student_id == student_id,
                StudentAdhocCharge.school_id == school_id,
                StudentAdhocCharge.academic_year_id == academic_year_id,
            )
            .order_by(StudentAdhocCharge.created_at.desc())
        )
        if not include_billed:
            stmt = stmt.where(StudentAdhocCharge.is_billed.is_(False))
        if not include_inactive:
            stmt = stmt.where(StudentAdhocCharge.is_active.is_(True))
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> int:
        return await self.count(
            school_id=school_id,
            filters={
                "student_id": student_id,
                "academic_year_id": academic_year_id,
                "is_active": True,
            },
        )

    async def deactivate(
        self,
        charge_id: int,
        school_id: int,
    ) -> StudentAdhocCharge | None:
        """
        Soft-delete. Only allowed if not yet billed.
        Raises ValueError if already billed (use invoice cancellation instead).
        """
        charge = await self.get(charge_id, school_id=school_id)
        if charge is None:
            return None
        if charge.is_billed:
            raise ValueError(
                f"Charge {charge_id} is already billed to invoice "
                f"{charge.invoice_id}. Cannot deactivate a billed charge."
            )
        charge.is_active = False
        await self.session.flush()
        return charge

    async def list_for_school(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        charge_type: str | None = None,
        is_billed: bool | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[StudentAdhocCharge]:
        stmt = (
            select(StudentAdhocCharge)
            .where(
                StudentAdhocCharge.school_id == school_id,
                StudentAdhocCharge.academic_year_id == academic_year_id,
                StudentAdhocCharge.is_active.is_(True),
            )
            .order_by(StudentAdhocCharge.created_at.desc())
        )
        if charge_type is not None:
            stmt = stmt.where(StudentAdhocCharge.charge_type == charge_type)
        if is_billed is not None:
            stmt = stmt.where(StudentAdhocCharge.is_billed.is_(is_billed))
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())