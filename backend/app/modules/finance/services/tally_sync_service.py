"""
Finance Module — Tally Sync Service (Gap 18)
=============================================
Gap 18: Tally Sync Status Tracking

Wraps the existing TallyExportService.
After generating a Tally export, creates a TallySyncBatch and
marks all included payments/vouchers with tally_sync_batch_id.

The key addition to the existing tally export endpoint:
    tally_only_new=True  → only export unsynced rows
    After export:        → create batch + UPDATE payments/vouchers

All existing TallyExportService functionality is unchanged.
This service orchestrates the before/after bookkeeping.

Invariants:
    - school_id from JWT
    - Batch is created BEFORE marking rows (failure = rows stay NULL = safe re-run)
    - Records never hard-deleted
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import text

from app.core.logging import get_logger
from app.modules.finance.models.tally_sync import TallySyncBatch

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class TallySyncService:
    """
    Manages Tally export batch creation and synced-row tracking.
    Owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session

    async def create_batch(
        self,
        school_id: int,
        academic_year_id: int,
        export_from: dt.date,
        export_to: dt.date,
        export_format: str,
        exported_by: str,
    ) -> TallySyncBatch:
        """
        Create a new TallySyncBatch record.
        Called BEFORE marking rows as synced.
        If marking fails, rows remain NULL (safe to re-export).
        """
        batch = TallySyncBatch(
            school_id=school_id,
            academic_year_id=academic_year_id,
            export_from=export_from,
            export_to=export_to,
            export_format=export_format,
            exported_by=exported_by,
        )
        self.session.add(batch)
        await self.session.flush()
        return batch

    async def mark_payments_synced(
        self,
        school_id: int,
        batch_id: int,
        export_from: dt.date,
        export_to: dt.date,
        academic_year_id: int,
        only_new: bool = True,
    ) -> int:
        """
        Mark payments included in this batch as synced.

        If only_new=True: only marks rows where tally_sync_batch_id IS NULL.
        If only_new=False: marks ALL matching payments (re-export scenario).

        Returns count of rows marked.
        """
        where_sync = "AND p.tally_sync_batch_id IS NULL" if only_new else ""
        result = await self.session.execute(
            text(
                f"""
                UPDATE payments p
                SET    tally_sync_batch_id = :batch_id
                WHERE  p.school_id        = :school_id
                  AND  p.academic_year_id = :year_id
                  AND  p.payment_date     BETWEEN :date_from AND :date_to
                  AND  p.is_voided        = FALSE
                  AND  p.status           = 'completed'
                  {where_sync}
                """
            ),
            {
                "batch_id": batch_id,
                "school_id": school_id,
                "year_id": academic_year_id,
                "date_from": export_from,
                "date_to": export_to,
            },
        )
        count = result.rowcount
        logger.debug("Marked %d payments synced for batch %d", count, batch_id)
        return count

    async def mark_vouchers_synced(
        self,
        school_id: int,
        batch_id: int,
        export_from: dt.date,
        export_to: dt.date,
        academic_year_id: int,
        only_new: bool = True,
    ) -> int:
        """Mark expense_vouchers included in this batch as synced."""
        where_sync = "AND ev.tally_sync_batch_id IS NULL" if only_new else ""
        result = await self.session.execute(
            text(
                f"""
                UPDATE expense_vouchers ev
                SET    tally_sync_batch_id = :batch_id
                WHERE  ev.school_id        = :school_id
                  AND  ev.academic_year_id = :year_id
                  AND  ev.status           = 'approved'
                  AND  ev.created_at::date BETWEEN :date_from AND :date_to
                  {where_sync}
                """
            ),
            {
                "batch_id": batch_id,
                "school_id": school_id,
                "year_id": academic_year_id,
                "date_from": export_from,
                "date_to": export_to,
            },
        )
        count = result.rowcount
        logger.debug("Marked %d vouchers synced for batch %d", count, batch_id)
        return count

    async def finalize_batch(
        self,
        batch: TallySyncBatch,
        payment_count: int,
        voucher_count: int,
        r2_file_key: str | None,
    ) -> None:
        """Update batch stats after rows are marked."""
        batch.payment_count = payment_count
        batch.voucher_count = voucher_count
        batch.total_rows = payment_count + voucher_count
        batch.r2_file_key = r2_file_key
        await self.session.flush()
        await self.session.commit()

    async def run_export_and_track(
        self,
        school_id: int,
        academic_year_id: int,
        export_from: dt.date,
        export_to: dt.date,
        export_format: str,
        exported_by: str,
        only_new: bool = True,
    ) -> dict:
        """
        Complete export-and-track sequence:
        1. Create batch record BEFORE marking any payment/voucher rows
        2. Mark payments as synced
        3. Mark vouchers as synced
        4. Finalize batch stats

        Returns batch summary dict.
        The actual file generation is handled by TallyExportService
        (caller should generate the file then call this).
        """
        if export_from > export_to:
            raise ValueError("export_from must be <= export_to")

        batch = await self.create_batch(
            school_id=school_id,
            academic_year_id=academic_year_id,
            export_from=export_from,
            export_to=export_to,
            export_format=export_format,
            exported_by=exported_by,
        )

        payment_count = await self.mark_payments_synced(
            school_id=school_id,
            batch_id=batch.id,
            export_from=export_from,
            export_to=export_to,
            academic_year_id=academic_year_id,
            only_new=only_new,
        )
        voucher_count = await self.mark_vouchers_synced(
            school_id=school_id,
            batch_id=batch.id,
            export_from=export_from,
            export_to=export_to,
            academic_year_id=academic_year_id,
            only_new=only_new,
        )

        await self.finalize_batch(
            batch=batch,
            payment_count=payment_count,
            voucher_count=voucher_count,
            r2_file_key=None,
        )

        return {
            "batch_id": batch.id,
            "payment_count": payment_count,
            "voucher_count": voucher_count,
            "total_rows": payment_count + voucher_count,
            "export_from": export_from,
            "export_to": export_to,
        }

    async def list_batches(
        self,
        school_id: int,
        academic_year_id: int | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[TallySyncBatch]:
        """List previous export batches for a school."""
        from sqlalchemy import select
        stmt = (
            select(TallySyncBatch)
            .where(TallySyncBatch.school_id == school_id)
            .order_by(TallySyncBatch.exported_at.desc())
        )
        if academic_year_id:
            stmt = stmt.where(TallySyncBatch.academic_year_id == academic_year_id)
        stmt = stmt.limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
