"""
Finance Module — Fee Certificate Repository (Gap 3)
=====================================================
Two repository classes:

    FeeCertificateSequenceRepository
        Atomic SELECT FOR UPDATE counter for CERT/{year}/{seq:06d} numbers.

    FeeCertificateRepository
        Log CRUD + raw SQL aggregation queries.

IMPORTANT — column reality check
---------------------------------
The invoice_items table in the REAL DB has only these columns:
    id, invoice_id, component_id, description, amount, component_name_snapshot

The model file has additional columns (base_amount, gst_amount, net_amount, etc.)
that were defined in the handoff but are NOT in the live DB schema.

ALL queries in this file use only columns that exist in the real DB.
Specifically: invoice_items.amount (not net_amount, not base_amount).

The fee_components table has component_type which is used to isolate
tuition fees from transport, uniform, lab fees etc.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select, text

from app.core.logging import get_logger
from app.db.base_repository import BaseRepository
from app.modules.finance.models.fee_certificate import (
    FeeCertificateLog,
    FeeCertificateSequence,
)

logger = get_logger(__name__)

_ZERO = Decimal("0.00")


# ══════════════════════════════════════════════════════════════════════════════
# 1. FeeCertificateSequenceRepository
# ══════════════════════════════════════════════════════════════════════════════

class FeeCertificateSequenceRepository(BaseRepository[FeeCertificateSequence]):
    """Atomic serial counter for fee certificate numbers."""

    model = FeeCertificateSequence
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "id"
    default_order_desc = False

    async def get_next_certificate_number(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> str:
        """
        Atomically increment the certificate sequence and return
        the formatted certificate number.

        Uses SELECT ... FOR UPDATE to prevent two concurrent certificate
        generation requests from producing the same number.

        Returns:
            e.g. "CERT/2025-26/000001"

        Raises:
            ValueError: No sequence row exists for this school+year.
                        Sequence is created lazily on first use.
        """
        # Lock the row
        stmt = (
            select(FeeCertificateSequence)
            .where(
                FeeCertificateSequence.school_id == school_id,
                FeeCertificateSequence.academic_year_id == academic_year_id,
            )
            .with_for_update()
        )
        result = await self.session.execute(stmt)
        seq_row = result.scalar_one_or_none()

        if seq_row is None:
            # Create sequence lazily on first certificate for this school+year
            seq_row = await self.create(
                {
                    "school_id": school_id,
                    "academic_year_id": academic_year_id,
                    "last_sequence": 0,
                },
                resource_type="FeeCertificateSequence",
            )

        seq_row.last_sequence += 1
        new_seq = seq_row.last_sequence
        await self.session.flush()

        # Fetch academic year label
        yr_result = await self.session.execute(
            text("SELECT name FROM academic_years WHERE id = :aid"),
            {"aid": academic_year_id},
        )
        row = yr_result.one_or_none()
        year_label = row[0] if row else str(academic_year_id)

        return f"CERT/{year_label}/{str(new_seq).zfill(6)}"


# ══════════════════════════════════════════════════════════════════════════════
# 2. FeeCertificateRepository
# ══════════════════════════════════════════════════════════════════════════════

class FeeCertificateRepository(BaseRepository[FeeCertificateLog]):
    """
    Data-access layer for :class:`FeeCertificateLog`.

    The most critical method is ``get_tuition_summary()`` which aggregates
    invoice data to produce the financial figures shown on the certificate.
    It uses only columns confirmed to exist in the real DB.
    """

    model = FeeCertificateLog
    pk_field = "id"
    school_id_field = "school_id"
    supports_soft_delete = False
    default_order_field = "generated_at"
    default_order_desc = True

    # ─────────────────────────────────────────────────────────────────────────
    # Financial aggregation (the core of the certificate)
    # ─────────────────────────────────────────────────────────────────────────

    async def get_tuition_summary(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> dict[str, Decimal]:
        """
        Compute the three financial figures shown on a fee certificate:

            tuition_amount_billed
                Sum of invoice_items.amount WHERE component_type = 'tuition'
                across all non-cancelled invoices for this student+year.

            total_fees_billed
                Sum of invoices.total_amount across all non-cancelled
                invoices for this student+year.

            total_fees_paid
                Sum of invoices.amount_paid across all non-cancelled
                invoices for this student+year.

        Columns used from real DB:
            invoice_items:  id, invoice_id, component_id, amount
            invoices:       id, school_id, student_id, academic_year_id,
                            status, total_amount, amount_paid
            fee_components: id, component_type

        Returns:
            Dict with keys: tuition_amount_billed, total_fees_billed,
                            total_fees_paid (all Decimal, >= 0).
        """
        stmt = text(
            """
            WITH invoice_base AS (
                -- All non-cancelled invoices for this student+year
                SELECT
                    id,
                    total_amount,
                    amount_paid
                FROM invoices
                WHERE school_id       = :school_id
                  AND student_id      = :student_id
                  AND academic_year_id = :academic_year_id
                  AND status          != 'cancelled'
            ),
            tuition_items AS (
                -- invoice_items for tuition components only
                -- Uses invoice_items.amount — the only financial column
                -- confirmed to exist in the real DB
                SELECT
                    ii.amount
                FROM invoice_items ii
                JOIN invoice_base  ib ON ii.invoice_id  = ib.id
                JOIN fee_components fc ON ii.component_id = fc.id
                WHERE fc.component_type = 'tuition'
            )
            SELECT
                COALESCE(
                    (SELECT SUM(amount) FROM tuition_items),
                    0
                )                                     AS tuition_amount_billed,
                COALESCE(SUM(ib.total_amount), 0)     AS total_fees_billed,
                COALESCE(SUM(ib.amount_paid),  0)     AS total_fees_paid
            FROM invoice_base ib
            """
        )
        result = await self.session.execute(
            stmt,
            {
                "school_id": school_id,
                "student_id": student_id,
                "academic_year_id": academic_year_id,
            },
        )
        row = result.mappings().one_or_none()
        if row is None:
            return {
                "tuition_amount_billed": _ZERO,
                "total_fees_billed": _ZERO,
                "total_fees_paid": _ZERO,
            }
        return {
            "tuition_amount_billed": Decimal(str(row["tuition_amount_billed"])),
            "total_fees_billed": Decimal(str(row["total_fees_billed"])),
            "total_fees_paid": Decimal(str(row["total_fees_paid"])),
        }

    async def get_invoice_breakdown_for_certificate(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> list[dict[str, Any]]:
        """
        Per-invoice breakdown included in the certificate body.

        Shows each invoice with its term name, tuition amount,
        total amount, and payment status.

        Used for the line-item section of the certificate PDF.
        Uses only confirmed real DB columns.
        """
        stmt = text(
            """
            SELECT
                i.invoice_number,
                i.due_date,
                i.status,
                i.total_amount,
                i.amount_paid,
                i.balance_due,
                COALESCE(
                    (
                        SELECT SUM(ii2.amount)
                        FROM   invoice_items ii2
                        JOIN   fee_components fc2 ON ii2.component_id = fc2.id
                        WHERE  ii2.invoice_id     = i.id
                          AND  fc2.component_type = 'tuition'
                    ),
                    0
                ) AS tuition_amount
            FROM invoices i
            WHERE i.school_id        = :school_id
              AND i.student_id       = :student_id
              AND i.academic_year_id = :academic_year_id
              AND i.status           != 'cancelled'
            ORDER BY i.due_date ASC
            """
        )
        result = await self.session.execute(
            stmt,
            {
                "school_id": school_id,
                "student_id": student_id,
                "academic_year_id": academic_year_id,
            },
        )
        rows = result.mappings().all()
        return [
            {
                "invoice_number": row["invoice_number"],
                "due_date": row["due_date"],
                "status": row["status"],
                "total_amount": Decimal(str(row["total_amount"])),
                "amount_paid": Decimal(str(row["amount_paid"])),
                "balance_due": Decimal(str(row["balance_due"])),
                "tuition_amount": Decimal(str(row["tuition_amount"])),
            }
            for row in rows
        ]

    async def get_last_invoice_update(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> Any | None:
        """
        Return the MAX(updated_at) across all non-cancelled invoices.
        Used for freshness check: if this is newer than certificate generated_at,
        the cached PDF is stale and must be regenerated.
        """
        result = await self.session.execute(
            text(
                """
                SELECT MAX(updated_at) AS last_updated
                FROM   invoices
                WHERE  school_id        = :school_id
                  AND  student_id       = :student_id
                  AND  academic_year_id = :academic_year_id
                  AND  status           != 'cancelled'
                """
            ),
            {
                "school_id": school_id,
                "student_id": student_id,
                "academic_year_id": academic_year_id,
            },
        )
        row = result.one_or_none()
        return row[0] if row else None

    # ─────────────────────────────────────────────────────────────────────────
    # Log CRUD
    # ─────────────────────────────────────────────────────────────────────────

    async def get_latest_for_student(
        self,
        student_id: int,
        school_id: int,
        academic_year_id: int,
    ) -> FeeCertificateLog | None:
        """
        Get the most recent certificate log for a student+year.
        Returns None if no certificate has been generated yet.
        """
        stmt = (
            select(FeeCertificateLog)
            .where(
                FeeCertificateLog.student_id == student_id,
                FeeCertificateLog.school_id == school_id,
                FeeCertificateLog.academic_year_id == academic_year_id,
            )
            .order_by(FeeCertificateLog.generated_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_log(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        certificate_number: str,
        tuition_amount_billed: Decimal,
        total_fees_billed: Decimal,
        total_fees_paid: Decimal,
        generated_by: str | None,
    ) -> FeeCertificateLog:
        """
        Create a new certificate log entry.
        Called when a certificate is freshly generated.
        """
        return await self.create(
            {
                "school_id": school_id,
                "student_id": student_id,
                "academic_year_id": academic_year_id,
                "certificate_number": certificate_number,
                "tuition_amount_billed": tuition_amount_billed,
                "total_fees_billed": total_fees_billed,
                "total_fees_paid": total_fees_paid,
                "generated_by": generated_by,
                "r2_pdf_key": None,
                "pdf_generated_at": None,
            },
            resource_type="FeeCertificateLog",
        )

    async def list_for_school(
        self,
        school_id: int,
        academic_year_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> list[FeeCertificateLog]:
        """
        List all certificates issued for a school+year.
        Used by admin report: "certificates issued this year".
        """
        stmt = (
            select(FeeCertificateLog)
            .where(
                FeeCertificateLog.school_id == school_id,
                FeeCertificateLog.academic_year_id == academic_year_id,
            )
            .order_by(FeeCertificateLog.generated_at.desc())
        )
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_student_info(
        self,
        student_id: int,
        school_id: int,
    ) -> dict[str, Any] | None:
        """
        Fetch student + profile + current class info needed on the certificate.

        Uses only confirmed real DB columns:
            students:  student_id, school_id, current_class_id, admission_number
            profiles:  first_name, last_name
            classes:   grade_level, section
        """
        result = await self.session.execute(
            text(
                """
                SELECT
                    s.student_id,
                    s.admission_number,
                    p.first_name,
                    p.last_name,
                    c.grade_level,
                    c.section
                FROM   students s
                JOIN   profiles p ON s.user_id           = p.user_id
                LEFT JOIN classes c ON s.current_class_id = c.class_id
                WHERE  s.student_id = :student_id
                  AND  s.school_id  = :school_id
                """
            ),
            {"student_id": student_id, "school_id": school_id},
        )
        row = result.mappings().one_or_none()
        if row is None:
            return None
        return {
            "student_id": row["student_id"],
            "admission_number": row["admission_number"],
            "student_name": f"{row['first_name'] or ''} {row['last_name'] or ''}".strip(),
            "grade_level": row["grade_level"],
            "section": row["section"],
        }

    async def get_school_info(
        self,
        school_id: int,
    ) -> dict[str, Any] | None:
        """
        Fetch school details needed on the certificate.

        GSTIN, PAN, and registration number are stored in
        schools.configuration JSONB under keys:
            configuration->>'gstin'
            configuration->>'pan'
            configuration->>'registration_number'
            configuration->>'school_code'

        Uses only confirmed real DB columns.
        """
        result = await self.session.execute(
            text(
                """
                SELECT
                    school_id,
                    name                                    AS school_name,
                    address,
                    city,
                    state,
                    configuration->>'gstin'                 AS gstin,
                    configuration->>'pan'                   AS pan,
                    configuration->>'registration_number'   AS registration_number,
                    configuration->>'school_code'           AS school_code,
                    logo_url
                FROM schools
                WHERE school_id = :school_id
                """
            ),
            {"school_id": school_id},
        )
        row = result.mappings().one_or_none()
        if row is None:
            return None
        return dict(row)

    async def get_academic_year_info(
        self,
        academic_year_id: int,
        school_id: int,
    ) -> dict[str, Any] | None:
        """Fetch academic year name for certificate header."""
        result = await self.session.execute(
            text(
                """
                SELECT id, name, start_date, end_date
                FROM   academic_years
                WHERE  id        = :year_id
                  AND  school_id = :school_id
                """
            ),
            {"year_id": academic_year_id, "school_id": school_id},
        )
        row = result.mappings().one_or_none()
        return dict(row) if row else None