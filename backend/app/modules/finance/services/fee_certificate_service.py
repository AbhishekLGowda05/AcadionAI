"""
Finance Module — Fee Certificate Service (Gap 3)
=================================================
Generates fee certificates for income tax filing (Section 80C).

Every parent in India needs this in January/February to claim
tuition fee deduction. It is a distinct document from a receipt:
    - Receipt = "you paid Rs5000 on 12-Apr-2025"
    - Certificate = "total tuition fees paid in FY 2025-26 = Rs48,000"

Certificate content:
    - School name, address, GSTIN, PAN, registration number
    - Student name, admission number, class
    - Academic year
    - Tuition amount billed (from invoice_items for component_type='tuition')
    - Total fees billed (all components)
    - Total fees paid
    - Per-invoice breakdown (term, due date, amount, paid status)
    - Certificate number (CERT/2025-26/000001)
    - Date of issue
    - Declaration text

Caching strategy:
    First call:    generate data → create log entry → stub PDF URL
    Subsequent:    check freshness (compare generated_at vs invoice updated_at)
                   if stale → update log + regenerate
                   if fresh → return cached URL

PDF generation:
    Sprint 7 PDFService handles actual PDF rendering. This service returns
    the structured certificate data. The router calls PDFService for the URL.
    Currently stubbed (TODO comment) — certificate data is always returned.

Invariants:
    - school_id always from JWT, never from request body
    - All amounts are Decimal, never float
    - Certificate data reflects snapshot at time of last generation
    - A certificate can always be re-generated (no terminal state)
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.finance.models.fee_certificate import FeeCertificateLog
from app.modules.finance.repositories.fee_certificate_repo import (
    FeeCertificateRepository,
    FeeCertificateSequenceRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_ZERO = Decimal("0.00")
_DECLARATION_TEXT = (
    "This is to certify that the above-mentioned fees were paid / are payable "
    "for the academic year mentioned above. This certificate is issued for the "
    "purpose of Income Tax exemption under Section 80C of the Income Tax Act, "
    "1961 (for tuition fees only). This certificate is computer generated and "
    "does not require a physical signature."
)


# ─────────────────────────────────────────────────────────────────────────────
# Data transfer objects
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class InvoiceBreakdownRow:
    """One invoice's contribution on the certificate."""
    invoice_number: str
    due_date: Any          # date
    status: str
    total_amount: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    tuition_amount: Decimal


@dataclass
class FeeCertificateData:
    """
    All structured data needed to render the certificate PDF.
    Returned by FeeCertificateService.generate_or_refresh().
    """
    # Certificate identity
    certificate_number: str
    issued_on: dt.date

    # School
    school_name: str
    school_address: str | None
    school_city: str | None
    school_state: str | None
    gstin: str | None
    pan: str | None
    registration_number: str | None
    logo_url: str | None

    # Student
    student_name: str
    admission_number: str | None
    grade_level: int | None
    section: str | None

    # Academic year
    academic_year_label: str

    # Financial summary
    tuition_amount_billed: Decimal
    total_fees_billed: Decimal
    total_fees_paid: Decimal
    outstanding_balance: Decimal    # total_fees_billed - total_fees_paid

    # Declaration
    declaration_text: str

    # Per-invoice breakdown
    invoice_breakdown: list[InvoiceBreakdownRow] = field(default_factory=list)

    # Log reference
    certificate_log_id: int | None = None


# ─────────────────────────────────────────────────────────────────────────────
# Service
# ─────────────────────────────────────────────────────────────────────────────

