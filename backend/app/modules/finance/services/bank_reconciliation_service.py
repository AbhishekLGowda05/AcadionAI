"""
Finance Module — Bank Reconciliation Repository & Service (Gap 17)
====================================================================
Gap 17: Bulk Bank Reconciliation (NEFT Import)

Repository:  BankReconciliationRepository
Service:     BankReconciliationService

Core operations:
    upload_statement()     — parse CSV/JSON, create upload + entries
    auto_match()           — match by UTR, then by amount+name similarity
    confirm_match()        — accountant confirms a match, creates Payment
    ignore_entry()         — mark as duplicate / not applicable
    list_unreconciled()    — pending entries for accountant review

Auto-match algorithm:
    1. UTR match: SELECT FROM payments WHERE reference_number = entry.reference_number
       → Exact match: mark as 'ignored' (already recorded)
    2. UTR match in invoices: not applicable (UTRs are on payments)
    3. Name+amount fuzzy: uses PostgreSQL similarity() function (pg_trgm)
       Compare entry.depositor_name with student names
       AND entry.amount matches an outstanding invoice balance_due
       → If similarity >= 0.6: mark auto_matched with confidence score

Invariants:
    - school_id always from JWT
    - All amounts Decimal, never float
    - Confirmed matches create a real Payment record via existing PaymentService
    - Bank entries are never hard-deleted (append-only)
"""

from __future__ import annotations

