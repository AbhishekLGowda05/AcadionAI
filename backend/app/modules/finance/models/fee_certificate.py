"""
Finance Module — Fee Certificate Models (Gap 3)
================================================
Tables:
    fee_certificate_sequences  — serial counter per school+year
    fee_certificate_logs       — one row per certificate issuance event

Certificate number format:
    CERT/{academic_year_label}/{seq:06d}
    e.g. CERT/2025-26/000001

Caching:
    r2_pdf_key NULL  = not yet cached → generate fresh on next request
    r2_pdf_key set   = serve from R2 (like invoice PDF)
    Invalidation: set r2_pdf_key = NULL whenever financial data changes

Design note:
    The certificate is always regenerated if any invoice for the student
    in this year changes status (payment received, late fee applied, etc.).
    Simple rule: if generated_at < any invoice.updated_at → regenerate.
    Implemented as a "freshness check" in FeeCertificateService.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Column,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
from app.db.base import Base


# ──────────────────────────────────────────────────────────────────────────────
# FeeCertificateSequence
# ──────────────────────────────────────────────────────────────────────────────

class FeeCertificateSequence(Base, SchoolIsolatedMixin):
    """
    Running counter for certificate numbers per school per academic year.
    Incremented atomically with SELECT FOR UPDATE.
    """

    __tablename__ = "fee_certificate_sequences"

    __table_args__ = (
        UniqueConstraint(
            "school_id", "academic_year_id",
            name="uq_fee_cert_seq",
        ),
    )

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    last_sequence: int = Column(Integer, nullable=False, server_default="0")
    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )
    updated_at: dt.datetime = Column(
        "updated_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
        onupdate=__import__("sqlalchemy").func.now(),
    )

    def __repr__(self) -> str:
        return (
            f"<FeeCertificateSequence school={self.school_id} "
            f"year={self.academic_year_id} last_seq={self.last_sequence}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# FeeCertificateLog
# ──────────────────────────────────────────────────────────────────────────────

class FeeCertificateLog(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    One row per fee certificate generation event.

    The financial snapshot columns (tuition_amount_billed, total_fees_billed,
    total_fees_paid) are denormalised at generation time so the certificate PDF
    always reflects the data at the moment it was issued — even if invoices are
    subsequently updated.

    r2_pdf_key:
        NULL    → PDF not yet generated; next request will generate + cache.
        Non-NULL → serve existing R2 object via pre-signed URL.

    Freshness:
        FeeCertificateService checks whether any invoice for this student+year
        was updated after generated_at. If so, it sets r2_pdf_key = NULL and
        regenerates so the certificate reflects the latest state.
    """

    __tablename__ = "fee_certificate_logs"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)

    student_id: int = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Certificate serial number (e.g. CERT/2025-26/000001)
    certificate_number: str = Column(String(50), nullable=False)

    # Financial snapshot at generation time (Decimal, never float)
    tuition_amount_billed: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Sum of invoice_items.amount for component_type='tuition' (non-cancelled invoices).",
    )
    total_fees_billed: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Sum of invoices.total_amount for all non-cancelled invoices this year.",
    )
    total_fees_paid: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Sum of invoices.amount_paid for all non-cancelled invoices this year.",
    )

    # PDF caching
    r2_pdf_key: str | None = Column(
        String(500),
        nullable=True,
        comment=(
            "R2 object key for the cached certificate PDF. "
            "NULL = not yet generated / stale (needs regeneration)."
        ),
    )
    pdf_generated_at: dt.datetime | None = Column(
        "pdf_generated_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=True,
    )

    # Audit
    generated_by: str | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
        comment="Profile UUID of the admin/accountant who requested this certificate.",
    )

    # created_at, updated_at from TimestampMixin

    def invalidate_cache(self) -> None:
        """Set r2_pdf_key = NULL to trigger regeneration on next download."""
        self.r2_pdf_key = None
        self.pdf_generated_at = None

    @property
    def is_cached(self) -> bool:
        return self.r2_pdf_key is not None

    def __repr__(self) -> str:
        return (
            f"<FeeCertificateLog id={self.id} "
            f"cert={self.certificate_number!r} "
            f"student={self.student_id} "
            f"year={self.academic_year_id}>"
        )