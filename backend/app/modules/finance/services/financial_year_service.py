from __future__ import annotations
 
import datetime as dt
from typing import TYPE_CHECKING
 
from sqlalchemy import text
 
from app.core.logging import get_logger
 
if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession
 
logger = get_logger(__name__)
 
 
class FinancialYearService:
    """
    Handles financial year computation based on school settings.
    Stateless — does not own commit/rollback.
    """
 
    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
 
    async def get_financial_year_start_month(self, school_id: int) -> int:
        """
        Fetch the school's financial year start month.
        Returns 4 (April) if not set or school not found.
        """
        result = await self.session.execute(
            text(
                """
                SELECT COALESCE(financial_year_start_month, 4) AS fy_start
                FROM   schools
                WHERE  school_id = :school_id
                """
            ),
            {"school_id": school_id},
        )
        row = result.one_or_none()
        return int(row[0]) if row else 4
 
    def get_financial_year_for_date(
        self,
        date: dt.date,
        fy_start_month: int = 4,
    ) -> tuple[int, int]:
        """
        Return (fy_start_year, fy_end_year) for a given date.
 
        Example with fy_start_month=4 (April):
            date=2025-06-15 → FY2025-26 → (2025, 2026)
            date=2025-02-15 → FY2024-25 → (2024, 2025)
            date=2025-03-31 → FY2024-25 → (2024, 2025)
            date=2025-04-01 → FY2025-26 → (2025, 2026)
        """
        if date.month >= fy_start_month:
            fy_start_year = date.year
        else:
            fy_start_year = date.year - 1
        return fy_start_year, fy_start_year + 1
 
    def get_financial_year_date_range(
        self,
        fy_start_year: int,
        fy_start_month: int = 4,
    ) -> tuple[dt.date, dt.date]:
        """
        Return (start_date, end_date) for a financial year.
 
        Example with fy_start_month=4:
            fy_start_year=2025 → 2025-04-01 to 2026-03-31
        """
        start = dt.date(fy_start_year, fy_start_month, 1)
        # End date = one day before next FY start
        next_start = dt.date(fy_start_year + 1, fy_start_month, 1)
        end = next_start - dt.timedelta(days=1)
        return start, end
 
    def split_transactions_by_fy(
        self,
        transactions: list[dict],
        date_field: str,
        fy_start_month: int = 4,
    ) -> dict[str, list[dict]]:
        """
        Split a list of transactions into financial-year buckets.
 
        Args:
            transactions:   List of dicts (each has a date_field key).
            date_field:     Key to extract the date from each transaction.
            fy_start_month: Month when FY starts.
 
        Returns:
            Dict keyed by "YYYY-YY" (e.g. "2025-26") → list of transactions.
 
        Used by TallyExportService to produce one xlsx sheet per FY.
        """
        buckets: dict[str, list[dict]] = {}
        for txn in transactions:
            date = txn[date_field]
            if isinstance(date, str):
                date = dt.date.fromisoformat(date)
            start_yr, end_yr = self.get_financial_year_for_date(date, fy_start_month)
            label = f"{start_yr}-{str(end_yr)[-2:]}"
            buckets.setdefault(label, []).append(txn)
        return buckets
 
    async def get_school_tax_settings(self, school_id: int) -> dict:
        """
        Get all school tax-related settings in one query.
        Returns dict with:
            financial_year_start_month, gst_registered,
            gst_registered_name, gstin, pan
        """
        result = await self.session.execute(
            text(
                """
                SELECT
                    COALESCE(financial_year_start_month, 4)  AS fy_start_month,
                    COALESCE(gst_registered, FALSE)          AS gst_registered,
                    gst_registered_name,
                    configuration->>'gstin'                  AS gstin,
                    configuration->>'pan'                    AS pan,
                    configuration->>'place_of_supply'        AS place_of_supply
                FROM   schools
                WHERE  school_id = :school_id
                """
            ),
            {"school_id": school_id},
        )
        row = result.mappings().one_or_none()
        if row is None:
            return {
                "fy_start_month": 4,
                "gst_registered": False,
                "gst_registered_name": None,
                "gstin": None,
                "pan": None,
                "place_of_supply": None,
            }
        return dict(row)
 