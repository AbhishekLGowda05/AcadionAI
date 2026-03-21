"""
Finance Module — Tally Export Service
=======================================
Generates Tally-compatible exports in Excel (.xlsx) or CSV format.

Phase 1 (this file): Excel / CSV for manual Tally import.
Phase 2 (future): Tally XML push via HTTP to Tally Prime on port 9000.

Export format rules (handoff Section 5.2):
  - Default export_format is 'xlsx'
  - Columns: Date, Voucher No, Party Name (Student), Ledger Name,
             Dr Amount, Cr Amount, Narration, Payment Mode
  - Ledger Name comes from tally_ledger_mappings.tally_ledger
  - Components where is_tally_reportable=False are EXCLUDED
    (handles books/uniform off-the-books requirement)
  - The router returns StreamingResponse for xlsx/csv

Tally Voucher Type mapping (handoff Section 4.2):
  online_razorpay / cash / neft / upi → Receipt Voucher
  expense voucher (cash)             → Payment Voucher
  bank withdrawal                    → Contra Voucher
  discount given                     → Journal Voucher

Column headers are fixed so the accountant's Tally import template
never needs editing.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.core.logging import get_logger
from app.modules.finance.exceptions import TallyMappingMissingError
from app.modules.finance.repositories.report_repo import ReportRepository
from app.modules.finance.repositories.tally_repo import TallyLedgerMappingRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_TALLY_COLUMNS = [
    "Date",
    "Voucher Type",
    "Voucher No",
    "Party Name",
    "Ledger Name",
    "Dr Amount",
    "Cr Amount",
    "Narration",
    "Payment Mode",
    "Reference No",
]

# Maps payment channels to Tally voucher types
_CHANNEL_TO_TALLY_TYPE: dict[str, str] = {
    "online_razorpay": "Receipt",
    "cash_at_school": "Receipt",
    "neft_rtgs": "Receipt",
    "cheque_at_school": "Receipt",
    "dd_at_school": "Receipt",
    "upi_at_school": "Receipt",
    "card_at_school": "Receipt",
    "other_offline": "Receipt",
}


class TallyExportService:
    """
    Builds Tally-compatible export data from fee collections and vouchers.
    Caller specifies export_format: 'xlsx', 'csv', or 'json'.
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.report_repo = ReportRepository(session)
        self.tally_repo = TallyLedgerMappingRepository(session)

    # =========================================================================
    # Main export entry point
    # =========================================================================

    async def generate_tally_export(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        voucher_type: str | None = None,  # receipt | payment | contra | journal
        export_format: str = "xlsx",
    ) -> dict[str, Any]:
        """
        Generate a Tally export for the given period.

        Returns:
            {
                "rows": [...],               # always included (for json format)
                "summary": {...},
                "xlsx_bytes": bytes | None,  # included when export_format='xlsx'
                "csv_bytes": bytes | None,   # included when export_format='csv'
                "filename": str,
            }
        """
        # Fetch raw payment data (Tally-reportable components only)
        raw_rows = await self.report_repo.tally_export_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            tally_reportable_only=True,
        )

        # Fetch expense vouchers for Payment vouchers
        expense_rows = await self.report_repo.expense_voucher_rows(
            school_id=school_id,
            academic_year_id=academic_year_id,
            date_from=date_from,
            date_to=date_to,
            status="approved",  # Only approved vouchers go to Tally
        )

        # Resolve tally rows
        tally_rows: list[dict] = []
        for row in raw_rows:
            resolved = await self._resolve_receipt_row(row, school_id)
            if resolved:
                tally_rows.append(resolved)

        for row in expense_rows:
            resolved = await self._resolve_payment_voucher_row(row, school_id)
            if resolved:
                tally_rows.append(resolved)

        # Filter by voucher_type if requested
        if voucher_type:
            tally_rows = [r for r in tally_rows if r["Voucher Type"] == voucher_type.title()]

        # Sort chronologically
        tally_rows.sort(key=lambda r: r["Date"])

        today_str = date.today().strftime("%Y%m%d")
        summary = self._compute_summary(tally_rows)

        result: dict[str, Any] = {
            "rows": tally_rows,
            "summary": summary,
            "filename": f"tally_export_{today_str}",
            "xlsx_bytes": None,
            "csv_bytes": None,
        }

        if export_format == "xlsx":
            result["xlsx_bytes"] = self._to_xlsx(tally_rows)
            result["filename"] += ".xlsx"
        elif export_format == "csv":
            result["csv_bytes"] = self._to_csv(tally_rows)
            result["filename"] += ".csv"

        logger.info(
            "Tally export generated: school=%s year=%s rows=%d format=%s",
            school_id,
            academic_year_id,
            len(tally_rows),
            export_format,
        )
        return result

    # =========================================================================
    # Row resolvers
    # =========================================================================

    async def _resolve_receipt_row(
        self, row: dict, school_id: int
    ) -> dict | None:
        """
        Map a fee payment row to a Tally Receipt Voucher row.
        Resolves tally_ledger_name from tally_ledger_mappings.
        Returns None if component is not tally_reportable.
        """
        component_id = row.get("component_id")

        # Look up ledger mapping
        mapping = await self.tally_repo.get_mapping_for_component(
            school_id=school_id,
            component_id=component_id,
            voucher_type="receipt",
        )

        if mapping is None:
            # Try school-level default
            mapping = await self.tally_repo.get_default_mapping(
                school_id=school_id,
                voucher_type="receipt",
            )

        if mapping is None:
            logger.warning(
                "No Tally ledger mapping for school=%s component=%s voucher_type='receipt' "
                "— skipping row",
                school_id,
                component_id,
            )
            return None

        channel = row.get("payment_channel", "cash_at_school")
        tally_type = _CHANNEL_TO_TALLY_TYPE.get(channel, "Receipt")

        amount = Decimal(str(row.get("component_net_amount", row.get("amount", 0))))

        return {
            "Date": str(row.get("payment_date", "")),
            "Voucher Type": tally_type,
            "Voucher No": row.get("invoice_number", ""),
            "Party Name": row.get("student_name", ""),
            "Ledger Name": mapping.tally_ledger,
            "Dr Amount": "",
            "Cr Amount": str(amount),
            "Narration": (
                f"Fee from {row.get('student_name', '')} - "
                f"{row.get('component_name', '')} "
                f"{row.get('term_name', '')}"
            ),
            "Payment Mode": channel.replace("_", " ").title(),
            "Reference No": row.get("receipt_number") or row.get("reference_number") or "",
        }

    async def _resolve_payment_voucher_row(
        self, row: dict, school_id: int
    ) -> dict | None:
        """Map an expense voucher to a Tally Payment Voucher row."""
        if not row.get("is_tally_reportable", True):
            return None

        mapping = await self.tally_repo.get_mapping_for_category(
            school_id=school_id,
            category_id=row.get("category_id"),
            voucher_type="payment",
        )
        if mapping is None:
            mapping = await self.tally_repo.get_default_mapping(
                school_id=school_id,
                voucher_type="payment",
            )
        if mapping is None:
            logger.warning(
                "No Tally payment mapping for school=%s category=%s — skipping",
                school_id,
                row.get("category_id"),
            )
            return None

        amount = Decimal(str(row.get("amount", 0)))
        return {
            "Date": str(row.get("payment_date", "")),
            "Voucher Type": "Payment",
            "Voucher No": row.get("voucher_number", ""),
            "Party Name": row.get("payee_name", ""),
            "Ledger Name": mapping.tally_ledger,
            "Dr Amount": str(amount),
            "Cr Amount": "",
            "Narration": row.get("title", ""),
            "Payment Mode": row.get("payment_method", "").replace("_", " ").title(),
            "Reference No": row.get("reference_number") or "",
        }

    # =========================================================================
    # Format builders
    # =========================================================================

    def _to_xlsx(self, rows: list[dict]) -> bytes:
        """
        Build an xlsx file from tally rows using openpyxl.
        Columns match _TALLY_COLUMNS exactly.

        Raises:
            RuntimeError: If openpyxl is not installed.
        """
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
        except ImportError as e:
            raise RuntimeError(
                "openpyxl is not installed. Add it to requirements.txt: openpyxl>=3.1.0"
            ) from e

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Tally Export"

        # Header row with formatting
        header_fill = PatternFill(
            start_color="1F4E79", end_color="1F4E79", fill_type="solid"
        )
        header_font = Font(color="FFFFFF", bold=True, size=11)

        for col_idx, col_name in enumerate(_TALLY_COLUMNS, start=1):
            cell = ws.cell(row=1, column=col_idx, value=col_name)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")

        # Data rows
        for row_idx, row in enumerate(rows, start=2):
            for col_idx, col_name in enumerate(_TALLY_COLUMNS, start=1):
                ws.cell(row=row_idx, column=col_idx, value=row.get(col_name, ""))

        # Auto-width columns
        for col in ws.columns:
            max_len = max(
                len(str(cell.value or "")) for cell in col
            )
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 40)

        # Freeze header row
        ws.freeze_panes = "A2"

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def _to_csv(self, rows: list[dict]) -> bytes:
        """Build a UTF-8 CSV with BOM (required for Excel to detect encoding)."""
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf,
            fieldnames=_TALLY_COLUMNS,
            extrasaction="ignore",
            lineterminator="\r\n",
        )
        writer.writeheader()
        writer.writerows(rows)
        # UTF-8 BOM so Excel opens correctly without manual encoding step
        return ("\ufeff" + buf.getvalue()).encode("utf-8")

    def _compute_summary(self, rows: list[dict]) -> dict:
        """Compute totals across all tally rows."""
        total_cr = sum(
            Decimal(str(r["Cr Amount"])) for r in rows if r.get("Cr Amount")
        )
        total_dr = sum(
            Decimal(str(r["Dr Amount"])) for r in rows if r.get("Dr Amount")
        )
        return {
            "total_receipts": str(total_cr),
            "total_payments": str(total_dr),
            "net": str(total_cr - total_dr),
            "row_count": len(rows),
        }