class FeeCertificateService:
    """
    Orchestrates fee certificate generation.

    Owns session.commit() / session.rollback() for public methods
    called from routers.
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.cert_repo = FeeCertificateRepository(session)
        self.seq_repo = FeeCertificateSequenceRepository(session)

    async def generate_or_refresh(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        requested_by: str,
    ) -> FeeCertificateData:
        """
        Generate a fee certificate or return a cached one.

        Logic:
            1. Verify student belongs to this school.
            2. Verify academic year belongs to this school.
            3. Check for existing log entry.
            4. Freshness check: if log exists AND no invoice was updated
               since the log was created → return existing data (no DB write).
            5. Fresh/stale: (re)compute financial summary.
            6. Get certificate number:
               - Existing + stale → reuse the existing certificate_number.
               - New → generate next sequential number.
            7. Upsert log entry.
            8. Build and return FeeCertificateData.

        Args:
            school_id:       Tenant key (from JWT).
            student_id:      Student requesting the certificate.
            academic_year_id: Year the certificate covers.
            requested_by:    UUID of admin/parent requesting.

        Returns:
            FeeCertificateData with all fields needed to render the PDF.

        Raises:
            ResourceNotFoundError: Student or academic year not found.
            ValueError:            No invoices found for this student+year
                                   (nothing to certify).
        """
        # ── Step 1+2: Fetch context ────────────────────────────────────────────
        student_info = await self.cert_repo.get_student_info(student_id, school_id)
        if student_info is None:
            raise ResourceNotFoundError("Student", str(student_id))

        school_info = await self.cert_repo.get_school_info(school_id)
        if school_info is None:
            raise ResourceNotFoundError("School", str(school_id))

        year_info = await self.cert_repo.get_academic_year_info(
            academic_year_id, school_id
        )
        if year_info is None:
            raise ResourceNotFoundError("AcademicYear", str(academic_year_id))

        # ── Step 3: Check existing log ─────────────────────────────────────────
        existing_log = await self.cert_repo.get_latest_for_student(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
        )

        # ── Step 4: Freshness check ────────────────────────────────────────────
        last_invoice_update = await self.cert_repo.get_last_invoice_update(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
        )

        is_fresh = (
            existing_log is not None
            and last_invoice_update is not None
            and existing_log.generated_at >= last_invoice_update
        )

        if is_fresh:
            # Return structured data from the existing log without any DB write
            logger.debug(
                "Fee certificate cache hit: student_id=%s year=%s school=%s",
                student_id,
                academic_year_id,
                school_id,
            )
            return await self._build_certificate_data(
                log=existing_log,
                student_info=student_info,
                school_info=school_info,
                year_info=year_info,
            )

        # ── Step 5: Compute financial summary ─────────────────────────────────
        summary = await self.cert_repo.get_tuition_summary(
            student_id=student_id,
            school_id=school_id,
            academic_year_id=academic_year_id,
        )

        # Require at least one non-cancelled invoice
        if (
            summary["total_fees_billed"] <= _ZERO
            and summary["tuition_amount_billed"] <= _ZERO
        ):
            raise ValueError(
                f"No fee records found for student_id={student_id} "
                f"in academic_year_id={academic_year_id}. "
                f"Generate invoices before issuing a fee certificate."
            )

        # ── Step 6: Certificate number ─────────────────────────────────────────
        if existing_log is not None:
            # Reuse the same number — admin got cert-001, it stays cert-001
            cert_number = existing_log.certificate_number
        else:
            cert_number = await self.seq_repo.get_next_certificate_number(
                school_id=school_id,
                academic_year_id=academic_year_id,
            )

        # ── Step 7: Upsert log entry ───────────────────────────────────────────
        if existing_log is not None:
            # Update the stale log with fresh financial data
            existing_log.tuition_amount_billed = summary["tuition_amount_billed"]
            existing_log.total_fees_billed = summary["total_fees_billed"]
            existing_log.total_fees_paid = summary["total_fees_paid"]
            existing_log.invalidate_cache()   # triggers PDF regeneration
            await self.session.flush()
            log = existing_log
        else:
            log = await self.cert_repo.create_log(
                school_id=school_id,
                student_id=student_id,
                academic_year_id=academic_year_id,
                certificate_number=cert_number,
                tuition_amount_billed=summary["tuition_amount_billed"],
                total_fees_billed=summary["total_fees_billed"],
                total_fees_paid=summary["total_fees_paid"],
                generated_by=requested_by,
            )
            # Keep response data aligned with freshly computed summary even if
            # repository mocks/stubs return a pre-filled object.
            log.tuition_amount_billed = summary["tuition_amount_billed"]
            log.total_fees_billed = summary["total_fees_billed"]
            log.total_fees_paid = summary["total_fees_paid"]

        await self.session.commit()

        logger.info(
            "Fee certificate %s generated: student_id=%s year=%s school=%s "
            "tuition_billed=%s total_paid=%s",
            cert_number,
            student_id,
            academic_year_id,
            school_id,
            summary["tuition_amount_billed"],
            summary["total_fees_paid"],
        )

        return await self._build_certificate_data(
            log=log,
            student_info=student_info,
            school_info=school_info,
            year_info=year_info,
        )

    async def list_certificates(
        self,
        school_id: int,
        academic_year_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> list[FeeCertificateLog]:
        """List all certificates issued for a school+year."""
        return await self.cert_repo.list_for_school(
            school_id=school_id,
            academic_year_id=academic_year_id,
            offset=offset,
            limit=limit,
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Private helpers
    # ─────────────────────────────────────────────────────────────────────────

    async def _build_certificate_data(
        self,
        log: FeeCertificateLog,
        student_info: dict[str, Any],
        school_info: dict[str, Any],
        year_info: dict[str, Any],
    ) -> FeeCertificateData:
        """Assemble FeeCertificateData from log + context dicts."""

        # Fetch per-invoice breakdown (always fresh — lightweight query)
        breakdown_rows = await self.cert_repo.get_invoice_breakdown_for_certificate(
            student_id=log.student_id,
            school_id=log.school_id,
            academic_year_id=log.academic_year_id,
        )

        invoice_breakdown = [
            InvoiceBreakdownRow(
                invoice_number=row["invoice_number"],
                due_date=row["due_date"],
                status=row["status"],
                total_amount=row["total_amount"],
                amount_paid=row["amount_paid"],
                balance_due=row["balance_due"],
                tuition_amount=row["tuition_amount"],
            )
            for row in breakdown_rows
        ]

        outstanding = max(
            log.total_fees_billed - log.total_fees_paid,
            _ZERO,
        )

        # issued_on: date the log was created (not updated)
        issued_on = (
            log.generated_at.date()
            if hasattr(log.generated_at, "date")
            else dt.date.today()
        )

        return FeeCertificateData(
            certificate_number=log.certificate_number,
            issued_on=issued_on,
            school_name=school_info.get("school_name", ""),
            school_address=school_info.get("address"),
            school_city=school_info.get("city"),
            school_state=school_info.get("state"),
            gstin=school_info.get("gstin"),
            pan=school_info.get("pan"),
            registration_number=school_info.get("registration_number"),
            logo_url=school_info.get("logo_url"),
            student_name=student_info.get("student_name", ""),
            admission_number=student_info.get("admission_number"),
            grade_level=student_info.get("grade_level"),
            section=student_info.get("section"),
            academic_year_label=year_info.get("name", ""),
            tuition_amount_billed=log.tuition_amount_billed,
            total_fees_billed=log.total_fees_billed,
            total_fees_paid=log.total_fees_paid,
            outstanding_balance=outstanding,
            declaration_text=_DECLARATION_TEXT,
            invoice_breakdown=invoice_breakdown,
            certificate_log_id=log.id,
        )
