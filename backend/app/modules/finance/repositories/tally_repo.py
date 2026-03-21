"""
Finance Module — Tally Export Repository

Repository:
  TallyLedgerMappingRepository — tally_ledger_mappings

This repository also provides the primary query method used by
TallyExportService to read from the v_invoice_component_breakdown view
for Phase 1 Excel/CSV export.

Tally ledger resolution order (handoff Section 8):
  1. school_id + component_id + voucher_type  (most specific)
  2. school_id + component_id=NULL + voucher_type  (school default)
  3. Raise TallyMappingMissingError

Components with is_tally_reportable=False are excluded from exports.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import func, or_, select, text

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models.tally import TallyLedgerMapping

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class TallyLedgerMappingRepository(BaseRepository[TallyLedgerMapping]):
    """
    Data-access layer for :class:`TallyLedgerMapping`.

    Maps fee components and voucher types to Tally ledger names.
    Used by TallyExportService to populate the 'Ledger Name' column
    in the Excel/CSV export so the accountant's Tally import maps
    to the correct heads of account without manual editing.

    Examples:
      component='Tuition Fee' + voucher_type='receipt' → 'Tuition Fee Income'
      component='Transport Fee' + voucher_type='receipt' → 'Transport Income'
      component=NULL (school default) + voucher_type='payment' → 'General Expenses'
    """

    model = TallyLedgerMapping
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def get_mapping(
        self,
        mapping_id: int,
        school_id: int,
    ) -> TallyLedgerMapping | None:
        """Get a Tally ledger mapping by ID within a school."""
        return await self.get(mapping_id, school_id=school_id)

    async def resolve_ledger(
        self,
        school_id: int,
        voucher_type: str,
        component_id: int | None = None,
    ) -> TallyLedgerMapping | None:
        """
        Resolve the Tally ledger mapping for a given school + voucher_type,
        with optional component-specific override.

        Resolution order (handoff Section 8):
          1. school_id + component_id + voucher_type  (most specific)
          2. school_id + component_id=NULL + voucher_type  (school default)

        If neither is found, TallyExportService raises TallyMappingMissingError.

        Args:
            school_id: Tenant isolation key.
            voucher_type: 'receipt', 'payment', 'contra', or 'journal'.
            component_id: The fee component ID (None for non-component rows
                like expense voucher payments).

        Returns:
            The most specific active mapping, or None if unmapped.
        """
        # Try component-specific first
        if component_id is not None:
            stmt = (
                select(TallyLedgerMapping)
                .where(
                    TallyLedgerMapping.school_id == school_id,
                    TallyLedgerMapping.voucher_type == voucher_type,
                    TallyLedgerMapping.component_id == component_id,
                    TallyLedgerMapping.is_active.is_(True),
                )
                .limit(1)
            )
            result = await self.session.execute(stmt)
            specific = result.scalar_one_or_none()
            if specific is not None:
                return specific

        # Fall back to school-level default (component_id=NULL)
        stmt = (
            select(TallyLedgerMapping)
            .where(
                TallyLedgerMapping.school_id == school_id,
                TallyLedgerMapping.voucher_type == voucher_type,
                TallyLedgerMapping.component_id.is_(None),
                TallyLedgerMapping.is_active.is_(True),
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_mappings(
        self,
        school_id: int,
        *,
        voucher_type: str | None = None,
        is_active: bool | None = True,
        offset: int = 0,
        limit: int = 100,
    ) -> list[TallyLedgerMapping]:
        """
        List all Tally ledger mappings for a school.
        Used by the Tally configuration screen where accountants set up
        their ledger names.
        """
        stmt = self._base_query()
        stmt = self._apply_school_filter(stmt, school_id)

        if voucher_type is not None:
            stmt = stmt.where(
                TallyLedgerMapping.voucher_type == voucher_type
            )
        if is_active is not None:
            stmt = stmt.where(TallyLedgerMapping.is_active == is_active)

        stmt = stmt.order_by(
            TallyLedgerMapping.voucher_type.asc(),
            TallyLedgerMapping.component_id.asc().nulls_last(),
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_mapping(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> TallyLedgerMapping:
        """Create a Tally ledger mapping."""
        return await self.create(
            {**data, "school_id": school_id},
            resource_type="TallyLedgerMapping",
        )

    async def update_mapping(
        self,
        mapping_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> TallyLedgerMapping | None:
        """Update a Tally ledger mapping (e.g., change the ledger name)."""
        return await self.update(mapping_id, updates, school_id=school_id)

    async def deactivate_mapping(
        self,
        mapping_id: int,
        school_id: int,
    ) -> bool:
        """Deactivate a Tally mapping — never hard-delete."""
        instance = await self.get(mapping_id, school_id=school_id)
        if instance is None:
            return False
        instance.is_active = False
        await self.session.flush()
        return True

    async def bulk_upsert_mappings(
        self,
        school_id: int,
        mappings: list[dict[str, Any]],
    ) -> list[TallyLedgerMapping]:
        """
        Create or update multiple Tally ledger mappings at once.
        Used when a school bulk-imports their Tally chart of accounts
        via a CSV template.
        """
        results = []
        for mapping_data in mappings:
            mapping_data["school_id"] = school_id
            # Check if a mapping for this component+voucher_type already exists
            existing_stmt = (
                select(TallyLedgerMapping)
                .where(
                    TallyLedgerMapping.school_id == school_id,
                    TallyLedgerMapping.voucher_type == mapping_data.get("voucher_type"),
                    (
                        TallyLedgerMapping.component_id == mapping_data.get("component_id")
                        if mapping_data.get("component_id") is not None
                        else TallyLedgerMapping.component_id.is_(None)
                    ),
                )
            )
            result = await self.session.execute(existing_stmt)
            existing = result.scalar_one_or_none()

            if existing is not None:
                existing.tally_ledger = mapping_data.get(
                    "tally_ledger", existing.tally_ledger
                )
                existing.tally_group = mapping_data.get(
                    "tally_group", existing.tally_group
                )
                existing.is_active = mapping_data.get("is_active", True)
                await self.session.flush()
                results.append(existing)
            else:
                new_mapping = await self.create_mapping(school_id, mapping_data)
                results.append(new_mapping)

        return results

    async def get_breakdown_for_export(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        fee_term_id: int | None = None,
        date_from: Any | None = None,
        date_to: Any | None = None,
        include_only_tally_reportable: bool = True,
        offset: int = 0,
        limit: int = 1000,
    ) -> list[Any]:
        """
        Fetch invoice component breakdown rows from the
        v_invoice_component_breakdown DB view, joined with
        tally_ledger_mappings to get the Tally ledger name.

        This is the primary query for Phase 1 Tally Export (Excel/CSV).
        The view already flattens invoice items with component metadata.
        We join tally_ledger_mappings here to resolve the ledger column.

        Tally ledger resolution follows the two-step priority order:
          1. school_id + component_id + voucher_type='receipt'
          2. school_id + component_id=NULL + voucher_type='receipt'

        Components with is_tally_reportable=False are excluded by default.

        Returns rows as mappings with columns matching TallyExportRow schema:
          invoice_number, invoice_date, student_name, class_name,
          component_name, base_amount, gst_amount, net_amount,
          tally_ledger, tally_group, payment_date, payment_channel,
          receipt_number

        Args:
            include_only_tally_reportable: If True, excludes components
                where is_tally_reportable=False (e.g., books/uniform
                sold off-the-books).
        """
        tally_filter = (
            "AND fc.is_tally_reportable = TRUE"
            if include_only_tally_reportable
            else ""
        )
        term_filter = (
            "AND v.fee_term_id = :fee_term_id" if fee_term_id is not None else ""
        )
        date_from_filter = (
            "AND i.created_at >= :date_from" if date_from is not None else ""
        )
        date_to_filter = (
            "AND i.created_at <= :date_to" if date_to is not None else ""
        )

        stmt = text(
            f"""
            SELECT
                v.invoice_number,
                v.invoice_date,
                v.student_name,
                v.class_name,
                v.component_name,
                v.component_id,
                v.base_amount,
                v.gst_amount,
                v.gst_rate,
                v.net_amount,
                COALESCE(tlm_specific.tally_ledger, tlm_default.tally_ledger)
                    AS tally_ledger,
                COALESCE(tlm_specific.tally_group, tlm_default.tally_group)
                    AS tally_group,
                v.payment_date,
                v.payment_channel,
                v.receipt_number
            FROM v_invoice_component_breakdown v
            JOIN fee_components fc
                ON fc.id = v.component_id
            LEFT JOIN tally_ledger_mappings tlm_specific
                ON tlm_specific.school_id   = v.school_id
                AND tlm_specific.component_id = v.component_id
                AND tlm_specific.voucher_type = 'receipt'
                AND tlm_specific.is_active    = TRUE
            LEFT JOIN tally_ledger_mappings tlm_default
                ON tlm_default.school_id    = v.school_id
                AND tlm_default.component_id IS NULL
                AND tlm_default.voucher_type = 'receipt'
                AND tlm_default.is_active    = TRUE
            WHERE v.school_id         = :school_id
              AND v.academic_year_id  = :academic_year_id
              {tally_filter}
              {term_filter}
              {date_from_filter}
              {date_to_filter}
            ORDER BY v.invoice_date DESC, v.invoice_number, v.component_id
            LIMIT :limit OFFSET :offset
            """
        )

        params: dict[str, Any] = {
            "school_id": school_id,
            "academic_year_id": academic_year_id,
            "limit": limit,
            "offset": offset,
        }
        if fee_term_id is not None:
            params["fee_term_id"] = fee_term_id
        if date_from is not None:
            params["date_from"] = date_from
        if date_to is not None:
            params["date_to"] = date_to

        result = await self.session.execute(stmt, params)
        return result.mappings().all()