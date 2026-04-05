"""
Finance Module — Invoice Waiver Repository (Gap 10)
====================================================
Data-access layer for InvoiceWaiver.

All writes go through create_waiver().
No update/delete — waivers are immutable once created.
Corrections are made by applying a new waiver with a clear reason.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select

from app.db.base_repository import BaseRepository
from app.modules.finance.models.invoice_waiver import InvoiceWaiver


class InvoiceWaiverRepository(BaseRepository[InvoiceWaiver]):

    model = InvoiceWaiver
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "created_at"
    default_order_desc = True

    async def create_waiver(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> InvoiceWaiver:
        """
        Insert a waiver record.

        Called by FeeWaiverService after invoice has been updated and
        flushed. Runs within the same transaction — if the outer
        transaction rolls back, the waiver record also rolls back.
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="InvoiceWaiver",
        )

    async def list_for_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> list[InvoiceWaiver]:
        """
        All waivers applied to a specific invoice (newest first).
        Used by invoice detail view to show waiver history.
        """
        stmt = (
            select(InvoiceWaiver)
            .where(
                InvoiceWaiver.invoice_id == invoice_id,
                InvoiceWaiver.school_id == school_id,
            )
            .order_by(InvoiceWaiver.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def total_waived_for_invoice(
        self,
        invoice_id: int,
        school_id: int,
    ) -> Decimal:
        """
        Sum of all waivers ever applied to an invoice.
        Used by the waiver service to guard against over-waiving
        (total waived cannot exceed original total_amount).
        """
        from sqlalchemy import func as sa_func

        stmt = (
            select(
                sa_func.coalesce(
                    sa_func.sum(InvoiceWaiver.waiver_amount), 0
                )
            )
            .where(
                InvoiceWaiver.invoice_id == invoice_id,
                InvoiceWaiver.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return Decimal(str(result.scalar_one()))

    async def list_for_school(
        self,
        school_id: int,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[InvoiceWaiver]:
        """
        School-level waiver listing for the waiver report.
        Optionally filtered by academic_year_id via invoice join.
        """
        if academic_year_id is not None:
            from sqlalchemy import text

            result = await self.session.execute(
                text(
                    """
                    SELECT iw.*
                    FROM   invoice_waivers iw
                    JOIN   invoices i ON iw.invoice_id = i.id
                    WHERE  iw.school_id        = :school_id
                      AND  i.academic_year_id  = :year_id
                    ORDER  BY iw.created_at DESC
                    LIMIT  :limit
                    OFFSET :offset
                    """
                ),
                {
                    "school_id": school_id,
                    "year_id": academic_year_id,
                    "limit": limit,
                    "offset": offset,
                },
            )
            # Return as ORM objects via scalars approach or raw dicts
            # Using raw mappings here since we used raw SQL for the join
            rows = result.mappings().all()
            return [InvoiceWaiver(**dict(row)) for row in rows]

        # No year filter — direct query
        stmt = (
            select(InvoiceWaiver)
            .where(InvoiceWaiver.school_id == school_id)
            .order_by(InvoiceWaiver.created_at.desc())
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())