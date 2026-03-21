"""
Finance Module — Voucher Repositories

Repositories:
  ExpenseCategoryRepository       — expense_categories
  VoucherNumberSequenceRepository — voucher_number_sequences
  ExpenseVoucherRepository        — expense_vouchers

Daily expense voucher workflow (handoff Section 4):
  1. Accountant creates voucher → status='pending'
  2. System pushes FCM notification to Principal
  3. Principal approves or rejects (async — can happen after funds disbursed)
  4. On approval: approved_by, approved_at set

The approval is for audit trail and compliance only, NOT for fund control.
The accountant can disburse before principal approval — this is the
reality of Indian school finance operations.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select, text

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models.voucher import (
    ExpenseCategory,
    ExpenseVoucher,
    VoucherNumberSequence,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


# ===========================================================================
# 1. ExpenseCategoryRepository
# ===========================================================================

class ExpenseCategoryRepository(BaseRepository[ExpenseCategory]):
    """
    Data-access layer for :class:`ExpenseCategory`.

    Master list of expense categories per school
    (Transport, Hospitality, Admin, Maintenance, etc.).
    """

    model = ExpenseCategory
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "name"
    default_order_desc = False

    async def get_category(
        self,
        category_id: int,
        school_id: int,
    ) -> ExpenseCategory | None:
        """Get an expense category by ID within a school."""
        return await self.get(category_id, school_id=school_id)

    async def list_categories(
        self,
        school_id: int,
        *,
        is_active: bool | None = True,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ExpenseCategory]:
        """List expense categories for a school."""
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)

        if is_active is not None:
            stmt = stmt.where(ExpenseCategory.is_active == is_active)

        stmt = stmt.order_by(ExpenseCategory.name.asc())
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_category(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> ExpenseCategory:
        """
        Create an expense category.

        Raises:
            DuplicateResourceError: If a category with the same name
                already exists in this school.
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="ExpenseCategory",
            conflicting_field="name",
        )

    async def update_category(
        self,
        category_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> ExpenseCategory | None:
        """Update an expense category."""
        return await self.update(category_id, updates, school_id=school_id)

    async def soft_delete_category(
        self,
        category_id: int,
        school_id: int,
    ) -> bool:
        """Deactivate a category — never hard-delete."""
        instance = await self.get(category_id, school_id=school_id)
        if instance is None:
            return False
        instance.is_active = False
        await self.session.flush()
        return True

    async def exists_category(
        self,
        category_id: int,
        school_id: int,
    ) -> bool:
        """Check existence of a category within a school."""
        return await self.exists(category_id, school_id=school_id)


# ===========================================================================
# 2. VoucherNumberSequenceRepository
# ===========================================================================

class VoucherNumberSequenceRepository(BaseRepository[VoucherNumberSequence]):
    """
    Data-access layer for :class:`VoucherNumberSequence`.

    Wraps the generate_voucher_number() PostgreSQL function.
    Uses the same pattern as InvoiceNumberSequenceRepository.

    Format: {prefix}/{year_label}/{padded_seq}
    Example: EXP/2025-26/000017
    """

    model = VoucherNumberSequence
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def next_voucher_number(
        self,
        school_id: int,
        academic_year_id: int,
        prefix: str = "EXP",
    ) -> str:
        """
        Call the generate_voucher_number() DB function to atomically
        reserve the next expense voucher number.

        The function signature on production:
          SELECT generate_voucher_number(:school_id, :academic_year_id, :prefix)
          Returns: "EXP/2025-26/000017"

        MUST be called within the same transaction as the ExpenseVoucher INSERT.
        """
        stmt = text(
            "SELECT generate_voucher_number(:school_id, :academic_year_id, :prefix)"
        )
        result = await self.session.execute(
            stmt,
            {
                "school_id": school_id,
                "academic_year_id": academic_year_id,
                "prefix": prefix,
            },
        )
        voucher_number: str = result.scalar_one()
        return voucher_number

    async def get_sequence(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> VoucherNumberSequence | None:
        """Peek at the current sequence without incrementing."""
        stmt = (
            select(VoucherNumberSequence)
            .where(
                VoucherNumberSequence.school_id == school_id,
                VoucherNumberSequence.academic_year_id == academic_year_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()


# ===========================================================================
# 3. ExpenseVoucherRepository
# ===========================================================================

class ExpenseVoucherRepository(BaseRepository[ExpenseVoucher]):
    """
    Data-access layer for :class:`ExpenseVoucher`.

    Daily expense vouchers for school operating expenses.
    The Tally voucher_type mapping is resolved via tally_ledger_mappings
    at export time — not stored here.
    """

    model = ExpenseVoucher
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "payment_date"
    default_order_desc = True

    async def get_voucher(
        self,
        voucher_id: int,
        school_id: int,
    ) -> ExpenseVoucher | None:
        """Get an expense voucher by ID within a school."""
        return await self.get(voucher_id, school_id=school_id)

    async def get_by_voucher_number(
        self,
        voucher_number: str,
        school_id: int,
    ) -> ExpenseVoucher | None:
        """
        Look up a voucher by its human-readable number (EXP/2025-26/000017).
        Used for receipt printing and Tally export.
        """
        stmt = (
            select(ExpenseVoucher)
            .where(
                ExpenseVoucher.voucher_number == voucher_number,
                ExpenseVoucher.school_id == school_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_vouchers(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        status: str | None = None,
        category_id: int | None = None,
        created_by: str | None = None,
        date_from: Any | None = None,
        date_to: Any | None = None,
        is_tally_reportable: bool | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[ExpenseVoucher]:
        """
        List expense vouchers with ad-hoc filters.
        Used by the expense voucher report (one of the 20+ reports in the
        report catalogue — see handoff Section 15).
        """
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)

        if academic_year_id is not None:
            stmt = stmt.where(
                ExpenseVoucher.academic_year_id == academic_year_id
            )
        if status is not None:
            stmt = stmt.where(ExpenseVoucher.status == status)
        if category_id is not None:
            stmt = stmt.where(ExpenseVoucher.category_id == category_id)
        if created_by is not None:
            stmt = stmt.where(ExpenseVoucher.created_by == created_by)
        if date_from is not None:
            stmt = stmt.where(ExpenseVoucher.payment_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(ExpenseVoucher.payment_date <= date_to)
        if is_tally_reportable is not None:
            stmt = stmt.where(
                ExpenseVoucher.is_tally_reportable == is_tally_reportable
            )

        stmt = stmt.order_by(ExpenseVoucher.payment_date.desc(), ExpenseVoucher.id.desc())
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_pending_for_principal(
        self,
        school_id: int,
        *,
        academic_year_id: int | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[ExpenseVoucher]:
        """
        Return all pending vouchers awaiting principal approval.
        Used by the principal's notification screen and approval queue.
        Ordered oldest first — approve in the order they were created.
        """
        stmt = (
            self._base_query()
            .where(
                ExpenseVoucher.school_id == school_id,
                ExpenseVoucher.status == "pending",
            )
            .order_by(ExpenseVoucher.created_at.asc())
        )
        if academic_year_id is not None:
            stmt = stmt.where(
                ExpenseVoucher.academic_year_id == academic_year_id
            )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_voucher(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> ExpenseVoucher:
        """
        Create an expense voucher with status='pending'.
        The voucher_number must be set by the caller using
        VoucherNumberSequenceRepository.next_voucher_number() within
        the same transaction.

        Raises:
            DuplicateResourceError: UNIQUE(school_id, voucher_number).
        """
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="ExpenseVoucher",
            conflicting_field="voucher_number",
        )

    async def approve_voucher(
        self,
        voucher_id: int,
        school_id: int,
        approved_by: str,
        approval_notes: str | None = None,
    ) -> ExpenseVoucher | None:
        """
        Mark a voucher as approved by the principal.
        Sets status='approved', approved_by, and approved_at=now().
        """
        instance = await self.get(voucher_id, school_id=school_id)
        if instance is None:
            return None
        instance.status = "approved"
        instance.approved_by = approved_by
        instance.approved_at = func.now()
        if approval_notes:
            instance.approval_notes = approval_notes
        await self.session.flush()
        return instance

    async def reject_voucher(
        self,
        voucher_id: int,
        school_id: int,
        rejected_by: str,
        rejection_notes: str,
    ) -> ExpenseVoucher | None:
        """
        Mark a voucher as rejected.
        The funds have likely already been disbursed — the accountant
        must reconcile manually. The rejection is for audit trail only.
        """
        instance = await self.get(voucher_id, school_id=school_id)
        if instance is None:
            return None
        instance.status = "rejected"
        instance.approved_by = rejected_by
        instance.approved_at = func.now()
        instance.approval_notes = rejection_notes
        await self.session.flush()
        return instance

    async def update_receipt_key(
        self,
        voucher_id: int,
        school_id: int,
        r2_key: str,
    ) -> None:
        """
        Store the R2 object key for the uploaded receipt scan.
        Called by VoucherService after the accountant uploads a receipt image.
        R2 key format: voucher_receipts/{school_id}/{year}/{voucher_id}_{ts}.jpg
        """
        from sqlalchemy import update as sa_update

        stmt = (
            sa_update(ExpenseVoucher)
            .where(
                ExpenseVoucher.id == voucher_id,
                ExpenseVoucher.school_id == school_id,
            )
            .values(receipt_r2_key=r2_key)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def sum_by_category(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        status: str | None = "approved",
        date_from: Any | None = None,
        date_to: Any | None = None,
    ) -> list[dict[str, Any]]:
        """
        Return [{category_id, category_name, total_amount}] breakdown.
        Used by the Income & Expenditure statement and expense summary report.
        """
        stmt = (
            select(
                ExpenseVoucher.category_id,
                ExpenseCategory.name.label("category_name"),
                func.sum(ExpenseVoucher.amount).label("total_amount"),
                func.count(ExpenseVoucher.id).label("count"),
            )
            .join(
                ExpenseCategory,
                ExpenseVoucher.category_id == ExpenseCategory.id,
            )
            .where(
                ExpenseVoucher.school_id == school_id,
                ExpenseVoucher.academic_year_id == academic_year_id,
            )
            .group_by(ExpenseVoucher.category_id, ExpenseCategory.name)
            .order_by(func.sum(ExpenseVoucher.amount).desc())
        )
        if status is not None:
            stmt = stmt.where(ExpenseVoucher.status == status)
        if date_from is not None:
            stmt = stmt.where(ExpenseVoucher.payment_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(ExpenseVoucher.payment_date <= date_to)

        result = await self.session.execute(stmt)
        rows = result.all()
        return [
            {
                "category_id": row.category_id,
                "category_name": row.category_name,
                "total_amount": Decimal(str(row.total_amount)),
                "count": row.count,
            }
            for row in rows
        ]

    async def count_pending(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> int:
        """
        Count pending vouchers awaiting principal approval.
        Used by dashboard KPI badge.
        """
        stmt = (
            select(func.count())
            .select_from(ExpenseVoucher)
            .where(
                ExpenseVoucher.school_id == school_id,
                ExpenseVoucher.academic_year_id == academic_year_id,
                ExpenseVoucher.status == "pending",
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()