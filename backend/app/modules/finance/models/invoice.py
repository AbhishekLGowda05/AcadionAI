"""
Finance Module — Invoice Models

Tables:
    invoice_number_sequences  — Running counter for invoice numbers per school/year
    invoice_pdf_templates     — Jinja2 HTML templates for PDF generation
    invoices                  — Student-facing fee invoices
    invoice_items             — Line items within an invoice (one per fee component)
    invoice_applied_discounts — Discount records applied when invoice was generated

Critical design notes:
    balance_due is a GENERATED ALWAYS column in PostgreSQL:
        balance_due = total_amount - amount_paid
    It is mapped as Computed() with persisted=True. NEVER assign to it in Python.
    After any amount_paid change: await session.refresh(invoice, ["balance_due"])

    status uses the invoice_status_type ENUM (create_type=False).

    idempotency_key = "{school_id}:{student_id}:{fee_term_id}"
    Unique partial index (WHERE idempotency_key IS NOT NULL) prevents
    duplicate invoice generation on concurrent bulk runs.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Computed,
    Date,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
if TYPE_CHECKING:
    from app.modules.finance.models import Discount
    from app.modules.finance.models import FeeComponent, FeeTerm
    from app.modules.finance.models import Payment, PaymentAllocation


# ──────────────────────────────────────────────────────────────────────────────
# ENUMs (already exist in DB — create_type=False)
# ──────────────────────────────────────────────────────────────────────────────

_INVOICE_STATUS_TYPE = Enum(
    "draft", "issued", "partial", "paid", "overdue", "cancelled",
    name="invoice_status_type",
    create_type=False,
)

_PDF_TEMPLATE_TYPE = Enum(
    "invoice", "receipt", "voucher",
    name="pdf_template_type",
    create_type=False,
)


# ──────────────────────────────────────────────────────────────────────────────
# InvoiceNumberSequence
# ──────────────────────────────────────────────────────────────────────────────

class InvoiceNumberSequence(Base, SchoolIsolatedMixin):
    """
    Running counter for invoice numbers per school per academic year.

    The generate_invoice_number(school_id, academic_year_id) PostgreSQL function
    atomically increments last_sequence and returns the formatted number.

    Format: {school_code}/{academic_year_name}/{LPAD(last_sequence, 6, '0')}
    Example: DPS/2025-26/000042

    Backend MUST call generate_invoice_number() within the same transaction
    as the invoice INSERT to guarantee uniqueness under concurrent load.

    Note: No TimestampMixin used directly; columns declared inline to match
    the exact DB column names (both created_at and updated_at present).
    """

    __tablename__ = "invoice_number_sequences"

    __table_args__ = (
        UniqueConstraint(
            "school_id", "academic_year_id",
            name="uq_invoice_number_sequence",
        ),
    )

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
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
            f"<InvoiceNumberSequence school={self.school_id} "
            f"year={self.academic_year_id} last_seq={self.last_sequence}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# InvoicePdfTemplate
# ──────────────────────────────────────────────────────────────────────────────

class InvoicePdfTemplate(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    Jinja2 HTML template used by PDFService to render invoice/receipt/voucher PDFs.

    Resolution order (in PDFService):
        1. Template where school_id matches AND component_id = invoice component (most specific)
        2. Template where school_id matches AND component_id IS NULL AND is_default = True
        3. Raise NoPdfTemplateError

    html_content is a Jinja2 template string. Available variables:
        {{ student_name }}, {{ student_admission_number }},
        {{ school_name }}, {{ school_logo_url }},
        {{ invoice_number }}, {{ invoice_date }}, {{ due_date }},
        {{ items }},   -- list of InvoiceItem dicts
        {{ subtotal }}, {{ gst_total }}, {{ discount_total }},
        {{ total_amount }}, {{ amount_paid }}, {{ balance_due }},
        {{ school_code }}, {{ academic_year }}, {{ fee_term_name }}

    r2_template_key: optional R2 object key if the template is also cached
    in Cloudflare R2. The DB is the source of truth; R2 is a read cache only.
    """

    __tablename__ = "invoice_pdf_templates"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    template_name: str = Column(String(100), nullable=False)
    template_type: str = Column(
        _PDF_TEMPLATE_TYPE,
        nullable=False,
        server_default="invoice",
        comment="invoice, receipt, or voucher",
    )
    component_id: int | None = Column(
        Integer,
        ForeignKey("fee_components.id", ondelete="SET NULL"),
        nullable=True,
        comment="NULL = default template for this type. Set for component-specific layouts.",
    )
    html_content: str = Column(Text, nullable=False)
    r2_template_key: str | None = Column(String(500), nullable=True)
    is_active: bool = Column(Boolean, nullable=False, server_default="true")
    is_default: bool = Column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="True = fallback template for (school_id, template_type) when no component match.",
    )
    created_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    def __repr__(self) -> str:
        return (
            f"<InvoicePdfTemplate id={self.id} type={self.template_type!r} "
            f"default={self.is_default} school={self.school_id}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# Invoice
# ──────────────────────────────────────────────────────────────────────────────

class Invoice(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    A student-facing fee invoice for a specific billing term.

    Lifecycle states (invoice_status_type ENUM):
        draft     → generated but not yet sent to parent
        issued    → sent to parent, payment pending
        partial   → partially paid; balance_due > 0
        paid      → fully settled; balance_due == 0
        overdue   → past due_date, not fully paid (set by nightly cron)
        cancelled → cancelled by admin (student left, error correction, etc.)

    CRITICAL COLUMNS:
        balance_due     — GENERATED ALWAYS AS (total_amount - amount_paid) STORED
                          Never assign this in Python. Call session.refresh(invoice)
                          after any amount_paid change.
        idempotency_key — "{school_id}:{student_id}:{fee_term_id}"
                          Unique partial index prevents duplicate generation.
        pdf_r2_key      — R2 object key for the cached PDF.
                          Set to NULL to invalidate cache; triggers regeneration
                          on next download request.
        segment         — Snapshot of student's segment (boys/girls/all) at generation time.
                          Stored as plain VARCHAR so it remains readable even if the
                          class_fee_segment ENUM values change in the future.
    """

    __tablename__ = "invoices"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    student_id: int = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Invoice identification
    invoice_number: str = Column(
        String(50),
        nullable=False,
        comment="Format: {school_code}/{year_label}/{padded_seq} e.g. DPS/2025-26/000042",
    )
    status: str = Column(
        _INVOICE_STATUS_TYPE,
        nullable=False,
        server_default="draft",
    )

    # Dates
    issue_date: dt.date = Column(
        Date,
        nullable=False,
        server_default=__import__("sqlalchemy").func.current_date(),
    )
    due_date: dt.date = Column(Date, nullable=False)

    # Term linkage (migration 120000)
    fee_term_id: int | None = Column(
        Integer,
        ForeignKey("fee_terms.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    # Financial amounts
    subtotal: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Sum of base_amount across all invoice_items (pre-GST, pre-discount).",
    )
    discount_total: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Total discount applied (component-level + template-level).",
    )
    tax_total: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Sum of gst_amount across all invoice_items.",
    )
    fine_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Non-late-fee fines (if any). Kept for legacy compat.",
    )
    late_fee_applied: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Total late fee applied to this invoice by LateFeeService.",
    )
    total_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="subtotal + tax_total - discount_total + late_fee_applied. Invoice face value.",
    )
    amount_paid: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Sum of all payment_allocations.amount_allocated for this invoice.",
    )

    # GENERATED ALWAYS column — NEVER SET IN PYTHON
    # After any amount_paid update: await session.refresh(invoice, ['balance_due'])
    balance_due: Decimal = Column(
        Numeric(12, 2),
        Computed("total_amount - amount_paid", persisted=True),
        nullable=True,                    # nullable in SQLAlchemy; NOT NULL in DB
        comment=(
            "COMPUTED COLUMN: total_amount - amount_paid. "
            "Never assign. Always refresh after amount_paid changes."
        ),
    )

    # Metadata
    idempotency_key: str | None = Column(
        String(100),
        nullable=True,
        unique=False,                     # unique partial index handled by DB migration
        comment=(
            "Format: {school_id}:{student_id}:{fee_term_id}. "
            "DB partial unique index (WHERE IS NOT NULL) prevents duplicate generation."
        ),
    )
    segment: str | None = Column(
        String(20),
        nullable=True,
        comment=(
            "Snapshot of student's segment (boys/girls/all/hosteller/day_scholar) "
            "at invoice generation time. Stored as VARCHAR for long-term readability."
        ),
    )
    generated_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    # PDF caching (migration 120000)
    pdf_r2_key: str | None = Column(
        String(500),
        nullable=True,
        comment=(
            "R2 object key: invoices/{school_id}/{year}/{term_id}/{invoice_number}.pdf "
            "NULL = not yet generated. Set to NULL to invalidate and trigger regeneration."
        ),
    )
    pdf_generated_at: dt.datetime | None = Column(
        "pdf_generated_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=True,
    )

    # Misc
    scholarship_ref: str | None = Column(String(100), nullable=True)
    notes: str | None = Column(Text, nullable=True)

    # ── Relationships ──────────────────────────────────────────────────────
    fee_term: Mapped[FeeTerm | None] = relationship(
        "FeeTerm",
        back_populates="invoices",
        lazy="select",
    )
    items: Mapped[list[InvoiceItem]] = relationship(
        "InvoiceItem",
        back_populates="invoice",
        lazy="selectin",            # items always needed when invoice is loaded
        cascade="all, delete-orphan",
        order_by="InvoiceItem.id",
    )
    applied_discounts: Mapped[list[InvoiceAppliedDiscount]] = relationship(
        "InvoiceAppliedDiscount",
        back_populates="invoice",
        lazy="select",
        cascade="all, delete-orphan",
    )
    allocations: Mapped[list[PaymentAllocation]] = relationship(
        "PaymentAllocation",
        back_populates="invoice",
        lazy="select",
    )

    # ── Properties ────────────────────────────────────────────────────────
    @property
    def is_terminal(self) -> bool:
        """
        True when the invoice is in a terminal state.

        Terminal invoices must not be modified. Any change attempt
        should raise InvoiceAlreadyPaidError or InvoiceCancelledError.
        """
        return self.status in ("paid", "cancelled")

    @property
    def is_outstanding(self) -> bool:
        """True when the invoice has an outstanding balance."""
        return self.status in ("issued", "partial", "overdue")

    @property
    def has_cached_pdf(self) -> bool:
        """True when a PDF has been generated and is cached in R2."""
        return self.pdf_r2_key is not None

    def invalidate_pdf_cache(self) -> None:
        """
        Clear the cached PDF reference.

        Must be called after any financial change to the invoice
        (late fee applied, discount added, payment recorded) so that
        the next download request triggers fresh PDF generation.
        """
        self.pdf_r2_key = None
        self.pdf_generated_at = None

    def __repr__(self) -> str:
        return (
            f"<Invoice id={self.id} number={self.invoice_number!r} "
            f"status={self.status!r} total={self.total_amount} paid={self.amount_paid}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# InvoiceItem
# ──────────────────────────────────────────────────────────────────────────────

class InvoiceItem(Base):
    """
    A single line item on an invoice, corresponding to one fee component.

    Financial breakdown per line:
        base_amount     — Pre-GST component amount
        gst_rate        — GST % applied (snapshot at generation time)
        gst_amount      — Rupee GST = base_amount * gst_rate / 100 (if not inclusive)
        total_amount    — base_amount + gst_amount (gross before discount)
        discount_amount — Component-scope discount applied to this line
        net_amount      — total_amount - discount_amount (what appears on invoice)

    Snapshots:
        component_name_snapshot — Component name at invoice generation time.
            Preserved so invoices remain readable even if the component is renamed.
        gst_rate — Snapshot of the GST rate at generation time.
            Prevents retroactive changes to component GST config from affecting
            historical invoices.

    The legacy amount column is kept for backward compat.
    New code should use base_amount / net_amount.
    """

    __tablename__ = "invoice_items"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    invoice_id: int = Column(
        BigInteger,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    component_id: int | None = Column(
        Integer,
        ForeignKey("fee_components.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Snapshots (immutable after generation)
    description: str = Column(String(255), nullable=False)
    component_name_snapshot: str | None = Column(
        String(255),
        nullable=True,
        comment="Snapshot of fee_component.name at invoice generation. Preserved if component is renamed.",
    )

    # Legacy column — kept for compat; equals base_amount for new invoices
    amount: Decimal = Column(Numeric(12, 2), nullable=False, server_default="0.00")

    # Full GST breakdown (migration 120000)
    base_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Pre-GST component amount.",
    )
    gst_rate: Decimal = Column(
        Numeric(5, 2),
        nullable=False,
        server_default="0.00",
        comment="GST % snapshot from fee_components.gst_rate at generation time.",
    )
    gst_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Rupee GST = base_amount * gst_rate / 100 (or reverse calculation if inclusive).",
    )
    total_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="base_amount + gst_amount (gross before any discount).",
    )
    discount_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Component-scope discount applied to this line.",
    )
    net_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="total_amount - discount_amount. Final amount shown on invoice for this line.",
    )

    # ── Gap 11: GST compliance columns ───────────────────────────────────────
    hsn_sac_code: str | None = Column(
        String(20),
        nullable=True,
        comment="Snapshot of fee_components.hsn_sac_code at invoice generation.",
    )
    gst_type: str | None = Column(
        String(20),
        nullable=True,
        comment="none | cgst_sgst | igst — snapshot at generation time.",
    )
    cgst_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=True,
        server_default="0.00",
        comment="CGST = gst_amount / 2 when gst_type = cgst_sgst.",
    )
    sgst_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=True,
        server_default="0.00",
        comment="SGST = gst_amount / 2 when gst_type = cgst_sgst.",
    )
    igst_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=True,
        server_default="0.00",
        comment="IGST = gst_amount when gst_type = igst.",
    )
 

    # ── Relationships ──────────────────────────────────────────────────────
    invoice: Mapped[Invoice] = relationship(
        "Invoice",
        back_populates="items",
        lazy="select",
    )
    component: Mapped[FeeComponent | None] = relationship(
        "FeeComponent",
        lazy="select",
        foreign_keys=[component_id],
    )

    @property
    def is_gst_applicable(self) -> bool:
        return self.gst_rate > 0
    
    @property
    def is_intrastate(self) -> bool:
        """True when this line item uses CGST + SGST (intra-state GST)."""
        return self.gst_type == "cgst_sgst"
 
    @property
    def is_interstate(self) -> bool:
        """True when this line item uses IGST (inter-state GST)."""
        return self.gst_type == "igst"

    def __repr__(self) -> str:
        return (
            f"<InvoiceItem id={self.id} invoice={self.invoice_id} "
            f"component={self.component_id} net={self.net_amount}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# InvoiceAppliedDiscount
# ──────────────────────────────────────────────────────────────────────────────

class InvoiceAppliedDiscount(Base):
    """
    Records each discount that was applied during invoice generation.

    Created by InvoiceGenerationService when computing invoice totals.
    Provides a full audit trail of which discounts were applied and
    how much was deducted.

    Note: amount_deducted > 0 enforced by DB CHECK constraint.
    """

    __tablename__ = "invoice_applied_discounts"

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)
    invoice_id: int = Column(
        BigInteger,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    discount_id: int = Column(
        Integer,
        ForeignKey("discounts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    amount_deducted: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="Actual rupees deducted from the invoice for this discount.",
    )
    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    # ── Relationships ──────────────────────────────────────────────────────
    invoice: Mapped[Invoice] = relationship(
        "Invoice",
        back_populates="applied_discounts",
        lazy="select",
    )
    discount: Mapped[Discount] = relationship(
        "Discount",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return (
            f"<InvoiceAppliedDiscount invoice={self.invoice_id} "
            f"discount={self.discount_id} deducted={self.amount_deducted}>"
        )