import csv
import io
import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, update, text

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models.bank_reconciliation import (
    BankCreditEntry,
    BankReconciliationUpload,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")
_AUTO_MATCH_CONFIDENCE_THRESHOLD = 60   # percentage
_AMOUNT_TOLERANCE = Decimal("1.00")     # ±Re1 amount tolerance


class BankReconciliationRepository(BaseRepository[BankCreditEntry]):
    model = BankCreditEntry
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "transaction_date"
    default_order_desc = True

    async def create_upload(
        self,
        school_id: int,
        data: dict,
    ) -> BankReconciliationUpload:
        upload = BankReconciliationUpload(**data, school_id=school_id)
        self.session.add(upload)
        await self.session.flush()
        return upload

    async def bulk_create_entries(
        self,
        entries: list[dict],
    ) -> int:
        """Bulk insert credit entries. Returns count inserted."""
        if not entries:
            return 0
        for entry_data in entries:
            entry = BankCreditEntry(**entry_data)
            self.session.add(entry)
        await self.session.flush()
        return len(entries)

    async def get_upload(
        self, upload_id: int, school_id: int
    ) -> BankReconciliationUpload | None:
        stmt = select(BankReconciliationUpload).where(
            BankReconciliationUpload.id == upload_id,
            BankReconciliationUpload.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_pending_entries(
        self,
        school_id: int,
        upload_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[BankCreditEntry]:
        stmt = (
            select(BankCreditEntry)
            .where(
                BankCreditEntry.school_id == school_id,
                BankCreditEntry.match_status.in_(["pending", "auto_matched"]),
            )
            .order_by(BankCreditEntry.transaction_date.desc())
        )
        if upload_id is not None:
            stmt = stmt.where(BankCreditEntry.upload_id == upload_id)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_duplicate_utr(
        self,
        reference_number: str,
        school_id: int,
    ) -> bool:
        """Check if a UTR already exists in payments."""
        result = await self.session.execute(
            text(
                """
                SELECT 1 FROM payments
                WHERE school_id        = :school_id
                  AND reference_number = :ref
                  AND is_voided        = FALSE
                LIMIT 1
                """
            ),
            {"school_id": school_id, "ref": reference_number},
        )
        return result.scalar_one_or_none() is not None

    async def find_matching_student_invoice(
        self,
        school_id: int,
        amount: Decimal,
        depositor_name: str | None,
        academic_year_id: int,
    ) -> dict | None:
        """
        Fuzzy match by amount + name similarity using pg_trgm.
        Returns best match or None.
        """
        if not depositor_name:
            return None

        try:
            result = await self.session.execute(
                text(
                    """
                    SELECT
                        s.student_id,
                        i.id                            AS invoice_id,
                        i.balance_due,
                        similarity(
                            lower(p.first_name || ' ' || p.last_name),
                            lower(:name)
                        )                               AS name_score
                    FROM   invoices i
                    JOIN   students s  ON i.student_id = s.student_id
                    JOIN   profiles p  ON s.user_id    = p.user_id
                    WHERE  i.school_id        = :school_id
                      AND  i.academic_year_id = :year_id
                      AND  i.status           IN ('issued', 'partial', 'overdue')
                      AND  ABS(i.balance_due - :amount) <= :tolerance
                    ORDER  BY name_score DESC
                    LIMIT  1
                    """
                ),
                {
                    "school_id": school_id,
                    "year_id": academic_year_id,
                    "amount": amount,
                    "tolerance": _AMOUNT_TOLERANCE,
                    "name": depositor_name,
                },
            )
            row = result.mappings().one_or_none()
            if row is None:
                return None
            score = float(row["name_score"] or 0)
            confidence = int(score * 100)
            if confidence < _AUTO_MATCH_CONFIDENCE_THRESHOLD:
                return None
            return {
                "student_id": row["student_id"],
                "invoice_id": row["invoice_id"],
                "confidence": confidence,
            }
        except Exception as exc:
            # pg_trgm may not be installed — fall back gracefully
            logger.warning("Fuzzy match failed (pg_trgm?): %s", exc)
            return None


class BankReconciliationService:
    """
    Manages bulk bank statement upload and reconciliation.
    Owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.repo = BankReconciliationRepository(session)

    async def upload_statement(
        self,
        school_id: int,
        academic_year_id: int,
        entries_data: list[dict],
        uploaded_by: str,
        filename: str | None = None,
        source_format: str = "csv",
    ) -> BankReconciliationUpload:
        """
        Upload a bank statement batch and auto-match where possible.

        entries_data: list of dicts with keys:
            transaction_date (str YYYY-MM-DD or date)
            amount (str or Decimal)
            reference_number (str | None)  — UTR
            depositor_name (str | None)
            narration (str | None)

        Returns the upload record (with stats populated).
        """
        if not entries_data:
            raise ValueError("No entries provided in statement.")

        total_amount = sum(Decimal(str(e["amount"])) for e in entries_data)

        # Create upload record
        upload = await self.repo.create_upload(
            school_id=school_id,
            data={
                "academic_year_id": academic_year_id,
                "uploaded_by": uploaded_by,
                "filename": filename,
                "source_format": source_format,
                "total_entries": len(entries_data),
                "total_amount": total_amount,
                "status": "processing",
            },
        )

        # Build entry objects
        auto_matched_count = 0
        ignored_count = 0
        pending_count = 0

        entry_models = []
        for raw in entries_data:
            amount = Decimal(str(raw["amount"]))
            ref = raw.get("reference_number") or None
            depositor_name = raw.get("depositor_name") or None
            trans_date = raw.get("transaction_date")
            if isinstance(trans_date, str):
                trans_date = dt.date.fromisoformat(trans_date)

            match_status = "pending"
            suggest_student_id = None
            suggest_invoice_id = None
            confidence = None

            # UTR duplicate check
            if ref:
                is_dup = await self.repo.find_duplicate_utr(ref, school_id)
                if is_dup:
                    match_status = "ignored"
                    ignored_count += 1
                    entry_models.append({
                        "school_id": school_id,
                        "upload_id": upload.id,
                        "transaction_date": trans_date,
                        "amount": amount,
                        "reference_number": ref,
                        "depositor_name": depositor_name,
                        "narration": raw.get("narration"),
                        "match_status": "ignored",
                        "ignore_reason": "UTR already recorded in payments",
                    })
                    continue

            # Fuzzy auto-match
            if match_status == "pending":
                match = await self.repo.find_matching_student_invoice(
                    school_id=school_id,
                    amount=amount,
                    depositor_name=depositor_name,
                    academic_year_id=academic_year_id,
                )
                if match:
                    match_status = "auto_matched"
                    suggest_student_id = match["student_id"]
                    suggest_invoice_id = match["invoice_id"]
                    confidence = match["confidence"]
                    auto_matched_count += 1
                else:
                    pending_count += 1

            entry_models.append({
                "school_id": school_id,
                "upload_id": upload.id,
                "transaction_date": trans_date,
                "amount": amount,
                "reference_number": ref,
                "depositor_name": depositor_name,
                "narration": raw.get("narration"),
                "match_status": match_status,
                "suggest_student_id": suggest_student_id,
                "suggest_invoice_id": suggest_invoice_id,
                "match_confidence": confidence,
            })

        await self.repo.bulk_create_entries(entry_models)

        # Update upload stats
        upload.auto_matched = auto_matched_count
        upload.pending_review = pending_count
        upload.ignored = ignored_count
        upload.status = "completed"
        await self.session.flush()
        await self.session.commit()

        logger.info(
            "Bank statement uploaded: upload=%s entries=%d auto=%d pending=%d "
            "ignored=%d school=%s",
            upload.id, len(entries_data), auto_matched_count,
            pending_count, ignored_count, school_id,
        )
        return upload

    async def confirm_match(
        self,
        entry_id: int,
        school_id: int,
        student_id: int,
        invoice_id: int,
        confirmed_by: str,
    ) -> dict:
        """
        Accountant confirms a match: create Payment + Allocation.
        Sets entry.match_status = 'matched'.
        """
        entry = await self.repo.get(entry_id, school_id=school_id)
        if entry is None:
            raise ResourceNotFoundError("BankCreditEntry", str(entry_id))

        if entry.match_status == "matched":
            raise ValueError(f"Entry {entry_id} is already matched.")
        if entry.match_status == "ignored":
            raise ValueError(f"Entry {entry_id} is ignored and cannot be matched.")

        # Create payment via raw SQL (avoids circular service import)
        now = dt.datetime.now(dt.timezone.utc)
        result = await self.session.execute(
            text(
                """
                INSERT INTO payments
                    (school_id, student_id, amount, currency, payment_date,
                     method, payment_channel, is_offline, reference_number,
                     status, is_voided, recorded_by)
                VALUES
                    (:school_id, :student_id, :amount, 'INR', :pay_date,
                     'neft_rtgs', 'neft_rtgs', TRUE, :ref,
                     'completed', FALSE, :recorded_by::uuid)
                RETURNING id
                """
            ),
            {
                "school_id": school_id,
                "student_id": student_id,
                "amount": entry.amount,
                "pay_date": entry.transaction_date,
                "ref": entry.reference_number,
                "recorded_by": confirmed_by,
            },
        )
        payment_id = result.scalar_one()

        # Create allocation
        await self.session.execute(
            text(
                """
                INSERT INTO payment_allocations
                    (payment_id, invoice_id, amount_allocated,
                     school_id, is_reversed)
                VALUES
                    (:payment_id, :invoice_id, :amount, :school_id, FALSE)
                """
            ),
            {
                "payment_id": payment_id,
                "invoice_id": invoice_id,
                "amount": entry.amount,
                "school_id": school_id,
            },
        )

        # Atomic invoice.amount_paid increment
        await self.session.execute(
            text(
                """
                UPDATE invoices
                SET amount_paid = amount_paid + :amount,
                    updated_at  = NOW()
                WHERE id        = :invoice_id
                  AND school_id = :school_id
                """
            ),
            {"amount": entry.amount, "invoice_id": invoice_id, "school_id": school_id},
        )

        # Mark entry as matched
        entry.match_status = "matched"
        entry.matched_student_id = student_id
        entry.matched_invoice_id = invoice_id
        entry.matched_payment_id = payment_id
        entry.matched_by = confirmed_by
        entry.matched_at = now
        await self.session.flush()
        await self.session.commit()

        logger.info(
            "Bank entry matched: entry=%s payment=%s invoice=%s school=%s",
            entry_id, payment_id, invoice_id, school_id,
        )
        return {
            "entry_id": entry_id,
            "payment_id": payment_id,
            "invoice_id": invoice_id,
            "amount": entry.amount,
        }

    async def ignore_entry(
        self,
        entry_id: int,
        school_id: int,
        reason: str,
    ) -> None:
        """Mark an entry as ignored (duplicate, not applicable, etc.)."""
        entry = await self.repo.get(entry_id, school_id=school_id)
        if entry is None:
            raise ResourceNotFoundError("BankCreditEntry", str(entry_id))
        if entry.match_status == "matched":
            raise ValueError(f"Entry {entry_id} is already matched and cannot be ignored.")

        entry.match_status = "ignored"
        entry.ignore_reason = reason[:200]
        await self.session.flush()
        await self.session.commit()

    async def list_unreconciled(
        self,
        school_id: int,
        upload_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[BankCreditEntry]:
        return await self.repo.get_pending_entries(
            school_id=school_id,
            upload_id=upload_id,
            offset=offset,
            limit=limit,
        )